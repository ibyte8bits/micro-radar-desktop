/**
 * Flight data sources with auto fallback, CORS proxy, and rate-limit backoff.
 *
 * Micro Radar Web
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 */

import { bboxForRadius, haversineNm } from "./geo.js";
import { parseAdsbPayload, parseOpenskyPayload, hasPosition } from "./parse.js";
import {
  applyGeographicFilter,
  missRoute,
  normalizeCallsign,
  parseAdsbdbPayload,
  parseAdsblolRouteset,
  RouteCache,
} from "./routes.js";
import { DemoFeed } from "./demo.js";

const USER_AGENT_NOTE = "micro-radar-web";
const TOKEN_REFRESH_MARGIN_S = 30;
const DEFAULT_EXPIRES_IN_S = 1800;

function proxyUrl(op, params = {}) {
  const url = new URL("./proxy.php", window.location.href);
  url.searchParams.set("op", op);
  for (const [key, value] of Object.entries(params)) {
    if (value != null && value !== "") url.searchParams.set(key, String(value));
  }
  return url.toString();
}

function parseRetryAfter(headers) {
  const raw =
    headers.get("X-Rate-Limit-Retry-After-Seconds") || headers.get("Retry-After");
  if (!raw) return null;
  const n = Number(raw);
  return Number.isFinite(n) ? n : null;
}

async function readJson(response) {
  const text = await response.text();
  if (!text.trim()) return null;
  return JSON.parse(text);
}

const FETCH_TIMEOUT_MS = 7000;

async function fetchWithTimeout(url, init = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
  try {
    return await fetch(url, { ...init, signal: controller.signal, cache: "no-store" });
  } finally {
    clearTimeout(timer);
  }
}

export class FlightDataClient {
  constructor() {
    this.demo = new DemoFeed();
    this.openskyBackoffUntil = 0;
    this.token = null;
    this.tokenExpiresAt = 0;
    this.proxyAvailable = null;
    this.routeCache = new RouteCache();
  }

  configureHome(lat, lon) {
    this.demo = new DemoFeed(lat, lon);
  }

  clearToken() {
    this.token = null;
    this.tokenExpiresAt = 0;
  }

  filterRadius(aircraft, lat, lon, radiusNm) {
    const limit = radiusNm * 1.02;
    return aircraft.filter((item) => {
      if (!hasPosition(item)) return false;
      return haversineNm(lat, lon, item.latitude, item.longitude) <= limit;
    });
  }

  async detectProxy() {
    if (this.proxyAvailable != null) return this.proxyAvailable;
    try {
      const response = await fetchWithTimeout(proxyUrl("ping"));
      this.proxyAvailable = response.ok;
    } catch {
      this.proxyAvailable = false;
    }
    return this.proxyAvailable;
  }

  async request(direct, proxied, settings, init = {}) {
    const mode = settings.proxyMode || "auto";
    const headers = { Accept: "application/json", ...(init.headers || {}) };
    const attempt = async (url) => fetchWithTimeout(url, { ...init, headers });

    if (mode === "always") {
      return attempt(proxied);
    }
    if (mode === "never") {
      return attempt(direct);
    }

    try {
      const response = await attempt(direct);
      return response;
    } catch (err) {
      const available = await this.detectProxy();
      if (!available) throw err;
      return attempt(proxied);
    }
  }

  async fetchAircraft(settings) {
    const lat = settings.lat;
    const lon = settings.lon;
    const radiusNm = settings.radiusNm;
    const source = (settings.source || "auto").trim().toLowerCase();
    const now = Date.now() / 1000;

    if (source === "demo") {
      const aircraft = this.filterRadius(this.demo.snapshot(now), lat, lon, radiusNm);
      return {
        aircraft,
        source: "demo",
        fetchedAt: now,
        notice: "Demo traffic around home",
        error: "",
        rateLimited: false,
        retryAfterS: null,
      };
    }

    if (source === "opensky") {
      const result = await this.fetchOpensky(settings);
      if (result.error && !result.aircraft.length) {
        const fallback = await this.fetchAdsbChain(settings);
        if (fallback.aircraft.length || !fallback.error) {
          fallback.notice = `${result.notice || result.error} · fell back to ${fallback.source}`;
          fallback.rateLimited = result.rateLimited;
          return fallback;
        }
      }
      return result;
    }

    if (source === "adsb.lol") return this.fetchAdsbLol(settings);
    if (source === "airplanes.live") return this.fetchAirplanesLive(settings);

    const hasCreds = Boolean(settings.openskyClientId && settings.openskyClientSecret);
    if (!hasCreds) {
      const fallback = await this.fetchAdsbChain(settings);
      if (fallback.aircraft.length || !fallback.error) {
        fallback.notice = fallback.notice || "Using free ADS-B feed";
        return fallback;
      }
      const result = await this.fetchOpensky(settings);
      if (result.aircraft.length && !result.rateLimited) return result;
      fallback.notice = result.notice || result.error || fallback.notice;
      fallback.rateLimited = result.rateLimited;
      return fallback;
    }

    if (hasCreds && Date.now() / 1000 >= this.openskyBackoffUntil) {
      const result = await this.fetchOpensky(settings);
      if (result.aircraft.length || (!result.error && !result.rateLimited)) return result;
      const fallback = await this.fetchAdsbChain(settings);
      fallback.notice = `${result.notice || result.error || "OpenSky unavailable"} · using ${fallback.source}`;
      fallback.rateLimited = result.rateLimited;
      return fallback;
    }

    const fallback = await this.fetchAdsbChain(settings);
    fallback.notice = `OpenSky cooling down · using ${fallback.source}`;
    fallback.rateLimited = true;
    return fallback;
  }

  async fetchAdsbChain(settings) {
    const primary = await this.fetchAdsbLol(settings);
    if (primary.aircraft.length || !primary.error) return primary;
    const secondary = await this.fetchAirplanesLive(settings);
    if (secondary.aircraft.length || !secondary.error) {
      secondary.notice = `${primary.error} · using airplanes.live`.replace(/^ · /, "");
      return secondary;
    }
    primary.error = `${primary.error}; ${secondary.error}`;
    return primary;
  }

  async fetchAdsbLol(settings) {
    const radius = Math.max(1.0, Math.min(250.0, settings.radiusNm));
    const direct = `https://api.adsb.lol/v2/lat/${settings.lat.toFixed(4)}/lon/${settings.lon.toFixed(4)}/dist/${radius.toFixed(0)}`;
    const proxied = proxyUrl("adsblol", {
      lat: settings.lat.toFixed(4),
      lon: settings.lon.toFixed(4),
      radius: radius.toFixed(0),
    });
    return this.fetchAdsb(direct, proxied, "adsb.lol", settings);
  }

  async fetchAirplanesLive(settings) {
    const radius = Math.max(1.0, Math.min(250.0, settings.radiusNm));
    const direct = `https://api.airplanes.live/v2/point/${settings.lat.toFixed(4)}/${settings.lon.toFixed(4)}/${radius.toFixed(0)}`;
    const proxied = proxyUrl("airplanes", {
      lat: settings.lat.toFixed(4),
      lon: settings.lon.toFixed(4),
      radius: radius.toFixed(0),
    });
    const headers = {};
    if (settings.airplanesLiveApiKey) headers["X-API-Key"] = settings.airplanesLiveApiKey;
    return this.fetchAdsb(direct, proxied, "airplanes.live", settings, headers);
  }

  async fetchAdsb(direct, proxied, source, settings, extraHeaders = {}) {
    const now = Date.now() / 1000;
    try {
      const response = await this.request(direct, proxied, settings, { headers: extraHeaders });
      const retryAfter = parseRetryAfter(response.headers);
      if (response.status === 429) {
        const wait = retryAfter || 15.0;
        return {
          aircraft: [],
          source,
          fetchedAt: now,
          error: `${source} rate limited`,
          notice: `${source} rate limited, retry in ${Math.floor(wait)}s`,
          rateLimited: true,
          retryAfterS: wait,
        };
      }
      if (response.status >= 400) {
        let detail = "";
        try {
          const payload = await readJson(response);
          if (payload && payload.message) detail = `: ${payload.message}`;
        } catch {
          detail = "";
        }
        return {
          aircraft: [],
          source,
          fetchedAt: now,
          error: `${source} HTTP ${response.status}${detail}`,
          notice: "",
          rateLimited: false,
          retryAfterS: null,
        };
      }
      const payload = await readJson(response);
      const aircraft = this.filterRadius(parseAdsbPayload(payload), settings.lat, settings.lon, settings.radiusNm);
      return {
        aircraft,
        source,
        fetchedAt: Date.now() / 1000,
        error: "",
        notice: "",
        rateLimited: false,
        retryAfterS: null,
      };
    } catch (err) {
      return {
        aircraft: [],
        source,
        fetchedAt: now,
        error: `${source} request failed: ${err && err.name ? err.name : "Error"}`,
        notice: settings.proxyMode === "never" ? "Direct browser fetch blocked; enable the PHP proxy" : "",
        rateLimited: false,
        retryAfterS: null,
      };
    }
  }

  async openskyHeaders(settings) {
    if (!settings.openskyClientId || !settings.openskyClientSecret) return {};
    const now = Date.now() / 1000;
    if (this.token && now < this.tokenExpiresAt) {
      return { Authorization: `Bearer ${this.token}` };
    }
    const token = await this.refreshToken(settings);
    return token ? { Authorization: `Bearer ${token}` } : {};
  }

  async refreshToken(settings) {
    const form = new URLSearchParams({
      grant_type: "client_credentials",
      client_id: settings.openskyClientId,
      client_secret: settings.openskyClientSecret,
    });
    const jsonBody = JSON.stringify({
      client_id: settings.openskyClientId,
      client_secret: settings.openskyClientSecret,
    });
    const direct = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token";
    const proxied = proxyUrl("opensky_token");
    try {
      let response;
      if ((settings.proxyMode || "auto") === "always") {
        response = await fetchWithTimeout(proxied, {
          method: "POST",
          headers: { Accept: "application/json", "Content-Type": "application/json" },
          body: jsonBody,
        });
      } else if ((settings.proxyMode || "auto") === "never") {
        response = await fetchWithTimeout(direct, {
          method: "POST",
          headers: {
            Accept: "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
          },
          body: form,
        });
      } else {
        try {
          response = await fetchWithTimeout(direct, {
            method: "POST",
            headers: {
              Accept: "application/json",
              "Content-Type": "application/x-www-form-urlencoded",
            },
            body: form,
          });
        } catch (err) {
          const available = await this.detectProxy();
          if (!available) throw err;
          response = await fetchWithTimeout(proxied, {
            method: "POST",
            headers: { Accept: "application/json", "Content-Type": "application/json" },
            body: jsonBody,
          });
        }
      }
      if (!response.ok) {
        this.clearToken();
        throw new Error("OpenSky token request failed");
      }
      const payload = await readJson(response);
      const token = payload && payload.access_token;
      if (!token) {
        this.clearToken();
        throw new Error("OpenSky token response missing access_token");
      }
      let expiresIn = DEFAULT_EXPIRES_IN_S;
      if (payload.expires_in != null) {
        const n = Number(payload.expires_in);
        if (Number.isFinite(n)) expiresIn = n;
      }
      this.token = token;
      this.tokenExpiresAt = Date.now() / 1000 + Math.max(5.0, expiresIn - TOKEN_REFRESH_MARGIN_S);
      return token;
    } catch (err) {
      this.clearToken();
      throw err;
    }
  }

  async fetchOpensky(settings) {
    const now = Date.now() / 1000;
    const [lamin, lomin, lamax, lomax] = bboxForRadius(settings.lat, settings.lon, settings.radiusNm);
    const params = {
      lamin: lamin.toFixed(4),
      lomin: lomin.toFixed(4),
      lamax: lamax.toFixed(4),
      lomax: lomax.toFixed(4),
      extended: "1",
    };
    const directUrl = new URL("https://opensky-network.org/api/states/all");
    for (const [k, v] of Object.entries(params)) directUrl.searchParams.set(k, v);
    const proxied = proxyUrl("opensky", params);
    let headers = {};
    try {
      headers = await this.openskyHeaders(settings);
      let response = await this.request(directUrl.toString(), proxied, settings, { headers });
      if (response.status === 401 && settings.openskyClientId) {
        this.clearToken();
        headers = await this.openskyHeaders(settings);
        response = await this.request(directUrl.toString(), proxied, settings, { headers });
      }
      const retryAfter = parseRetryAfter(response.headers);
      const remaining = response.headers.get("X-Rate-Limit-Remaining");
      if (response.status === 429) {
        const wait = retryAfter || 60.0;
        this.openskyBackoffUntil = Date.now() / 1000 + wait;
        return {
          aircraft: [],
          source: "opensky",
          fetchedAt: now,
          error: "OpenSky rate limited",
          notice: `OpenSky rate limited, retry in ${Math.floor(wait)}s`,
          rateLimited: true,
          retryAfterS: wait,
        };
      }
      if (response.status >= 400) {
        return {
          aircraft: [],
          source: "opensky",
          fetchedAt: now,
          error: `OpenSky HTTP ${response.status}`,
          notice: "",
          rateLimited: false,
          retryAfterS: null,
        };
      }
      const payload = await readJson(response);
      const aircraft = this.filterRadius(
        parseOpenskyPayload(payload),
        settings.lat,
        settings.lon,
        settings.radiusNm
      );
      return {
        aircraft,
        source: "opensky",
        fetchedAt: Date.now() / 1000,
        error: "",
        notice: remaining != null ? `OpenSky credits left: ${remaining}` : "",
        rateLimited: false,
        retryAfterS: null,
      };
    } catch (err) {
      this.openskyBackoffUntil = Date.now() / 1000 + 60;
      return {
        aircraft: [],
        source: "opensky",
        fetchedAt: now,
        error: `OpenSky request failed: ${err && err.name ? err.name : "Error"}`,
        notice: "",
        rateLimited: false,
        retryAfterS: null,
      };
    }
  }

  async lookupRoute(plane, settings) {
    const callsign = normalizeCallsign(plane.callsign);
    if (!callsign) return missRoute("", "none");
    const cached = this.routeCache.get(callsign);
    if (cached) return cached;

    let resolved = await this.lookupAdsblol(plane, settings);
    let route = applyGeographicFilter(resolved, plane.lat, plane.lng);
    if (!route || (route.origin === "---" && route.destination === "---")) {
      const adsbdb = await this.lookupAdsbdb(callsign, settings);
      route = applyGeographicFilter(adsbdb, plane.lat, plane.lng);
    }
    if (!route || (route.origin === "---" && route.destination === "---")) {
      route = missRoute(callsign, "none");
    }
    this.routeCache.put(route);
    return route;
  }

  async lookupAdsblol(plane, settings) {
    const payload = {
      planes: [
        {
          callsign: normalizeCallsign(plane.callsign),
          lat: plane.lat != null ? plane.lat : 0.0,
          lng: plane.lng != null ? plane.lng : 0.0,
        },
      ],
    };
    try {
      const response = await this.request(
        "https://api.adsb.lol/api/0/routeset",
        proxyUrl("routeset"),
        settings,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      );
      if (response.status >= 400) return null;
      const data = await readJson(response);
      const parsed = parseAdsblolRouteset(data);
      return parsed[normalizeCallsign(plane.callsign)] || null;
    } catch {
      return null;
    }
  }

  async lookupAdsbdb(callsign, settings) {
    const encoded = encodeURIComponent(callsign);
    try {
      const response = await this.request(
        `https://api.adsbdb.com/v0/callsign/${encoded}`,
        proxyUrl("adsbdb", { callsign }),
        settings
      );
      if (response.status === 404) return missRoute(callsign, "adsbdb");
      if (response.status >= 400) return null;
      const payload = await readJson(response);
      return parseAdsbdbPayload(payload, callsign);
    } catch {
      return null;
    }
  }
}

export { USER_AGENT_NOTE };
