import unittest

from micro_radar_desktop.units import (
    altitude_band,
    format_altitude,
    format_distance,
    format_speed,
    m_to_ft,
    mps_to_kt,
    vertical_trend,
)


class UnitTests(unittest.TestCase):
    def test_conversions(self):
        self.assertAlmostEqual(m_to_ft(1000), 3280.84, places=1)
        self.assertAlmostEqual(mps_to_kt(100), 194.384, places=2)

    def test_formatters(self):
        self.assertEqual(format_altitude(0, "aviation", on_ground=True), "GND")
        self.assertTrue(format_altitude(3048, "aviation").endswith("ft"))
        self.assertTrue(format_speed(100, "metric").endswith("km/h"))
        self.assertTrue(format_distance(10, "aviation").endswith("NM"))
        self.assertTrue(format_distance(10, "metric").endswith("km"))

    def test_altitude_bands_and_trend(self):
        self.assertEqual(altitude_band(None, on_ground=True), "ground")
        self.assertEqual(altitude_band(100), "low")
        self.assertEqual(vertical_trend(3.0), "↑")
        self.assertEqual(vertical_trend(-3.0), "↓")
        self.assertEqual(vertical_trend(0.1), "→")


if __name__ == "__main__":
    unittest.main()
