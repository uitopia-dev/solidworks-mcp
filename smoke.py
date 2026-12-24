"""Run from the checkout. Pass --live with a part active for the full test."""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    workspace = "--workspace" in sys.argv
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("sw_server.py"))],
        env={
            "SW_MCP_WORKSPACE": str(Path.cwd()) if workspace else "",
        },
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        tools = (await client.list_tools()).tools
        if workspace:
            names = {t.name for t in tools}
            assert len(names) == 33 and "execute_python" not in names
            assert {"drawing_generate", "draw_polygon"} <= names
            print(f"Workspace: {len(names)} tools")
            invalid = await client.call_tool("draw_polygon", {"sides": 2})
            assert invalid.isError
            typo = await client.call_tool("save_document", {"file_path": "ignored.sldprt"})
            assert typo.isError and "Unknown arguments" in typo.content[0].text
            return
        assert len(tools) == 8 and all(t.annotations.readOnlyHint for t in tools)
        failures = []
        for tool in tools:
            print(tool.name, flush=True)
            if "--live" in sys.argv:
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
