/**
 * Unit conversion helpers for aviation and metric displays.
 *
 * Micro Radar Web
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 */

export const AVIATION = "aviation";
export const METRIC = "metric";

export const M_TO_FT = 3.280839895;
export const MPS_TO_KT = 1.943844492;
export const MPS_TO_KMH = 3.6;
export const FPM_TO_MPS = 0.00508;
export const NM_TO_KM = 1.852;

export const RANGE_PRESETS_NM = [10.0, 20.0, 25.0, 50.0, 100.0, 150.0];
export const RANGE_PRESETS_KM = [20.0, 37.0, 50.0, 90.0, 185.0, 280.0];

export const ALTITUDE_COLORS = {
  ground: "#9aa0a6",
  low: "#ff7a45",
  midlow: "#ffd24a",
  mid: "#7dff6b",
  high: "#4ad2ff",
  veryhigh: "#d28cff",
  unknown: "#00e676",
};

export function normalizeUnits(value) {
  const text = String(value || AVIATION)
    .trim()
    .toLowerCase();
  if (text === "metric" || text === "si" || text === "km" || text === "m") {
    return METRIC;
  }
  return AVIATION;
}

export function mToFt(metres) {
  return metres * M_TO_FT;
}

export function ftToM(feet) {
  return feet / M_TO_FT;
}

export function mpsToKt(mps) {
  return mps * MPS_TO_KT;
}

export function ktToMps(knots) {
  return knots / MPS_TO_KT;
}

export function mpsToFpm(mps) {
  return mps / FPM_TO_MPS;
}

export function fpmToMps(fpm) {
  return fpm * FPM_TO_MPS;
}

export function nmToKm(nm) {
  return nm * NM_TO_KM;
}

export function kmToNm(km) {
  return km / NM_TO_KM;
}

export function formatAltitude(metres, units, onGround = false) {
  if (onGround) return "GND";
  if (metres == null || Number.isNaN(metres)) return "—";
  if (normalizeUnits(units) === METRIC) return `${metres.toFixed(0)} m`;
  return `${mToFt(metres).toFixed(0)} ft`;
}

export function formatSpeed(mps, units) {
  if (mps == null || Number.isNaN(mps)) return "—";
  if (normalizeUnits(units) === METRIC) return `${(mps * MPS_TO_KMH).toFixed(0)} km/h`;
  return `${mpsToKt(mps).toFixed(0)} kt`;
}

export function formatDistance(nm, units) {
  if (nm == null || Number.isNaN(nm)) return "—";
  if (normalizeUnits(units) === METRIC) return `${nmToKm(nm).toFixed(1)} km`;
  return `${nm.toFixed(1)} NM`;
}

export function formatVerticalRate(mps, units) {
  if (mps == null || Number.isNaN(mps)) return "—";
  if (normalizeUnits(units) === METRIC) return `${mps >= 0 ? "+" : ""}${mps.toFixed(1)} m/s`;
  const fpm = mpsToFpm(mps);
  return `${fpm >= 0 ? "+" : ""}${fpm.toFixed(0)} fpm`;
}

export function formatRange(radiusNm, units) {
  if (normalizeUnits(units) === METRIC) return `${nmToKm(radiusNm).toFixed(0)} km`;
  return `${radiusNm.toFixed(0)} NM`;
}

export function rangePresets(units) {
  return normalizeUnits(units) === METRIC ? RANGE_PRESETS_KM : RANGE_PRESETS_NM;
}

export function displayRangeToNm(value, units) {
  return normalizeUnits(units) === METRIC ? kmToNm(value) : value;
}

export function nmToDisplayRange(radiusNm, units) {
  return normalizeUnits(units) === METRIC ? nmToKm(radiusNm) : radiusNm;
}

export function altitudeBand(metres, onGround = false) {
  if (onGround) return "ground";
  if (metres == null || Number.isNaN(metres)) return "unknown";
  const feet = mToFt(metres);
  if (feet < 2000) return "low";
  if (feet < 10000) return "midlow";
  if (feet < 20000) return "mid";
  if (feet < 30000) return "high";
  return "veryhigh";
}

export function altitudeColor(metres, onGround = false) {
  return ALTITUDE_COLORS[altitudeBand(metres, onGround)];
}

export function verticalTrend(mps) {
  if (mps == null || Number.isNaN(mps)) return "·";
  if (mps > 1.0) return "↑";
  if (mps < -1.0) return "↓";
  return "→";
}
