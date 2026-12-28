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

class AuthAndDemoTest {
    @Test
    fun parseOfficialCredentialsJson() {
        val creds = parseCredentialsJson("""{"clientId":"demo-client","clientSecret":"demo-secret"}""")
        assertEquals("demo-client", creds.clientId)
        assertEquals("demo-secret", creds.clientSecret)
        assertFalse(creds.toString().contains("demo-secret"))
    }

    @Test
    fun parseAliasKeys() {
        val creds = parseCredentialsJson("""{"client_id":"alias-id","client_secret":"alias-secret"}""")
        assertEquals("alias-id", creds.clientId)
    }

    @Test(expected = CredentialsError::class)
    fun incompleteCredentials() {
        parseCredentialsJson("""{"clientId":"only-id"}""")
    }

    @Test
    fun tokenRefreshAndCache() {
        val http = FakeHttp()
        var now = 1000.0
        http.postFormHandler = { _, form, _ ->
            assertEquals("client_credentials", form["grant_type"])
            assertEquals("id", form["client_id"])
            assertEquals("secret", form["client_secret"])
            HttpResponse(200, """{"access_token":"tok-1","expires_in":1800}""")
        }
        val manager = TokenManager(
            OpenskyCredentials("id", "secret"),
            http,
            clock = { now },
        )
        assertEquals("tok-1", manager.getToken())
        assertEquals("Bearer tok-1", manager.headers()["Authorization"])
        now = 1100.0
        assertEquals("tok-1", manager.getToken())
        now = 2771.0
        http.postFormHandler = { _, _, _ -> HttpResponse(200, """{"access_token":"tok-2","expires_in":1800}""") }
        assertEquals("tok-2", manager.getToken())
    }

    @Test
    fun unconfiguredManagerReturnsNoToken() {
        val manager = TokenManager(http = FakeHttp())
        assertNull(manager.getToken())
        assertTrue(manager.headers().isEmpty())
    }

    @Test
    fun demoAircraftNearPortland() {
        val feed = DemoFeed(t0 = 0.0)
        val aircraft = feed.snapshot(now = 12.0)
        assertTrue(aircraft.size >= 8)
        val airborne = aircraft.filter { it.hasPosition && !it.onGround }
        assertTrue(airborne.size >= 6)
        for (ac in airborne) {
            val dist = haversineNm(DEFAULT_HOME_LAT, DEFAULT_HOME_LON, ac.latitude!!, ac.longitude!!)
            assertTrue(dist < 40.0)
            assertTrue(ac.displayCallsign.isNotEmpty())
        }
        val heli = aircraft.first { it.icao24 == "a8dheli" }
        assertEquals(8, heli.category)
        assertTrue(heli.isRotorcraft)
        val ground = aircraft.first { it.onGround }
        assertEquals("PDXOPS1", ground.callsign)
    }

    @Test
    fun sanitizeAndroidDefaults() {
        val clean = sanitizeSettings(RadarSettings())
        assertEquals(45.5898, clean.lat, 0.00001)
        assertEquals(-122.5951, clean.lon, 0.00001)
        assertEquals(9.0, clean.altM, 0.0)
        assertEquals(20.0, clean.radiusNm, 0.0)
        assertEquals("auto", clean.source)
        assertEquals(10.0, clean.intervalS, 0.0)
        assertFalse(clean.showGround)
        assertTrue(clean.sweep)
    }
}
