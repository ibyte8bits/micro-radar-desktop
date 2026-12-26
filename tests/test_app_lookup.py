import inspect
import os
import time
import unittest
from unittest.mock import Mock

from micro_radar_desktop.app import RadarApp
from micro_radar_desktop.config import sanitize_config
from micro_radar_desktop.models import Aircraft, FetchResult
from micro_radar_desktop.routes import RouteLookupClient


class FakeResponse:
    def __init__(self, payload=None, status=200, content=None):
        self._payload = payload
        self.status_code = status
        self.content = content if content is not None else b"{}"

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


@unittest.skipUnless(os.environ.get("DISPLAY"), "Tk lookup test needs DISPLAY")
class AppLookupTests(unittest.TestCase):
    def test_ingest_source_does_not_request_routes(self):
        source = inspect.getsource(RadarApp._ingest)
        self.assertNotIn("self.routes.request", source)
        self.assertNotIn("_request_routes", source)
        select_src = inspect.getsource(RadarApp._select_aircraft)
        self.assertIn("_request_selected_route", select_src)

    def test_lookup_runs_only_after_selection(self):
        session = Mock()
        session.headers = {}
        session.post.return_value = FakeResponse(
            [
                {
                    "callsign": "ASA670",
                    "_airport_codes_iata": "PDX-LAS",
                    "_airports": [
                        {
                            "iata": "PDX",
                            "icao": "KPDX",
                            "name": "Portland International Airport",
                            "lat": 45.5898,
                            "lon": -122.5951,
                        },
                        {
                            "iata": "LAS",
                            "icao": "KLAS",
                            "name": "Harry Reid International Airport",
                            "lat": 36.0840,
                            "lon": -115.1537,
                        },
                    ],
                }
            ],
            content=b"[]",
        )
        session.get.return_value = FakeResponse({"response": "unknown callsign"}, status=404)

        config = sanitize_config(
            {
                "demo": False,
                "source": "adsb.lol",
                "radius_nm": 50,
            }
        )
        config["_save"] = False
        app = RadarApp(config)
        try:
            app.tracker.pause()
            app.routes.client = RouteLookupClient(
                session=session,
                cache=app.routes.client.cache,
                adsbdb_pause_s=0,
            )
            aircraft = Aircraft(
                icao24="a1b2c3",
                callsign="ASA670",
                latitude=45.50,
                longitude=-122.70,
                baro_altitude=3000.0,
                velocity=120.0,
                true_track=180.0,
            )
            app._ingest(
                FetchResult(
                    aircraft=[aircraft],
                    source="adsb.lol",
                    fetched_at=time.time(),
                )
            )
            app.update()
            self.assertEqual(session.post.call_count, 0)
            self.assertEqual(session.get.call_count, 0)
            self.assertEqual(app.tracked["a1b2c3"].state.origin, "---")

            app._select_aircraft("a1b2c3")
            deadline = time.time() + 3.0
            while time.time() < deadline and session.post.call_count == 0:
                app.update()
                time.sleep(0.05)
            self.assertGreaterEqual(session.post.call_count, 1)

            deadline = time.time() + 3.0
            while time.time() < deadline:
                update = app.routes.poll_result()
                if update:
                    app._apply_routes(update)
                    app._refresh_table()
                    app._update_details()
                    break
                app.update()
                time.sleep(0.05)
            self.assertEqual(app.tracked["a1b2c3"].state.origin, "PDX")
            self.assertEqual(app.tracked["a1b2c3"].state.destination, "LAS")
            self.assertEqual(str(app.flightaware_btn["state"]), "normal")

            post_count = session.post.call_count
            app._select_aircraft("a1b2c3")
            app.update()
            time.sleep(0.2)
            app.update()
            self.assertEqual(session.post.call_count, post_count)
        finally:
            app._on_close()


if __name__ == "__main__":
    unittest.main()
