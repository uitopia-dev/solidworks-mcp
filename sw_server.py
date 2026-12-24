"""Local MCP server. Only plain data crosses the COM boundary."""

import os
from threading import Lock
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field, StrictInt

import sw_assembly as assembly
import sw_model as model
from sw_com import (
    active,
    addins,
    allowed_addins,
    describe,
    features,
    get,
    invoke,
    session,
)
from sw_tools import register


class DesktopServer(FastMCP):
    async def call_tool(self, name: str, arguments: dict[str, Any]):
        # Prevent misspelled options silently falling back to defaults such as Save3.
        tool = next((t for t in await self.list_tools() if t.name == name), None)
        if tool is not None:
            unknown = set(arguments or {}) - set(tool.inputSchema.get("properties", {}))
            if unknown:
                raise ValueError(f"Unknown arguments for {name}: {sorted(unknown)}")
        return await super().call_tool(name, arguments)


server = DesktopServer("SOLIDWORKS Local")
lock = Lock()
read = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
limit_type = Annotated[int, Field(strict=True, ge=1, le=500)]
trusted = allowed_addins()


def run(fn):
    with lock, session() as app:
        try:
            return fn(app)
        finally:
            del app


@server.tool(annotations=read)
def sw_get_status() -> dict[str, Any]:
    """Return revision, PID, license enum and explicitly enabled development DLL names."""
    return run(
        lambda app: {
            "revision": invoke(app, "RevisionNumber"),
            "pid": invoke(app, "GetProcessID"),
            "license_type": invoke(app, "GetCurrentLicenseType"),
            "managed_addins": sorted(trusted),
        }
    )


@server.tool(annotations=read)
def sw_list_documents() -> dict[str, Any]:
    """List open documents including local paths and modification flags."""
    return run(lambda app: {"documents": [describe(d) for d in invoke(app, "GetDocuments") or ()]})


@server.tool(annotations=read)
def sw_active_document() -> dict[str, Any]:
    """Inspect the active document without saving it."""
    return run(lambda app: describe(active(app)))


@server.tool(annotations=read)
def sw_get_feature_tree(limit: limit_type = 100) -> dict[str, Any]:
    """List top-level features in traversal order, without subfeatures."""
    return run(lambda app: features(active(app), limit))


@server.tool(annotations=read)
def sw_get_selection(limit: limit_type = 100) -> dict[str, Any]:
    """Return selection indices and swSelectType_e codes, including all selection marks."""

    def inspect(app):
        manager = get(active(app), "SelectionManager")
        count = invoke(manager, "GetSelectedObjectCount2", -1)
        return {
            "count": count,
            "items": [
                {"index": i, "type": invoke(manager, "GetSelectedObjectType3", i, -1)}
                for i in range(1, min(limit, count) + 1)
            ],
        }

    return run(inspect)


@server.tool(annotations=read)
def sw_get_configurations() -> dict[str, Any]:
    """List configurations of the active part or assembly."""

    def inspect(app):
        doc = active(app)
        if invoke(doc, "GetType") not in (1, 2):
            raise ValueError("Select a part or assembly.")
        return {"names": list(invoke(doc, "GetConfigurationNames") or ())}

    return run(inspect)


@server.tool(annotations=read)
def sw_get_part_bounds() -> dict[str, Any]:
    """Approximate part bounding box in mm, unsuitable for machining tolerances."""

    def inspect(app):
        doc = active(app)
        if invoke(doc, "GetType") != 1:
            raise ValueError("Select a part.")
        box = invoke(doc, "GetPartBox", True)
        if not box or len(box) != 6:
            raise ValueError("No part bounds available.")
        values = [round(n * 1000, 6) for n in box]
        return {"min_mm": values[:3], "max_mm": values[3:]}

    return run(inspect)


@server.tool(annotations=read)
def sw_list_addins() -> dict[str, Any]:
    """List machine-registered add-ins. Registration does not imply loaded or licensed."""
    return run(lambda app: {"registered": addins(invoke(app, "RevisionNumber"))})


@server.tool(annotations=read)
def sw_get_dimensions(name: str | None = None, limit: limit_type = 100) -> dict[str, Any]:
    """List part display dimensions or read an exact dimension@feature. Values in mm or degrees."""
    return run(lambda app: model.dimensions(active(app), name, limit))


@server.tool(annotations=read)
def sw_get_material() -> dict[str, Any]:
    """Read part-level material and database for the active configuration."""
    return run(lambda app: model.material(active(app)))


@server.tool(annotations=read)
def sw_get_mass_properties() -> dict[str, Any]:
    """Whole part mass (kg), center (mm), volume (mm³). Verify density before use."""
    return run(lambda app: model.mass(active(app)))


@server.tool(annotations=read)
def sw_get_assembly_tree() -> dict[str, Any]:
    """Inspect recursive occurrences, parent, state, configuration and missing local paths."""
    return run(lambda app: assembly.tree(active(app)))


@server.tool(annotations=read)
def sw_get_assembly_bom() -> dict[str, Any]:
    """Parts-only quantities and mass by file and referenced configuration. Check incomplete."""
    return run(lambda app: assembly.bom(active(app)))


@server.tool(annotations=read)
def sw_get_assembly_mass() -> dict[str, Any]:
    """Whole active assembly mass (kg), volume (mm³) and center of mass (mm)."""
    return run(lambda app: assembly.mass(active(app)))


@server.tool(annotations=read)
def sw_get_assembly_mates() -> dict[str, Any]:
    """Top-level mate features, suppression state and rebuild error or warning codes."""
    return run(lambda app: assembly.mates(active(app)))


if trusted:

    @server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
    def sw_set_addin(
        name: str, action: Literal["load", "unload"], pid: StrictInt
    ) -> dict[str, Any]:
        """Load or unload a trusted DLL by configured stem. Confirm target PID first."""
        if name not in trusted:
            raise ValueError("Add-in not allowlisted.")

        def change(app):
            if invoke(app, "GetProcessID") != pid:
                raise ValueError("Session changed. Check sw_get_status.")
            method = "LoadAddIn" if action == "load" else "UnloadAddIn"
            return {"action": action, "api_result": invoke(app, method, trusted[name])}

        return run(change)


if os.environ.get("SW_MCP_WORKSPACE"):
    for alias, func in {
        "connect_solidworks": sw_get_status,
        "list_features": sw_get_feature_tree,
        "get_document_info": sw_active_document,
        "list_open_documents": sw_list_documents,
    }.items():
        server.add_tool(func, name=alias, annotations=read)
    register(server, run, read)
    if os.environ.get("SW_MCP_UNRESTRICTED_PYTHON") == "1":

        @server.tool(
            annotations=ToolAnnotations(
                readOnlyHint=False, destructiveHint=True, openWorldHint=True
            )
        )
        def execute_python(code: str) -> dict[str, Any]:
            """UNRESTRICTED local Python with swApp and model. Full user permissions, no sandbox."""
            import subprocess
            import sys

            bootstrap = (
                "import sys, win32com.client as client\n"
                "swApp = sw = client.GetActiveObject('SldWorks.Application')\n"
                "model = swApp.ActiveDoc\n"
                "exec(compile(sys.stdin.read(), '<tool>', 'exec'))\n"
            )
            with lock:
                result = subprocess.run(
                    [sys.executable, "-I", "-X", "utf8", "-c", bootstrap],
                    check=False,
                    input=code,
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=60,
                )
            return {
                "exit_code": result.returncode,
                "stdout": result.stdout[-16000:],
                "stderr": result.stderr[-16000:],
            }


def main():
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
