import math
import unittest
from unittest.mock import Mock, patch

import sw_model as model


class ModelTests(unittest.TestCase):
    def test_non_part(self):
        with patch.object(model, "invoke", return_value=2), self.assertRaises(ValueError):
            model.mass(object())

    def test_error_status(self):
        def call(obj, method, accuracy, status, selection):
            status.value = 2
            return [1] * 6

        with (
            patch.object(model, "get"),
            patch.object(model, "part"),
            patch.object(model, "invoke", call),
            self.assertRaises(RuntimeError),
        ):
            model.mass(object())

    def test_whole_part(self):
        with (
            patch.object(model, "get"),
            patch.object(model, "part"),
            patch.object(model, "invoke", return_value=[0.01, 0.02, 0.03, 0.001, 0.1, 2.5]) as call,
            patch.object(model, "material", return_value={"name": ""}),
        ):
            data = model.mass(None)
            self.assertIs(call.call_args.args[-1], False)
            self.assertEqual(data["center_mm"], [10, 20, 30])
            self.assertEqual(data["mass_kg"], 2.5)

    def test_angular_change(self):
        with (
            patch.object(model, "ready"),
            patch.object(model, "dimension", return_value="d"),
            patch.object(
                model,
                "info",
                side_effect=[dict(driving=True, value=10, unit="deg"), dict(value=90)],
            ),
            patch.object(model, "invoke", return_value=0) as call,
            patch.object(model, "rebuild"),
        ):
            model.set_dimension(None, "A@B", 90, "deg")
            call.assert_called_once_with("d", "SetSystemValue3", math.pi / 2, 1, None)

    def test_reject_driven_or_wrong_units(self):
        for driving, unit in [(False, "mm"), (True, "deg")]:
            with (
                patch.object(model, "ready"),
                patch.object(model, "dimension"),
                patch.object(model, "info", return_value=dict(driving=driving, unit=unit)),
                patch.object(model, "invoke") as call,
                self.assertRaises(ValueError),
            ):
                model.set_dimension(None, "A@B", 1, "mm")
            call.assert_not_called()

    def test_reject_unknown_database(self):
        with (
            patch.object(model, "ready"),
            patch.object(model, "invoke", return_value=[]) as call,
            self.assertRaises(ValueError),
        ):
            model.set_material(None, None, "steel", "missing")
        self.assertEqual(call.call_count, 1)

    def test_export_guard(self):
        with (
            patch.object(model, "ready"),
            patch.object(model.cad, "path_for", side_effect=ValueError),
            patch.object(model, "invoke") as call,
            self.assertRaises(ValueError),
        ):
            model.export(None, "../escape.stl")
        call.assert_not_called()

    def test_invalid_drill(self):
        with patch.object(model, "ready"), self.assertRaises(ValueError):
            model.hole(None, (1, 2, 3), 4.03, None)

    def test_release_on_modify_error(self):
        definition = Mock()
        calls = []

        def dispatch(obj, name, *args):
            calls.append(name)
            if name == "GetDefinition":
                return definition
            if name == "ModifyDefinition":
                raise RuntimeError("original")
            if name == "ReleaseSelectionAccess":
                raise RuntimeError("cleanup")
            return True

        with (
            patch.object(model, "invoke", dispatch),
            self.assertRaisesRegex(RuntimeError, "original"),
        ):
            model.through_all(None, None)
        self.assertEqual(calls[-2:], ["ModifyDefinition", "ReleaseSelectionAccess"])
