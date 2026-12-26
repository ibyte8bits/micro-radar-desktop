import unittest
from unittest.mock import Mock

from datetime import datetime, timezone
from pathlib import Path
import tempfile

from micro_radar_desktop.app import TABLE_COLUMNS
from micro_radar_desktop.routes import (
    UNKNOWN_AIRPORT,
    RouteCache,
    RouteInfo,
    RouteLookupClient,
    apply_geographic_filter,
    choose_flightaware_leg,
    normalize_airport_code,
    parse_adsbdb_payload,
    parse_adsblol_routeset,
    parse_flightaware_payload,
    plane_for_selection_lookup,
    planes_for_background_route_lookup,
)
from micro_radar_desktop.usage import UsageCounter


ROUTESET_PAYLOAD = [
    {
        "_airport_codes_iata": "SAN-PDX",
        "_airports": [
            {
                "iata": "SAN",
                "icao": "KSAN",
                "name": "San Diego International Airport",
                "location": "San Diego",
                "lat": 32.7336,
                "lon": -117.1897,
            },
            {
                "iata": "PDX",
                "icao": "KPDX",
                "name": "Portland International Airport",
                "location": "Portland",
                "lat": 45.5898,
                "lon": -122.5951,
            },
        ],
        "airport_codes": "KSAN-KPDX",
        "callsign": "SWA2371",
    }
]

ADSBDB_PAYLOAD = {
    "response": {
        "flightroute": {
            "callsign": "ASA670",
            "origin": {
                "iata_code": "PDX",
                "icao_code": "KPDX",
                "name": "Portland International Airport",
                "municipality": "Portland",
                "latitude": 45.5898,
                "longitude": -122.5951,
            },
            "destination": {
                "iata_code": "LAS",
                "icao_code": "KLAS",
                "name": "Harry Reid International Airport",
                "municipality": "Las Vegas",
                "latitude": 36.0840,
                "longitude": -115.1537,
            },
        }
    }
}


class FakeResponse:
    def __init__(self, payload=None, status=200, content=None):
        self._payload = payload
        self.status_code = status
        if content is not None:
            self.content = content
        elif payload is None:
            self.content = b""
        else:
            self.content = b"{}"

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class RouteTests(unittest.TestCase):
    def test_normalize_iata_and_us_icao(self):
        self.assertEqual(normalize_airport_code("PDX"), "PDX")
        self.assertEqual(normalize_airport_code("KPDX"), "PDX")
        self.assertEqual(normalize_airport_code("kpdx"), "PDX")
        self.assertEqual(normalize_airport_code("KPDX", iata="PDX"), "PDX")
        self.assertEqual(normalize_airport_code("CYVR", iata="YVR"), "YVR")
        self.assertEqual(normalize_airport_code("CYVR"), UNKNOWN_AIRPORT)
        self.assertEqual(normalize_airport_code(""), UNKNOWN_AIRPORT)
        self.assertEqual(normalize_airport_code(None), UNKNOWN_AIRPORT)
        self.assertEqual(normalize_airport_code("unknown"), UNKNOWN_AIRPORT)

    def test_parse_adsblol_routeset(self):
        parsed = parse_adsblol_routeset(ROUTESET_PAYLOAD)
        self.assertIn("SWA2371", parsed)
        route = parsed["SWA2371"]
        self.assertEqual(route.origin, "SAN")
        self.assertEqual(route.destination, "PDX")
        self.assertEqual(route.origin_name, "San Diego International Airport")
        self.assertEqual(route.destination_name, "Portland International Airport")
        self.assertTrue(route.resolved)

    def test_parse_adsblol_iata_pair_and_k_icao_fallback(self):
        parsed = parse_adsblol_routeset(
            [{"callsign": "UAL1", "_airport_codes_iata": "SFO-LAX"}]
        )
        self.assertEqual(parsed["UAL1"].origin, "SFO")
        self.assertEqual(parsed["UAL1"].destination, "LAX")
        parsed = parse_adsblol_routeset(
            [{"callsign": "ASA2", "airport_codes": "KSEA-KPDX"}]
        )
        self.assertEqual(parsed["ASA2"].origin, "SEA")
        self.assertEqual(parsed["ASA2"].destination, "PDX")

    def test_parse_adsbdb_payload(self):
        route = parse_adsbdb_payload(ADSBDB_PAYLOAD)
        self.assertIsNotNone(route)
        assert route is not None
        self.assertEqual(route.callsign, "ASA670")
        self.assertEqual(route.origin, "PDX")
        self.assertEqual(route.destination, "LAS")
        self.assertEqual(route.origin_name, "Portland International Airport")
        self.assertEqual(route.destination_name, "Harry Reid International Airport")
        self.assertIsNone(parse_adsbdb_payload({"response": "unknown callsign"}))

    def test_cache_ttl_and_lookup_skip(self):
        clock = {"now": 100.0}
        cache = RouteCache(ttl_s=10, miss_ttl_s=3, clock=lambda: clock["now"])
        cache.put(RouteInfo("ASA670", "PDX", "LAS", source="adsbdb"))
        self.assertIsNotNone(cache.get("asa670"))
        self.assertFalse(cache.needs_lookup("ASA670"))
        clock["now"] = 111.0
        self.assertIsNone(cache.get("ASA670"))
        self.assertTrue(cache.needs_lookup("ASA670"))

        cache.put(RouteInfo("N123AB", source="none"))
        clock["now"] = 113.0
        self.assertIsNotNone(cache.get("N123AB"))
        clock["now"] = 115.0
        self.assertIsNone(cache.get("N123AB"))

    def test_lookup_uses_routeset_then_adsbdb_fallback(self):
        session = Mock()
        session.headers = {}
        session.post.return_value = FakeResponse(ROUTESET_PAYLOAD, content=b"[]")
        session.get.return_value = FakeResponse(ADSBDB_PAYLOAD, content=b"{}")
        client = RouteLookupClient(session=session, cache=RouteCache(), adsbdb_pause_s=0)
        found = client.lookup_many(
            [
                {"callsign": "SWA2371", "lat": 45.5, "lng": -122.7},
                {"callsign": "ASA670", "lat": 45.6, "lng": -122.6},
            ]
        )
        self.assertEqual(found["SWA2371"].origin, "SAN")
        self.assertEqual(found["SWA2371"].destination, "PDX")
        self.assertEqual(found["ASA670"].origin, "PDX")
        self.assertEqual(found["ASA670"].destination, "LAS")
        self.assertEqual(session.post.call_count, 1)
        self.assertEqual(session.get.call_count, 1)

        # Cached callsigns are not queried again.
        client.lookup_many([{"callsign": "SWA2371", "lat": 45.5, "lng": -122.7}])
        self.assertEqual(session.post.call_count, 1)
        self.assertEqual(session.get.call_count, 1)

    def test_empty_routeset_falls_back(self):
        session = Mock()
        session.headers = {}
        session.post.return_value = FakeResponse(None, status=201, content=b"")
        session.get.return_value = FakeResponse(ADSBDB_PAYLOAD, content=b"{}")
        client = RouteLookupClient(session=session, cache=RouteCache(), adsbdb_pause_s=0)
        found = client.lookup_many([{"callsign": "ASA670", "lat": 45.6, "lng": -122.6}])
        self.assertEqual(found["ASA670"].origin, "PDX")
        self.assertEqual(found["ASA670"].source, "adsbdb")

    def test_table_columns(self):
        keys = [col[0] for col in TABLE_COLUMNS]
        titles = [col[1] for col in TABLE_COLUMNS]
        self.assertEqual(keys, ["callsign", "orig", "dest", "alt", "spd", "hdg"])
        self.assertEqual(titles, ["Callsign", "Orig", "Dest", "Alt", "Speed", "Hdg"])
        self.assertNotIn("dist", keys)
        self.assertNotIn("brg", keys)
        self.assertNotIn("vs", keys)

    def test_background_poll_does_not_lookup_routes(self):
        planes = [
            {"callsign": "ASA670", "lat": 45.5, "lng": -122.7},
            {"callsign": "SWA2371", "lat": 45.4, "lng": -122.6},
        ]
        self.assertEqual(planes_for_background_route_lookup(planes), [])
        selected = plane_for_selection_lookup(planes[0])
        self.assertIsNotNone(selected)
        assert selected is not None
        self.assertEqual(selected["callsign"], "ASA670")
        self.assertIsNone(plane_for_selection_lookup({"callsign": "", "lat": 45.5, "lng": -122.7}))

        session = Mock()
        session.headers = {}
        session.post.return_value = FakeResponse(ROUTESET_PAYLOAD, content=b"[]")
        session.get.return_value = FakeResponse(ADSBDB_PAYLOAD, content=b"{}")
        client = RouteLookupClient(session=session, cache=RouteCache(), adsbdb_pause_s=0)
        # Polling must not query; only an explicit selection lookup may.
        self.assertEqual(session.post.call_count, 0)
        self.assertEqual(session.get.call_count, 0)
        found = client.lookup_one(selected)
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.origin, "PDX")
        self.assertEqual(found.destination, "LAS")
        self.assertEqual(session.get.call_count, 1)
        # Re-selecting the same callsign hits the cache.
        client.lookup_one(selected)
        self.assertEqual(session.get.call_count, 1)

    def test_flightaware_picks_active_leg_and_iata(self):
        now = datetime(2026, 12, 24, 19, 0, tzinfo=timezone.utc)
        payload = {
            "flights": [
                {
                    "ident": "ASA670",
                    "origin": {"code_iata": "SEA", "code_icao": "KSEA", "name": "Seattle"},
                    "destination": {"code_iata": "PDX", "code_icao": "KPDX", "name": "Portland"},
                    "actual_off": "2026-12-24T12:00:00Z",
                    "actual_on": "2026-12-24T13:05:00Z",
                    "scheduled_off": "2026-12-24T12:00:00Z",
                },
                {
                    "ident": "ASA670",
                    "origin": {
                        "code_iata": "PDX",
                        "code_icao": "KPDX",
                        "name": "Portland International",
                    },
                    "destination": {
                        "code_iata": "LAS",
                        "code_icao": "KLAS",
                        "name": "Harry Reid International",
                    },
                    "actual_off": "2026-12-24T18:10:00Z",
                    "actual_on": None,
                    "scheduled_off": "2026-12-24T18:00:00Z",
                },
                {
                    "ident": "ASA670",
                    "origin": {"code_icao": "KLAS", "name": "Harry Reid"},
                    "destination": {"code_icao": "KPDX", "name": "Portland"},
                    "actual_off": None,
                    "actual_on": None,
                    "scheduled_off": "2026-12-25T02:00:00Z",
                },
            ]
        }
        leg = choose_flightaware_leg(payload["flights"], now=now)
        self.assertIsNotNone(leg)
        assert leg is not None
        self.assertEqual(leg["origin"]["code_iata"], "PDX")
        route = parse_flightaware_payload(payload, "ASA670", now=now)
        self.assertIsNotNone(route)
        assert route is not None
        self.assertEqual(route.origin, "PDX")
        self.assertEqual(route.destination, "LAS")
        self.assertEqual(route.origin_name, "Portland International")
        self.assertEqual(route.source, "flightaware")

        closest_only = {
            "flights": [
                payload["flights"][0],
                payload["flights"][2],
            ]
        }
        closest = parse_flightaware_payload(closest_only, "ASA670", now=now)
        self.assertIsNotNone(closest)
        assert closest is not None
        # No active leg: the arrived SEA-PDX hop is closer to 19:00Z than tomorrow's flight.
        self.assertEqual(closest.origin, "SEA")
        self.assertEqual(closest.destination, "PDX")

        icao_only = parse_flightaware_payload(
            {
                "flights": [
                    {
                        "ident": "UAL1",
                        "origin": {"code_icao": "KPDX", "name": "Portland"},
                        "destination": {"code_icao": "KDFW", "name": "Dallas"},
                        "actual_off": "2026-12-24T18:00:00Z",
                        "actual_on": None,
                    }
                ]
            },
            "UAL1",
            now=now,
        )
        self.assertIsNotNone(icao_only)
        assert icao_only is not None
        self.assertEqual(icao_only.origin, "PDX")
        self.assertEqual(icao_only.destination, "DFW")

    def test_flightaware_lookup_increments_usage_and_skips_cache(self):
        now = datetime(2026, 12, 24, 19, 0, tzinfo=timezone.utc)
        payload = {
            "flights": [
                {
                    "ident": "ASA670",
                    "origin": {"code_iata": "PDX", "code_icao": "KPDX", "name": "Portland"},
                    "destination": {"code_iata": "LAS", "code_icao": "KLAS", "name": "Las Vegas"},
                    "actual_off": "2026-12-24T18:10:00Z",
                    "actual_on": None,
                }
            ]
        }
        session = Mock()
        session.headers = {}
        session.get.return_value = FakeResponse(payload, content=b"{}")
        with tempfile.TemporaryDirectory() as tmp:
            usage = UsageCounter(path=Path(tmp) / "usage.json")
            client = RouteLookupClient(
                session=session,
                cache=RouteCache(),
                adsbdb_pause_s=0,
                flightaware_api_key="secret-test-key",
                usage=usage,
                clock=lambda: now,
            )
            self.assertNotIn("secret-test-key", repr(client))
            found = client.lookup_one({"callsign": "ASA670", "lat": 45.5, "lng": -122.7})
            self.assertIsNotNone(found)
            assert found is not None
            self.assertEqual(found.origin, "PDX")
            self.assertEqual(found.destination, "LAS")
            self.assertEqual(found.source, "flightaware")
            self.assertEqual(usage.current(), 1)
            self.assertEqual(session.get.call_count, 1)
            headers = session.get.call_args.kwargs.get("headers") or {}
            self.assertEqual(headers.get("x-apikey"), "secret-test-key")
            session.post.assert_not_called()
            client.lookup_one({"callsign": "ASA670", "lat": 45.5, "lng": -122.7})
            self.assertEqual(session.get.call_count, 1)
            self.assertEqual(usage.current(), 1)

    def test_geographic_filter_rejects_bogus_and_accepts_local_routes(self):
        pdx = (45.5898, -122.5951)
        bogus = RouteInfo(
            "N123XX",
            "HPN",
            "ATL",
            source="adsbdb",
            origin_lat=41.0670,
            origin_lon=-73.7076,
            dest_lat=33.6407,
            dest_lon=-84.4277,
        )
        rejected = apply_geographic_filter(bogus, *pdx)
        self.assertIsNotNone(rejected)
        assert rejected is not None
        self.assertEqual(rejected.origin, UNKNOWN_AIRPORT)
        self.assertEqual(rejected.destination, UNKNOWN_AIRPORT)

        pdx_dfw = RouteInfo(
            "AAL100",
            "PDX",
            "DFW",
            source="adsb.lol",
            origin_lat=45.5898,
            origin_lon=-122.5951,
            dest_lat=32.8998,
            dest_lon=-97.0403,
        )
        accepted = apply_geographic_filter(pdx_dfw, *pdx)
        self.assertIsNotNone(accepted)
        assert accepted is not None
        self.assertEqual(accepted.origin, "PDX")
        self.assertEqual(accepted.destination, "DFW")

        oak_pdx = RouteInfo(
            "SWA200",
            "OAK",
            "PDX",
            source="adsbdb",
            origin_lat=37.7213,
            origin_lon=-122.2208,
            dest_lat=45.5898,
            dest_lon=-122.5951,
        )
        accepted = apply_geographic_filter(oak_pdx, *pdx)
        self.assertIsNotNone(accepted)
        assert accepted is not None
        self.assertEqual(accepted.origin, "OAK")
        self.assertEqual(accepted.destination, "PDX")

        session = Mock()
        session.headers = {}
        session.post.return_value = FakeResponse(
            [
                {
                    "callsign": "N123XX",
                    "_airport_codes_iata": "HPN-ATL",
                    "_airports": [
                        {"iata": "HPN", "icao": "KHPN", "lat": 41.0670, "lon": -73.7076},
                        {"iata": "ATL", "icao": "KATL", "lat": 33.6407, "lon": -84.4277},
                    ],
                }
            ],
            content=b"[]",
        )
        session.get.return_value = FakeResponse({"response": "unknown callsign"}, status=404, content=b"{}")
        client = RouteLookupClient(session=session, cache=RouteCache(), adsbdb_pause_s=0)
        found = client.lookup_one({"callsign": "N123XX", "lat": pdx[0], "lng": pdx[1]})
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.origin, UNKNOWN_AIRPORT)
        self.assertEqual(found.destination, UNKNOWN_AIRPORT)


if __name__ == "__main__":
    unittest.main()
