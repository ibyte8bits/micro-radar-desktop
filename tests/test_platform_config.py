import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from micro_radar_desktop.config import (
    APP_DIR_NAME,
    config_dir,
    restrict_owner_permissions,
    save_config,
)


def _env_without(*names: str) -> dict:
    env = dict(os.environ)
    for name in names:
        env.pop(name, None)
    return env


class PlatformConfigDirTests(unittest.TestCase):
    def test_xdg_config_home_override_wins_on_every_platform(self):
        xdg = "/tmp/custom-xdg-config"
        for platform in ("linux", "darwin", "win32"):
            with self.subTest(platform=platform):
                with patch.dict(os.environ, {"XDG_CONFIG_HOME": xdg}, clear=False):
                    with patch("micro_radar_desktop.config.sys.platform", platform):
                        self.assertEqual(config_dir(), Path(xdg) / APP_DIR_NAME)

    def test_linux_config_dir_default(self):
        home = Path("/tmp/fake-linux-home")
        with patch.dict(os.environ, _env_without("XDG_CONFIG_HOME"), clear=True):
            with patch("micro_radar_desktop.config.sys.platform", "linux"), patch(
                "micro_radar_desktop.config.Path.home", return_value=home
            ):
                self.assertEqual(config_dir(), home / ".config" / APP_DIR_NAME)

    def test_windows_config_dir_uses_appdata(self):
        appdata = "/tmp/fake-appdata"
        with patch.dict(
            os.environ,
            {**_env_without("XDG_CONFIG_HOME"), "APPDATA": appdata},
            clear=True,
        ):
            with patch("micro_radar_desktop.config.sys.platform", "win32"):
                self.assertEqual(config_dir(), Path(appdata) / APP_DIR_NAME)

    def test_windows_config_dir_falls_back_when_appdata_missing(self):
        home = Path("/tmp/fake-windows-home")
        with patch.dict(os.environ, _env_without("XDG_CONFIG_HOME", "APPDATA"), clear=True):
            with patch("micro_radar_desktop.config.sys.platform", "win32"), patch(
                "micro_radar_desktop.config.Path.home", return_value=home
            ):
                self.assertEqual(
                    config_dir(),
                    home / "AppData" / "Roaming" / APP_DIR_NAME,
                )

    def test_macos_config_dir_uses_application_support(self):
        home = Path("/tmp/fake-macos-home")
        with patch.dict(os.environ, _env_without("XDG_CONFIG_HOME"), clear=True):
            with patch("micro_radar_desktop.config.sys.platform", "darwin"), patch(
                "micro_radar_desktop.config.Path.home", return_value=home
            ):
                self.assertEqual(
                    config_dir(),
                    home / "Library" / "Application Support" / APP_DIR_NAME,
                )


class PermissionTests(unittest.TestCase):
    def test_posix_save_sets_owner_only_mode(self):
        if os.name != "posix":
            self.skipTest("POSIX file modes")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            save_config({"lat": 45.5, "lon": -122.6}, path=path)
            mode = stat.S_IMODE(path.stat().st_mode)
            self.assertEqual(mode, 0o600)

    def test_restrict_owner_permissions_skips_chmod_on_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "secret.json"
            path.write_text("{}", encoding="utf-8")
            with patch("micro_radar_desktop.config.os.name", "nt"), patch(
                "micro_radar_desktop.config.os.chmod"
            ) as chmod:
                restrict_owner_permissions(path)
                chmod.assert_not_called()

    def test_restrict_owner_permissions_runs_chmod_on_posix(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "secret.json"
            path.write_text("{}", encoding="utf-8")
            with patch("micro_radar_desktop.config.os.name", "posix"), patch(
                "micro_radar_desktop.config.os.chmod"
            ) as chmod:
                restrict_owner_permissions(path)
                chmod.assert_called_once_with(path, 0o600)


if __name__ == "__main__":
    unittest.main()
