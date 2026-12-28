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

val CATEGORY_LABELS = mapOf(
    0 to "Unknown",
    1 to "No category",
    2 to "Light",
    3 to "Small",
    4 to "Large",
    5 to "High vortex large",
    6 to "Heavy",
    7 to "High performance",
    8 to "Rotorcraft",
    9 to "Glider",
    10 to "Lighter-than-air",
    11 to "Parachutist",
    12 to "Ultralight",
    13 to "Reserved",
    14 to "UAV",
    15 to "Space vehicle",
    16 to "Emergency vehicle",
    17 to "Service vehicle",
    18 to "Point obstacle",
    19 to "Cluster obstacle",
    20 to "Line obstacle",
)

val ADSB_CATEGORY_MAP = mapOf(
    "A0" to 1,
    "A1" to 2,
    "A2" to 3,
    "A3" to 4,
    "A4" to 5,
    "A5" to 6,
    "A6" to 7,
    "A7" to 8,
    "B0" to 1,
    "B1" to 9,
    "B2" to 10,
    "B3" to 11,
    "B4" to 12,
    "B6" to 14,
    "B7" to 15,
    "C0" to 1,
    "C1" to 16,
    "C2" to 17,
    "C3" to 18,
)

const val ROTORCRAFT_CATEGORY = 8

/**
 * Normalized aircraft state used by every data source.
 *
 * Internal units match OpenSky: altitude in metres, speed in m/s,
 * vertical rate in m/s, heading in degrees.
 */
data class Aircraft(
    val icao24: String,
    val callsign: String = "",
    val originCountry: String = "",
    val timePosition: Int? = null,
    val lastContact: Int? = null,
    val longitude: Double? = null,
    val latitude: Double? = null,
    val baroAltitude: Double? = null,
    val onGround: Boolean = false,
    val velocity: Double? = null,
    val trueTrack: Double? = null,
    val verticalRate: Double? = null,
    val geoAltitude: Double? = null,
    val squawk: String = "",
    val spi: Boolean = false,
    val positionSource: Int? = null,
    val category: Int? = null,
    val registration: String = "",
    val aircraftType: String = "",
    val origin: String = "",
    val destination: String = "",
    val originName: String = "",
    val destinationName: String = "",
) {
    val displayCallsign: String
        get() {
            val text = callsign.trim()
            if (text.isNotEmpty()) return text
            if (registration.isNotEmpty()) return registration
            return (icao24.ifEmpty { "??????" }).uppercase()
        }

    val altitudeM: Double?
        get() = baroAltitude ?: geoAltitude

    val hasPosition: Boolean
        get() = latitude != null && longitude != null

    val isRotorcraft: Boolean
        get() = category == ROTORCRAFT_CATEGORY

    fun categoryLabel(): String {
        val cat = category ?: return ""
        return CATEGORY_LABELS[cat] ?: cat.toString()
    }
}

data class TrailPoint(
    val lat: Double,
    val lon: Double,
    val timestamp: Double,
)

data class TrackedAircraft(
    var state: Aircraft,
    var lastSeen: Double,
    val trail: MutableList<TrailPoint> = mutableListOf(),
    var distanceNm: Double? = null,
    var bearingDeg: Double? = null,
) {
    fun update(aircraft: Aircraft, now: Double) {
        var next = aircraft
        if (aircraft.hasPosition) {
            val point = TrailPoint(aircraft.latitude!!, aircraft.longitude!!, now)
            val last = trail.lastOrNull()
            if (last == null || last.lat != point.lat || last.lon != point.lon) {
                trail.add(point)
            }
            if (trail.size > 24) {
                val trimmed = trail.takeLast(24)
                trail.clear()
                trail.addAll(trimmed)
            }
        }
        if (next.origin.isEmpty() && state.origin.isNotEmpty()) {
            next = next.copy(origin = state.origin, originName = state.originName)
        }
        if (next.destination.isEmpty() && state.destination.isNotEmpty()) {
            next = next.copy(destination = state.destination, destinationName = state.destinationName)
        }
        state = next
        lastSeen = now
    }
}

data class FetchResult(
    val aircraft: List<Aircraft>,
    val source: String,
    val fetchedAt: Double,
    val error: String = "",
    val notice: String = "",
    val rateLimited: Boolean = false,
    val retryAfterS: Double? = null,
    val authenticated: Boolean = false,
)
