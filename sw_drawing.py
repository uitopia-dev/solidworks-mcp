"""Drawing automation on saved workspace copies. Sheet distances in mm."""

import tempfile
from pathlib import Path

import sw_cad as cad
import sw_model as model
from sw_com import active, get, invoke


def drawing(doc):
    if invoke(doc, "GetType") != 3:
        raise ValueError("Activate a drawing")
    cad.path_for(invoke(doc, "GetPathName"), [".slddrw"])


def views(doc):
    drawing(doc)
    view = invoke(invoke(doc, "GetFirstView"), "GetNextView")
    while view:
        yield view
        view = invoke(view, "GetNextView")


def size(doc):
    values = invoke(invoke(doc, "GetCurrentSheet"), "GetProperties2")
    return [v * 1000 for v in values[5:7]]


def describe(view):
    return {
        "name": invoke(view, "GetName2"),
        "model": invoke(view, "GetReferencedModelName"),
        "scale": get(view, "ScaleDecimal"),
        "dimensions": invoke(view, "GetDisplayDimensionCount"),
        "outline_mm": [v * 1000 for v in invoke(view, "GetOutline")],
        "position_mm": [v * 1000 for v in get(view, "Position")],
    }


def list_views(doc):
    return {"views": [describe(v) for v in views(doc)], "sheet_mm": size(doc)}


def sheet_mode(doc):
    # A drawing normally exposes its sheet sketch even when no sketch is being edited.
    if not invoke(doc, "GetEditSheet") or invoke(doc, "GetEditBlock"):
        raise ValueError("Exit sheet format or block editing first")


def clean(doc):
    sheet_mode(doc)
    if invoke(doc, "GetSaveFlag"):
        raise ValueError("Save changes to the drawing before batch export")


def target(doc, name):
    found = [v for v in views(doc) if invoke(v, "GetName2") == name]
    if len(found) != 1:
        raise ValueError("Use an exact current-sheet view name")
    sheet_mode(doc)
    if invoke(doc, "IsOpenedReadOnly"):
        raise ValueError("Exit sketch editing and use a writable drawing")
    invoke(doc, "ClearSelection2", True)
    return found[0]


def placement(doc, point):
    if not all(0 < v < bound for v, bound in zip(point, size(doc), strict=True)):
        raise ValueError("Choose a point inside the current sheet")
    return [v / 1000 for v in point]


def select(doc, name):
    cad.require(
        invoke(
            get(doc, "Extension"),
            "SelectByID2",
            name,
            "DRAWINGVIEW",
            0.0,
            0.0,
            0.0,
            False,
            0,
            cad.NULL,
            0,
        ),
        "Drawing view selection failed",
    )


def dimensions(doc, name):
    view = target(doc, name)
    before = invoke(view, "GetDisplayDimensionCount")
    if before:
        raise ValueError("Choose a view without existing dimensions")
    select(doc, name)
    result = invoke(doc, "AutoDimension", 1, 1, 1, 1, -1)
    model.rebuild(doc)
    count = invoke(view, "GetDisplayDimensionCount")
    cad.require(count > before, f"No dimensions inserted ({result})")
    return {
        "view": name,
        "added": count - before,
        "api_status": result,
        "success": result == 0,
        "warning": None
        if result == 0
        else "Nonzero AutoDimension status. Dimensions were inserted. Inspect before saving and do not retry automatically.",
    }


def bom(doc, name, point):
    view = target(doc, name)
    ref = invoke(view, "GetReferencedModelName")
    if not ref or Path(ref).suffix.lower() != ".sldasm":
        raise ValueError("Select an assembly view")
    x, y = placement(doc, point)
    table = invoke(
        view,
        "InsertBomTable4",
        False,
        x,
        y,
        1,
        1,
        get(view, "ReferencedConfiguration"),
        "",
        False,
        0,
        False,
    )
    cad.require(table, "BOM insertion failed. Check the BOM template.")
    rows = get(table, "RowCount")
    width = sum(invoke(table, "GetColumnWidth", i) for i in range(get(table, "ColumnCount")))
    height = sum(invoke(table, "GetRowHeight", i) for i in range(rows))
    inside = (x + width) * 1000 <= size(doc)[0] and y >= height
    return {
        "view": name,
        "rows_including_header": rows,
        "table_size_mm": [width * 1000, height * 1000],
        "fits_sheet": inside,
        "warning": None if inside else "Table extends beyond sheet. Reposition before saving.",
    }


def balloons(doc, name):
    view = target(doc, name)
    if not (invoke(view, "GetReferencedModelName") or "").lower().endswith(".sldasm"):
        raise ValueError("Select an assembly view")
    select(doc, name)
    notes = invoke(doc, "AutoBalloon5", invoke(doc, "CreateAutoBalloonOptions"))
    cad.require(notes, "No balloons inserted. Check the selected view and existing balloons.")
    return {"view": name, "added": len(notes)}


def derived(doc, name, label, point, geometry, scale=None):
    parent = target(doc, name)
    x, y = placement(doc, point)
    if not label.isascii() or not label.isalpha() or not 1 <= len(label) <= 3:
        raise ValueError("Choose a one to three letter view label")
    if any(not abs(v) <= 10000 for v in geometry):
        raise ValueError("View coordinates must be within 10 m")
    values = [v / 1000 for v in geometry]
    if scale is None:
        a, b, u, v = values
        if (a, b) == (u, v):
            raise ValueError("Section line needs two distinct points")
        method, args = "CreateLine", (a, b, 0.0, u, v, 0.0)
    else:
        a, b, r = values
        if r <= 0 or not 0.01 <= scale <= 100:
            raise ValueError("Use a positive radius and scale from 0.01 to 100")
        method, args = "CreateCircleByRadius", (a, b, 0.0, r)
    cad.require(get(parent, "ScaleDecimal") > 0, "Invalid parent view")
    cad.require(invoke(doc, "ActivateView", name), "View activation failed")
    seg = cad.require(invoke(get(doc, "SketchManager"), method, *args), "View sketch failed")
    cad.require(invoke(seg, "Select4", False, cad.NULL), "View sketch selection failed")
    if scale is None:
        result = invoke(doc, "CreateSectionViewAt5", x, y, 0.0, label, 1, None, 0.0)
    else:
        result = invoke(
            doc, "CreateDetailViewAt4", x, y, 0.0, 0, scale, 1.0, label, 0, True, False, False, 0
        )
    cad.require(result, "View failed. Inspect the unsaved sketch.")
    model.rebuild(doc)
    count = invoke(result, "GetPolyLineCount5", 0, model.byref_int())
    cad.require(count > 0, "Empty view. Inspect the unsaved drawing.")
    if (invoke(parent, "GetReferencedModelName") or "").lower().endswith(".sldasm"):
        cad.require(
            invoke(result, "GetVisibleComponents"), "No components visible. Inspect unsaved view."
        )
    return {**describe(result), "polylines": count}


def batch(app, files):
    prior = active(app)
    drawing(prior)
    original = Path(invoke(prior, "GetPathName"))
    if not 1 <= len(files) <= 30:
        raise ValueError("Choose 1 to 30 workspace drawings")
    paths = [cad.path_for(f, [".slddrw"]) for f in files]
    if len({p.name.casefold() for p in paths}) != len(paths):
        raise ValueError("Duplicate drawing filename")
    outputs = [cad.path_for(str(p.with_suffix(".pdf")), [".pdf"], output=True) for p in paths]
    for p in [original, *paths]:
        if cad.conflicting_document(app, p):
            raise ValueError("Conflicting drawing name")
    for opened in invoke(app, "GetDocuments") or ():
        if Path(invoke(opened, "GetPathName")) in [original, *paths]:
            clean(opened)
    results = []
    failure = None
    try:
        for source, dest in zip(paths, outputs, strict=True):
            opened = cad.open_file(app, str(source))
            doc = active(app)
            if Path(invoke(doc, "GetPathName")) != source:
                raise RuntimeError("Active drawing changed")
            clean(doc)
            invoke(doc, "ClearSelection2", True)
            with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
                path = Path(tmp) / dest.name
                code = invoke(doc, "SaveAs3", str(path), 0, 1)
                if code or not path.is_file():
                    raise RuntimeError(f"Export failed for {source.name} ({code})")
                with path.open("rb") as fh:
                    cad.require(fh.read(5) == b"%PDF-", "Invalid PDF")
                path.rename(dest)
            results.append({"path": str(dest), "open_warnings": opened["warnings"]})
    except Exception as exc:
        failure = exc
    try:
        current = get(app, "ActiveDoc")
        if not current or Path(invoke(current, "GetPathName")) != original:
            cad.open_file(app, str(original))
    except Exception as restore:
        raise RuntimeError(
            f"Restore failed: {restore}. Export error: {failure}. Created: {results}"
        ) from restore
    if failure:
        raise RuntimeError(f"Export failed: {failure}. Created: {results}") from failure
    return {"pdfs": results}
