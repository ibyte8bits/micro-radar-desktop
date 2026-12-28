/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RoutesTest {
    private val routeset = """
        [{
          "_airport_codes_iata":"SAN-PDX",
          "_airports":[
            {"iata":"SAN","icao":"KSAN","name":"San Diego International Airport","location":"San Diego","lat":32.7336,"lon":-117.1897},
            {"iata":"PDX","icao":"KPDX","name":"Portland International Airport","location":"Portland","lat":45.5898,"lon":-122.5951}
          ],
          "airport_codes":"KSAN-KPDX",
          "callsign":"SWA2371"
        }]
    """.trimIndent()

    private val adsbdb = """
        {"response":{"flightroute":{
          "callsign":"ASA670",
          "origin":{"iata_code":"PDX","icao_code":"KPDX","name":"Portland International Airport","municipality":"Portland","latitude":45.5898,"longitude":-122.5951},
          "destination":{"iata_code":"LAS","icao_code":"KLAS","name":"Harry Reid International Airport","municipality":"Las Vegas","latitude":36.0840,"longitude":-115.1537}
        }}}
    """.trimIndent()

    @Test
    fun normalizeIataAndUsIcao() {
        assertEquals("PDX", normalizeAirportCode("PDX"))
        assertEquals("PDX", normalizeAirportCode("KPDX"))
        assertEquals("PDX", normalizeAirportCode("kpdx"))
        assertEquals("PDX", normalizeAirportCode("KPDX", "PDX"))
        assertEquals("YVR", normalizeAirportCode("CYVR", "YVR"))
        assertEquals(UNKNOWN_AIRPORT, normalizeAirportCode("CYVR"))
        assertEquals(UNKNOWN_AIRPORT, normalizeAirportCode(""))
        assertEquals(UNKNOWN_AIRPORT, normalizeAirportCode(null))
        assertEquals(UNKNOWN_AIRPORT, normalizeAirportCode("unknown"))
    }

    @Test
    fun parseAdsblolRouteset() {
        val parsed = parseAdsblolRouteset(parseJsonElement(routeset))
        val route = parsed["SWA2371"]
        assertNotNull(route)
        assertEquals("SAN", route!!.origin)
        assertEquals("PDX", route.destination)
        assertEquals("San Diego International Airport", route.originName)
        assertTrue(route.resolved)
    }

    @Test
    fun parseAdsbdbPayload() {
        val route = parseAdsbdbPayload(parseJsonElement(adsbdb))
        assertNotNull(route)
        assertEquals("PDX", route!!.origin)
        assertEquals("LAS", route.destination)
        assertNull(parseAdsbdbPayload(parseJsonElement("""{"response":"unknown callsign"}""")))
    }

    @Test
    fun cacheTtlAndLookupSkip() {
        var now = 100.0
        val cache = RouteCache(ttlS = 10.0, missTtlS = 3.0, clock = { now })
        cache.put(RouteInfo("ASA670", "PDX", "LAS", source = "adsbdb"))
        assertNotNull(cache.get("asa670"))
        assertFalse(cache.needsLookup("ASA670"))
        now = 111.0
        assertNull(cache.get("ASA670"))
        cache.put(RouteInfo("N123AB", source = "none"))
        now = 113.0
        assertNotNull(cache.get("N123AB"))
        now = 115.0
        assertNull(cache.get("N123AB"))
    }

    @Test
    fun lookupUsesRoutesetThenAdsbdbFallback() {
        val http = FakeHttp()
        http.postJsonHandler = { _, _, _ -> HttpResponse(200, routeset) }
        http.getHandler = { _, _, _ -> HttpResponse(200, adsbdb) }
        val client = RouteLookupClient(http, cache = RouteCache(), adsbdbPauseMs = 0)
        val found = client.lookupMany(
            listOf(
                mapOf("callsign" to "SWA2371", "lat" to 45.5, "lng" to -122.7),
                mapOf("callsign" to "ASA670", "lat" to 45.6, "lng" to -122.6),
            ),
        )
        assertEquals("SAN", found["SWA2371"]!!.origin)
        assertEquals("PDX", found["ASA670"]!!.origin)
        assertEquals("LAS", found["ASA670"]!!.destination)
        assertEquals(1, http.postCount)
        assertEquals(1, http.getCount)
        client.lookupMany(listOf(mapOf("callsign" to "SWA2371", "lat" to 45.5, "lng" to -122.7)))
        assertEquals(1, http.postCount)
        assertEquals(1, http.getCount)
    }

    @Test
    fun backgroundPollDoesNotLookupRoutes() {
        val planes = listOf(mapOf("callsign" to "ASA670", "lat" to 45.5, "lng" to -122.7))
        assertEquals(emptyList<Map<String, Any?>>(), planesForBackgroundRouteLookup(planes))
        val selected = planeForSelectionLookup(planes[0])
        assertNotNull(selected)
        assertEquals("ASA670", selected!!["callsign"])
        assertNull(planeForSelectionLookup(mapOf("callsign" to "", "lat" to 45.5, "lng" to -122.7)))
    }

    @Test
    fun geographicFilterRejectsBogusRoutes() {
        val bogus = RouteInfo(
            "N123XX", "HPN", "ATL", source = "adsbdb",
            originLat = 41.0670, originLon = -73.7076, destLat = 33.6407, destLon = -84.4277,
        )
        val rejected = applyGeographicFilter(bogus, 45.5898, -122.5951)
        assertEquals(UNKNOWN_AIRPORT, rejected!!.origin)
        val local = RouteInfo(
            "AAL100", "PDX", "DFW", source = "adsb.lol",
            originLat = 45.5898, originLon = -122.5951, destLat = 32.8998, destLon = -97.0403,
        )
        val accepted = applyGeographicFilter(local, 45.5898, -122.5951)
        assertEquals("PDX", accepted!!.origin)
        assertEquals("DFW", accepted.destination)
    }
}

class FakeHttp : HttpClient {
    var getCount = 0
    var postCount = 0
    var getHandler: (String, Map<String, String>, Map<String, String>) -> HttpResponse =
        { _, _, _ -> HttpResponse(404, "") }
    var postJsonHandler: (String, String, Map<String, String>) -> HttpResponse =
        { _, _, _ -> HttpResponse(404, "") }
    var postFormHandler: (String, Map<String, String>, Map<String, String>) -> HttpResponse =
        { _, _, _ -> HttpResponse(404, "") }

    override fun get(url: String, params: Map<String, String>, headers: Map<String, String>): HttpResponse {
        getCount += 1
        return getHandler(url, params, headers)
    }

    override fun postForm(url: String, form: Map<String, String>, headers: Map<String, String>): HttpResponse {
        return postFormHandler(url, form, headers)
    }

    override fun postJson(url: String, json: String, headers: Map<String, String>): HttpResponse {
        postCount += 1
        return postJsonHandler(url, json, headers)
    }
}
