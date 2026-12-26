import importlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import micro_radar_desktop
from micro_radar_desktop.config import (
    APP_DIR_NAME,
    LEGACY_APP_DIR_NAME,
    config_dir,
    load_config_file,
)
from micro_radar_desktop.usage import usage_path


class PackageNameTests(unittest.TestCase):
    def test_package_imports_as_micro_radar_desktop(self):
        self.assertEqual(micro_radar_desktop.__name__, "micro_radar_desktop")
        self.assertEqual(micro_radar_desktop.__app_name__, "micro-radar-desktop")
        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module("micro_radar_linux")

    def test_config_directory_names(self):
        self.assertEqual(APP_DIR_NAME, "micro-radar-desktop")
        self.assertEqual(LEGACY_APP_DIR_NAME, "micro-radar-linux")


class LegacyConfigDirTests(unittest.TestCase):
    def test_new_default_directory_when_neither_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            xdg = Path(tmp) / "xdg"
            xdg.mkdir()
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg)}, clear=False):
                self.assertEqual(config_dir(), xdg / APP_DIR_NAME)

    def test_legacy_directory_used_when_new_dir_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            xdg = Path(tmp) / "xdg"
            legacy = xdg / LEGACY_APP_DIR_NAME
            legacy.mkdir(parents=True)
            (legacy / "config.json").write_text(
                '{"lat": 47.45, "lon": -122.31, "flightaware_api_key": "legacy-key"}\n',
                encoding="utf-8",
            )
            (legacy / "usage.json").write_text('{"2026-12": 4}\n', encoding="utf-8")
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg)}, clear=False):
                self.assertEqual(config_dir(), legacy)
                loaded = load_config_file()
                self.assertAlmostEqual(loaded["lat"], 47.45)
                self.assertEqual(loaded["flightaware_api_key"], "legacy-key")
                self.assertEqual(usage_path(), legacy / "usage.json")

    def test_preferred_directory_wins_when_both_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            xdg = Path(tmp) / "xdg"
            preferred = xdg / APP_DIR_NAME
            legacy = xdg / LEGACY_APP_DIR_NAME
            preferred.mkdir(parents=True)
            legacy.mkdir()
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg)}, clear=False):
                self.assertEqual(config_dir(), preferred)

    def test_linux_home_legacy_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            legacy = home / ".config" / LEGACY_APP_DIR_NAME
            legacy.mkdir(parents=True)
            env = dict(os.environ)
            env.pop("XDG_CONFIG_HOME", None)
            with patch.dict(os.environ, env, clear=True):
                with patch("micro_radar_desktop.config.sys.platform", "linux"), patch(
                    "micro_radar_desktop.config.Path.home", return_value=home
                ):
                    self.assertEqual(config_dir(), legacy)


if __name__ == "__main__":
    unittest.main()
