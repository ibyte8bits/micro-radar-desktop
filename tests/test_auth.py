import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from micro_radar_desktop.auth import CredentialsError, TokenManager, load_credentials_file


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception("http error")

    def json(self):
        return self._payload


class AuthTests(unittest.TestCase):
    def test_load_official_credentials_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "credentials.json"
            path.write_text(
                json.dumps({"clientId": "demo-client", "clientSecret": "demo-secret"}),
                encoding="utf-8",
            )
            creds = load_credentials_file(str(path))
            self.assertEqual(creds["client_id"], "demo-client")
            self.assertEqual(creds["client_secret"], "demo-secret")

    def test_load_alias_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "credentials.json"
            path.write_text(
                json.dumps({"client_id": "alias-id", "client_secret": "alias-secret"}),
                encoding="utf-8",
            )
            creds = load_credentials_file(str(path))
            self.assertEqual(creds["client_id"], "alias-id")

    def test_missing_file(self):
        with self.assertRaises(CredentialsError):
            load_credentials_file("/tmp/does-not-exist-micro-radar-creds.json")

    def test_incomplete_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "credentials.json"
            path.write_text(json.dumps({"clientId": "only-id"}), encoding="utf-8")
            with self.assertRaises(CredentialsError):
                load_credentials_file(str(path))

    def test_token_refresh_and_cache(self):
        session = Mock()
        session.post.return_value = FakeResponse(
            {"access_token": "tok-1", "expires_in": 1800}
        )
        clock = {"now": 1000.0}

        manager = TokenManager(
            "id",
            "secret",
            session=session,
            clock=lambda: clock["now"],
        )
        self.assertEqual(manager.get_token(), "tok-1")
        self.assertEqual(manager.headers()["Authorization"], "Bearer tok-1")
        self.assertEqual(session.post.call_count, 1)

        clock["now"] = 1100.0
        self.assertEqual(manager.get_token(), "tok-1")
        self.assertEqual(session.post.call_count, 1)

        # Refresh margin is 30s, so expiry is at 1000+1800-30 = 2770.
        clock["now"] = 2771.0
        session.post.return_value = FakeResponse(
            {"access_token": "tok-2", "expires_in": 1800}
        )
        self.assertEqual(manager.get_token(), "tok-2")
        self.assertEqual(session.post.call_count, 2)

        posted = session.post.call_args.kwargs["data"]
        self.assertEqual(posted["grant_type"], "client_credentials")
        self.assertEqual(posted["client_id"], "id")
        self.assertEqual(posted["client_secret"], "secret")

    def test_unconfigured_manager_returns_no_token(self):
        manager = TokenManager()
        self.assertIsNone(manager.get_token())
        self.assertEqual(manager.headers(), {})

    def test_from_json_file(self):
        session = Mock()
        session.post.return_value = FakeResponse({"access_token": "abc", "expires_in": 60})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "credentials.json"
            path.write_text(
                json.dumps({"clientId": "file-id", "clientSecret": "file-secret"}),
                encoding="utf-8",
            )
            manager = TokenManager.from_json_file(str(path), session=session, clock=lambda: 0.0)
            self.assertTrue(manager.configured)
            self.assertEqual(manager.get_token(), "abc")


if __name__ == "__main__":
    unittest.main()
