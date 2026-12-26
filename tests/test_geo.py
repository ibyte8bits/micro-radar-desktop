import math
import unittest

from micro_radar_desktop.geo import (
    bbox_for_radius,
    compass_label,
    destination_point,
    haversine_nm,
    initial_bearing_deg,
    normalize_heading,
    predict_position,
    project_to_radar,
    route_is_plausible,
)


PDX = (45.5898, -122.5951)
HIO = (45.5404, -122.9498)
HOME = PDX


class GeoTests(unittest.TestCase):
    def test_haversine_pdx_to_hio(self):
        dist = haversine_nm(*PDX, *HIO)
        # Hillsboro is roughly 15 NM west of Portland International Airport.
        self.assertGreater(dist, 13.0)
        self.assertLess(dist, 17.0)

    def test_zero_distance(self):
        self.assertAlmostEqual(haversine_nm(45.0, -122.0, 45.0, -122.0), 0.0, places=6)

    def test_bearing_north_and_east(self):
        north = destination_point(45.0, -122.0, 0.0, 10.0)
        east = destination_point(45.0, -122.0, 90.0, 10.0)
        self.assertAlmostEqual(initial_bearing_deg(45.0, -122.0, *north), 0.0, delta=0.5)
        self.assertAlmostEqual(initial_bearing_deg(45.0, -122.0, *east), 90.0, delta=0.5)
        self.assertGreater(north[0], 45.0)
        self.assertGreater(east[1], -122.0)

    def test_destination_roundtrip_distance(self):
        lat, lon = destination_point(*HOME, 217.0, 25.0)
        dist = haversine_nm(*HOME, lat, lon)
        self.assertAlmostEqual(dist, 25.0, delta=0.05)
        bearing = initial_bearing_deg(*HOME, lat, lon)
        self.assertAlmostEqual(bearing, 217.0, delta=0.6)

    def test_normalize_heading(self):
        self.assertAlmostEqual(normalize_heading(-10), 350.0)
        self.assertAlmostEqual(normalize_heading(370), 10.0)
        self.assertAlmostEqual(normalize_heading(360), 0.0)

    def test_bbox_covers_radius(self):
        lamin, lomin, lamax, lomax = bbox_for_radius(*HOME, 25.0)
        self.assertLess(lamin, HOME[0])
        self.assertGreater(lamax, HOME[0])
        self.assertLess(lomin, HOME[1])
        self.assertGreater(lomax, HOME[1])
        north = destination_point(*HOME, 0.0, 25.0)
        self.assertGreaterEqual(north[0], lamin)
        self.assertLessEqual(north[0], lamax)

    def test_project_to_radar_north_and_east(self):
        north = destination_point(*HOME, 0.0, 12.5)
        east = destination_point(*HOME, 90.0, 12.5)
        x, y, dist, brg = project_to_radar(*HOME, *north, 25.0, 100.0, 100.0, 80.0)
        self.assertAlmostEqual(dist, 12.5, delta=0.05)
        self.assertAlmostEqual(brg, 0.0, delta=0.6)
        self.assertAlmostEqual(x, 100.0, delta=1.0)
        self.assertLess(y, 100.0)
        x, y, dist, brg = project_to_radar(*HOME, *east, 25.0, 100.0, 100.0, 80.0)
        self.assertAlmostEqual(brg, 90.0, delta=0.6)
        self.assertGreater(x, 100.0)
        self.assertAlmostEqual(y, 100.0, delta=1.0)

    def test_predict_position_moves_along_track(self):
        lat, lon = predict_position(*HOME, 90.0, 360.0, 10.0)
        # 360 kt for 10 seconds is 1 NM east.
        dist = haversine_nm(*HOME, lat, lon)
        self.assertAlmostEqual(dist, 1.0, delta=0.05)
        self.assertGreater(lon, HOME[1])

    def test_compass_label(self):
        self.assertEqual(compass_label(0), "N")
        self.assertEqual(compass_label(90), "E")
        self.assertEqual(compass_label(180), "S")
        self.assertEqual(compass_label(270), "W")
        self.assertEqual(compass_label(44), "NE")

    def test_route_plausibility_at_portland(self):
        ac = HOME
        hpn = (41.0670, -73.7076)
        atl = (33.6407, -84.4277)
        dfw = (32.8998, -97.0403)
        oak = (37.7213, -122.2208)
        sea = (47.4502, -122.3088)
        sfo = (37.6213, -122.3790)
        self.assertFalse(route_is_plausible(*ac, *hpn, *atl))
        self.assertTrue(route_is_plausible(*ac, *PDX, *dfw))
        self.assertTrue(route_is_plausible(*ac, *oak, *PDX))
        self.assertTrue(route_is_plausible(*ac, *sea, *sfo))


if __name__ == "__main__":
    unittest.main()
