import unittest
from unittest.mock import patch

import sw_edit as e


class AssemblyEdits(unittest.TestCase):
    def test_exact_occurrence(self):
        with (
            patch.object(e, "invoke", return_value=["a", "b"]),
            patch.object(e, "get", return_value="duplicate"),
            self.assertRaises(ValueError),
        ):
            e.find(None, "duplicate")

    def test_bounds(self):
        self.assertEqual(e.coords([5, 0, -1]), [0.005, 0, -0.001])
        for value in (float("nan"), 10001):
            with self.assertRaises(ValueError):
                e.coords([0, 0, value])

    def test_fixed(self):
        with (
            patch.object(e, "prepare"),
            patch.object(e, "find"),
            patch.object(e, "invoke", return_value=True),
            patch.object(e, "put") as put,
            self.assertRaises(ValueError),
        ):
            e.position(None, "x", (0, 0, 0), "z", 0)
        put.assert_not_called()

    def test_mate_arguments(self):
        with patch.object(e, "prepare"):
            for a, b, d in [("a", "a", 1), ("a", "b", -1), ("a", "b", 0)]:
                with self.assertRaises(ValueError):
                    e.add_mate(None, a, b, "Front", "Top", "distance", d)

    def test_config_unchanged(self):
        with (
            patch.object(e, "prepare"),
            patch.object(e, "invoke", return_value=("Current",)) as call,
            patch.object(e.model, "config", return_value="Current"),
        ):
            self.assertEqual(e.configure(None, "Current"), {"configuration": "Current"})
            call.assert_called_once()

    def test_reject_unrelated_feature(self):
        with (
            patch.object(e, "prepare"),
            patch.object(e.reports, "mate_features", return_value=[1]),
            patch.object(e, "get", return_value="x"),
            patch.object(e, "invoke", return_value="MateGroup") as call,
            self.assertRaises(ValueError),
        ):
            e.remove_mate(None, "x")
        call.assert_called_once()
