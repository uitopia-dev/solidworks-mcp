"""Desktop CAD operations. All numeric distances at the COM boundary are metres."""

import math
import os
import shutil
import tempfile
from pathlib import Path

import pythoncom
from win32com.client import VARIANT

from sw_com import active, describe, get, invoke

default_unit = "mm"
SCALE = {"mm": 0.001, "cm": 0.01, "m": 1.0, "inch": 0.0254, "foot": 0.3048}
TYPES = {".sldprt": 1, ".sldasm": 2, ".slddrw": 3}
NULL = VARIANT(pythoncom.VT_DISPATCH, None)


def workspace():
    configured = Path(os.environ["SW_MCP_WORKSPACE"])
    if not configured.is_absolute() or configured.drive.startswith("\\"):
        raise ValueError("SW_MCP_WORKSPACE must be an absolute local directory")
    root = configured.resolve(strict=True)
    if not root.is_dir() or root.drive.startswith("\\"):
        raise ValueError("Expected a local workspace directory")
    return root


def path_for(name, suffixes, *, output=False):
    root = workspace()
    candidate = Path(name)
    if not name or ":" in str(candidate)[len(candidate.drive) :]:
        raise ValueError("Invalid workspace or path")
    if candidate.drive.startswith("\\") or (
        os.path.isreserved(candidate) if hasattr(os.path, "isreserved") else candidate.is_reserved()
    ):
        raise ValueError("Local document paths only")
    lexical = root / candidate
    if lexical.is_symlink():
        raise ValueError("Document symlinks are not allowed")
    path = lexical.resolve()
    if not path.is_relative_to(root) or path.suffix.lower() not in suffixes:
        raise ValueError("Invalid extension or path outside SW_MCP_WORKSPACE")
    if output:
        if path.exists() or not path.parent.is_dir():
            raise ValueError("Choose an unused filename in an existing directory")
    elif path.is_file() and path.stat().st_nlink > 1:
        raise ValueError("Use a private copy instead of a hard-linked document")
    elif not path.is_file():
        raise FileNotFoundError(name)
    return path


def require(value, message):
    if not value:
        raise RuntimeError(message)
    return value


def new(app, kind, template=None):
    if template:
        template = str(path_for(template, [{1: ".prtdot", 2: ".asmdot", 3: ".drwdot"}[kind]]))
    else:
        template = invoke(app, "GetDocumentTemplate", kind, "", 6, 0.0, 0.0)
    if kind == 2 and (not template or template.startswith("~")):
        return require(invoke(app, "NewAssembly"), "Set an assembly template")
    require(template, "Configure a default SOLIDWORKS document template.")
    doc = invoke(app, "NewDocument", template, 6, 0.0, 0.0)
    return require(doc, "Cannot create document. Check the template.")


def conflicting_document(app, path, title=None):
    for other in invoke(app, "GetDocuments") or ():
        stored = invoke(other, "GetPathName")
        if stored and Path(stored).resolve() == path:
            continue
        label = invoke(other, "GetTitle").casefold()
        if stored and Path(stored).name.casefold() == path.name.casefold():
            return True
        if label in {path.name.casefold(), path.stem.casefold(), (title or "").casefold()}:
            return True
    return False


def backup_document(path):
    backup = path.with_name(path.name + ".bak")
    if backup.is_symlink() or (backup.exists() and not backup.is_file()):
        raise ValueError("Expected a regular .bak file")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        shutil.copyfile(path, temporary)
        temporary.replace(backup)
    finally:
        temporary.unlink(missing_ok=True)
    return backup


def open_file(app, filepath):
    path = path_for(filepath, TYPES)
    if conflicting_document(app, path):
        raise ValueError("Another open document has this filename. Close it first.")
    err, warn = [VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0) for _ in range(2)]
    doc = invoke(app, "OpenDoc6", str(path), TYPES[path.suffix.lower()], 1, "", err, warn)
    require(doc, f"OpenDoc6 failed: {err.value}")
    if Path(invoke(doc, "GetPathName")) != path:
        raise ValueError("Another document has this filename")
    if Path(invoke(active(app), "GetPathName")) != path:
        invoke(app, "ActivateDoc3", invoke(doc, "GetTitle"), False, 2, err)
    if Path(invoke(active(app), "GetPathName")) != path:
        raise RuntimeError("File opened but not active. Activate it before editing.")
    return {**describe(doc), "warnings": warn.value}


def save(doc, filepath=None):
    kind = invoke(doc, "GetType")
    suffix = next(ext for ext, k in TYPES.items() if k == kind)
    if filepath is not None:
        path = path_for(filepath, [suffix], output=True)
        error = invoke(doc, "SaveAs3", str(path), 0, 1)
    else:
        path = path_for(invoke(doc, "GetPathName"), [suffix])
        if invoke(doc, "IsOpenedReadOnly"):
            raise ValueError("Cannot overwrite a read-only document")
        backup = backup_document(path)
        err, warn = [VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0) for _ in range(2)]
        ok = invoke(doc, "Save3", 1, err, warn)
        error = err.value or int(not ok)
    if error or not path.is_file() or not path.stat().st_size:
        raise RuntimeError(f"Save failed: {error}")
    result = {"path": str(path), "bytes": path.stat().st_size}
    if filepath is None:
        result["backup"] = str(backup)
        result["warnings"] = warn.value
    return result


def close(app, save_first):
    doc = active(app)
    info = describe(doc)
    if not info["path"]:
        raise ValueError("Save the new document first or close it manually.")
    path = path_for(info["path"], TYPES)
    if conflicting_document(app, path, info["title"]):
        raise ValueError("Multiple open documents share this title. Close manually.")
    result = {}
    if save_first:
        result = save(doc)
        if invoke(doc, "GetSaveFlag"):
            raise RuntimeError("Document still modified after save. Close manually.")
    elif info["modified"]:
        raise ValueError("Document is modified. Save first or close manually.")
    invoke(app, "CloseDoc", info["title"])
    return {
        **result,
        "closed": not any(
            Path(invoke(x, "GetPathName") or "").resolve() == path
            for x in invoke(app, "GetDocuments") or ()
        ),
    }


def sketch(doc):
    return get(get(doc, "SketchManager"), "ActiveSketch")


def planar_face(doc, point):
    """Resolve a model-space point on a visible solid, independent of the viewport."""
    found = None
    for body in invoke(doc, "GetBodies2", 0, True) or ():
        for face in invoke(body, "GetFaces") or ():
            nearest = invoke(face, "GetClosestPointOn", *point)
            if nearest and math.dist(point, nearest[:3]) <= 1e-7:
                if found is not None:
                    raise ValueError(
                        "Ambiguous point. Pick a point inside one face, away from edges."
                    )
                found = face
    require(found, "No face at these coordinates on a visible solid")
    require(invoke(invoke(found, "GetSurface"), "IsPlane"), "Choose a planar face")
    return found


def start(doc, plane=None, point=None):
    if sketch(doc) is not None:
        raise ValueError("A sketch is already active")
    invoke(doc, "ClearSelection2", True)
    if point is not None:
        if invoke(doc, "GetType") == 1:
            ok = invoke(planar_face(doc, point), "Select4", False, NULL)
        else:
            ok = invoke(get(doc, "Extension"), "SelectByID2", "", "FACE", *point, False, 0, NULL, 0)
    else:
        index = {"front": 0, "top": 1, "right": 2}.get(plane.lower())
        feature = invoke(doc, "FirstFeature")
        while feature is not None:
            if invoke(feature, "GetTypeName2") == "RefPlane":
                if index == 0 or (index is None and get(feature, "Name") == plane):
                    break
                if index is not None:
                    index -= 1
            feature = invoke(feature, "GetNextFeature")
        require(feature, "Plane not found")
        ok = invoke(feature, "Select2", False, 0)
    require(ok, "Could not select sketch support")
    invoke(get(doc, "SketchManager"), "InsertSketch", True)
    require(sketch(doc), "Cannot start sketch. Choose a planar face or plane.")
    return {"editing": True}


def finish(doc):
    require(sketch(doc), "No active sketch")
    invoke(get(doc, "SketchManager"), "InsertSketch", True)
    if sketch(doc) is not None:
        raise RuntimeError("Could not exit sketch")
    return {"editing": False}


def draw(doc, method, *args):
    require(sketch(doc), "Start a sketch first")
    require(invoke(get(doc, "SketchManager"), method, *args), f"{method} failed")
    return {"created": method}


def extrude(doc, length, both, cut=False, through=False, reverse=False):
    if sketch(doc) is not None:
        finish(doc)
    sel = get(doc, "SelectionManager")
    if (
        invoke(sel, "GetSelectedObjectCount2", -1) != 1
        or invoke(sel, "GetSelectedObjectType3", 1, -1) != 9
    ):
        raise ValueError("Select exactly one sketch before extruding")
    end = int(through)
    args = [
        not both,
        False,
        reverse,
        end,
        end,
        length,
        length,
        False,
        False,
        False,
        False,
        0.0,
        0.0,
        False,
        False,
        False,
        False,
    ]
    args += [False, True, True, True, True, False] if cut else [True, True, True]
    feature = invoke(
        get(doc, "FeatureManager"),
        "FeatureCut3" if cut else "FeatureExtrusion2",
        *args,
        0,
        0.0,
        False,
    )
    require(feature, "Extrusion failed. Check profile, direction and intersections.")
    return {"feature": get(feature, "Name")}


def edge_finish(doc, size, angle=None):
    sel = get(doc, "SelectionManager")
    count = invoke(sel, "GetSelectedObjectCount2", -1)
    if not count or any(
        invoke(sel, "GetSelectedObjectType3", i, -1) != 1 for i in range(1, count + 1)
    ):
        raise ValueError("Select one or more edges only")
    if angle is None:
        before = invoke(doc, "GetFeatureCount")
        invoke(doc, "FeatureFillet", size, False, False, False, 0)
        require(invoke(doc, "GetFeatureCount") > before, "Fillet failed")
    else:
        require(
            invoke(
                get(doc, "FeatureManager"),
                "InsertFeatureChamfer",
                0,
                1,
                size,
                math.radians(angle),
                0.0,
                0.0,
                0.0,
                0.0,
            ),
            "Chamfer failed",
        )
    return {"edges": count}


def rebuilt_views(sheet, model):
    # A hidden session may report four views before any drawing geometry is ready.
    require(invoke(sheet, "ForceRebuild3", False), "Drawing rebuild failed")
    invoke(sheet, "GraphicsRedraw2")
    invoke(sheet, "ViewZoomtofit2")
    view = invoke(invoke(sheet, "GetFirstView"), "GetNextView")
    counts = []
    while view is not None:
        referenced = invoke(view, "GetReferencedModelName")
        if referenced and Path(referenced).resolve() == model:
            size = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            counts.append(invoke(view, "GetPolyLineCount5", 0, size))
        view = invoke(view, "GetNextView")
    require(
        sum(n > 0 for n in counts) >= 3,
        "Three nonempty model views required. Check the drawing in SOLIDWORKS.",
    )
    return counts


def drawing(app, filepath, template=None, pdf=False):
    source = active(app)
    if invoke(source, "GetType") not in (1, 2) or invoke(source, "GetSaveFlag"):
        raise ValueError("Save the active part or assembly before generating a drawing")
    model = path_for(invoke(source, "GetPathName"), [".sldprt", ".sldasm"])
    path = path_for(filepath, [".slddrw"], output=True)
    if pdf:
        export = path_for(str(path.with_suffix(".pdf")), [".pdf"], output=True)
    if conflicting_document(app, path):
        raise ValueError("Drawing name conflicts with an open document")
    sheet = new(app, 3, template)
    require(invoke(sheet, "Create3rdAngleViews2", str(model)), "Third-angle views failed")
    geometry = rebuilt_views(sheet, model)
    count = invoke(sheet, "GetViewCount")
    require(count >= 4, "Expected a sheet and at least three views")
    result = save(sheet, str(path))
    result["view_count_including_sheet"] = count
    result["view_polylines"] = geometry
    if pdf:
        error = invoke(sheet, "SaveAs3", str(export), 0, 1)
        if error or not export.is_file() or not export.stat().st_size:
            raise RuntimeError(f"Drawing saved but PDF export failed: {error}")
        result["pdf"] = str(export)
    return result
