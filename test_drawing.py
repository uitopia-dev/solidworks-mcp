import unittest
from pathlib import Path
from unittest.mock import patch

import sw_drawing as d


class DrawingTests(unittest.TestCase):
    def test_placement(self):
        with patch.object(d, "size", return_value=[297, 210]):
            self.assertEqual(d.placement(None, (100, 50)), [0.1, 0.05])
            for point in [(298, 1), (20, 0), (10, float("nan"))]:
                with self.assertRaises(ValueError):
                    d.placement(None, point)

    def test_edit_modes_and_dirty_drawing(self):
        for states in [[False], [True, True], [True, False, True]]:
            with patch.object(d, "invoke", side_effect=states), self.assertRaises(ValueError):
                d.clean(None)

    def test_dimension_status(self):
        with (
            patch.object(d, "target"),
            patch.object(d, "select"),
            patch.object(d.model, "rebuild"),
            patch.object(d, "invoke", side_effect=[0, 1, 2]),
        ):
            result = d.dimensions(None, "front")
            self.assertFalse(result["success"])
            self.assertEqual(result["added"], 2)
            self.assertTrue(result["warning"])

    def test_no_duplicate_dimensions(self):
        with (
            patch.object(d, "target"),
            patch.object(d, "invoke", return_value=2),
            self.assertRaises(ValueError),
        ):
            d.dimensions(None, "front")

    def test_view_geometry(self):
        with patch.object(d, "target"), patch.object(d, "placement", return_value=[0.1, 0.1]):
            for geometry, scale in [((0, 0, 0, 0), None), ((1, 1, -1), 2), ((1, 2, 3), 0)]:
                with self.assertRaises(ValueError):
                    d.derived(None, "view", "B", (100, 100), geometry, scale)

    def test_batch_preflight(self):
        with (
            patch.object(d, "active"),
            patch.object(d, "drawing"),
            patch.object(d, "invoke", return_value="A.slddrw"),
            patch.object(d.cad, "path_for", side_effect=lambda name, *a, **k: Path(name)),
            patch.object(d.cad, "open_file") as opened,
        ):
            for files in [[], ["a.slddrw", "A.slddrw"], ["a"] * 31]:
                with self.assertRaises(ValueError):
                    d.batch(None, files)
            opened.assert_not_called()

    def test_restore_failure_reports_both_errors(self):
        with (
            patch.object(d, "active"),
            patch.object(d, "drawing"),
            patch.object(d, "invoke", side_effect=["A.slddrw", ()]),
            patch.object(d.cad, "path_for", side_effect=lambda name, *a, **k: Path(name)),
            patch.object(d.cad, "conflicting_document", return_value=False),
            patch.object(d, "get", return_value=None),
            patch.object(
                d.cad,
                "open_file",
                side_effect=[RuntimeError("open_error"), RuntimeError("restore_error")],
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "restore_error.*open_error"):
                d.batch(None, ["B.slddrw"])
