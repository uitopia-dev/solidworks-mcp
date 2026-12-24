import unittest
from unittest.mock import patch

import sw_assembly as a


class Reports(unittest.TestCase):
    def test_bom(self):
        base = dict(
            name="p",
            excluded=False,
            suppressed=False,
            assembly=False,
            path="p.sldprt",
            configuration="A",
            state=2,
            missing=False,
            virtual=False,
            unloaded=False,
        )
        rows = [
            (base | change, None)
            for change in [
                {},
                {},
                {"configuration": "B"},
                {"excluded": True},
                {"suppressed": True},
                {"name": "bad", "state": 5},
                {"name": "missing", "missing": True},
                {"name": "sub", "assembly": True, "unloaded": True},
            ]
        ]
        with (
            patch.object(a, "components", return_value=rows),
            patch.object(a, "assembly"),
            patch.object(a, "invoke", return_value=None),
        ):
            data = a.bom(None)
        self.assertEqual([r["quantity"] for r in data["items"]], [2, 1])
        self.assertEqual(data["incomplete"], ["bad", "missing", "sub"])
        self.assertIsNone(data["items"][0]["total_kg"])

    def test_incomplete(self):
        with (
            patch.object(a, "components", return_value=[]),
            patch.object(a, "assembly"),
            patch.object(a, "invoke", return_value=True),
        ):
            self.assertEqual(a.bom(None)["incomplete"], ["<root>"])

    def test_csv(self):
        self.assertEqual(a.safe_cell(" =cmd"), "' =cmd")
        self.assertEqual(a.safe_cell(3), 3)

    def test_done_on_error(self):
        with (
            patch.object(a, "assembly"),
            patch.object(a, "get", return_value=True),
            patch.object(a, "invoke", side_effect=[RuntimeError("fail"), None]) as f,
        ):
            with self.assertRaises(RuntimeError):
                a.interferences(None)
            f.assert_called_with(True, "Done")
