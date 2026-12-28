/**
 * Parsers for OpenSky state vectors and ADS-B Exchange v2 aircraft objects.
 *
 * Micro Radar Web
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 */

import { ftToM, fpmToMps, ktToMps } from "./units.js";

export const ADSB_CATEGORY_MAP = {
  A0: 1,
  A1: 2,
  A2: 3,
  A3: 4,
  A4: 5,
  A5: 6,
  A6: 7,
  A7: 8,
  B0: 1,
  B1: 9,
  B2: 10,
  B3: 11,
  B4: 12,
  B6: 14,
  B7: 15,
  C0: 1,
  C1: 16,
  C2: 17,
  C3: 18,
};

function asOptionalFloat(value) {
  if (value == null || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

function asOptionalInt(value) {
  if (value == null || value === "") return null;
  const n = Number.parseInt(value, 10);
  return Number.isFinite(n) ? n : null;
}

function asStr(value) {
  if (value == null) return "";
  return String(value).trim();
}

export function displayCallsign(aircraft) {
  const text = asStr(aircraft.callsign);
  if (text) return text;
  if (aircraft.registration) return aircraft.registration;
  return (aircraft.icao24 || "??????").toUpperCase();
}

export function altitudeM(aircraft) {
  if (aircraft.baroAltitude != null) return aircraft.baroAltitude;
  return aircraft.geoAltitude;
}

export function hasPosition(aircraft) {
  return aircraft.latitude != null && aircraft.longitude != null;
}

export function parseOpenskyState(state) {
  if (!Array.isArray(state) || state.length < 11) return null;
  const icao24 = asStr(state[0]).toLowerCase();
  if (!icao24) return null;
  return {
    icao24,
    callsign: asStr(state[1]),
    originCountry: asStr(state[2]),
    timePosition: asOptionalInt(state[3]),
    lastContact: asOptionalInt(state[4]),
    longitude: asOptionalFloat(state[5]),
    latitude: asOptionalFloat(state[6]),
    baroAltitude: asOptionalFloat(state[7]),
    onGround: state[8] != null ? Boolean(state[8]) : false,
    velocity: asOptionalFloat(state[9]),
    trueTrack: asOptionalFloat(state[10]),
    verticalRate: asOptionalFloat(state[11]),
    geoAltitude: asOptionalFloat(state[13]),
    squawk: asStr(state[14]),
    spi: state[15] != null ? Boolean(state[15]) : false,
    positionSource: asOptionalInt(state[16]),
    category: asOptionalInt(state[17]),
    registration: "",
    aircraftType: "",
    origin: "",
    destination: "",
    originName: "",
    destinationName: "",
  };
}

export function parseOpenskyPayload(payload) {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) return [];
  const states = payload.states || [];
  if (!Array.isArray(states)) return [];
  const aircraft = [];
  for (const row of states) {
    const parsed = parseOpenskyState(row);
    if (parsed) aircraft.push(parsed);
  }
  return aircraft;
}

function adsbAltitudeM(value) {
  if (value == null || value === "") return [null, false];
  if (typeof value === "string" && value.trim().toLowerCase() === "ground") {
    return [0.0, true];
  }
  const feet = asOptionalFloat(value);
  if (feet == null) return [null, false];
  return [ftToM(feet), false];
}

export function parseAdsbAircraft(item) {
  if (!item || typeof item !== "object" || Array.isArray(item)) return null;
  const icao24 = asStr(item.hex).toLowerCase().replace(/^~+/, "");
  if (!icao24) return null;
  const [altM, groundFromAlt] = adsbAltitudeM(item.alt_baro);
  const geoFt = asOptionalFloat(item.alt_geom);
  const gs = asOptionalFloat(item.gs);
  const baroRate = item.baro_rate != null ? item.baro_rate : item.geom_rate;
  const rateFpm = asOptionalFloat(baroRate);
  const categoryRaw = asStr(item.category).toUpperCase();
  const category = ADSB_CATEGORY_MAP[categoryRaw] ?? null;
  const onGround = groundFromAlt || Boolean(item.ground);
  return {
    icao24,
    callsign: asStr(item.flight),
    originCountry: "",
    timePosition: null,
    lastContact: null,
    longitude: asOptionalFloat(item.lon),
    latitude: asOptionalFloat(item.lat),
    baroAltitude: altM,
    onGround,
    velocity: gs == null ? null : ktToMps(gs),
    trueTrack: asOptionalFloat(item.track != null ? item.track : item.true_heading),
    verticalRate: rateFpm == null ? null : fpmToMps(rateFpm),
    geoAltitude: geoFt == null ? null : ftToM(geoFt),
    squawk: asStr(item.squawk),
    spi: Boolean(item.spi),
    positionSource: null,
    category,
    registration: asStr(item.r),
    aircraftType: asStr(item.t),
    origin: asStr(item.orig || item.from),
    destination: asStr(item.dest || item.to),
    originName: "",
    destinationName: "",
  };
}

export function parseAdsbPayload(payload) {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) return [];
  let rows = payload.ac;
  if (rows == null) rows = payload.aircraft || [];
  if (!Array.isArray(rows)) return [];
  const aircraft = [];
  for (const item of rows) {
    const parsed = parseAdsbAircraft(item);
    if (parsed) aircraft.push(parsed);
  }
  return aircraft;
}
