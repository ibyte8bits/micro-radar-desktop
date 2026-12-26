import json
import os
import tempfile
import unittest
from pathlib import Path

from micro_radar_desktop.config import (
    DEFAULT_HOME_LAT,
    DEFAULT_HOME_LON,
    load_config_file,
    load_runtime_config,
    merge_cli,
    sanitize_config,
    save_config,
    build_arg_parser,
)
from micro_radar_desktop.units import km_to_nm


class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        cfg = sanitize_config()
        self.assertAlmostEqual(cfg["lat"], DEFAULT_HOME_LAT)
        self.assertAlmostEqual(cfg["lon"], DEFAULT_HOME_LON)
        self.assertAlmostEqual(DEFAULT_HOME_LAT, 45.5898)
        self.assertAlmostEqual(DEFAULT_HOME_LON, -122.5951)
        self.assertEqual(cfg["radius_nm"], 25.0)
        self.assertEqual(cfg["source"], "auto")
        self.assertEqual(cfg["units"], "aviation")

    def test_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            save_config(
                {
                    "lat": 45.5,
                    "lon": -122.6,
                    "radius_nm": 50,
                    "source": "adsb.lol",
                    "units": "metric",
                    "interval": 12,
                    "credentials": "/tmp/creds.json",
                },
                path=path,
            )
            loaded = load_config_file(path)
            self.assertAlmostEqual(loaded["lat"], 45.5)
            self.assertEqual(loaded["radius_nm"], 50)
            self.assertEqual(loaded["source"], "adsb.lol")
            self.assertEqual(loaded["units"], "metric")
            self.assertEqual(loaded["credentials"], "/tmp/creds.json")
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn("clientSecret", raw)
            self.assertNotIn("client_secret", raw)

    def test_flightaware_key_roundtrip_and_cli_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            save_config({"flightaware_api_key": "file-key-123"}, path=path)
            loaded = load_config_file(path)
            self.assertEqual(loaded["flightaware_api_key"], "file-key-123")
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(raw["flightaware_api_key"], "file-key-123")

            parser = build_arg_parser()
            args = parser.parse_args(["--flightaware-key", "cli-key-456"])
            merged = merge_cli(sanitize_config({"flightaware_api_key": "file-key-123"}), args)
            self.assertEqual(merged["flightaware_api_key"], "cli-key-456")

            previous = os.environ.get("FLIGHTAWARE_API_KEY")
            os.environ["FLIGHTAWARE_API_KEY"] = "env-key-789"
            try:
                cfg = load_runtime_config(
                    ["--config", str(path), "--demo", "--no-save"]
                )
                self.assertEqual(cfg["flightaware_api_key"], "env-key-789")
                cfg = load_runtime_config(
                    [
                        "--config",
                        str(path),
                        "--demo",
                        "--no-save",
                        "--flightaware-key",
                        "cli-wins",
                    ]
                )
                self.assertEqual(cfg["flightaware_api_key"], "cli-wins")
            finally:
                if previous is None:
                    os.environ.pop("FLIGHTAWARE_API_KEY", None)
                else:
                    os.environ["FLIGHTAWARE_API_KEY"] = previous

    def test_cli_overrides(self):
        parser = build_arg_parser()
        args = parser.parse_args(
            [
                "--lat",
                "47.0",
                "--lon",
                "-122.3",
                "--radius",
                "50",
                "--source",
                "adsb.lol",
                "--units",
                "aviation",
                "--interval",
                "8",
                "--credentials",
                "credentials.json",
                "--demo",
            ]
        )
        merged = merge_cli(sanitize_config(), args)
        self.assertEqual(merged["lat"], 47.0)
        self.assertEqual(merged["lon"], -122.3)
        self.assertEqual(merged["radius_nm"], 50)
        self.assertTrue(merged["demo"])
        self.assertEqual(merged["source"], "demo")
        self.assertEqual(merged["interval"], 8)
        self.assertEqual(merged["credentials"], "credentials.json")

    def test_metric_radius_cli(self):
        parser = build_arg_parser()
        args = parser.parse_args(["--units", "metric", "--radius", "50"])
        merged = merge_cli(sanitize_config(), args)
        self.assertEqual(merged["units"], "metric")
        self.assertAlmostEqual(merged["radius_nm"], km_to_nm(50), places=5)

    def test_load_runtime_config_no_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            cfg = load_runtime_config(
                ["--config", str(path), "--demo", "--no-save", "--lat", "45.5"]
            )
            self.assertTrue(cfg["demo"])
            self.assertEqual(cfg["lat"], 45.5)
            self.assertFalse(cfg["_save"])
            self.assertFalse(path.exists())

    def test_help_formats_platform_config_paths(self):
        help_text = build_arg_parser().format_help()
        compact_help = "".join(help_text.split())
        self.assertIn("%APPDATA%", help_text)
        self.assertIn("Application Support", help_text)
        self.assertIn("~/.config/micro-radar-desktop/config.json", compact_help)

    def test_invalid_file_falls_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text("{not json", encoding="utf-8")
            loaded = load_config_file(path)
            self.assertAlmostEqual(loaded["lat"], DEFAULT_HOME_LAT)


if __name__ == "__main__":
    unittest.main()
