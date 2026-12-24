"""Workspace-only edits on saved assemblies and exact top-level occurrences."""

import math
from pathlib import Path

import pythoncom as pc
from win32com.client import VARIANT

import sw_assembly as reports
import sw_cad as cad
import sw_model as model
from sw_com import active, get, invoke


def prepare(doc):
    reports.assembly(doc)
    path = cad.path_for(invoke(doc, "GetPathName"), [".sldasm"])
    target = invoke(doc, "GetEditTarget")
    if not target or Path(invoke(target, "GetPathName")) != path or cad.sketch(doc):
        raise ValueError("Exit in-context and sketch editing first")
    if invoke(doc, "IsOpenedReadOnly"):
        raise ValueError("Read-only assembly")
    return path


def find(doc, name):
    matches = [x for x in invoke(doc, "GetComponents", True) or () if get(x, "Name2") == name]
    if len(matches) != 1:
        raise ValueError("Use an exact unique top-level component name")
    item = matches[0]
    if invoke(item, "GetSuppression2") == 5:
        raise ValueError("Internal component ID mismatch")
    return item


def select(doc, item):
    invoke(doc, "ClearSelection2", True)
    cad.require(invoke(item, "Select4", False, cad.NULL, False), "Component selection failed")


def put(obj, key, value, ref=False):
    kind = pc.DISPATCH_PROPERTYPUTREF if ref else pc.DISPATCH_PROPERTYPUT
    obj.Invoke(obj.GetIDsOfNames(key), 0, kind, False, value)


def coords(values):
    if not all(abs(x) <= 10000 for x in values):
        raise ValueError("Translation exceeds 10 m")
    return [v / 1000 for v in values]


def insert(app, doc, filepath, point):
    parent = prepare(doc)
    path = cad.path_for(filepath, [".sldprt", ".sldasm"])
    if path == parent or cad.conflicting_document(app, path):
        raise ValueError("Self reference or ambiguous file")
    if not any(Path(invoke(d, "GetPathName")) == path for d in invoke(app, "GetDocuments") or ()):
        raise ValueError("Open the component first, then activate the assembly")
    item = cad.require(
        invoke(doc, "AddComponent5", str(path), 0, "", False, "", *coords(point)),
        "Insertion failed",
    )
    if Path(invoke(item, "GetPathName")) != path:
        raise RuntimeError("Unexpected component. Inspect the assembly.")
    name = get(item, "Name2")
    model.rebuild(doc)
    return {"component": name, "path": str(path)}


def position(doc, name, point, axis, angle):
    prepare(doc)
    item = find(doc, name)
    if (
        invoke(item, "IsFixed")
        or invoke(item, "GetMates")
        or invoke(item, "GetSuppression2") not in (2, 3)
    ):
        raise ValueError("Choose a floating, resolved, unmated component")
    transform = get(item, "Transform2")
    data = list(get(transform, "ArrayData"))
    if angle is not None:
        if not abs(angle) <= 360:
            raise ValueError("Rotation must be within 360 degrees")
        i = ("x", "y", "z").index(axis)
        j, k = (i + 1) % 3, (i + 2) % 3
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        for base in (0, 3, 6):
            a, b = data[base + j], data[base + k]
            data[base + j], data[base + k] = a * c - b * s, a * s + b * c
    if point is not None:
        data[9:12] = coords(point)
    put(transform, "ArrayData", VARIANT(pc.VT_ARRAY | pc.VT_R8, data))
    put(item, "Transform2", transform, True)
    model.rebuild(doc)
    actual = get(get(find(doc, name), "Transform2"), "ArrayData")
    if math.dist(data[:12], actual[:12]) > 1e-7:
        raise RuntimeError("Transform not retained after rebuild")
    return {
        "component": name,
        "origin_mm": [v * 1000 for v in actual[9:12]],
        "rotation": list(actual[:9]),
    }


def state(doc, name, action):
    prepare(doc)
    item = find(doc, name)
    if action in ("fix", "float"):
        select(doc, item)
        try:
            invoke(doc, "FixComponent" if action == "fix" else "UnfixComponent")
        finally:
            invoke(doc, "ClearSelection2", True)
    else:
        invoke(item, "SetSuppression2", 0 if action == "suppress" else 3)
    model.rebuild(doc)
    item = find(doc, name)
    current = invoke(item, "GetSuppression2")
    fixed = bool(invoke(item, "IsFixed"))
    if not {
        "fix": fixed,
        "float": not fixed,
        "suppress": current == 0,
        "resolve": current in (2, 3),
    }[action]:
        raise RuntimeError("Component state did not change as requested")
    return {"component": name, "state": current, "fixed": fixed}


def replace(app, doc, name, filepath):
    parent = prepare(doc)
    item = find(doc, name)
    old = cad.path_for(invoke(item, "GetPathName"), [".sldprt", ".sldasm"])
    path = cad.path_for(filepath, [old.suffix.lower()])
    if (
        old.name.casefold() == path.name.casefold()
        or path in (parent, old)
        or cad.conflicting_document(app, path)
    ):
        raise ValueError("Invalid or ambiguous replacement")
    if any(invoke(d, "GetSaveFlag") for d in invoke(app, "GetDocuments") or ()):
        raise ValueError("Save open documents first. SOLIDWORKS may close component windows.")

    def count(p):
        return sum(
            Path(invoke(x, "GetPathName")) == p for x in invoke(doc, "GetComponents", True) or ()
        )

    before = count(path), count(old)
    select(doc, item)
    try:
        ok = invoke(doc, "ReplaceComponents2", str(path), "", False, 0, True)
    finally:
        invoke(doc, "ClearSelection2", True)
    cad.require(ok, "Replacement failed")
    if Path(invoke(active(app), "GetPathName")) != parent:
        raise RuntimeError("Active document changed. Inspect assembly.")
    model.rebuild(doc)
    if (count(path), count(old)) != (before[0] + 1, before[1] - 1):
        raise RuntimeError("Unexpected replacement count. Review unsaved assembly.")
    return {"old": str(old), "new": str(path), "mates": reports.mates(doc)}


def configure(doc, name):
    prepare(doc)
    if name not in invoke(doc, "GetConfigurationNames"):
        raise ValueError("Unknown assembly configuration")
    if model.config(doc) == name:
        return {"configuration": name}
    cad.require(invoke(doc, "ShowConfiguration2", name), "Configuration activation failed")
    model.rebuild(doc)
    cad.require(model.config(doc) == name, "Configuration mismatch")
    return {"configuration": name}


def plane(item, label):
    index = ("Front", "Top", "Right").index(label)
    feature = invoke(item, "FirstFeature")
    while feature:
        if invoke(feature, "GetTypeName2") == "RefPlane":
            if index == 0:
                return feature
            index -= 1
        feature = invoke(feature, "GetNextFeature")
    raise ValueError("Missing reference plane")


def add_mate(doc, first, second, plane_a, plane_b, kind, offset):
    prepare(doc)
    if first == second or not 0 <= offset <= 10000 or (kind == "distance") != (offset > 0):
        raise ValueError(
            "Choose distinct components and specify a positive offset only for distance"
        )
    planes = [plane(find(doc, n), p) for n, p in [(first, plane_a), (second, plane_b)]]
    previous = {get(f, "Name") for f in reports.mate_features(doc)}
    invoke(doc, "ClearSelection2", True)
    try:
        for f in planes:
            cad.require(invoke(f, "Select2", True, 1), "Plane selection failed")
        status = model.byref_int()
        d = offset / 1000
        mate = invoke(
            doc,
            "AddMate5",
            {"coincident": 0, "parallel": 3, "distance": 5}[kind],
            2,
            False,
            d,
            d,
            d,
            1.0,
            1.0,
            0.0,
            0.0,
            0.0,
            False,
            False,
            0,
            status,
        )
        cad.require(mate and status.value == 1, f"Mate failed ({status.value})")
    finally:
        invoke(doc, "ClearSelection2", True)
    model.rebuild(doc)
    added = [m for m in reports.mates(doc)["mates"] if m["name"] not in previous]
    cad.require(len(added) == 1 and not added[0]["code"], "Check mate and unsaved assembly")
    return added[0]


def remove_mate(doc, name):
    prepare(doc)
    matches = [f for f in reports.mate_features(doc) if get(f, "Name") == name]
    if len(matches) != 1 or invoke(matches[0], "GetTypeName2") not in (
        "MateCoincident",
        "MateParallel",
        "MateDistance",
        "MateDistanceDim",
    ):
        raise ValueError("Specify one supported mate by its exact name")
    invoke(doc, "ClearSelection2", True)
    try:
        cad.require(invoke(matches[0], "Select2", False, 0), "Mate selection failed")
        cad.require(invoke(get(doc, "Extension"), "DeleteSelection2", 0), "Mate deletion failed")
    finally:
        invoke(doc, "ClearSelection2", True)
    model.rebuild(doc)
    cad.require(all(get(f, "Name") != name for f in reports.mate_features(doc)), "Mate remains")
    return {"removed": name}
