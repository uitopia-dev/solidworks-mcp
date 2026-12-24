import unittest
from unittest.mock import patch

import sw_features as f


class Features(unittest.TestCase):
    def test_prompt_restored(self):
        calls = []

        def invoke(obj, name, *args):
            calls.append((name, args))
            if name == "AddDimension2":
                raise RuntimeError("rejected")
            if name == "GetUserPreferenceToggle":
                return len(calls) != 3

        with (
            patch.object(f.model, "part"),
            patch.object(f.cad, "sketch"),
            patch.object(f, "selection"),
            patch.object(f, "invoke", invoke),
            self.assertRaisesRegex(RuntimeError, "rejected"),
        ):
            f.dimension(None, None, (1, 2, 3))
        self.assertEqual(calls[-2], ("SetUserPreferenceToggle", (10, True)))

    def test_selection_guard(self):
        with (
            patch.object(f, "get"),
            patch.object(f, "invoke", side_effect=[2, 22]),
            self.assertRaises(ValueError),
        ):
            f.selection(None, [(4, 2), (22,)], [2, 1])

    def test_short_tap_rejected_before_selection(self):
        with (
            patch.object(f.model, "ready"),
            patch.object(f, "invoke", return_value=[1]),
            patch.object(f.cad, "planar_face") as select,
            self.assertRaisesRegex(ValueError, "drill depth"),
        ):
            f.fastener(None, (0, 0, 0), "tap", 5, 9)
        select.assert_not_called()

    def test_mirror_order(self):
        with (
            patch.object(f.model, "ready"),
            patch.object(f, "get"),
            patch.object(f, "selection") as select,
            patch.object(f, "invoke"),
            patch.object(f, "checked"),
        ):
            f.pattern(None, "mirror", None, None)
        self.assertEqual(select.call_args.args[-1], [2, 1])

    def test_invalid_inputs(self):
        with patch.object(f.model, "ready"), patch.object(f, "get"):
            for fn, args in [
                (f.pattern, ("linear", 100, 200)),
                (f.profile, ("revolve", 361, False)),
                (f.shell, ((0, 0, 0), -1)),
                (f.fastener, ((0, 0, 0), "tap", 4, 0)),
            ]:
                with self.assertRaises(ValueError):
                    fn(None, *args)
