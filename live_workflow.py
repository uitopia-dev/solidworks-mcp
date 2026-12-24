"""Explicit integration test. Creates new files in a unique test directory."""

import asyncio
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

        async def call(name, **args):
            result = await client.call_tool(name, args)
            if result.isError:
                raise RuntimeError(f"{name}: {result.content[0].text}")
            print(name, result.structuredContent, flush=True)
            return result.structuredContent

        await call("get_solidworks_info")
        await call("create_new_part")
        await call("create_sketch")
        await call("draw_rectangle", x1=0, y1=0, x2=60, y2=40)
        await call("extrude_sketch", depth=8)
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
