"""Late-bound IDispatch adapter. Never retain COM objects across calls."""

import os
from contextlib import contextmanager
from pathlib import Path

import pythoncom as com


def product_year(revision):
    major = str(revision).split(".")[0]
    return int(major) + 1992 if major.isdecimal() and 1 <= len(major) <= 3 else None


def invoke(obj, name, *args, prop=False):
    kind = com.DISPATCH_PROPERTYGET if prop else com.DISPATCH_METHOD
    try:
        member = obj.GetIDsOfNames(name)
        return obj.Invoke(member, 0, kind, True, *args)
    except com.com_error as exc:
        if exc.hresult & 0xFFFFFFFF in (0x80020006, 0x80020003):
            raise RuntimeError(f"{name} unavailable for this SOLIDWORKS object or version") from exc
        raise


def get(obj, name):
    return invoke(obj, name, prop=True)


@contextmanager
def session():
    com.CoInitializeEx(com.COINIT_APARTMENTTHREADED)
    try:
        try:
            app = com.GetActiveObject("SldWorks.Application").QueryInterface(com.IID_IDispatch)
        except com.com_error as exc:
            raise RuntimeError(
                "Open SOLIDWORKS in the same Windows session and privilege level."
            ) from exc
        try:
            yield app
        except com.com_error as exc:
            raise RuntimeError(
                f"SOLIDWORKS API failed (HRESULT 0x{exc.hresult & 0xFFFFFFFF:08X}). "
                "Check modal dialogs and API availability."
            ) from exc
        finally:
            del app
    finally:
        com.CoUninitialize()


def active(app):
    doc = get(app, "ActiveDoc")
    if doc is None:
        raise ValueError("No active document.")
    return doc


def describe(doc):
    kind = invoke(doc, "GetType")
    return {
        "title": invoke(doc, "GetTitle"),
        "path": invoke(doc, "GetPathName"),
        "type": {1: "part", 2: "assembly", 3: "drawing"}.get(kind, "unknown"),
        "modified": bool(invoke(doc, "GetSaveFlag")),
    }


def features(doc, limit):
    item = invoke(doc, "FirstFeature")
    rows = []
    while item is not None and len(rows) < limit:
        rows.append({"name": get(item, "Name"), "type": invoke(item, "GetTypeName2")})
        item = invoke(item, "GetNextFeature")
    return {"features": rows, "truncated": item is not None}


def addins(revision):
    import winreg as reg

    # Use registered product keys, including versions with year-specific add-ins.
    root = r"SOFTWARE\SolidWorks"
    result = {}
    year = product_year(revision)
    for sub in ["Addins", f"SOLIDWORKS {year}\\Addins"] if year else ["Addins"]:
        try:
            with reg.OpenKey(reg.HKEY_LOCAL_MACHINE, root + "\\" + sub) as key:
                for i in range(reg.QueryInfoKey(key)[0]):
                    guid = reg.EnumKey(key, i)
                    try:
                        with reg.OpenKey(key, guid) as entry:
                            result[guid.lower()] = reg.QueryValueEx(entry, "Title")[0]
                    except FileNotFoundError:
                        continue
        except FileNotFoundError:
            continue
    return [{"id": k, "name": v} for k, v in sorted(result.items())]


def allowed_addins():
    paths = {}
    for raw in os.environ.get("SW_MCP_ADDINS", "").split(";"):
        if not raw:
            continue
        path = Path(raw)
        if not path.is_absolute() or path.drive.startswith("\\\\") or path.suffix.lower() != ".dll":
            raise ValueError("SW_MCP_ADDINS requires absolute local DLL paths.")
        path = path.resolve(strict=True)
        if (
            path.drive.startswith("\\\\")
            or path.suffix.lower() != ".dll"
            or not path.is_file()
            or path.stem.casefold() in {k.casefold() for k in paths}
        ):
            raise ValueError("Expected unique local DLLs.")
        paths[path.stem] = str(path)
    return paths
