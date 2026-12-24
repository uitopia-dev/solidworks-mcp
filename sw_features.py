"""Part features from explicit user selections in the current workspace model."""

import math

import sw_cad as cad
import sw_model as model
from sw_com import get, invoke


def feature(doc, name):
    item = invoke(doc, "FirstFeature")
    while item:
        if get(item, "Name") == name:
            return item
        item = invoke(item, "GetNextFeature")
    raise ValueError("No such top-level feature")


def selection(doc, types, marks=None):
    sel = get(doc, "SelectionManager")
    count = invoke(sel, "GetSelectedObjectCount2", -1)
    if count != len(types) or any(
        invoke(sel, "GetSelectedObjectType3", i, -1) not in allowed
        for i, allowed in enumerate(types, 1)
    ):
        raise ValueError(f"Expected selected entity types in order: {types}")
    for i, mark in enumerate(marks or (), 1):
        cad.require(invoke(sel, "SetSelectedObjectMark", i, mark, 0), "Could not mark selection")
    return sel


def checked(doc, f):
    cad.require(f, "Feature failed. Check profile, selection order and intersections.")
    model.rebuild(doc)
    code = invoke(f, "GetErrorCode")
    if code:
        raise RuntimeError(f"Feature status {code}. Inspect the unsaved model.")
    return {"feature": get(f, "Name"), "type": invoke(f, "GetTypeName2")}


def suppress(doc, name, value):
    model.ready(doc)
    f = feature(doc, name)
    if invoke(f, "GetTypeName2") in ("RefPlane", "OriginProfileFeature", "HistoryFolder"):
        raise ValueError("Choose a modeling feature")
    if bool(invoke(f, "IsSuppressed")) != value:
        cad.require(invoke(f, "SetSuppression2", 0 if value else 1, 1, None), "Suppression refused")
        model.rebuild(doc)
    cad.require(bool(invoke(feature(doc, name), "IsSuppressed")) == value, "Suppression mismatch")
    return {"feature": name, "suppressed": value}


def constrain(doc, relation):
    model.part(doc)
    sketch = cad.require(cad.sketch(doc), "Edit a part sketch first")
    n = 1 if relation in ("horizontal", "vertical") else 2
    selection(doc, [(10,)] * n)
    mgr = get(sketch, "RelationManager")
    before = invoke(mgr, "GetRelationsCount", 0)
    invoke(doc, "SketchAddConstraints", "sg" + relation.upper())
    after = invoke(mgr, "GetRelationsCount", 0)
    cad.require(after > before, "No new relation detected. Check existing constraints.")
    return {"relation": relation, "added": after - before}


def dimension(app, doc, point):
    model.part(doc)
    cad.require(cad.sketch(doc), "Edit a part sketch first")
    selection(doc, [(10,)])
    if any(abs(v) > 10000 for v in point):
        raise ValueError("Position outside 10 m range")
    # Avoid the modal value prompt. Restore the application preference even on failure.
    prompt = invoke(app, "GetUserPreferenceToggle", 10)
    try:
        if prompt:
            invoke(app, "SetUserPreferenceToggle", 10, False)
            cad.require(
                not invoke(app, "GetUserPreferenceToggle", 10), "Disable dimension prompt first"
            )
        display = invoke(doc, "AddDimension2", *(v / 1000 for v in point))
    finally:
        if prompt:
            invoke(app, "SetUserPreferenceToggle", 10, True)
            cad.require(
                invoke(app, "GetUserPreferenceToggle", 10), "Restore dimension prompt manually"
            )
    cad.require(display, "Cannot dimension the selected entity")
    return model.info(invoke(display, "GetDimension2", 0))


def profile(doc, kind, angle, cut):
    model.ready(doc)
    mgr = get(doc, "FeatureManager")
    if kind == "revolve":
        if not 0 < angle <= 360:
            raise ValueError("Angle must be in (0,360]")
        selection(doc, [(9,), (1, 5)], [0, 4])
        f = invoke(
            mgr,
            "FeatureRevolve2",
            True,
            True,
            False,
            cut,
            False,
            False,
            0,
            0,
            math.radians(angle),
            0.0,
            False,
            False,
            0.0,
            0.0,
            0,
            0.0,
            0.0,
            True,
            True,
            True,
        )
    elif kind == "sweep":
        selection(doc, [(9,), (9,)], [1, 4])
        f = invoke(
            mgr,
            "InsertProtrusionSwept4",
            False,
            False,
            0,
            False,
            False,
            0,
            0,
            False,
            0.0,
            0.0,
            0,
            0,
            True,
            True,
            True,
            0.0,
            True,
            False,
            0.0,
            0,
        )
    else:
        selection(doc, [(9,), (9,)], [1, 1])
        f = invoke(
            mgr,
            "InsertProtrusionBlend2",
            False,
            True,
            False,
            1.0,
            0,
            0,
            1.0,
            1.0,
            True,
            True,
            False,
            0.0,
            0.0,
            0,
            True,
            True,
            True,
            0,
        )
    return checked(doc, f)


def pattern(doc, kind, count, pitch):
    model.ready(doc)
    mgr = get(doc, "FeatureManager")
    if kind == "mirror":
        selection(doc, [(4, 2), (22,)], [2, 1])
        f = invoke(mgr, "InsertMirrorFeature", False, False, True, False)
    elif kind == "linear":
        if not 0 < pitch * (count - 1) <= 10000:
            raise ValueError("Pattern must span at most 10 m")
        selection(doc, [(1, 5), (22,)], [1, 4])
        f = invoke(
            mgr,
            "FeatureLinearPattern5",
            count,
            pitch / 1000,
            1,
            0.0,
            False,
            False,
            "",
            "",
            False,
            False,
            *([False] * 8),
            0.0,
            0.0,
            False,
            False,
        )
    else:
        selection(doc, [(5, 1, 2), (22,)], [1, 4])
        f = invoke(mgr, "FeatureCircularPattern4", count, math.tau, False, "", False, True, False)
    return checked(doc, f)


def shell(doc, point, thickness):
    model.ready(doc)
    if not 0 < thickness <= 10000 or any(abs(v) > 10000 for v in point):
        raise ValueError("Use positive thickness and coordinates within 10 m")
    face = cad.planar_face(doc, tuple(v / 1000 for v in point))
    invoke(doc, "ClearSelection2", True)
    cad.require(invoke(face, "Select4", False, cad.NULL), "Cannot select opening")
    old = get(invoke(get(doc, "Extension"), "GetLastFeatureAdded"), "Name")
    invoke(doc, "InsertFeatureShell", thickness / 1000, False)
    f = invoke(get(doc, "Extension"), "GetLastFeatureAdded")
    cad.require(f and get(f, "Name") != old, "No new shell feature")
    return checked(doc, f)


# Nominal ISO metric coarse sizes and normal clearance / tap drill diameters (mm).
ISO = {3: (3.4, 2.5), 4: (4.5, 3.3), 5: (5.5, 4.2), 6: (6.6, 5.0), 8: (9.0, 6.8), 10: (11.0, 8.5)}


def fastener(doc, point, style, size, depth):
    model.ready(doc)
    if not 0 < depth <= 10000 or any(abs(v) > 10000 for v in point):
        raise ValueError("Invalid point or depth")
    if len(invoke(doc, "GetBodies2", 0, False) or ()) != 1:
        raise ValueError("Choose a single solid part")
    if style == "tap" and depth <= 2 * size:
        raise ValueError("Allow more drill depth than the default two-diameter thread length")
    kind, fast = {"counterbore": (0, 139), "countersink": (1, 140), "tap": (4, 147)}[style]
    xyz = tuple(v / 1000 for v in point)
    face = cad.planar_face(doc, xyz)
    invoke(doc, "ClearSelection2", True)
    cad.require(invoke(face, "Select4", False, cad.NULL), "Face selection failed")
    sel = get(doc, "SelectionManager")
    cad.require(invoke(sel, "SetSelectionPoint2", 1, -1, *xyz), "Cannot place hole")
    if math.dist(invoke(sel, "GetSelectionPoint2", 1, -1), xyz) > 1e-8:
        raise RuntimeError("Hole position mismatch")
    f = invoke(
        get(doc, "FeatureManager"),
        "HoleWizard5",
        kind,
        8,
        fast,
        f"M{size}",
        0,
        ISO[size][int(kind == 4)] / 1000,
        depth / 1000,
        -1.0,
        *([-1.0] * 12),
        "",
        False,
        True,
        True,
        True,
        True,
        False,
    )
    result = checked(doc, f)
    data = invoke(f, "GetDefinition")
    actual = get(data, "TapDrillDepth" if kind == 4 else "HoleDepth") * 1000
    if (
        get(data, "EndCondition") != 0
        or (kind == 4 and get(data, "ThreadDepth") <= 0)
        or get(data, "FastenerType2") != fast
        or get(data, "FastenerSize") != f"M{size}"
        or not math.isclose(actual, depth)
    ):
        raise RuntimeError(f"Check unsaved hole size and depth ({actual} mm)")
    return {
        **result,
        "size": f"M{size}",
        "drill_depth_mm": actual,
        "thread_depth_mm": get(data, "ThreadDepth") * 1000 if kind == 4 else None,
    }
