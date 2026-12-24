"""Run from the checkout. Pass --live with a part active for the full test."""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    if "--live" in sys.argv and "--live-assembly" in sys.argv:
        raise ValueError("Choose either part or assembly live mode")
    workspace = "--workspace" in sys.argv
    root = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path.cwd()
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("sw_server.py"))],
        env={
            "SW_MCP_WORKSPACE": str(root) if workspace else "",
        },
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        tools = (await client.list_tools()).tools
        if workspace:
            names = {t.name for t in tools}
            assert (
                len(names) == 76
                and "drawing_auto_dimension" not in names
                and "execute_python" not in names
            )
            assert {
                "drawing_generate",
                "shell_part",
                "pack_and_go",
                "batch_convert",
                "capture_view",
                "model_configuration",
                "design_report",
                "document_references",
                "custom_properties",
                "set_custom_property",
                "blend_sketches",
                "fastener_hole",
                "pattern_feature",
                "revolve_sketch",
                "suppress_feature",
                "constrain_sketch",
                "dimension_sketch",
                "drawing_views",
                "drawing_detail",
                "drawing_batch_pdf",
                "drawing_bom",
                "drawing_section",
                "drawing_balloons",
                "draw_polygon",
                "set_dimension",
                "set_material",
                "export_part",
                "hole_wizard",
                "insert_component",
                "add_plane_mate",
                "delete_mate",
                "replace_component",
            } <= names
            print(f"Workspace: {len(names)} tools")
            for tool, args in [
                ("chamfer_edges", {"angle": True}),
                ("save_document", {"filepath": False}),
                ("close_document", {"save": "true"}),
                ("draw_circle", {"radius": True}),
                ("set_dimension", {"name": "D1@Boss", "value": True, "unit": "mm"}),
                ("hole_wizard", {"x_mm": False, "y_mm": 1, "z_mm": 0, "diameter_mm": 4}),
            ]:
                rejected = await client.call_tool(tool, args)
                assert rejected.isError and "validation" in rejected.content[0].text.lower()
            invalid = await client.call_tool("draw_polygon", {"sides": 2})
            assert invalid.isError
            typo = await client.call_tool("save_document", {"file_path": "ignored.sldprt"})
            assert typo.isError and "Unknown arguments" in typo.content[0].text
            return
        assert len(tools) == 15 and all(t.annotations.readOnlyHint for t in tools)
        assert {"sw_get_dimensions", "sw_get_material", "sw_get_mass_properties"} <= {
            t.name for t in tools
        }
        failures = []
        for tool in tools:
            print(tool.name, flush=True)
            if "--live-assembly" in sys.argv and not tool.name.startswith("sw_get_assembly_"):
                continue
            if "--live" in sys.argv and tool.name.startswith("sw_get_assembly_"):
                continue
            if "--live" in sys.argv or "--live-assembly" in sys.argv:
                result = await client.call_tool(tool.name, {})
                if result.isError:
                    failures.append(result.content[0].text)
                else:
                    assert result.structuredContent, tool.name
                    print(
                        str(result.structuredContent)[:120]
                        if tool.name in ("sw_get_status", "sw_get_part_bounds")
                        else list(result.structuredContent)
                    )
        invalid = await client.call_tool("sw_get_feature_tree", {"limit": 0})
        assert invalid.isError
        if failures:
            raise RuntimeError(failures)


if __name__ == "__main__":
    asyncio.run(main())
