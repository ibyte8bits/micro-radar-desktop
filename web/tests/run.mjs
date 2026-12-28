/**
 * Node tests for parsing, units, geometry, routes, and config.
 *
 * Micro Radar Web
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 */

import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { sanitizeConfig, DEFAULT_RADIUS_NM, DEFAULT_HOME_LAT } from "../js/config.js";
import {
  bboxForRadius,
  destinationPoint,
  haversineNm,
  initialBearingDeg,
  projectToRadar,
  routeIsPlausible,
} from "../js/geo.js";
import { parseAdsbAircraft, parseAdsbPayload, parseOpenskyPayload, parseOpenskyState } from "../js/parse.js";
import {
  applyGeographicFilter,
  normalizeAirportCode,
  parseAdsbdbPayload,
  parseAdsblolRouteset,
} from "../js/routes.js";
import {
  altitudeBand,
  formatAltitude,
  formatDistance,
  formatSpeed,
  ftToM,
  ktToMps,
  mToFt,
  mpsToKt,
  verticalTrend,
} from "../js/units.js";

const OPENSKY_ROW = [
  "a1b2c3",
  "ASA214  ",
  "United States",
  1710000000,
  1710000002,
  -122.7,
  45.5,
  3048.0,
  false,
  128.6,
  42.0,
  -4.5,
  null,
  3100.0,
  "3341",
  false,
  0,
  4,
];

describe("parse", () => {
  it("parses an OpenSky state vector", () => {
    const ac = parseOpenskyState(OPENSKY_ROW);
    assert.equal(ac.icao24, "a1b2c3");
    assert.equal(ac.callsign, "ASA214");
    assert.equal(ac.latitude, 45.5);
    assert.equal(ac.category, 4);
  });

  it("parses ADS-B aircraft and ground altitude", () => {
    const ac = parseAdsbAircraft({
      hex: "a7e2af",
      flight: "EJA607  ",
      r: "N607QS",
      t: "C68A",
      alt_baro: 7425,
      gs: 289.7,
      track: 329.27,
      baro_rate: -1088,
      category: "A7",
      lat: 45.37,
      lon: -122.71,
    });
    assert.equal(ac.icao24, "a7e2af");
    assert.equal(ac.callsign, "EJA607");
    assert.equal(ac.category, 8);
    assert.ok(Math.abs(ac.baroAltitude - ftToM(7425)) < 1e-6);
    assert.ok(Math.abs(ac.velocity - ktToMps(289.7)) < 1e-6);

    const ground = parseAdsbAircraft({
      hex: "~abc123",
      flight: "TAXI1",
      alt_baro: "ground",
      lat: 45.5,
      lon: -122.6,
    });
    assert.equal(ground.icao24, "abc123");
    assert.equal(ground.onGround, true);
  });

  it("parses payloads and skips junk rows", () => {
    assert.equal(parseOpenskyPayload({ states: [OPENSKY_ROW, null, ["short"]] }).length, 1);
    assert.equal(parseAdsbPayload({ ac: [{ hex: "abc123", lat: 1, lon: 2 }, { flight: "NOHEX" }] }).length, 1);
  });
});

describe("units", () => {
  it("converts and formats", () => {
    assert.ok(Math.abs(mToFt(1000) - 3280.84) < 0.1);
    assert.ok(Math.abs(mpsToKt(100) - 194.384) < 0.01);
    assert.equal(formatAltitude(0, "aviation", true), "GND");
    assert.ok(formatAltitude(3048, "aviation").endsWith("ft"));
    assert.ok(formatSpeed(100, "metric").endsWith("km/h"));
    assert.ok(formatDistance(10, "aviation").endsWith("NM"));
    assert.equal(altitudeBand(100), "low");
    assert.equal(verticalTrend(3), "↑");
  });
});

describe("geo", () => {
  it("measures PDX to Hillsboro", () => {
    const dist = haversineNm(45.5898, -122.5951, 45.5404, -122.9498);
    assert.ok(dist > 13 && dist < 17);
  });

  it("round-trips destination and bearing", () => {
    const north = destinationPoint(45, -122, 0, 10);
    const east = destinationPoint(45, -122, 90, 10);
    assert.ok(Math.abs(initialBearingDeg(45, -122, north[0], north[1]) - 0) < 0.5);
    assert.ok(Math.abs(initialBearingDeg(45, -122, east[0], east[1]) - 90) < 0.5);
  });

  it("projects home to the radar center", () => {
    const p = projectToRadar(45.5898, -122.5951, 45.5898, -122.5951, 20, 100, 100, 80);
    assert.ok(Math.abs(p.x - 100) < 1e-6);
    assert.ok(Math.abs(p.y - 100) < 1e-6);
  });

  it("builds a bounding box and checks route plausibility", () => {
    const [lamin, lomin, lamax, lomax] = bboxForRadius(45.5898, -122.5951, 20);
    assert.ok(lamin < 45.5898 && lamax > 45.5898);
    assert.ok(lomin < -122.5951 && lomax > -122.5951);
    assert.equal(routeIsPlausible(45.5, -122.6, 45.5898, -122.5951, 37.6213, -122.379), true);
    assert.equal(routeIsPlausible(0, 0, 45.5898, -122.5951, 37.6213, -122.379), false);
  });
});

describe("routes", () => {
  it("normalizes airport codes", () => {
    assert.equal(normalizeAirportCode("KPDX"), "PDX");
    assert.equal(normalizeAirportCode("KSAN", "SAN"), "SAN");
    assert.equal(normalizeAirportCode("UNKNOWN"), "---");
  });

  it("parses routeset and adsbdb payloads", () => {
    const routes = parseAdsblolRouteset([
      {
        callsign: "SWA2371",
        _airport_codes_iata: "SAN-PDX",
        _airports: [
          { iata: "SAN", icao: "KSAN", lat: 32.7336, lon: -117.1897 },
          { iata: "PDX", icao: "KPDX", lat: 45.5898, lon: -122.5951 },
        ],
      },
    ]);
    assert.equal(routes.SWA2371.origin, "SAN");
    assert.equal(routes.SWA2371.destination, "PDX");

    const adsbdb = parseAdsbdbPayload({
      response: {
        flightroute: {
          callsign: "ASA670",
          origin: { iata_code: "PDX", icao_code: "KPDX", latitude: 45.5898, longitude: -122.5951 },
          destination: { iata_code: "LAS", icao_code: "KLAS", latitude: 36.084, longitude: -115.1537 },
        },
      },
    });
    assert.equal(adsbdb.origin, "PDX");
    assert.equal(adsbdb.destination, "LAS");
  });

  it("rejects geographically implausible free-source routes", () => {
    const route = {
      callsign: "TEST1",
      origin: "PDX",
      destination: "LAS",
      originLat: 45.5898,
      originLon: -122.5951,
      destLat: 36.084,
      destLon: -115.1537,
    };
    const kept = applyGeographicFilter(route, 42.0, -120.0);
    assert.equal(kept.origin, "PDX");
    const dropped = applyGeographicFilter(route, 10.0, 10.0);
    assert.equal(dropped.origin, "---");
  });
});

describe("config", () => {
  it("defaults to PDX and 20 NM", () => {
    const cfg = sanitizeConfig();
    assert.equal(cfg.lat, DEFAULT_HOME_LAT);
    assert.equal(cfg.radiusNm, DEFAULT_RADIUS_NM);
    assert.equal(cfg.showGround, false);
    assert.equal(cfg.interval, 10);
  });
});
