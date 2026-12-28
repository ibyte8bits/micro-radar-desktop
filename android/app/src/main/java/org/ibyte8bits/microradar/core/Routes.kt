/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * Callsign route lookup: FlightAware AeroAPI, adsb.lol, adsbdb, cache, plausibility.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.core

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import java.net.URLEncoder
import java.nio.charset.StandardCharsets
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneOffset
import java.time.format.DateTimeParseException

const val UNKNOWN_AIRPORT = "---"
const val ADSBLOL_ROUTESET_URL = "https://api.adsb.lol/api/0/routeset"
const val ADSBDB_CALLSIGN_URL = "https://api.adsbdb.com/v0/callsign/{callsign}"
const val FLIGHTAWARE_FLIGHTS_URL = "https://aeroapi.flightaware.com/aeroapi/flights/{callsign}"
const val DEFAULT_TTL_S = 30.0 * 60.0
const val DEFAULT_MISS_TTL_S = 5.0 * 60.0
const val AUTO_LOOKUP_ON_POLL = false

data class RouteInfo(
    val callsign: String,
    val origin: String = UNKNOWN_AIRPORT,
    val destination: String = UNKNOWN_AIRPORT,
    val originName: String = "",
    val destinationName: String = "",
    val source: String = "",
    val originLat: Double? = null,
    val originLon: Double? = null,
    val destLat: Double? = null,
    val destLon: Double? = null,
) {
    val resolved: Boolean
        get() = origin != UNKNOWN_AIRPORT || destination != UNKNOWN_AIRPORT

    val hasCoords: Boolean
        get() = originLat != null && originLon != null && destLat != null && destLon != null
}

fun normalizeCallsign(callsign: String?): String = (callsign ?: "").trim().uppercase()

private fun cleanCode(value: Any?): String {
    if (value == null) return ""
    return value.toString().trim().uppercase()
}

fun normalizeAirportCode(code: Any?, iata: Any? = null): String {
    val preferred = cleanCode(iata).ifEmpty { cleanCode(code) }
    if (preferred.isEmpty()) return UNKNOWN_AIRPORT
    if (preferred in setOf("UNKNOWN", "NONE", "NULL", "---", "???", "N/A")) return UNKNOWN_AIRPORT
    if (preferred.length == 3 && preferred.all { it.isLetterOrDigit() }) return preferred
    if (preferred.length == 4 && preferred.startsWith("K") && preferred.all { it.isLetter() }) {
        return preferred.substring(1)
    }
    return UNKNOWN_AIRPORT
}

private fun airportName(item: JsonObject?): String {
    if (item == null) return ""
    for (key in listOf("name", "location", "municipality", "city")) {
        val value = item.str(key)
        if (value.isNotEmpty()) return value
    }
    return ""
}

private fun airportCoords(item: JsonObject?): Pair<Double?, Double?> {
    if (item == null) return null to null
    val lat = item.optDouble("lat") ?: item.optDouble("latitude")
    val lon = item.optDouble("lon") ?: item.optDouble("lng") ?: item.optDouble("longitude")
    return lat to lon
}

fun parseAdsblolRouteItem(item: JsonElement?): RouteInfo? {
    val obj = item.asObject() ?: return null
    val callsign = normalizeCallsign(obj.str("callsign"))
    if (callsign.isEmpty()) return null
    val airports = obj.childArray("_airports") ?: JsonArray(emptyList())
    var origin = UNKNOWN_AIRPORT
    var destination = UNKNOWN_AIRPORT
    var originName = ""
    var destinationName = ""
    var originLat: Double? = null
    var originLon: Double? = null
    var destLat: Double? = null
    var destLon: Double? = null
    if (airports.isNotEmpty()) {
        val first = airports[0].asObject()
        origin = normalizeAirportCode(first?.str("icao"), first?.str("iata"))
        originName = airportName(first)
        val coords = airportCoords(first)
        originLat = coords.first
        originLon = coords.second
        if (airports.size >= 2) {
            val last = airports[airports.size - 1].asObject()
            destination = normalizeAirportCode(last?.str("icao"), last?.str("iata"))
            destinationName = airportName(last)
            val destCoords = airportCoords(last)
            destLat = destCoords.first
            destLon = destCoords.second
        }
    }
    val iataPair = obj.str("_airport_codes_iata").uppercase()
    if (iataPair.isNotEmpty() && iataPair != "UNKNOWN" && "-" in iataPair) {
        val parts = iataPair.split("-").map { it.trim() }.filter { it.isNotEmpty() }
        if (parts.isNotEmpty() && origin == UNKNOWN_AIRPORT) {
            origin = normalizeAirportCode(parts[0])
        }
        if (parts.size >= 2 && destination == UNKNOWN_AIRPORT) {
            destination = normalizeAirportCode(parts.last())
        }
    }
    if (origin == UNKNOWN_AIRPORT && destination == UNKNOWN_AIRPORT) {
        val icaoPair = obj.str("airport_codes").uppercase()
        if (icaoPair.isNotEmpty() && "-" in icaoPair) {
            val parts = icaoPair.split("-").map { it.trim() }.filter { it.isNotEmpty() }
            if (parts.isNotEmpty()) origin = normalizeAirportCode(parts[0])
            if (parts.size >= 2) destination = normalizeAirportCode(parts.last())
        }
    }
    return RouteInfo(
        callsign = callsign,
        origin = origin,
        destination = destination,
        originName = originName,
        destinationName = destinationName,
        source = "adsb.lol",
        originLat = originLat,
        originLon = originLon,
        destLat = destLat,
        destLon = destLon,
    )
}

fun parseAdsblolRouteset(payload: JsonElement?): Map<String, RouteInfo> {
    val rows: List<JsonElement> = when (payload) {
        is JsonArray -> payload
        is JsonObject -> {
            val nested = payload["routes"] ?: payload["planes"] ?: payload["data"]
            when (nested) {
                is JsonArray -> nested
                is JsonObject -> nested.values.toList()
                else -> emptyList()
            }
        }
        else -> return emptyMap()
    }
    val parsed = linkedMapOf<String, RouteInfo>()
    for (item in rows) {
        val route = parseAdsblolRouteItem(item) ?: continue
        parsed[route.callsign] = route
    }
    return parsed
}

fun parseAdsbdbPayload(payload: JsonElement?, callsign: String = ""): RouteInfo? {
    val obj = payload.asObject() ?: return null
    val response = obj.childObject("response") ?: return null
    val route = response.childObject("flightroute") ?: return null
    val resolved = normalizeCallsign(
        route.str("callsign").ifEmpty { route.str("callsign_icao").ifEmpty { callsign } },
    )
    if (resolved.isEmpty()) return null
    val originObj = route.childObject("origin")
    val destObj = route.childObject("destination")
    val originCoords = airportCoords(originObj)
    val destCoords = airportCoords(destObj)
    return RouteInfo(
        callsign = resolved,
        origin = normalizeAirportCode(originObj?.str("icao_code"), originObj?.str("iata_code")),
        destination = normalizeAirportCode(destObj?.str("icao_code"), destObj?.str("iata_code")),
        originName = airportName(originObj),
        destinationName = airportName(destObj),
        source = "adsbdb",
        originLat = originCoords.first,
        originLon = originCoords.second,
        destLat = destCoords.first,
        destLon = destCoords.second,
    )
}

fun parseIsoUtc(value: String?): Instant? {
    if (value.isNullOrBlank()) return null
    var text = value.trim()
    if (text.endsWith("Z")) {
        text = text.dropLast(1) + "+00:00"
    }
    return try {
        OffsetDateTime.parse(text).toInstant()
    } catch (_: DateTimeParseException) {
        try {
            Instant.parse(value.trim())
        } catch (_: DateTimeParseException) {
            null
        }
    }
}

private fun legTime(flight: JsonObject): Instant? {
    for (key in listOf(
        "actual_off",
        "estimated_off",
        "scheduled_off",
        "actual_out",
        "estimated_out",
        "scheduled_out",
        "actual_on",
        "scheduled_on",
    )) {
        val parsed = parseIsoUtc(flight.str(key).ifEmpty { null })
        if (parsed != null) return parsed
    }
    return null
}

private fun isActiveLeg(flight: JsonObject): Boolean {
    return flight.str("actual_off").isNotEmpty() && flight.str("actual_on").isEmpty()
}

fun chooseFlightawareLeg(
    flights: List<JsonElement>,
    now: Instant = Instant.now(),
): JsonObject? {
    var candidates = flights.mapNotNull { it.asObject() }.filter { it.optBool("cancelled") != true }
    if (candidates.isEmpty()) {
        candidates = flights.mapNotNull { it.asObject() }
    }
    if (candidates.isEmpty()) return null
    val active = candidates.filter { isActiveLeg(it) }
    val pool = active.ifEmpty { candidates }
    return pool.minByOrNull { item ->
        val stamp = legTime(item) ?: return@minByOrNull Double.POSITIVE_INFINITY
        kotlin.math.abs((stamp.toEpochMilli() - now.toEpochMilli()) / 1000.0)
    }
}

fun parseFlightawareAirport(item: JsonElement?): QuadAirport {
    val obj = item.asObject() ?: return QuadAirport(UNKNOWN_AIRPORT, "", null, null)
    val code = normalizeAirportCode(
        obj.str("code_icao").ifEmpty { obj.str("code") },
        obj.str("code_iata"),
    )
    val coords = airportCoords(obj)
    return QuadAirport(code, airportName(obj), coords.first, coords.second)
}

data class QuadAirport(
    val code: String,
    val name: String,
    val lat: Double?,
    val lon: Double?,
)

fun parseFlightawarePayload(
    payload: JsonElement?,
    callsign: String = "",
    now: Instant = Instant.now(),
): RouteInfo? {
    val obj = payload.asObject() ?: return null
    val flights = obj.childArray("flights") ?: return null
    if (flights.isEmpty()) return null
    val leg = chooseFlightawareLeg(flights, now) ?: return null
    val origin = parseFlightawareAirport(leg["origin"])
    val dest = parseFlightawareAirport(leg["destination"])
    val resolved = normalizeCallsign(
        leg.str("ident").ifEmpty { leg.str("ident_icao").ifEmpty { callsign } },
    ).ifEmpty { normalizeCallsign(callsign) }
    if (resolved.isEmpty()) return null
    return RouteInfo(
        callsign = resolved,
        origin = origin.code,
        destination = dest.code,
        originName = origin.name,
        destinationName = dest.name,
        source = "flightaware",
        originLat = origin.lat,
        originLon = origin.lon,
        destLat = dest.lat,
        destLon = dest.lon,
    )
}

fun missRoute(callsign: String, source: String = "none"): RouteInfo {
    return RouteInfo(callsign = normalizeCallsign(callsign), source = source)
}

fun routeMatchesAircraft(route: RouteInfo, lat: Double?, lon: Double?): Boolean {
    if (!route.resolved) return false
    if (lat == null || lon == null || !route.hasCoords) return false
    return routeIsPlausible(
        lat,
        lon,
        route.originLat!!,
        route.originLon!!,
        route.destLat!!,
        route.destLon!!,
    )
}

fun applyGeographicFilter(route: RouteInfo?, lat: Double?, lon: Double?): RouteInfo? {
    if (route == null || !route.resolved) return route
    if (routeMatchesAircraft(route, lat, lon)) return route
    return missRoute(route.callsign, source = route.source.ifEmpty { "filter" })
}

fun planesForBackgroundRouteLookup(planes: List<Map<String, Any?>>): List<Map<String, Any?>> {
    return if (AUTO_LOOKUP_ON_POLL) planes else emptyList()
}

fun planeForSelectionLookup(plane: Map<String, Any?>?): Map<String, Any?>? {
    if (plane == null) return null
    val callsign = normalizeCallsign(plane["callsign"]?.toString())
    if (callsign.isEmpty()) return null
    val lng = plane["lng"] ?: plane["lon"]
    return mapOf(
        "callsign" to callsign,
        "lat" to plane["lat"],
        "lng" to lng,
    )
}

class RouteCache(
    private val ttlS: Double = DEFAULT_TTL_S,
    private val missTtlS: Double = DEFAULT_MISS_TTL_S,
    private val clock: () -> Double = { System.currentTimeMillis() / 1000.0 },
) {
    private val items = mutableMapOf<String, Pair<RouteInfo, Double>>()

    fun get(callsign: String): RouteInfo? {
        val key = normalizeCallsign(callsign)
        val item = items[key] ?: return null
        if (clock() >= item.second) {
            items.remove(key)
            return null
        }
        return item.first
    }

    fun put(route: RouteInfo) {
        val key = normalizeCallsign(route.callsign)
        val ttl = if (route.resolved) ttlS else missTtlS
        items[key] = route to (clock() + ttl)
    }

    fun needsLookup(callsign: String): Boolean {
        val key = normalizeCallsign(callsign)
        return key.isNotEmpty() && get(key) == null
    }

    val size: Int get() = items.size
}

class RouteLookupClient(
    private val http: HttpClient,
    val cache: RouteCache = RouteCache(),
    private val adsbdbPauseMs: Long = 120L,
    var flightawareApiKey: String = "",
    private val clock: () -> Instant = { Instant.now() },
    private val sleeper: (Long) -> Unit = { Thread.sleep(it) },
) {
    override fun toString(): String {
        val state = if (flightawareApiKey.isNotBlank()) "set" else "unset"
        return "RouteLookupClient(flightaware=$state)"
    }

    fun lookupMany(planes: List<Map<String, Any?>>): Map<String, RouteInfo> {
        val pending = mutableListOf<Map<String, Any?>>()
        val results = linkedMapOf<String, RouteInfo>()
        val seen = mutableSetOf<String>()
        for (plane in planes) {
            val callsign = normalizeCallsign(plane["callsign"]?.toString())
            if (callsign.isEmpty() || callsign in seen) continue
            seen.add(callsign)
            val cached = cache.get(callsign)
            if (cached != null) {
                results[callsign] = cached
                continue
            }
            pending.add(
                mapOf(
                    "callsign" to callsign,
                    "lat" to plane["lat"],
                    "lng" to (plane["lng"] ?: plane["lon"]),
                ),
            )
        }
        val stillPending = mutableListOf<Map<String, Any?>>()
        if (flightawareApiKey.isNotBlank()) {
            for (plane in pending) {
                val callsign = plane["callsign"] as String
                val route = lookupFlightaware(callsign)
                if (route != null && route.resolved) {
                    cache.put(route)
                    results[callsign] = route
                } else {
                    stillPending.add(plane)
                }
            }
        } else {
            stillPending.addAll(pending)
        }
        if (stillPending.isNotEmpty()) {
            val resolved = lookupAdsblol(stillPending)
            val unresolved = mutableListOf<Map<String, Any?>>()
            for (plane in stillPending) {
                val callsign = plane["callsign"] as String
                val lat = asDouble(plane["lat"])
                val lng = asDouble(plane["lng"])
                val route = applyGeographicFilter(resolved[callsign], lat, lng)
                if (route != null && route.resolved) {
                    cache.put(route)
                    results[callsign] = route
                } else {
                    unresolved.add(plane)
                }
            }
            for (plane in unresolved) {
                val callsign = plane["callsign"] as String
                val lat = asDouble(plane["lat"])
                val lng = asDouble(plane["lng"])
                var route = applyGeographicFilter(lookupAdsbdb(callsign), lat, lng)
                if (route == null || !route.resolved) {
                    route = missRoute(callsign, source = "none")
                }
                cache.put(route)
                results[callsign] = route
                if (adsbdbPauseMs > 0) sleeper(adsbdbPauseMs)
            }
        }
        return results
    }

    fun lookupOne(plane: Map<String, Any?>): RouteInfo? {
        val found = lookupMany(listOf(plane))
        val callsign = normalizeCallsign(plane["callsign"]?.toString())
        return found[callsign]
    }

    private fun lookupFlightaware(callsign: String): RouteInfo? {
        val key = flightawareApiKey.trim()
        if (key.isEmpty()) return null
        val encoded = URLEncoder.encode(callsign, StandardCharsets.UTF_8)
        val url = FLIGHTAWARE_FLIGHTS_URL.replace("{callsign}", encoded)
        val response = try {
            http.get(
                url,
                params = mapOf("max_pages" to "1"),
                headers = mapOf("Accept" to "application/json", "x-apikey" to key),
            )
        } catch (_: Exception) {
            return null
        }
        if (response.code >= 400) return null
        return parseFlightawarePayload(parseJsonElement(response.body), callsign, clock())
    }

    private fun lookupAdsblol(planes: List<Map<String, Any?>>): Map<String, RouteInfo> {
        val planesJson = planes.joinToString(prefix = "[", postfix = "]") { plane ->
            val callsign = plane["callsign"].toString().replace("\"", "")
            val lat = asDouble(plane["lat"]) ?: 0.0
            val lng = asDouble(plane["lng"]) ?: 0.0
            """{"callsign":"$callsign","lat":$lat,"lng":$lng}"""
        }
        val body = """{"planes":$planesJson}"""
        val response = try {
            http.postJson(
                ADSBLOL_ROUTESET_URL,
                body,
                headers = mapOf(
                    "Accept" to "application/json",
                    "Content-Type" to "application/json",
                ),
            )
        } catch (_: Exception) {
            return emptyMap()
        }
        if (response.code >= 400 || response.body.isBlank()) return emptyMap()
        return parseAdsblolRouteset(parseJsonElement(response.body))
    }

    private fun lookupAdsbdb(callsign: String): RouteInfo? {
        val url = ADSBDB_CALLSIGN_URL.replace("{callsign}", callsign)
        val response = try {
            http.get(url)
        } catch (_: Exception) {
            return null
        }
        if (response.code == 404) return missRoute(callsign, source = "adsbdb")
        if (response.code >= 400) return null
        return parseAdsbdbPayload(parseJsonElement(response.body), callsign)
    }
}

private fun asDouble(value: Any?): Double? {
    return when (value) {
        null -> null
        is Double -> value
        is Float -> value.toDouble()
        is Int -> value.toDouble()
        is Long -> value.toDouble()
        is Number -> value.toDouble()
        else -> value.toString().toDoubleOrNull()
    }
}

@Suppress("unused")
private val zoneUtc = ZoneOffset.UTC
