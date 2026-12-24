import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import sw_com
import sw_server as api


class ServerTests(unittest.TestCase):
    def test_version_detection(self):
        self.assertEqual(sw_com.product_year("34.2.1"), 2026)
        self.assertIsNone(sw_com.product_year("unknown"))

    def test_missing_document(self):
        with (
            patch("sw_com.get", return_value=None),
            self.assertRaisesRegex(ValueError, "No active"),
        ):
            sw_com.active(object())

    def test_bounded_traversal(self):
        with patch("sw_com.invoke", return_value="feature"), patch("sw_com.get", return_value="A"):
            result = sw_com.features(object(), 2)
            self.assertEqual(len(result["features"]), 2)
            self.assertTrue(result["truncated"])

    def test_metric_conversion(self):
        with (
            patch.object(api, "run", side_effect=lambda f: f(None)),
            patch.object(api, "active"),
            patch.object(api, "invoke", side_effect=[1, (-0.01, 0, 0, 0.1, 0.2, 0.05)]),
        ):
            result = api.sw_get_part_bounds()
            self.assertEqual(result["min_mm"], [-10, 0, 0])
            self.assertEqual(result["max_mm"], [100, 200, 50])

    def test_relative_dll_rejected(self):
        with patch.dict(os.environ, SW_MCP_ADDINS="test.dll"), self.assertRaises(ValueError):
            sw_com.allowed_addins()

    def test_local_allowlist(self):
        with TemporaryDirectory() as folder:
            dll = Path(folder, "Example.dll")
            dll.touch()
            with patch.dict(os.environ, SW_MCP_ADDINS=str(dll)):
                self.assertEqual(sw_com.allowed_addins(), {"Example": str(dll.resolve())})
