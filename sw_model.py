"""Part tools. Lengths in mm, angles in degrees, mass in kg."""

import math
import tempfile
from pathlib import Path

import pythoncom as pc
from win32com.client import VARIANT

import sw_cad as cad
from sw_com import get, invoke


def part(doc):
    if invoke(doc, "GetType") != 1:
        raise ValueError("Activate a part document")


def ready(doc):
    part(doc)
    if cad.sketch(doc) is not None:
        raise ValueError("Close the sketch first")


def rebuild(doc):
    cad.require(invoke(doc, "EditRebuild3"), "Rebuild failed. Inspect the unsaved part.")


def config(doc):
    return get(get(get(doc, "ConfigurationManager"), "ActiveConfiguration"), "Name")


def dimension(doc, name):
    if name.count("@") != 1 or not all(s.strip() for s in name.split("@")):
        raise ValueError("Use dimension@feature from the active part")
    dim = cad.require(invoke(doc, "Parameter", name), "Dimension not found")
    if get(dim, "FullName").rsplit("@", 1)[0] != name:
        raise ValueError("Dimension name did not match exactly")
    return dim


def info(dim):
    kind = invoke(dim, "GetType")
    if kind not in (0, 1):
        raise ValueError("Expected a linear or angular dimension")
    raw = get(dim, "SystemValue")
    return {
        "name": get(dim, "FullName").rsplit("@", 1)[0],
        "unit": "mm" if kind == 0 else "deg",
        "value": raw * 1000 if kind == 0 else math.degrees(raw),
        "driving": get(dim, "DrivenState") == 2 and not get(dim, "ReadOnly"),
    }


def dimensions(doc, name, limit):
    part(doc)
    if name is not None:
        return {"dimensions": [info(dimension(doc, name))], "truncated": False}
    feat = invoke(doc, "FirstFeature")
    rows = {}
    for _ in range(500):
        if not feat:
            break
        display = invoke(feat, "GetFirstDisplayDimension")
        for _ in range(500):
            if not display:
                break
            dim = invoke(display, "GetDimension2", 0)
            if dim and invoke(dim, "GetType") in (0, 1):
                row = info(dim)
                rows[row["name"]] = row
                if len(rows) > limit:
                    return {"dimensions": list(rows.values())[:limit], "truncated": True}
            display = invoke(feat, "GetNextDisplayDimension", display)
        if display:
            return {"dimensions": list(rows.values())[:limit], "truncated": True}
        feat = invoke(feat, "GetNextFeature")
    return {"dimensions": list(rows.values()), "truncated": bool(feat)}


def set_dimension(doc, name, value, unit):
    ready(doc)
    dim = dimension(doc, name)
    before = info(dim)
    if not before["driving"] or before["unit"] != unit:
        raise ValueError("Check driving state and unit (mm or deg)")
    if not 0 < value <= (10000 if unit == "mm" else 360):
        raise ValueError("Expected a positive value up to 10000 mm or 360 deg")
    raw = value / 1000 if unit == "mm" else math.radians(value)
    status = invoke(dim, "SetSystemValue3", raw, 1, None)  # active configuration
    if status != 0:
        raise RuntimeError(f"SetSystemValue3 failed ({status})")
    rebuild(doc)
    after = info(dimension(doc, name))
    if not math.isclose(after["value"], value, abs_tol=1e-8):
        raise RuntimeError("Value changed during rebuild. Check equations and the unsaved part.")
    return {**after, "previous": before["value"]}


def material(doc):
    part(doc)
    cfg = config(doc)
    db = VARIANT(pc.VT_BYREF | pc.VT_BSTR, "")
    name = invoke(doc, "GetMaterialPropertyName2", cfg, db)
    return {"configuration": cfg, "name": name or "", "database": db.value or ""}


def set_material(app, doc, name, database):
    ready(doc)
    if not name.strip() or not database.strip():
        raise ValueError("Material and database must be specified")
    paths = invoke(app, "GetMaterialDatabases") or ()
    matches = [Path(p) for p in paths if Path(p).stem.casefold() == database.casefold()]
    if len(matches) != 1 or not matches[0].is_absolute() or matches[0].drive.startswith("\\"):
        raise ValueError("Specify a unique registered local material database stem")
    cfg = config(doc)
    invoke(doc, "SetMaterialPropertyName2", cfg, str(matches[0]), name)
    rebuild(doc)
    result = material(doc)
    if (
        result["configuration"] != cfg
        or result["name"] != name
        or result["database"].casefold() != database.casefold()
    ):
        raise RuntimeError("Material not confirmed. Check the database and unsaved part.")
    return result


def byref_int():
    return VARIANT(pc.VT_BYREF | pc.VT_I4, 0)


def mass(doc):
    part(doc)
    status = byref_int()
    values = invoke(get(doc, "Extension"), "GetMassProperties2", 1, status, False)
    if status.value or not values or len(values) < 6 or not all(map(math.isfinite, values[:6])):
        raise RuntimeError(f"Mass properties unavailable ({status.value})")
    return {
        "mass_kg": values[5],
        "center_mm": [v * 1000 for v in values[:3]],
        "volume_mm3": values[3] * 1e9,
        "part_material": material(doc)["name"],
    }


def export(doc, filename):
    ready(doc)
    path = cad.path_for(filename, [".step", ".stp", ".stl"], output=True)
    err, warn = byref_int(), byref_int()
    invoke(doc, "ClearSelection2", True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / path.name
        ok = invoke(get(doc, "Extension"), "SaveAs", str(temp), 0, 3, cad.NULL, err, warn)
        if not ok or err.value or not temp.is_file() or not temp.stat().st_size:
            raise RuntimeError(f"Export failed ({err.value}, warnings {warn.value})")
        temp.rename(path)  # Windows refuses an existing destination.
    return {"path": str(path), "bytes": path.stat().st_size, "warnings": warn.value}


def hole(doc, point, diameter, depth):
    ready(doc)
    if any(not abs(v) <= 10000 for v in point) or not 0 < diameter <= 100:
        raise ValueError("Coordinates up to 10 m and diameter up to 100 mm")
    if depth is not None and not 0 < depth <= 10000:
        raise ValueError("Invalid depth")
    size = f"{diameter:.1f}"
    if float(size) != diameter:
        raise ValueError("Use an ISO drill size in increments of 0.1 mm")
    bodies = invoke(doc, "GetBodies2", 0, False) or ()
    if len(bodies) != 1:
        raise ValueError("Hole Wizard requires one solid body")
    xyz = tuple(v / 1000 for v in point)
    face = cad.planar_face(doc, xyz)
    sel = get(doc, "SelectionManager")
    invoke(doc, "ClearSelection2", True)
    cad.require(invoke(face, "Select4", False, cad.NULL), "Face selection failed")
    cad.require(invoke(sel, "SetSelectionPoint2", 1, -1, *xyz), "Cannot set hole center")
    if math.dist(invoke(sel, "GetSelectionPoint2", 1, -1), xyz) > 1e-8:
        raise RuntimeError("Selection point mismatch")
    # swWzdHole, swStandardISO, swStandardISODrillSizes. Start blind, then
    # change the definition for Through All (direct creation can return null).
    feature = invoke(
        get(doc, "FeatureManager"),
        "HoleWizard5",
        2,
        8,
        143,
        "Ø" + size,
        0,
        diameter / 1000,
        (depth or diameter) / 1000,
        -1.0,
        0.0,
        math.radians(118),
        *([-1.0] * 10),
        "",
        False,
        True,
        True,
        True,
        True,
        False,
    )
    cad.require(feature, "Hole Wizard failed. Check ISO size, Toolbox and placement.")
    if depth is None:
        through_all(doc, feature)
    rebuild(doc)
    check = invoke(feature, "GetDefinition")
    if (
        get(check, "EndCondition") != int(depth is None)
        or not math.isclose(get(check, "HoleDiameter") * 1000, diameter)
        or (depth is not None and not math.isclose(get(check, "HoleDepth") * 1000, depth))
    ):
        raise RuntimeError("Hole definition mismatch. Inspect the unsaved part.")
    return {
        "feature": get(feature, "Name"),
        "diameter_mm": diameter,
        "depth_mm": depth,
        "through_all": depth is None,
        "requested_center_mm": point,
    }


def through_all(doc, feature):
    data = invoke(feature, "GetDefinition")
    cad.require(invoke(data, "AccessSelections", doc, cad.NULL), "Check unsaved blind hole")
    try:
        data.Invoke(data.GetIDsOfNames("EndCondition"), 0, pc.DISPATCH_PROPERTYPUT, False, 1)
        modified = invoke(feature, "ModifyDefinition", data, doc, cad.NULL)
    except Exception as exc:
        try:
            invoke(data, "ReleaseSelectionAccess")
        except Exception as cleanup:
            exc.add_note(f"Selection access cleanup failed: {cleanup}")
        raise
    cad.require(modified, "Through All failed. Inspect the unsaved blind hole.")
