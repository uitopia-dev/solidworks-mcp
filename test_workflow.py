import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP

import sw_cad
from sw_tools import register


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ, SW_MCP_WORKSPACE=folder.name)
        env.start()
        self.addCleanup(env.stop)

    def test_workspace(self):
        for name in ["../escape.pdf", "wrong.exe", "a:stream.pdf", "missing/file.pdf"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                sw_cad.path_for(name, [".pdf"], output=True)
        target = sw_cad.path_for("file.pdf", [".pdf"], output=True)
        target.touch()
        with self.assertRaises(ValueError):
            sw_cad.path_for("file.pdf", [".pdf"], output=True)

    def test_hardlink_input_is_rejected(self):
        source = self.root / "a.sldprt"
        source.write_bytes(b"original")
        target = self.root / "b.sldprt"
        target.hardlink_to(source)
        with self.assertRaisesRegex(ValueError, "hard-linked"):
            sw_cad.path_for(str(target), sw_cad.TYPES)

    def test_readonly_save_refused_before_backup(self):
        source = self.root / "a.sldprt"
        source.write_bytes(b"original")
        with (
            patch("sw_cad.invoke", side_effect=[1, str(source), True]),
            self.assertRaisesRegex(ValueError, "read-only"),
        ):
            sw_cad.save(None)
        self.assertFalse((self.root / "a.sldprt.bak").exists())

    def test_unit_scaling(self):
        self.assertAlmostEqual(sw_cad.SCALE["inch"] * 12, sw_cad.SCALE["foot"])

    def test_no_writes_by_default(self):
        server = FastMCP("test")
        with patch.dict(os.environ, SW_MCP_WORKSPACE=""):
            register(server, None, None)
        self.assertFalse(server._tool_manager.list_tools())

    def test_no_silent_in_place_save(self):
        with patch("sw_cad.invoke", return_value=1) as invoke, self.assertRaises(ValueError):
            sw_cad.save(object(), "")
        invoke.assert_called_once()

    def test_workspace_must_be_absolute(self):
        with patch.dict(os.environ, SW_MCP_WORKSPACE="."), self.assertRaises(ValueError):
            sw_cad.workspace()

    def test_unsaved_close_is_rejected(self):
        with (
            patch("sw_cad.active"),
            patch("sw_cad.describe", return_value={"path": ""}),
            self.assertRaisesRegex(ValueError, "Save the new"),
        ):
            sw_cad.close(object(), False)

    def test_ambiguous_edge_is_rejected(self):
        def dispatch(obj, method, *args):
            return {
                "GetBodies2": ["body"],
                "GetFaces": ["left", "right"],
                "GetClosestPointOn": (0, 0, 0, 1, 1),
            }[method]

        with patch("sw_cad.invoke", dispatch), self.assertRaisesRegex(ValueError, "Ambiguous"):
            sw_cad.planar_face(object(), (0, 0, 0))

    def test_foreign_draft_cannot_be_modified(self):
        server = FastMCP("drafts")
        register(server, lambda operation: operation("app"), None)
        tool = server._tool_manager.get_tool("create_sketch")
        with (
            patch("sw_tools.active", return_value="foreign"),
            patch("sw_tools.invoke", side_effect=["", 123, 1, "Part1"]),
            patch("sw_cad.start") as start,
            self.assertRaisesRegex(ValueError, "external draft"),
        ):
            tool.fn()
        start.assert_not_called()

    def test_backup_failure_preserves_previous_copy(self):
        source = self.root / "example.sldprt"
        source.write_bytes(b"first")
        backup = sw_cad.backup_document(source)
        source.write_bytes(b"second")
        with (
            patch("sw_cad.shutil.copyfile", side_effect=OSError("full")),
            self.assertRaises(OSError),
        ):
            sw_cad.backup_document(source)
        self.assertEqual(backup.read_bytes(), b"first")
        sw_cad.backup_document(source)
        self.assertEqual(backup.read_bytes(), b"second")
        self.assertEqual(len(list(self.root.iterdir())), 2)

    def test_backup_does_not_write_through_link(self):
        source = self.root / "example.sldprt"
        other = self.root / "other"
        other.write_bytes(b"keep")
        source.write_bytes(b"new")
        try:
            (self.root / "example.sldprt.bak").hardlink_to(other)
        except PermissionError:
            self.skipTest("This workspace does not permit hard links")
        sw_cad.backup_document(source)
        self.assertEqual(other.read_bytes(), b"keep")

    def test_name_collision_precedes_open_and_save(self):
        source = self.root / "part.slddrw"
        source.touch()
        info = {"path": str(source), "title": "part - Sheet1", "modified": True}

        def invoke(obj, method, *args):
            return {
                "GetDocuments": ["other"],
                "GetPathName": str(self.root / "sub" / "Part.SLDDRW"),
                "GetTitle": "Part - Sheet2",
            }[method]

        with (
            patch("sw_cad.invoke", invoke),
            patch("sw_cad.describe", return_value=info),
            patch("sw_cad.active"),
            patch("sw_cad.save") as save,
        ):
            with self.assertRaises(ValueError):
                sw_cad.open_file("app", source.name)
            with self.assertRaises(ValueError):
                sw_cad.close("app", True)
            save.assert_not_called()

    def test_geometry_validation(self):
        server = FastMCP("bounds")
        register(server, lambda operation: None, None)
        for name, kw in [
            ("draw_line", dict(x1=0, x2=0)),
            ("draw_rectangle", dict(x1=5, x2=5)),
            ("draw_arc", dict(end_angle=360)),
            ("draw_polygon", dict(cx=-5, radius=12, unit="m")),
            ("draw_arc", dict(cx=-5, radius=12, end_angle=10, unit="m")),
            ("draw_circle", dict(radius=10001)),
            ("create_sketch_on_face", dict(x=-10001)),
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                server._tool_manager.get_tool(name).fn(**kw)
        server._tool_manager.get_tool("draw_circle").fn(radius=10000)

    def test_blank_model_view_rejected(self):
        model = self.root.resolve() / "plate.sldprt"

        def invoke(obj, method, *args):
            if method == "GetNextView":
                return obj + 1 if obj < 3 else None
            if method == "GetReferencedModelName":
                return str(model)
            if method == "GetPolyLineCount5":
                return 0 if obj == 2 else 4
            return 0 if method == "GetFirstView" else True

        with patch("sw_cad.invoke", invoke), self.assertRaisesRegex(RuntimeError, "nonempty"):
            sw_cad.rebuilt_views("drawing", model)
