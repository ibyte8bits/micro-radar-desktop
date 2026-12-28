/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.core

const val DEFAULT_HOME_LAT = 45.5898
const val DEFAULT_HOME_LON = -122.5951
const val DEFAULT_HOME_ALT_M = 9.0
const val DEFAULT_RADIUS_NM = 20.0
const val DEFAULT_INTERVAL_S = 10.0
const val DEFAULT_SOURCE = "auto"

val VALID_SOURCES = listOf("auto", "opensky", "adsb.lol", "airplanes.live", "demo")

data class RadarSettings(
    val lat: Double = DEFAULT_HOME_LAT,
    val lon: Double = DEFAULT_HOME_LON,
    val altM: Double = DEFAULT_HOME_ALT_M,
    val radiusNm: Double = DEFAULT_RADIUS_NM,
    val source: String = DEFAULT_SOURCE,
    val units: String = AVIATION,
    val intervalS: Double = DEFAULT_INTERVAL_S,
    val sweep: Boolean = true,
    val labels: Boolean = true,
    val trails: Boolean = true,
    val showGround: Boolean = false,
    val useGps: Boolean = true,
    val demo: Boolean = false,
) {
    val effectiveSource: String
        get() = if (demo) "demo" else source
}

fun sanitizeSettings(raw: RadarSettings): RadarSettings {
    val lat = raw.lat.coerceIn(-90.0, 90.0)
    var lon = ((raw.lon + 180.0) % 360.0) - 180.0
    if (lon == -180.0 && raw.lon > 0) lon = 180.0
    val source = raw.source.trim().lowercase().let { if (it in VALID_SOURCES) it else DEFAULT_SOURCE }
    val demo = raw.demo || source == "demo"
    return raw.copy(
        lat = lat,
        lon = lon,
        radiusNm = raw.radiusNm.coerceIn(1.0, 250.0),
        source = if (demo) "demo" else source,
        units = normalizeUnits(raw.units),
        intervalS = raw.intervalS.coerceIn(2.0, 300.0),
        demo = demo,
    )
}

fun displayAirport(code: String): String {
    val normalized = normalizeAirportCode(code)
    return if (normalized.isNotEmpty()) normalized else UNKNOWN_AIRPORT
}
