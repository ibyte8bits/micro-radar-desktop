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

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive

fun parseOpenskyState(state: JsonElement?): Aircraft? {
    val row = state.asArray() ?: return null
    if (row.size < 11) return null
    val icao24 = row.optString(0).lowercase()
    if (icao24.isEmpty()) return null
    val lat = row.optDouble(6)
    val lon = row.optDouble(5)
    return Aircraft(
        icao24 = icao24,
        callsign = row.optString(1),
        originCountry = row.optString(2),
        timePosition = row.optInt(3),
        lastContact = row.optInt(4),
        longitude = lon,
        latitude = lat,
        baroAltitude = row.optDouble(7),
        onGround = row.optBool(8) ?: false,
        velocity = row.optDouble(9),
        trueTrack = row.optDouble(10),
        verticalRate = row.optDouble(11),
        geoAltitude = row.optDouble(13),
        squawk = row.optString(14),
        spi = row.optBool(15) ?: false,
        positionSource = row.optInt(16),
        category = row.optInt(17),
    )
}

fun parseOpenskyPayload(payload: JsonElement?): List<Aircraft> {
    val obj = payload.asObject() ?: return emptyList()
    val states = obj["states"].asArray() ?: return emptyList()
    return states.mapNotNull { parseOpenskyState(it) }
}

private fun adsbAltitudeM(item: JsonObject): Pair<Double?, Boolean> {
    val value = item["alt_baro"] ?: return null to false
    if (value is kotlinx.serialization.json.JsonNull) return null to false
    val text = try {
        value.jsonPrimitive.contentOrNull
    } catch (_: Exception) {
        null
    }
    if (text != null && text.trim().lowercase() == "ground") {
        return 0.0 to true
    }
    val feet = item.optDouble("alt_baro") ?: return null to false
    return ftToM(feet) to false
}

fun parseAdsbAircraft(item: JsonElement?): Aircraft? {
    val obj = item.asObject() ?: return null
    val icao24 = obj.str("hex").lowercase().trimStart('~')
    if (icao24.isEmpty()) return null
    val (altM, groundFromAlt) = adsbAltitudeM(obj)
    val geoFt = obj.optDouble("alt_geom")
    val gs = obj.optDouble("gs")
    val rateFpm = obj.optDouble("baro_rate") ?: obj.optDouble("geom_rate")
    val categoryRaw = obj.str("category").uppercase()
    val category = ADSB_CATEGORY_MAP[categoryRaw]
    val onGround = groundFromAlt || (obj.optBool("ground") ?: false)
    val track = obj.optDouble("track") ?: obj.optDouble("true_heading")
    return Aircraft(
        icao24 = icao24,
        callsign = obj.str("flight"),
        originCountry = "",
        longitude = obj.optDouble("lon"),
        latitude = obj.optDouble("lat"),
        baroAltitude = altM,
        onGround = onGround,
        velocity = gs?.let { ktToMps(it) },
        trueTrack = track,
        verticalRate = rateFpm?.let { fpmToMps(it) },
        geoAltitude = geoFt?.let { ftToM(it) },
        squawk = obj.str("squawk"),
        spi = obj.optBool("spi") ?: false,
        category = category,
        registration = obj.str("r"),
        aircraftType = obj.str("t"),
        origin = obj.str("orig").ifEmpty { obj.str("from") },
        destination = obj.str("dest").ifEmpty { obj.str("to") },
    )
}

fun parseAdsbPayload(payload: JsonElement?): List<Aircraft> {
    val obj = payload.asObject() ?: return emptyList()
    val rows = obj["ac"].asArray() ?: obj["aircraft"].asArray() ?: return emptyList()
    return rows.mapNotNull { parseAdsbAircraft(it) }
}

fun parseOpenskyPayloadText(text: String): List<Aircraft> = parseOpenskyPayload(parseJsonElement(text))

fun parseAdsbPayloadText(text: String): List<Aircraft> = parseAdsbPayload(parseJsonElement(text))
