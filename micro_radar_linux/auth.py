"""OpenSky OAuth2 client-credentials token handling.

Matches the micro-radar-CYD OpenSkyAuthTokenHandler / TokenManager flow:
POST client_id + client_secret to the OpenSky token endpoint, cache the
bearer token, and refresh shortly before expiry. Secrets are never logged.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

import requests

TOKEN_URL = (
    "https://auth.opensky-network.org/auth/realms/opensky-network/"
    "protocol/openid-connect/token"
)
TOKEN_REFRESH_MARGIN_S = 30.0
DEFAULT_EXPIRES_IN_S = 1800.0

CLIENT_ID_KEYS = (
    "clientId",
    "client_id",
    "opensky-id",
    "opensky_id",
    "opensky_client_id",
    "id",
)
CLIENT_SECRET_KEYS = (
    "clientSecret",
    "client_secret",
    "opensky-secret",
    "opensky_secret",
    "opensky_client_secret",
    "secret",
    "apiKey",
    "api_key",
)


class CredentialsError(ValueError):
    """Raised when a credentials file cannot be parsed."""


def _first_present(data: Mapping[str, Any], keys: tuple) -> str:
    for key in keys:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def load_credentials_file(path: str) -> Dict[str, str]:
    """Load OpenSky client credentials from JSON.

    Accepts the official OpenSky download format::

        {"clientId": "...", "clientSecret": "..."}

    as well as a few common aliases. The returned dict never includes extra
    fields, and callers must not log the secret.
    """
    file_path = Path(path).expanduser()
    if not file_path.is_file():
        raise CredentialsError(f"Credentials file not found: {file_path}")
    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CredentialsError(f"Could not read credentials file: {file_path}") from exc
    if not isinstance(raw, dict):
        raise CredentialsError("Credentials file must contain a JSON object")
    client_id = _first_present(raw, CLIENT_ID_KEYS)
    client_secret = _first_present(raw, CLIENT_SECRET_KEYS)
    if not client_id or not client_secret:
        raise CredentialsError(
            "Credentials file must include clientId and clientSecret"
        )
    return {"client_id": client_id, "client_secret": client_secret}


class TokenManager:
    """Caches and refreshes an OpenSky OAuth2 access token."""

    def __init__(
        self,
        client_id: str = "",
        client_secret: str = "",
        session: Optional[requests.Session] = None,
        clock: Optional[Callable[[], float]] = None,
        token_url: str = TOKEN_URL,
        timeout: float = 15.0,
    ) -> None:
        self._client_id = client_id or ""
        self._client_secret = client_secret or ""
        self._session = session or requests.Session()
        self._clock = clock or time.time
        self._token_url = token_url
        self._timeout = timeout
        self._token: Optional[str] = None
        self._expires_at: Optional[float] = None

    @classmethod
    def from_json_file(cls, path: str, **kwargs: Any) -> "TokenManager":
        creds = load_credentials_file(path)
        return cls(creds["client_id"], creds["client_secret"], **kwargs)

    @property
    def configured(self) -> bool:
        return bool(self._client_id and self._client_secret)

    def clear(self) -> None:
        self._token = None
        self._expires_at = None

    def get_token(self) -> Optional[str]:
        if not self.configured:
            return None
        now = self._clock()
        if self._token and self._expires_at is not None and now < self._expires_at:
            return self._token
        return self._refresh()

    def headers(self) -> Dict[str, str]:
        token = self.get_token()
        if not token:
            return {}
        return {"Authorization": f"Bearer {token}"}

    def _refresh(self) -> str:
        try:
            response = self._session.post(
                self._token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                },
                timeout=self._timeout,
            )
            response.raise_for_status()
            payload = response.json()
        except requests.RequestException as exc:
            self.clear()
            raise RuntimeError("OpenSky token request failed") from exc
        except ValueError as exc:
            self.clear()
            raise RuntimeError("OpenSky token response was not JSON") from exc

        token = payload.get("access_token") if isinstance(payload, dict) else None
        if not isinstance(token, str) or not token:
            self.clear()
            raise RuntimeError("OpenSky token response missing access_token")

        expires_in = DEFAULT_EXPIRES_IN_S
        if isinstance(payload, dict) and payload.get("expires_in") is not None:
            try:
                expires_in = float(payload["expires_in"])
            except (TypeError, ValueError):
                expires_in = DEFAULT_EXPIRES_IN_S
        self._token = token
        self._expires_at = self._clock() + max(5.0, expires_in - TOKEN_REFRESH_MARGIN_S)
        return token
