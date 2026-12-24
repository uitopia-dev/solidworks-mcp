import unittest
from unittest.mock import patch

import sw_data as d


class DataTests(unittest.TestCase):
    def test_assembly_guard(self):
        with (
            patch.object(d, "invoke", side_effect=[False, 2]),
            patch.object(d.sw_edit, "prepare", side_effect=ValueError("guard")),
            self.assertRaisesRegex(ValueError, "guard"),
        ):
            d.configuration(None, "cfg", False)

    def test_existing_property(self):
        for linked, value, kind in [(True, "old", 30), (False, "other", 30), (False, "old", 3)]:
            prop = {"properties": {"x": {"value": value, "type": kind, "linked": linked}}}
            with (
                patch.object(d, "writable"),
                patch.object(d, "properties", return_value=prop),
                patch.object(d, "manager"),
                patch.object(d, "invoke") as call,
                self.assertRaises(ValueError),
            ):
                d.change(None, "", "x", "new", "old")
            call.assert_not_called()

    def test_reference_pairs(self):
        with patch.object(d, "invoke", return_value=["part", "path"]):
            self.assertEqual(d.references(None)["references"][0]["path"], "path")
        with patch.object(d, "invoke", return_value=["part"]), self.assertRaises(RuntimeError):
            d.references(None)

    def test_report_difference(self):
        with (
            patch.object(d, "invoke", side_effect=[None, 3]),
            patch.object(d, "properties", return_value={"properties": {"A": "new"}}),
        ):
            result = d.snapshot(None, {"features": {}, "properties": {"A": "old"}})
            self.assertEqual(result["changes"], {"properties": ["A"]})

    def test_read_only(self):
        with patch.object(d, "invoke", return_value=True), self.assertRaises(ValueError):
            d.change(None, "", "x", "value", None)
