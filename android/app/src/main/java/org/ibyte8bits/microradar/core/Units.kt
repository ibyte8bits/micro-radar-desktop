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

const val AVIATION = "aviation"
const val METRIC = "metric"

const val M_TO_FT = 3.280839895
const val MPS_TO_KT = 1.943844492
const val MPS_TO_KMH = 3.6
const val KT_TO_KMH = 1.852
const val FPM_TO_MPS = 0.00508
const val NM_TO_KM = 1.852

val RANGE_PRESETS_NM = listOf(10.0, 20.0, 25.0, 50.0, 100.0, 150.0)
val RANGE_PRESETS_KM = listOf(20.0, 37.0, 50.0, 90.0, 185.0, 280.0)

fun normalizeUnits(value: String?): String {
    val text = (value ?: AVIATION).trim().lowercase()
    return if (text in setOf("metric", "si", "km", "m")) METRIC else AVIATION
}

fun mToFt(metres: Double): Double = metres * M_TO_FT

fun ftToM(feet: Double): Double = feet / M_TO_FT

fun mpsToKt(mps: Double): Double = mps * MPS_TO_KT

fun ktToMps(knots: Double): Double = knots / MPS_TO_KT

fun mpsToFpm(mps: Double): Double = mps / FPM_TO_MPS

fun fpmToMps(fpm: Double): Double = fpm * FPM_TO_MPS

fun nmToKm(nm: Double): Double = nm * NM_TO_KM

fun kmToNm(km: Double): Double = km / NM_TO_KM

fun formatAltitude(metres: Double?, units: String, onGround: Boolean = false): String {
    if (onGround) return "GND"
    if (metres == null) return "—"
    return if (normalizeUnits(units) == METRIC) {
        "${kotlin.math.round(metres).toInt()} m"
    } else {
        "${kotlin.math.round(mToFt(metres)).toInt()} ft"
    }
}

fun formatSpeed(mps: Double?, units: String): String {
    if (mps == null) return "—"
    return if (normalizeUnits(units) == METRIC) {
        "${kotlin.math.round(mps * MPS_TO_KMH).toInt()} km/h"
    } else {
        "${kotlin.math.round(mpsToKt(mps)).toInt()} kt"
    }
}

fun formatDistance(nm: Double?, units: String): String {
    if (nm == null) return "—"
    return if (normalizeUnits(units) == METRIC) {
        String.format("%.1f km", nmToKm(nm))
    } else {
        String.format("%.1f NM", nm)
    }
}

fun formatVerticalRate(mps: Double?, units: String): String {
    if (mps == null) return "—"
    return if (normalizeUnits(units) == METRIC) {
        String.format("%+.1f m/s", mps)
    } else {
        String.format("%+.0f fpm", mpsToFpm(mps))
    }
}

fun formatRange(radiusNm: Double, units: String): String {
    return if (normalizeUnits(units) == METRIC) {
        "${kotlin.math.round(nmToKm(radiusNm)).toInt()} km"
    } else {
        "${kotlin.math.round(radiusNm).toInt()} NM"
    }
}

fun rangePresets(units: String): List<Double> {
    return if (normalizeUnits(units) == METRIC) RANGE_PRESETS_KM else RANGE_PRESETS_NM
}

fun displayRangeToNm(value: Double, units: String): Double {
    return if (normalizeUnits(units) == METRIC) kmToNm(value) else value
}

fun nmToDisplayRange(radiusNm: Double, units: String): Double {
    return if (normalizeUnits(units) == METRIC) nmToKm(radiusNm) else radiusNm
}

fun altitudeBand(metres: Double?, onGround: Boolean = false): String {
    if (onGround) return "ground"
    if (metres == null) return "unknown"
    val feet = mToFt(metres)
    return when {
        feet < 2000 -> "low"
        feet < 10000 -> "midlow"
        feet < 20000 -> "mid"
        feet < 30000 -> "high"
        else -> "veryhigh"
    }
}

val ALTITUDE_COLORS = mapOf(
    "ground" to 0xFF9AA0A6,
    "low" to 0xFFFF7A45,
    "midlow" to 0xFFFFD24A,
    "mid" to 0xFF7DFF6B,
    "high" to 0xFF4AD2FF,
    "veryhigh" to 0xFFD28CFF,
    "unknown" to 0xFF00E676,
)

fun altitudeColorArgb(metres: Double?, onGround: Boolean = false): Long {
    return ALTITUDE_COLORS[altitudeBand(metres, onGround)] ?: 0xFF00E676
}

fun verticalTrend(mps: Double?): String {
    if (mps == null) return "·"
    if (mps > 1.0) return "↑"
    if (mps < -1.0) return "↓"
    return "→"
}
