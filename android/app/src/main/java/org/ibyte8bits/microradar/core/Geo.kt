/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.core

import kotlin.math.asin
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.sin
import kotlin.math.sqrt

const val EARTH_RADIUS_KM = 6371.0088
val EARTH_RADIUS_NM = EARTH_RADIUS_KM / 1.852
const val NM_PER_DEG_LAT = 60.0

private fun toRad(degrees: Double): Double = Math.toRadians(degrees)

fun normalizeHeading(degrees: Double): Double {
    var wrapped = degrees % 360.0
    if (wrapped < 0) wrapped += 360.0
    return wrapped
}

fun haversineNm(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
    val phi1 = toRad(lat1)
    val phi2 = toRad(lat2)
    val dPhi = toRad(lat2 - lat1)
    val dLambda = toRad(lon2 - lon1)
    val a = sin(dPhi / 2.0) * sin(dPhi / 2.0) +
        cos(phi1) * cos(phi2) * sin(dLambda / 2.0) * sin(dLambda / 2.0)
    val c = 2.0 * atan2(sqrt(a), sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_NM * c
}

fun haversineKm(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
    return haversineNm(lat1, lon1, lat2, lon2) * 1.852
}

fun routeCorridorLimitNm(originDestNm: Double): Double {
    return max(originDestNm * 1.35 + 150.0, 300.0)
}

fun routeIsPlausible(
    aircraftLat: Double,
    aircraftLon: Double,
    originLat: Double,
    originLon: Double,
    destLat: Double,
    destLon: Double,
): Boolean {
    val originDest = haversineNm(originLat, originLon, destLat, destLon)
    val viaAircraft = haversineNm(originLat, originLon, aircraftLat, aircraftLon) +
        haversineNm(aircraftLat, aircraftLon, destLat, destLon)
    return viaAircraft <= routeCorridorLimitNm(originDest)
}

fun initialBearingDeg(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
    val phi1 = toRad(lat1)
    val phi2 = toRad(lat2)
    val dLambda = toRad(lon2 - lon1)
    val y = sin(dLambda) * cos(phi2)
    val x = cos(phi1) * sin(phi2) - sin(phi1) * cos(phi2) * cos(dLambda)
    return normalizeHeading(Math.toDegrees(atan2(y, x)))
}

fun destinationPoint(
    lat: Double,
    lon: Double,
    bearingDeg: Double,
    distanceNm: Double,
): Pair<Double, Double> {
    if (distanceNm == 0.0) return lat to lon
    val delta = distanceNm / EARTH_RADIUS_NM
    val theta = toRad(bearingDeg)
    val phi1 = toRad(lat)
    val lambda1 = toRad(lon)
    val sinPhi1 = sin(phi1)
    val cosPhi1 = cos(phi1)
    val sinDelta = sin(delta)
    val cosDelta = cos(delta)
    val phi2 = asin(sinPhi1 * cosDelta + cosPhi1 * sinDelta * cos(theta))
    val lambda2 = lambda1 + atan2(
        sin(theta) * sinDelta * cosPhi1,
        cosDelta - sinPhi1 * sin(phi2),
    )
    val lon2 = (Math.toDegrees(lambda2) + 540.0) % 360.0 - 180.0
    return Math.toDegrees(phi2) to lon2
}

data class BoundingBox(
    val lamin: Double,
    val lomin: Double,
    val lamax: Double,
    val lomax: Double,
)

fun bboxForRadius(
    lat: Double,
    lon: Double,
    radiusNm: Double,
    padNm: Double = 1.0,
): BoundingBox {
    val radius = max(0.1, radiusNm + padNm)
    val dLat = radius / NM_PER_DEG_LAT
    val cosLat = cos(toRad(lat))
    val dLon = radius / (NM_PER_DEG_LAT * max(0.01, kotlin.math.abs(cosLat)))
    val lamin = max(-90.0, lat - dLat)
    val lamax = minOf(90.0, lat + dLat)
    var lomin = lon - dLon
    var lomax = lon + dLon
    if (lomin < -180.0) lomin += 360.0
    if (lomax > 180.0) lomax -= 360.0
    return BoundingBox(lamin, lomin, lamax, lomax)
}

data class RadarProjection(
    val x: Double,
    val y: Double,
    val distanceNm: Double,
    val bearingDeg: Double,
)

fun projectToRadar(
    homeLat: Double,
    homeLon: Double,
    lat: Double,
    lon: Double,
    radiusNm: Double,
    centerX: Double,
    centerY: Double,
    pixelRadius: Double,
): RadarProjection {
    val distanceNm = haversineNm(homeLat, homeLon, lat, lon)
    val bearing = initialBearingDeg(homeLat, homeLon, lat, lon)
    val scale = if (radiusNm <= 0.0) 0.0 else (distanceNm / radiusNm) * pixelRadius
    val theta = toRad(bearing)
    val x = centerX + scale * sin(theta)
    val y = centerY - scale * cos(theta)
    return RadarProjection(x, y, distanceNm, bearing)
}

fun predictPosition(
    lat: Double,
    lon: Double,
    trackDeg: Double,
    speedKt: Double,
    elapsedS: Double,
): Pair<Double, Double> {
    if (elapsedS <= 0.0 || speedKt <= 0.0) return lat to lon
    val distanceNm = speedKt * (elapsedS / 3600.0)
    return destinationPoint(lat, lon, trackDeg, distanceNm)
}

fun compassLabel(bearingDeg: Double): String {
    val labels = listOf("N", "NE", "E", "SE", "S", "SW", "W", "NW")
    val idx = ((normalizeHeading(bearingDeg) + 22.5) / 45.0).toInt() % 8
    return labels[idx]
}
