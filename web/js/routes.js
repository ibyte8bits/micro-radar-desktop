/**
 * Callsign route lookup: adsb.lol routeset, adsbdb fallback, cache, plausibility.
 *
 * Micro Radar Web
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 */

import { routeIsPlausible } from "./geo.js";

export const UNKNOWN_AIRPORT = "---";
export const DEFAULT_TTL_MS = 30 * 60 * 1000;
export const DEFAULT_MISS_TTL_MS = 5 * 60 * 1000;

export function normalizeCallsign(callsign) {
  return String(callsign || "")
    .trim()
    .toUpperCase();
}

function cleanCode(value) {
  if (value == null) return "";
  return String(value).trim().toUpperCase();
}

export function normalizeAirportCode(code, iata = null) {
  const preferred = cleanCode(iata) || cleanCode(code);
  if (!preferred) return UNKNOWN_AIRPORT;
  if (["UNKNOWN", "NONE", "NULL", "---", "???", "N/A"].includes(preferred)) {
    return UNKNOWN_AIRPORT;
  }
  if (preferred.length === 3 && /^[A-Z0-9]+$/.test(preferred)) return preferred;
  if (preferred.length === 4 && preferred.startsWith("K") && /^[A-Z]+$/.test(preferred)) {
    return preferred.slice(1);
  }
  return UNKNOWN_AIRPORT;
}

function airportName(item) {
  if (!item || typeof item !== "object") return "";
  for (const key of ["name", "location", "municipality", "city"]) {
    const value = item[key];
    if (typeof value === "string" && value.trim()) return value.trim();
  }
  return "";
}

function asFloat(value) {
  if (value == null || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

function airportCoords(item) {
  if (!item || typeof item !== "object") return [null, null];
  const lat = asFloat(item.lat != null ? item.lat : item.latitude);
  const lon = asFloat(
    item.lon != null ? item.lon : item.lng != null ? item.lng : item.longitude
  );
  return [lat, lon];
}

export function missRoute(callsign, source = "none") {
  return {
    callsign: normalizeCallsign(callsign),
    origin: UNKNOWN_AIRPORT,
    destination: UNKNOWN_AIRPORT,
    originName: "",
    destinationName: "",
    source,
    originLat: null,
    originLon: null,
    destLat: null,
    destLon: null,
  };
}

export function routeResolved(route) {
  return Boolean(
    route && (route.origin !== UNKNOWN_AIRPORT || route.destination !== UNKNOWN_AIRPORT)
  );
}

export function routeHasCoords(route) {
  return (
    route &&
    route.originLat != null &&
    route.originLon != null &&
    route.destLat != null &&
    route.destLon != null
  );
}

export function parseAdsblolRouteItem(item) {
  if (!item || typeof item !== "object") return null;
  const callsign = normalizeCallsign(item.callsign || "");
  if (!callsign) return null;
  const airports = Array.isArray(item._airports) ? item._airports : [];
  let origin = UNKNOWN_AIRPORT;
  let destination = UNKNOWN_AIRPORT;
  let originName = "";
  let destinationName = "";
  let originLat = null;
  let originLon = null;
  let destLat = null;
  let destLon = null;
  if (airports.length) {
    const first = airports[0] && typeof airports[0] === "object" ? airports[0] : {};
    origin = normalizeAirportCode(first.icao, first.iata);
    originName = airportName(first);
    [originLat, originLon] = airportCoords(first);
    if (airports.length >= 2) {
      const last =
        airports[airports.length - 1] && typeof airports[airports.length - 1] === "object"
          ? airports[airports.length - 1]
          : {};
      destination = normalizeAirportCode(last.icao, last.iata);
      destinationName = airportName(last);
      [destLat, destLon] = airportCoords(last);
    }
  }
  const iataPair = String(item._airport_codes_iata || "")
    .trim()
    .toUpperCase();
  if (iataPair && iataPair !== "UNKNOWN" && iataPair.includes("-")) {
    const parts = iataPair.split("-").map((p) => p.trim()).filter(Boolean);
    if (parts.length && origin === UNKNOWN_AIRPORT) origin = normalizeAirportCode(parts[0]);
    if (parts.length >= 2 && destination === UNKNOWN_AIRPORT) {
      destination = normalizeAirportCode(parts[parts.length - 1]);
    }
  }
  if (origin === UNKNOWN_AIRPORT && destination === UNKNOWN_AIRPORT) {
    const icaoPair = String(item.airport_codes || "")
      .trim()
      .toUpperCase();
    if (icaoPair.includes("-")) {
      const parts = icaoPair.split("-").map((p) => p.trim()).filter(Boolean);
      if (parts.length) origin = normalizeAirportCode(parts[0]);
      if (parts.length >= 2) destination = normalizeAirportCode(parts[parts.length - 1]);
    }
  }
  return {
    callsign,
    origin,
    destination,
    originName,
    destinationName,
    source: "adsb.lol",
    originLat,
    originLon,
    destLat,
    destLon,
  };
}

export function parseAdsblolRouteset(payload) {
  let rows = [];
  if (Array.isArray(payload)) rows = payload;
  else if (payload && typeof payload === "object") {
    rows = payload.routes || payload.planes || payload.data || [];
    if (rows && typeof rows === "object" && !Array.isArray(rows)) rows = Object.values(rows);
  } else return {};
  if (!Array.isArray(rows)) return {};
  const parsed = {};
  for (const item of rows) {
    const route = parseAdsblolRouteItem(item);
    if (route) parsed[route.callsign] = route;
  }
  return parsed;
}

export function parseAdsbdbPayload(payload, callsign = "") {
  if (!payload || typeof payload !== "object") return null;
  const response = payload.response;
  if (!response || typeof response !== "object") return null;
  const route = response.flightroute;
  if (!route || typeof route !== "object") return null;
  const resolved = normalizeCallsign(route.callsign || route.callsign_icao || callsign);
  if (!resolved) return null;
  const originObj = route.origin && typeof route.origin === "object" ? route.origin : {};
  const destObj =
    route.destination && typeof route.destination === "object" ? route.destination : {};
  const [originLat, originLon] = airportCoords(originObj);
  const [destLat, destLon] = airportCoords(destObj);
  return {
    callsign: resolved,
    origin: normalizeAirportCode(originObj.icao_code, originObj.iata_code),
    destination: normalizeAirportCode(destObj.icao_code, destObj.iata_code),
    originName: airportName(originObj),
    destinationName: airportName(destObj),
    source: "adsbdb",
    originLat,
    originLon,
    destLat,
    destLon,
  };
}

export function routeMatchesAircraft(route, lat, lon) {
  if (!routeResolved(route)) return false;
  const acLat = asFloat(lat);
  const acLon = asFloat(lon);
  if (acLat == null || acLon == null || !routeHasCoords(route)) return false;
  return routeIsPlausible(
    acLat,
    acLon,
    route.originLat,
    route.originLon,
    route.destLat,
    route.destLon
  );
}

export function applyGeographicFilter(route, lat, lon) {
  if (!route || !routeResolved(route)) return route;
  if (routeMatchesAircraft(route, lat, lon)) return route;
  return missRoute(route.callsign, route.source || "filter");
}

export class RouteCache {
  constructor(ttlMs = DEFAULT_TTL_MS, missTtlMs = DEFAULT_MISS_TTL_MS, clock = () => Date.now()) {
    this.ttlMs = ttlMs;
    this.missTtlMs = missTtlMs;
    this.clock = clock;
    this.items = new Map();
  }

  get(callsign) {
    const key = normalizeCallsign(callsign);
    const item = this.items.get(key);
    if (!item) return null;
    const [route, expiresAt] = item;
    if (this.clock() >= expiresAt) {
      this.items.delete(key);
      return null;
    }
    return route;
  }

  put(route) {
    const key = normalizeCallsign(route.callsign);
    const ttl = routeResolved(route) ? this.ttlMs : this.missTtlMs;
    this.items.set(key, [route, this.clock() + ttl]);
  }

  needsLookup(callsign) {
    const key = normalizeCallsign(callsign);
    return Boolean(key) && this.get(key) == null;
  }
}
