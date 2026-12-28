/**
 * Offline simulated traffic around Portland, OR.
 *
 * Micro Radar Web
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 */

import { destinationPoint, initialBearingDeg, normalizeHeading } from "./geo.js";
import { ftToM, ktToMps, fpmToMps } from "./units.js";

const PDX = [45.5898, -122.5951];
const HIO = [45.5404, -122.9498];
const TTD = [45.5494, -122.4013];

const AIRPORT_NAMES = {
  PDX: "Portland International Airport",
  HIO: "Hillsboro Airport",
  TTD: "Portland Troutdale Airport",
  SEA: "Seattle-Tacoma International Airport",
  SFO: "San Francisco International Airport",
  LAX: "Los Angeles International Airport",
  YVR: "Vancouver International Airport",
  MEM: "Memphis International Airport",
  BOI: "Boise Airport",
  LAS: "Harry Reid International Airport",
  SLC: "Salt Lake City International Airport",
  YEG: "Edmonton International Airport",
  DEN: "Denver International Airport",
};

function lerp(a, b, t) {
  return a + (b - a) * t;
}

function routePosition(start, end, progress) {
  const t = Math.max(0.0, Math.min(1.0, progress));
  const lat = lerp(start[0], end[0], t);
  const lon = lerp(start[1], end[1], t);
  const track = initialBearingDeg(start[0], start[1], end[0], end[1]);
  return [lat, lon, track];
}

function ac(
  icao24,
  callsign,
  lat,
  lon,
  altFt,
  speedKt,
  track,
  vsFpm,
  squawk,
  country,
  acType,
  registration,
  origin,
  destination,
  category,
  onGround = false
) {
  const now = Math.floor(Date.now() / 1000);
  return {
    icao24,
    callsign,
    originCountry: country,
    timePosition: now,
    lastContact: now,
    longitude: lon,
    latitude: lat,
    baroAltitude: ftToM(altFt),
    onGround,
    velocity: ktToMps(speedKt),
    trueTrack: normalizeHeading(track),
    verticalRate: fpmToMps(vsFpm),
    geoAltitude: ftToM(altFt + 50),
    squawk,
    spi: false,
    positionSource: null,
    category,
    registration,
    aircraftType: acType,
    origin,
    destination,
    originName: AIRPORT_NAMES[origin] || "",
    destinationName: AIRPORT_NAMES[destination] || "",
  };
}

export class DemoFeed {
  constructor(homeLat = PDX[0], homeLon = PDX[1]) {
    this.homeLat = homeLat;
    this.homeLon = homeLon;
    this.t0 = Date.now() / 1000;
  }

  snapshot(now = Date.now() / 1000) {
    const t = now - this.t0;
    return [
      ...this.arrivalsDepartures(t),
      ...this.overflights(t),
      ...this.local(t),
    ];
  }

  arrivalsDepartures(t) {
    const flights = [];

    let cycle = 420.0;
    let p = (t % cycle) / cycle;
    let [lat, lon, track] = routePosition([45.22, -123.05], PDX, p);
    flights.push(
      ac("a1b214", "ASA214", lat, lon, lerp(12000, 1800, p), 240, track, p < 0.92 ? -900 : -200, "3341", "United States", "B738", "N214AK", "SFO", "PDX", 4)
    );

    p = ((t + 80.0) % 480.0) / 480.0;
    [lat, lon, track] = routePosition(PDX, [45.62, -123.25], p);
    flights.push(
      ac("a2c552", "UAL552", lat, lon, lerp(400, 18000, Math.min(1.0, p * 1.4)), 280, track, p < 0.55 ? 1800 : 400, "1200", "United States", "A320", "N552UA", "PDX", "SFO", 4)
    );

    p = ((t + 140.0) % 390.0) / 390.0;
    [lat, lon, track] = routePosition([45.5, -122.05], PDX, p);
    flights.push(
      ac("a3d408", "QXE2408", lat, lon, lerp(9000, 2200, p), 230, track, -700, "4512", "United States", "E75L", "N408QX", "BOI", "PDX", 3)
    );

    p = ((t + 30.0) % 510.0) / 510.0;
    [lat, lon, track] = routePosition(PDX, [45.18, -122.62], p);
    flights.push(
      ac("a4e331", "NKS331", lat, lon, lerp(600, 16000, Math.min(1.0, p * 1.3)), 270, track, p < 0.5 ? 1600 : 300, "2234", "United States", "A20N", "N331NK", "PDX", "LAS", 4)
    );
    return flights;
  }

  overflights(t) {
    const flights = [];
    let p = ((t + 10.0) % 600.0) / 600.0;
    let [lat, lon, track] = routePosition([45.72, -123.35], [45.7, -122.1], p);
    flights.push(ac("a5f889", "DAL889", lat, lon, 36000, 460, track, 0, "6612", "United States", "B739", "N889DN", "SEA", "SLC", 4));

    p = ((t + 200.0) % 640.0) / 640.0;
    [lat, lon, track] = routePosition([45.15, -122.8], [45.85, -122.78], p);
    flights.push(ac("c0a118", "ACA118", lat, lon, 34000, 445, track, 50, "7043", "Canada", "B38M", "C-FSEQ", "LAX", "YVR", 4));

    p = ((t + 90.0) % 560.0) / 560.0;
    [lat, lon, track] = routePosition([45.3, -122.2], [45.58, -123.2], p);
    flights.push(ac("a6b204", "FDX1204", lat, lon, 22000, 390, track, -100, "3456", "United States", "B763", "N120FE", "MEM", "PDX", 6));
    return flights;
  }

  local(t) {
    const flights = [];
    let angle = normalizeHeading(t * 8.0);
    let [lat, lon] = destinationPoint(HIO[0], HIO[1], angle, 4.2);
    flights.push(ac("a7c901", "N7391P", lat, lon, 2500, 105, normalizeHeading(angle + 90.0), 0, "1200", "United States", "P28A", "N7391P", "HIO", "HIO", 2));

    angle = normalizeHeading(40.0 + t * 3.5);
    [lat, lon] = destinationPoint(45.5152, -122.6784, angle, 2.4);
    flights.push(
      ac("a8dheli", "LIFEFLIGHT", lat, lon, 1200, 95, normalizeHeading(angle + 90.0), Math.sin(t / 18.0) * 200, "5100", "United States", "EC35", "N911LF", "", "", 8)
    );

    angle = normalizeHeading(200.0 - t * 6.0);
    [lat, lon] = destinationPoint(TTD[0], TTD[1], angle, 2.8);
    const alt = 1400 + 200 * Math.sin(t / 25.0);
    flights.push(ac("a9e172", "N172TT", lat, lon, alt, 90, normalizeHeading(angle - 90.0), 150 * Math.cos(t / 25.0), "1200", "United States", "C172", "N172TT", "TTD", "TTD", 2));

    flights.push(ac("aadgnd", "PDXOPS1", PDX[0] + 0.002, PDX[1] - 0.003, 0, 12, 280, 0, "", "United States", "GRND", "PDX1", "", "", 17, true));

    const p = ((t + 50.0) % 700.0) / 700.0;
    let track;
    [lat, lon, track] = routePosition([45.18, -122.25], [45.28, -122.4], p);
    flights.push(ac("abejza", "JZA401", lat, lon, 28000, 410, track, -200, "2671", "Canada", "CRJ9", "C-GJZA", "YEG", "PDX", 4));
    return flights;
  }
}
