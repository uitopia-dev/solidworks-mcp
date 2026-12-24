"""Active configuration assembly reports. Do not resolve or activate references."""

import csv
from pathlib import Path

import pythoncom as pc

import sw_cad as cad
import sw_model as model
from sw_com import get, invoke


def assembly(doc):
    if invoke(doc, "GetType") != 2:
        raise ValueError("Activate an assembly document")


def components(doc):
    assembly(doc)
    top = invoke(doc, "GetComponents", True) or ()
    queue = [(child, None, False) for child in reversed(top)]
    rows = []
    while queue:
        if len(rows) >= 10000:
            raise ValueError("Assembly exceeds 10000 occurrences. Open a subassembly.")
        item, parent, excluded = queue.pop()
        name = get(item, "Name2")
        state = invoke(item, "GetSuppression2")
        path = invoke(item, "GetPathName") or ""
        virtual = bool(get(item, "IsVirtual"))
        cfg = get(item, "ReferencedConfiguration")
        excluded = excluded or bool(get(item, "ExcludeFromBOM"))
        sub = path.lower().endswith(".sldasm")
        children = invoke(item, "GetChildren") if state != 0 else ()
        missing = None
        if path and not virtual and not path.startswith("\\\\"):
            try:
                missing = not Path(path).is_file()
            except OSError:
                pass
        row = dict(
            name=name,
            parent=parent,
            path=path,
            configuration=cfg,
            state=state,
            suppressed=state == 0,
            virtual=virtual,
            excluded=excluded,
            assembly=sub or bool(children),
            missing=missing,
            unloaded=bool(sub and state != 0 and invoke(item, "HasUnloadedComponents")),
            fixed=bool(invoke(item, "IsFixed")),
        )
        rows.append((row, item))
        queue.extend((child, name, excluded) for child in reversed(children or ()))
    return rows


def tree(doc):
    rows = [r for r, _ in components(doc)]
    return {
        "configuration": model.config(doc),
        "components": rows,
        "unloaded": (["<root>"] if invoke(doc, "HasUnloadedComponents") else [])
        + [r["name"] for r in rows if r["unloaded"]],
        "missing": [r["name"] for r in rows if r["missing"]],
        "unresolved": [r["name"] for r in rows if r["state"] not in (0, 2, 3)],
    }


def bom(doc):
    groups = {}
    assembly(doc)
    incomplete = ["<root>"] if invoke(doc, "HasUnloadedComponents") else []
    for row, item in components(doc):
        if row["excluded"] or row["suppressed"]:
            continue
        if row["state"] not in (2, 3) or row["missing"] or row["unloaded"]:
            incomplete.append(row["name"])
        if row["assembly"] or row["state"] == 5 or row["missing"]:
            continue
        if not row["path"] or (not row["virtual"] and not row["path"].lower().endswith(".sldprt")):
            incomplete.append(row["name"])
            continue
        key = (row["path"].casefold(), row["configuration"])
        if key not in groups:
            weight = None
            part = invoke(item, "GetModelDoc2")
            if part and invoke(part, "GetType") == 1 and model.config(part) == row["configuration"]:
                try:
                    weight = model.mass(part)["mass_kg"]
                except (pc.com_error, RuntimeError):
                    pass
            groups[key] = dict(
                path=row["path"],
                configuration=row["configuration"],
                quantity=0,
                unit_kg=weight,
                total_kg=None,
            )
        group = groups[key]
        group["quantity"] += 1
        if group["unit_kg"] is not None:
            group["total_kg"] = group["quantity"] * group["unit_kg"]
    return {"items": list(groups.values()), "incomplete": incomplete}


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export_bom(doc, filepath):
    path = cad.path_for(filepath, [".csv"], output=True)
    report = bom(doc)
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        fields = ["path", "configuration", "quantity", "unit_kg", "total_kg"]
        writer.writerow(fields)
        for row in report["items"]:
            writer.writerow([safe_cell(row[k]) for k in fields])
    return {"path": str(path), "rows": len(report["items"]), "incomplete": report["incomplete"]}


def mass(doc):
    assembly(doc)
    status = model.byref_int()
    data = invoke(get(doc, "Extension"), "GetMassProperties2", 1, status, False)
    if status.value or not data or len(data) < 6:
        raise RuntimeError(f"Assembly mass unavailable ({status.value})")
    return {
        "mass_kg": data[5],
        "center_mm": [v * 1000 for v in data[:3]],
        "volume_mm3": data[3] * 1e9,
    }


def mate_features(doc):
    assembly(doc)
    feature = invoke(doc, "FirstFeature")
    while feature:
        if invoke(feature, "GetTypeName2") == "MateGroup":
            mate = invoke(feature, "GetFirstSubFeature")
            while mate:
                if invoke(mate, "GetTypeName2").startswith("Mate"):
                    yield mate
                mate = invoke(mate, "GetNextSubFeature")
        feature = invoke(feature, "GetNextFeature")


def mates(doc):
    result = []
    for mate in mate_features(doc):
        warning = model.VARIANT(pc.VT_BYREF | pc.VT_BOOL, False)
        code = invoke(mate, "GetErrorCode2", warning)
        result.append(
            dict(
                name=get(mate, "Name"),
                type=invoke(mate, "GetTypeName2"),
                suppressed=bool(invoke(mate, "IsSuppressed")),
                code=code,
                warning=warning.value,
            )
        )
    return {"mates": result}


def interferences(doc):
    assembly(doc)
    manager = get(doc, "InterferenceDetectionManager")
    try:
        options = {
            key: bool(get(manager, key))
            for key in (
                "TreatCoincidenceAsInterference",
                "IgnoreHiddenBodies",
                "TreatSubAssembliesAsComponents",
                "ShowIgnoredInterferences",
            )
        }
        hits = invoke(manager, "GetInterferences") or ()
        rows = [
            {
                "components": [get(c, "Name2") for c in get(hit, "Components") or ()],
                "ignored": bool(get(hit, "Ignore")),
                "possible": bool(get(hit, "IsPossibleInterference")),
                "volume_mm3": get(hit, "Volume") * 1e9,
            }
            for hit in hits
        ]
        return {"settings": options, "interferences": rows}
    finally:
        invoke(manager, "Done")
