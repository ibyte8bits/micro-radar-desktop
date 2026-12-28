/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * Offline simulated traffic around Portland, OR.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.core

import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin

val PDX = 45.5898 to -122.5951
val HIO = 45.5404 to -122.9498
val TTD = 45.5494 to -122.4013

private val AIRPORT_NAMES = mapOf(
    "PDX" to "Portland International Airport",
    "HIO" to "Hillsboro Airport",
    "TTD" to "Portland Troutdale Airport",
    "SEA" to "Seattle-Tacoma International Airport",
    "SFO" to "San Francisco International Airport",
    "LAX" to "Los Angeles International Airport",
    "YVR" to "Vancouver International Airport",
    "MEM" to "Memphis International Airport",
    "BOI" to "Boise Airport",
    "LAS" to "Harry Reid International Airport",
    "SLC" to "Salt Lake City International Airport",
    "YEG" to "Edmonton International Airport",
    "DEN" to "Denver International Airport",
)

private fun lerp(a: Double, b: Double, t: Double): Double = a + (b - a) * t

private data class RoutePos(val lat: Double, val lon: Double, val track: Double)

private fun routePosition(start: Pair<Double, Double>, end: Pair<Double, Double>, progress: Double): RoutePos {
    val t = max(0.0, min(1.0, progress))
    val lat = lerp(start.first, end.first, t)
    val lon = lerp(start.second, end.second, t)
    val track = initialBearingDeg(start.first, start.second, end.first, end.second)
    return RoutePos(lat, lon, track)
}

class DemoFeed(
    var homeLat: Double = PDX.first,
    var homeLon: Double = PDX.second,
    private val t0: Double = System.currentTimeMillis() / 1000.0,
) {
    fun snapshot(now: Double = System.currentTimeMillis() / 1000.0): List<Aircraft> {
        val t = now - t0
        val aircraft = mutableListOf<Aircraft>()
        aircraft += arrivalsDepartures(t)
        aircraft += overflights(t)
        aircraft += local(t)
        return aircraft
    }

    private fun arrivalsDepartures(t: Double): List<Aircraft> {
        val flights = mutableListOf<Aircraft>()

        val cycle = 420.0
        var p = (t % cycle) / cycle
        var pos = routePosition(45.22 to -123.05, PDX, p)
        var altFt = lerp(12000.0, 1800.0, p)
        flights += ac(
            "a1b214", "ASA214", pos.lat, pos.lon, altFt, 240.0, pos.track,
            if (p < 0.92) -900.0 else -200.0, "3341", "United States", "B738", "N214AK",
            "SFO", "PDX", 4,
        )

        p = ((t + 80.0) % 480.0) / 480.0
        pos = routePosition(PDX, 45.62 to -123.25, p)
        altFt = lerp(400.0, 18000.0, min(1.0, p * 1.4))
        flights += ac(
            "a2c552", "UAL552", pos.lat, pos.lon, altFt, 280.0, pos.track,
            if (p < 0.55) 1800.0 else 400.0, "1200", "United States", "A320", "N552UA",
            "PDX", "SFO", 4,
        )

        p = ((t + 140.0) % 390.0) / 390.0
        pos = routePosition(45.50 to -122.05, PDX, p)
        altFt = lerp(9000.0, 2200.0, p)
        flights += ac(
            "a3d408", "QXE2408", pos.lat, pos.lon, altFt, 230.0, pos.track,
            -700.0, "4512", "United States", "E75L", "N408QX",
            "BOI", "PDX", 3,
        )

        p = ((t + 30.0) % 510.0) / 510.0
        pos = routePosition(PDX, 45.18 to -122.62, p)
        altFt = lerp(600.0, 16000.0, min(1.0, p * 1.3))
        flights += ac(
            "a4e331", "NKS331", pos.lat, pos.lon, altFt, 270.0, pos.track,
            if (p < 0.5) 1600.0 else 300.0, "2234", "United States", "A20N", "N331NK",
            "PDX", "LAS", 4,
        )
        return flights
    }

    private fun overflights(t: Double): List<Aircraft> {
        val flights = mutableListOf<Aircraft>()

        var p = ((t + 10.0) % 600.0) / 600.0
        var pos = routePosition(45.72 to -123.35, 45.70 to -122.10, p)
        flights += ac(
            "a5f889", "DAL889", pos.lat, pos.lon, 36000.0, 460.0, pos.track,
            0.0, "6612", "United States", "B739", "N889DN",
            "SEA", "SLC", 4,
        )

        p = ((t + 200.0) % 640.0) / 640.0
        pos = routePosition(45.15 to -122.80, 45.85 to -122.78, p)
        flights += ac(
            "c0a118", "ACA118", pos.lat, pos.lon, 34000.0, 445.0, pos.track,
            50.0, "7043", "Canada", "B38M", "C-FSEQ",
            "LAX", "YVR", 4,
        )

        p = ((t + 90.0) % 560.0) / 560.0
        pos = routePosition(45.30 to -122.20, 45.58 to -123.20, p)
        flights += ac(
            "a6b204", "FDX1204", pos.lat, pos.lon, 22000.0, 390.0, pos.track,
            -100.0, "3456", "United States", "B763", "N120FE",
            "MEM", "PDX", 6,
        )
        return flights
    }

    private fun local(t: Double): List<Aircraft> {
        val flights = mutableListOf<Aircraft>()

        var angle = normalizeHeading(t * 8.0)
        var point = destinationPoint(HIO.first, HIO.second, angle, 4.2)
        var track = normalizeHeading(angle + 90.0)
        flights += ac(
            "a7c901", "N7391P", point.first, point.second, 2500.0, 105.0, track,
            0.0, "1200", "United States", "P28A", "N7391P",
            "HIO", "HIO", 2,
        )

        angle = normalizeHeading(40.0 + t * 3.5)
        point = destinationPoint(45.5152, -122.6784, angle, 2.4)
        track = normalizeHeading(angle + 90.0)
        flights += ac(
            "a8dheli", "LIFEFLIGHT", point.first, point.second, 1200.0, 95.0, track,
            sin(t / 18.0) * 200.0, "5100", "United States", "EC35", "N911LF",
            "", "", 8,
        )

        angle = normalizeHeading(200.0 - t * 6.0)
        point = destinationPoint(TTD.first, TTD.second, angle, 2.8)
        track = normalizeHeading(angle - 90.0)
        val alt = 1400.0 + 200.0 * sin(t / 25.0)
        flights += ac(
            "a9e172", "N172TT", point.first, point.second, alt, 90.0, track,
            150.0 * cos(t / 25.0), "1200", "United States", "C172", "N172TT",
            "TTD", "TTD", 2,
        )

        flights += ac(
            "aadgnd", "PDXOPS1", PDX.first + 0.002, PDX.second - 0.003, 0.0, 12.0, 280.0,
            0.0, "", "United States", "GRND", "PDX1",
            "", "", 17, onGround = true,
        )

        pUnused(t)
        val p = ((t + 50.0) % 700.0) / 700.0
        val pos = routePosition(45.18 to -122.25, 45.28 to -122.40, p)
        flights += ac(
            "abejza", "JZA401", pos.lat, pos.lon, 28000.0, 410.0, pos.track,
            -200.0, "2671", "Canada", "CRJ9", "C-GJZA",
            "YEG", "PDX", 4,
        )
        return flights
    }

    private fun pUnused(t: Double) {
        haversineNm(homeLat, homeLon, 45.20, -122.30)
        @Suppress("UNUSED_VARIABLE")
        val unused = t
    }

    private fun ac(
        icao24: String,
        callsign: String,
        lat: Double,
        lon: Double,
        altFt: Double,
        speedKt: Double,
        track: Double,
        vsFpm: Double,
        squawk: String,
        country: String,
        acType: String,
        registration: String,
        origin: String,
        destination: String,
        category: Int,
        onGround: Boolean = false,
    ): Aircraft {
        val now = (System.currentTimeMillis() / 1000L).toInt()
        return Aircraft(
            icao24 = icao24,
            callsign = callsign,
            originCountry = country,
            timePosition = now,
            lastContact = now,
            longitude = lon,
            latitude = lat,
            baroAltitude = ftToM(altFt),
            onGround = onGround,
            velocity = ktToMps(speedKt),
            trueTrack = normalizeHeading(track),
            verticalRate = vsFpm * 0.00508,
            geoAltitude = ftToM(altFt + 50.0),
            squawk = squawk,
            category = category,
            registration = registration,
            aircraftType = acType,
            origin = origin,
            destination = destination,
            originName = AIRPORT_NAMES[origin].orEmpty(),
            destinationName = AIRPORT_NAMES[destination].orEmpty(),
        )
    }
}
