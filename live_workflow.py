"""Explicit integration test. Creates new files in a unique test directory."""

import asyncio
import math
import sys
from pathlib import Path
from tempfile import mkdtemp

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    root = Path(mkdtemp(prefix="sw-test-", dir=Path(sys.argv[1]).resolve()))
    print(root, flush=True)
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("sw_server.py"))],
        env={
            "SW_MCP_WORKSPACE": str(root),
        },
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()

        async def call(tool, **args):
            result = await client.call_tool(tool, args)
            if result.isError:
                raise RuntimeError(f"{tool}: {result.content[0].text}")
            print(tool, result.structuredContent, flush=True)
            return result.structuredContent

        await call("get_solidworks_info")
        await call("create_new_part")
        await call("create_sketch")
        await call("draw_rectangle", x1=0, y1=0, x2=60, y2=40)
        await call("extrude_sketch", depth=8)
        if len(sys.argv) == 3:
            # Supply the exact localized material name for the extended part test.
            dims = (await call("sw_get_dimensions"))["dimensions"]
            dim = next(d for d in dims if d["unit"] == "mm" and d["value"] == 8 and d["driving"])
            await call("set_dimension", name=dim["name"], value=9, unit="mm")
            changed = await call("sw_get_dimensions", name=dim["name"])
            assert math.isclose(changed["dimensions"][0]["value"], 9)
            await call("set_material", name=sys.argv[2])
            assert (await call("sw_get_material"))["name"] == sys.argv[2]
            before = await call("sw_get_mass_properties")
            assert math.dist(before["center_mm"], (30, 20, 4.5)) < 1e-5
            assert math.isclose(before["volume_mm3"], 21600) and before["mass_kg"] > 0
            await call("hole_wizard", x_mm=15, y_mm=20, z_mm=9, diameter_mm=5)
            after = await call("sw_get_mass_properties")
            removed = math.pi * 2.5**2 * 9
            assert math.isclose(before["volume_mm3"] - after["volume_mm3"], removed, rel_tol=1e-5)
            assert math.isclose(
                after["center_mm"][0], (21600 * 30 - removed * 15) / (21600 - removed)
            )
            assert math.isclose(after["center_mm"][1], 20)
            await call("hole_wizard", x_mm=45, y_mm=20, z_mm=9, diameter_mm=4, depth_mm=3)
            assert (await call("sw_get_mass_properties"))["mass_kg"] < after["mass_kg"]
            await call("save_document", filepath=root.name + ".sldprt")
            for ext in ("step", "stl"):
                out = await call("export_part", filepath="plate." + ext)
                data = Path(out["path"]).read_bytes()
                if ext == "step":
                    assert data.startswith(b"ISO-10303-21;") and b"END-ISO-10303-21;" in data
                else:
                    binary = len(data) == 84 + 50 * int.from_bytes(data[80:84], "little")
                    assert len(data) > 84 and (binary or b"facet normal" in data.lower())
            return
        await call("create_sketch_on_face", x=20, y=20, z=8)
        await call("draw_circle", x=20, y=20, radius=5)
        await call("cut_extrude", through_all=True)
        await call("save_document", filepath=root.name + "-plate.sldprt")
        await call("drawing_generate", filepath=root.name + "-plate.slddrw", pdf=True)
        assert (root / (root.name + "-plate.pdf")).read_bytes().startswith(b"%PDF")
        # PDF export can mark a drawing modified even after SaveAs3.
        current = await call("sw_active_document")
        if Path(current["path"]) != root / (root.name + "-plate.slddrw"):
            raise RuntimeError("The active drawing changed. Test stopped.")
        closed = await call("close_document", save=True)
        if not closed["closed"]:
            raise RuntimeError("Drawing did not close")


if __name__ == "__main__":
    asyncio.run(main())
