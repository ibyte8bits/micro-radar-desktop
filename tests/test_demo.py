import unittest

from micro_radar_desktop.config import DEFAULT_HOME_LAT, DEFAULT_HOME_LON
from micro_radar_desktop.demo import DemoFeed
from micro_radar_desktop.geo import haversine_nm


class DemoTests(unittest.TestCase):
    def test_demo_aircraft_near_portland(self):
        feed = DemoFeed()
        aircraft = feed.snapshot(now=feed._t0 + 12.0)
        self.assertGreaterEqual(len(aircraft), 8)
        airborne = [ac for ac in aircraft if ac.has_position and not ac.on_ground]
        self.assertGreaterEqual(len(airborne), 6)
        for ac in airborne:
            dist = haversine_nm(DEFAULT_HOME_LAT, DEFAULT_HOME_LON, ac.latitude, ac.longitude)
            self.assertLess(dist, 40.0)
            self.assertTrue(ac.display_callsign)
        routed = [ac for ac in airborne if ac.origin or ac.destination]
        self.assertGreaterEqual(len(routed), 6)
        for ac in routed:
            if ac.origin:
                self.assertEqual(len(ac.origin), 3, ac.origin)
                self.assertFalse(ac.origin.startswith("K") and len(ac.origin) == 4)
            if ac.destination:
                self.assertEqual(len(ac.destination), 3, ac.destination)
        codes = {ac.origin for ac in routed} | {ac.destination for ac in routed}
        for expected in ("PDX", "SEA", "HIO", "SFO", "LAX", "YVR", "MEM"):
            self.assertIn(expected, codes)


if __name__ == "__main__":
    unittest.main()
