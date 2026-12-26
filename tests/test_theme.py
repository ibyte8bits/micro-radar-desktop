import unittest

from micro_radar_desktop.theme import FONT_MONO, FONT_UI, fonts_for_platform


class ThemeFontTests(unittest.TestCase):
    def test_windows_fonts(self):
        self.assertEqual(fonts_for_platform("win32"), ("Segoe UI", "Consolas"))

    def test_macos_fonts(self):
        self.assertEqual(fonts_for_platform("darwin"), ("Helvetica Neue", "Menlo"))

    def test_linux_and_other_fonts(self):
        self.assertEqual(fonts_for_platform("linux"), ("DejaVu Sans", "DejaVu Sans Mono"))
        self.assertEqual(fonts_for_platform("freebsd"), ("DejaVu Sans", "DejaVu Sans Mono"))

    def test_imported_constants_match_current_platform(self):
        import sys

        self.assertEqual((FONT_UI, FONT_MONO), fonts_for_platform(sys.platform))
        if sys.platform not in {"win32", "darwin"}:
            self.assertEqual(FONT_UI, "DejaVu Sans")
            self.assertEqual(FONT_MONO, "DejaVu Sans Mono")


if __name__ == "__main__":
    unittest.main()
