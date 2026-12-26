import unittest

from micro_radar_desktop.parse import (
    parse_adsb_aircraft,
    parse_adsb_payload,
    parse_opensky_payload,
    parse_opensky_state,
)
from micro_radar_desktop.units import ft_to_m, kt_to_mps


OPENSKY_ROW = [
    "a1b2c3",
    "ASA214  ",
    "United States",
    1710000000,
    1710000002,
    -122.70,
    45.50,
    3048.0,
    False,
    128.6,
    42.0,
    -4.5,
    None,
    3100.0,
    "3341",
    False,
    0,
    4,
]


class ParseTests(unittest.TestCase):
    def test_opensky_state_vector(self):
        ac = parse_opensky_state(OPENSKY_ROW)
        self.assertIsNotNone(ac)
        assert ac is not None
        self.assertEqual(ac.icao24, "a1b2c3")
        self.assertEqual(ac.callsign, "ASA214")
        self.assertEqual(ac.origin_country, "United States")
        self.assertAlmostEqual(ac.latitude, 45.50)
        self.assertAlmostEqual(ac.longitude, -122.70)
        self.assertAlmostEqual(ac.baro_altitude, 3048.0)
        self.assertFalse(ac.on_ground)
        self.assertAlmostEqual(ac.velocity, 128.6)
        self.assertAlmostEqual(ac.true_track, 42.0)
        self.assertAlmostEqual(ac.vertical_rate, -4.5)
        self.assertEqual(ac.squawk, "3341")
        self.assertEqual(ac.category, 4)
        self.assertTrue(ac.has_position)

    def test_opensky_null_fields(self):
        row = ["abc123", None, None, None, 1, None, None, None, False, None, None]
        ac = parse_opensky_state(row)
        self.assertIsNotNone(ac)
        assert ac is not None
        self.assertEqual(ac.callsign, "")
        self.assertIsNone(ac.latitude)
        self.assertFalse(ac.has_position)
        self.assertEqual(ac.display_callsign, "ABC123")

    def test_opensky_payload(self):
        payload = {"time": 1, "states": [OPENSKY_ROW, None, ["short"]]}
        aircraft = parse_opensky_payload(payload)
        self.assertEqual(len(aircraft), 1)
        self.assertEqual(parse_opensky_payload({"states": None}), [])
        self.assertEqual(parse_opensky_payload([]), [])

    def test_adsb_aircraft(self):
        item = {
            "hex": "a7e2af",
            "flight": "EJA607  ",
            "r": "N607QS",
            "t": "C68A",
            "alt_baro": 7425,
            "alt_geom": 7050,
            "gs": 289.7,
            "track": 329.27,
            "baro_rate": -1088,
            "squawk": "3233",
            "category": "A2",
            "lat": 45.370975,
            "lon": -122.714003,
        }
        ac = parse_adsb_aircraft(item)
        self.assertIsNotNone(ac)
        assert ac is not None
        self.assertEqual(ac.icao24, "a7e2af")
        self.assertEqual(ac.callsign, "EJA607")
        self.assertEqual(ac.registration, "N607QS")
        self.assertEqual(ac.aircraft_type, "C68A")
        self.assertAlmostEqual(ac.baro_altitude, ft_to_m(7425), places=3)
        self.assertAlmostEqual(ac.velocity, kt_to_mps(289.7), places=3)
        self.assertAlmostEqual(ac.true_track, 329.27)
        self.assertLess(ac.vertical_rate, 0)
        self.assertEqual(ac.category, 3)
        self.assertFalse(ac.on_ground)

    def test_adsb_ground_string(self):
        ac = parse_adsb_aircraft(
            {"hex": "abc999", "flight": "TAXI1", "alt_baro": "ground", "lat": 45.5, "lon": -122.6}
        )
        self.assertIsNotNone(ac)
        assert ac is not None
        self.assertTrue(ac.on_ground)
        self.assertEqual(ac.baro_altitude, 0.0)

    def test_adsb_payload_and_tilde_hex(self):
        payload = {
            "ac": [
                {"hex": "~abc123", "lat": 45.4, "lon": -122.7, "alt_baro": 1000},
                {"flight": "NOHEX"},
            ],
            "total": 2,
        }
        aircraft = parse_adsb_payload(payload)
        self.assertEqual(len(aircraft), 1)
        self.assertEqual(aircraft[0].icao24, "abc123")
        self.assertEqual(parse_adsb_payload({"aircraft": []}), [])


if __name__ == "__main__":
    unittest.main()
