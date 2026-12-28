/**
 * Device-local settings for the web radar. Secrets stay in localStorage.
 *
 * Micro Radar Web
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 */

import { AVIATION, METRIC, displayRangeToNm, normalizeUnits } from "./units.js";

export const STORAGE_KEY = "micro-radar-web-settings";
export const DEFAULT_HOME_LAT = 45.5898;
export const DEFAULT_HOME_LON = -122.5951;
export const DEFAULT_HOME_ALT_M = 9.0;
export const DEFAULT_RADIUS_NM = 20.0;
export const DEFAULT_INTERVAL_S = 10.0;
export const DEFAULT_SOURCE = "auto";

export const VALID_SOURCES = ["auto", "opensky", "adsb.lol", "airplanes.live", "demo"];
export const VALID_PROXY = ["auto", "always", "never"];

export const DEFAULTS = {
  lat: DEFAULT_HOME_LAT,
  lon: DEFAULT_HOME_LON,
  altM: DEFAULT_HOME_ALT_M,
  radiusNm: DEFAULT_RADIUS_NM,
  source: DEFAULT_SOURCE,
  units: AVIATION,
  interval: DEFAULT_INTERVAL_S,
  sweep: true,
  labels: true,
  trails: true,
  showGround: false,
  proxyMode: "auto",
  openskyClientId: "",
  openskyClientSecret: "",
  airplanesLiveApiKey: "",
};

function coerceBool(value, fallback) {
  if (typeof value === "boolean") return value;
  if (typeof value === "number") return Boolean(value);
  if (typeof value === "string") {
    return ["1", "true", "yes", "on"].includes(value.trim().toLowerCase());
  }
  return fallback;
}

function coerceFloat(value, fallback) {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
}

export function sanitizeConfig(raw) {
  const data = { ...DEFAULTS, ...(raw && typeof raw === "object" ? raw : {}) };
  data.lat = Math.min(90.0, Math.max(-90.0, coerceFloat(data.lat, DEFAULT_HOME_LAT)));
  data.lon = ((((coerceFloat(data.lon, DEFAULT_HOME_LON) + 180.0) % 360.0) + 360.0) % 360.0) - 180.0;
  data.altM = coerceFloat(data.altM, DEFAULT_HOME_ALT_M);
  data.radiusNm = Math.min(250.0, Math.max(1.0, coerceFloat(data.radiusNm, DEFAULT_RADIUS_NM)));
  const source = String(data.source || DEFAULT_SOURCE)
    .trim()
    .toLowerCase();
  data.source = VALID_SOURCES.includes(source) ? source : DEFAULT_SOURCE;
  data.units = normalizeUnits(String(data.units || AVIATION));
  data.interval = Math.min(300.0, Math.max(2.0, coerceFloat(data.interval, DEFAULT_INTERVAL_S)));
  data.sweep = coerceBool(data.sweep, true);
  data.labels = coerceBool(data.labels, true);
  data.trails = coerceBool(data.trails, true);
  data.showGround = coerceBool(data.showGround, false);
  const proxy = String(data.proxyMode || "auto")
    .trim()
    .toLowerCase();
  data.proxyMode = VALID_PROXY.includes(proxy) ? proxy : "auto";
  data.openskyClientId = String(data.openskyClientId || "").trim();
  data.openskyClientSecret = String(data.openskyClientSecret || "").trim();
  data.airplanesLiveApiKey = String(data.airplanesLiveApiKey || "").trim();
  return data;
}

export function loadConfig(storage = globalThis.localStorage) {
  if (!storage) return sanitizeConfig();
  try {
    const raw = storage.getItem(STORAGE_KEY);
    if (!raw) return sanitizeConfig();
    return sanitizeConfig(JSON.parse(raw));
  } catch {
    return sanitizeConfig();
  }
}

export function saveConfig(config, storage = globalThis.localStorage) {
  const clean = sanitizeConfig(config);
  if (storage) {
    storage.setItem(STORAGE_KEY, JSON.stringify(clean));
  }
  return clean;
}

export function radiusFromDisplay(value, units) {
  return displayRangeToNm(Number(value), units === METRIC ? METRIC : AVIATION);
}
