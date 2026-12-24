"""Design data, change reports and workspace exports."""

import tempfile
from pathlib import Path

import pythoncom as pc
from win32com.client import VARIANT

import sw_cad as cad
import sw_edit
import sw_model as model
from sw_com import active, get, invoke


def manager(doc, scope):
    if scope and (invoke(doc, "GetType") == 3 or scope not in invoke(doc, "GetConfigurationNames")):
        raise ValueError("Use an existing configuration or an empty document scope")
    return invoke(get(doc, "Extension"), "CustomPropertyManager", scope, prop=True)


def properties(doc, scope):
    mgr = manager(doc, scope)
    result = {}
    for key in invoke(mgr, "GetNames") or ():
        raw, resolved = [VARIANT(pc.VT_BYREF | pc.VT_BSTR, "") for _ in range(2)]
        ok, linked = [VARIANT(pc.VT_BYREF | pc.VT_BOOL, False) for _ in range(2)]
        status = invoke(mgr, "Get6", key, True, raw, resolved, ok, linked)
        result[key] = dict(
            value=raw.value,
            resolved=resolved.value,
            linked=linked.value,
            evaluated=ok.value,
            status=status,
            type=invoke(mgr, "GetType2", key),
        )
    return {"scope": scope, "properties": result}


def writable(doc):
    if invoke(doc, "IsOpenedReadOnly"):
        raise ValueError("Read-only document")
    if invoke(doc, "GetType") == 2:
        sw_edit.prepare(doc)


def change(doc, scope, name, value, previous):
    writable(doc)
    if (
        not name.strip()
        or len(name) > 128
        or len(value) > 1024
        or any(ord(x) < 32 for x in name + value)
    ):
        raise ValueError("Use a short property name and single-line text")
    mgr = manager(doc, scope)
    props = properties(doc, scope)["properties"]
    old = props.get(name)
    if old:
        if old["type"] != 30 or old["linked"] or old["value"] != previous:
            raise ValueError("Only unlinked text with exact previous value may be updated")
        code = invoke(mgr, "Set2", name, value)
    else:
        if previous is not None or any(k.casefold() == name.casefold() for k in props):
            raise ValueError("Check exact property name and previous value")
        code = invoke(mgr, "Add3", name, 30, value, 0)
    if code or properties(doc, scope)["properties"].get(name, {}).get("value") != value:
        raise RuntimeError(f"Property change unconfirmed ({code})")
    return {"name": name, "value": value, "scope": scope}


def configuration(doc, name, create):
    writable(doc)
    if invoke(doc, "GetType") not in (1, 2) or cad.sketch(doc):
        raise ValueError("Activate a model outside sketch editing")
    if not name.strip() or len(name) > 100 or any(ch in name for ch in '@/\\:*?"<>|\r\n'):
        raise ValueError("Invalid configuration name")
    names = invoke(doc, "GetConfigurationNames")
    if create:
        if name.casefold() in {s.casefold() for s in names}:
            raise ValueError("Configuration exists")
        cad.require(
            invoke(doc, "AddConfiguration3", name, "", "", 0), "Configuration creation failed"
        )
    elif name not in names:
        raise ValueError("Configuration not found")
    if model.config(doc) != name:
        cad.require(invoke(doc, "ShowConfiguration2", name), "Activation failed")
    model.rebuild(doc)
    cad.require(model.config(doc) == name, "Configuration mismatch")
    return {"configuration": name}


def references(doc):
    pairs = invoke(doc, "GetDependencies2", True, False, False) or ()
    if len(pairs) % 2:
        raise RuntimeError("Incomplete reference list")
    return {
        "references": [{"name": k, "path": v} for k, v in zip(pairs[::2], pairs[1::2], strict=True)]
    }


def snapshot(doc, baseline=None):
    f = invoke(doc, "FirstFeature")
    rows = {}
    errors = []
    for _ in range(5000):
        if not f:
            break
        name = get(f, "Name")
        warning = VARIANT(pc.VT_BYREF | pc.VT_BOOL, False)
        code = invoke(f, "GetErrorCode2", warning)
        if code:
            errors.append({"feature": name, "code": code, "warning": warning.value})
        rows[name] = [invoke(f, "GetTypeName2"), code]
        f = invoke(f, "GetNextFeature")
    if f:
        raise ValueError("Feature limit exceeded")
    state = {"features": rows, "properties": properties(doc, "")["properties"]}
    if invoke(doc, "GetType") in (1, 2):
        state["configuration"] = model.config(doc)
    if invoke(doc, "GetType") == 1:
        dims = model.dimensions(doc, None, 500)
        state["dimensions"] = {r["name"]: [r["value"], r["unit"]] for r in dims["dimensions"]}
        state["dimension_limit"] = dims["truncated"]
        state["material"] = model.material(doc)
    result = {"snapshot": state, "issues": errors}
    if baseline is not None:
        changes = {}
        for key in state.keys() | baseline.keys():
            left, right = baseline.get(key), state.get(key)
            if left != right:
                changes[key] = (
                    sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
                    if isinstance(left, dict) and isinstance(right, dict)
                    else {"before": left, "after": right}
                )
        result["changes"] = changes
    return result


def image(doc, filepath):
    path = cad.path_for(filepath, [".bmp"], output=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        file = Path(tmp) / path.name
        cad.require(invoke(doc, "SaveBMP", str(file), 1280, 960), "Image capture failed")
        with file.open("rb") as f:
            cad.require(f.read(2) == b"BM", "Not a BMP")
        file.rename(path)
    return {"path": str(path)}


def convert(app, files, fmt):
    initial = active(app)
    origin = cad.path_for(invoke(initial, "GetPathName"), cad.TYPES)
    if not 1 <= len(files) <= 30:
        raise ValueError("Choose 1–30 workspace inputs")
    ext = ".slddrw" if fmt == "dxf" else ".sldprt"
    sources = [cad.path_for(f, [ext]) for f in files]
    if len({s.name.casefold() for s in sources}) != len(files):
        raise ValueError("Duplicate input name")
    outputs = [
        cad.path_for(str(s.with_suffix("." + fmt)), ["." + fmt], output=True) for s in sources
    ]
    for path in [origin, *sources]:
        if cad.conflicting_document(app, path):
            raise ValueError("Ambiguous document name")
    for doc in invoke(app, "GetDocuments") or ():
        if Path(invoke(doc, "GetPathName")) in [origin, *sources] and invoke(doc, "GetSaveFlag"):
            raise ValueError("Save all selected documents first")
    results = []
    error = None
    try:
        for source, path in zip(sources, outputs, strict=True):
            opened = cad.open_file(app, str(source))
            doc = active(app)
            if Path(invoke(doc, "GetPathName")) != source or invoke(doc, "GetSaveFlag"):
                raise RuntimeError("Document changed")
            if fmt == "dxf":
                if (
                    invoke(doc, "GetSheetCount") != 1
                    or not invoke(doc, "GetEditSheet")
                    or invoke(doc, "GetEditBlock")
                ):
                    raise ValueError("Use a single-sheet drawing outside edit mode")
                invoke(doc, "ClearSelection2", True)
                with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                    out = Path(tmp) / path.name
                    code = invoke(doc, "SaveAs3", str(out), 0, 1)
                    if code or not out.is_file() or not out.stat().st_size:
                        raise RuntimeError(f"DXF failed ({code})")
                    out.rename(path)
                entry = {"path": str(path)}
            else:
                entry = model.export(doc, str(path))
            results.append({**entry, "open_warnings": opened["warnings"]})
    except Exception as exc:
        error = exc
    try:
        current = get(app, "ActiveDoc")
        if not current or Path(invoke(current, "GetPathName")) != origin:
            cad.open_file(app, str(origin))
    except Exception as restore:
        raise RuntimeError(
            f"Restore failed: {restore}. Export error: {error}. Created: {results}"
        ) from restore
    if error:
        raise RuntimeError(f"Export failed: {error}. Created: {results}") from error
    return {"exports": results}
