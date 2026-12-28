/**
 * Geographic helpers: distance, bearing, projection, and bounding boxes.
 *
 * Micro Radar Web
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 */

export const EARTH_RADIUS_KM = 6371.0088;
export const EARTH_RADIUS_NM = EARTH_RADIUS_KM / 1.852;
export const NM_PER_DEG_LAT = 60.0;

function toRad(degrees) {
  return (degrees * Math.PI) / 180.0;
}

export function normalizeHeading(degrees) {
  let wrapped = degrees % 360.0;
  if (wrapped < 0) wrapped += 360.0;
  return wrapped;
}

export function haversineNm(lat1, lon1, lat2, lon2) {
  const phi1 = toRad(lat1);
  const phi2 = toRad(lat2);
  const dPhi = toRad(lat2 - lat1);
  const dLambda = toRad(lon2 - lon1);
  const a =
    Math.sin(dPhi / 2.0) ** 2 +
    Math.cos(phi1) * Math.cos(phi2) * Math.sin(dLambda / 2.0) ** 2;
  const c = 2.0 * Math.atan2(Math.sqrt(a), Math.sqrt(Math.max(0.0, 1.0 - a)));
  return EARTH_RADIUS_NM * c;
}

export function haversineKm(lat1, lon1, lat2, lon2) {
  return haversineNm(lat1, lon1, lat2, lon2) * 1.852;
}

export function routeCorridorLimitNm(originDestNm) {
  return Math.max(originDestNm * 1.35 + 150.0, 300.0);
}

export function routeIsPlausible(
  aircraftLat,
  aircraftLon,
  originLat,
  originLon,
  destLat,
  destLon
) {
  const originDest = haversineNm(originLat, originLon, destLat, destLon);
  const viaAircraft =
    haversineNm(originLat, originLon, aircraftLat, aircraftLon) +
    haversineNm(aircraftLat, aircraftLon, destLat, destLon);
  return viaAircraft <= routeCorridorLimitNm(originDest);
}

export function initialBearingDeg(lat1, lon1, lat2, lon2) {
  const phi1 = toRad(lat1);
  const phi2 = toRad(lat2);
  const dLambda = toRad(lon2 - lon1);
  const y = Math.sin(dLambda) * Math.cos(phi2);
  const x =
    Math.cos(phi1) * Math.sin(phi2) -
    Math.sin(phi1) * Math.cos(phi2) * Math.cos(dLambda);
  return normalizeHeading((Math.atan2(y, x) * 180.0) / Math.PI);
}

export function destinationPoint(lat, lon, bearingDeg, distanceNm) {
  if (distanceNm === 0) return [lat, lon];
  const delta = distanceNm / EARTH_RADIUS_NM;
  const theta = toRad(bearingDeg);
  const phi1 = toRad(lat);
  const lambda1 = toRad(lon);
  const sinPhi1 = Math.sin(phi1);
  const cosPhi1 = Math.cos(phi1);
  const sinDelta = Math.sin(delta);
  const cosDelta = Math.cos(delta);
  const phi2 = Math.asin(sinPhi1 * cosDelta + cosPhi1 * sinDelta * Math.cos(theta));
  const lambda2 =
    lambda1 +
    Math.atan2(
      Math.sin(theta) * sinDelta * cosPhi1,
      cosDelta - sinPhi1 * Math.sin(phi2)
    );
  const lon2 = ((((lambda2 * 180.0) / Math.PI + 540.0) % 360.0) - 180.0);
  return [(phi2 * 180.0) / Math.PI, lon2];
}

export function bboxForRadius(lat, lon, radiusNm, padNm = 1.0) {
  const radius = Math.max(0.1, radiusNm + padNm);
  const dLat = radius / NM_PER_DEG_LAT;
  const cosLat = Math.cos(toRad(lat));
  const dLon = radius / (NM_PER_DEG_LAT * Math.max(0.01, Math.abs(cosLat)));
  let lamin = Math.max(-90.0, lat - dLat);
  let lamax = Math.min(90.0, lat + dLat);
  let lomin = lon - dLon;
  let lomax = lon + dLon;
  if (lomin < -180.0) lomin += 360.0;
  if (lomax > 180.0) lomax -= 360.0;
  return [lamin, lomin, lamax, lomax];
}

export function projectToRadar(
  homeLat,
  homeLon,
  lat,
  lon,
  radiusNm,
  centerX,
  centerY,
  pixelRadius
) {
  const distanceNm = haversineNm(homeLat, homeLon, lat, lon);
  const bearing = initialBearingDeg(homeLat, homeLon, lat, lon);
  const scale = radiusNm <= 0 ? 0.0 : (distanceNm / radiusNm) * pixelRadius;
  const theta = toRad(bearing);
  const x = centerX + scale * Math.sin(theta);
  const y = centerY - scale * Math.cos(theta);
  return { x, y, distanceNm, bearing };
}

export function predictPosition(lat, lon, trackDeg, speedKt, elapsedS) {
  if (elapsedS <= 0 || speedKt <= 0) return [lat, lon];
  const distanceNm = speedKt * (elapsedS / 3600.0);
  return destinationPoint(lat, lon, trackDeg, distanceNm);
}

export function compassLabel(bearingDeg) {
  const labels = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
  const idx = Math.floor((normalizeHeading(bearingDeg) + 22.5) / 45.0) % 8;
  return labels[idx];
}
