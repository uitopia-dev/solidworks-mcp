"""Exercise registration and argument rejection without connecting to SOLIDWORKS."""

import asyncio
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import sw_server


class Contract(unittest.TestCase):
    def test_modes(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "Example.dll"
            path.touch()
            modes = [
                ("", False, 15),
                (root, False, 76),
                (root, True, 79),
            ]
            for workspace, extra, count in modes:
                with (
                    self.subTest(count=count),
                    patch.dict(
                        os.environ,
                        {
                            "SW_MCP_WORKSPACE": workspace,
                            "SW_MCP_EXPERIMENTAL_DIMENSIONS": str(int(extra)),
                            "SW_MCP_ADDINS": str(path) if extra else "",
                            "SW_MCP_UNRESTRICTED_PYTHON": str(int(extra)),
                        },
                    ),
                ):
                    import runpy

                    with patch(
                        "sw_com.session", side_effect=AssertionError("Unexpected COM access")
                    ):
                        server = runpy.run_path(sw_server.__file__)["server"]
                        asyncio.run(self.exercise(server, count, extra))

    async def exercise(self, server, count, extra):
        tools = await server.list_tools()
        self.assertEqual(len({t.name for t in tools}), count)
        optional = {"execute_python", "sw_set_addin", "drawing_auto_dimension"}
        self.assertEqual(optional & {t.name for t in tools}, optional if extra else set())
        for tool in tools:
            self.assertTrue(tool.description, tool.name)
            with self.assertRaisesRegex(ValueError, "Unknown arguments"):
                await server.call_tool(tool.name, {"unexpected_field": True})
        if extra:
            with self.assertRaisesRegex(Exception, "not allowlisted"):
                await server.call_tool(
                    "sw_set_addin", {"name": "other", "action": "load", "pid": 1}
                )
