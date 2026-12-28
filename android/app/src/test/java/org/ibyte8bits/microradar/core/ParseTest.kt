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

class ParseTest {
    private val openskyRow = """
        ["a1b2c3","ASA214  ","United States",1710000000,1710000002,-122.70,45.50,3048.0,false,128.6,42.0,-4.5,null,3100.0,"3341",false,0,4]
    """.trimIndent()

    @Test
    fun openskyStateVector() {
        val ac = parseOpenskyState(parseJsonElement(openskyRow))
        assertNotNull(ac)
        ac!!
        assertEquals("a1b2c3", ac.icao24)
        assertEquals("ASA214", ac.callsign)
        assertEquals("United States", ac.originCountry)
        assertEquals(45.50, ac.latitude!!, 0.0001)
        assertEquals(-122.70, ac.longitude!!, 0.0001)
        assertEquals(3048.0, ac.baroAltitude!!, 0.0001)
        assertFalse(ac.onGround)
        assertEquals(128.6, ac.velocity!!, 0.0001)
        assertEquals(42.0, ac.trueTrack!!, 0.0001)
        assertEquals(-4.5, ac.verticalRate!!, 0.0001)
        assertEquals("3341", ac.squawk)
        assertEquals(4, ac.category)
        assertTrue(ac.hasPosition)
    }

    @Test
    fun openskyNullFields() {
        val ac = parseOpenskyState(parseJsonElement("""["abc123",null,null,null,1,null,null,null,false,null,null]"""))
        assertNotNull(ac)
        ac!!
        assertEquals("", ac.callsign)
        assertNull(ac.latitude)
        assertFalse(ac.hasPosition)
        assertEquals("ABC123", ac.displayCallsign)
    }

    @Test
    fun openskyPayload() {
        val payload = parseJsonElement("""{"time":1,"states":[$openskyRow,null,["short"]]}""")
        val aircraft = parseOpenskyPayload(payload)
        assertEquals(1, aircraft.size)
        assertEquals(emptyList<Aircraft>(), parseOpenskyPayload(parseJsonElement("""{"states":null}""")))
        assertEquals(emptyList<Aircraft>(), parseOpenskyPayload(parseJsonElement("[]")))
    }

    @Test
    fun adsbAircraft() {
        val item = parseJsonElement(
            """
            {
              "hex":"a7e2af","flight":"EJA607  ","r":"N607QS","t":"C68A",
              "alt_baro":7425,"alt_geom":7050,"gs":289.7,"track":329.27,
              "baro_rate":-1088,"squawk":"3233","category":"A2",
              "lat":45.370975,"lon":-122.714003
            }
            """.trimIndent(),
        )
        val ac = parseAdsbAircraft(item)
        assertNotNull(ac)
        ac!!
        assertEquals("a7e2af", ac.icao24)
        assertEquals("EJA607", ac.callsign)
        assertEquals("N607QS", ac.registration)
        assertEquals("C68A", ac.aircraftType)
        assertEquals(ftToM(7425.0), ac.baroAltitude!!, 0.001)
        assertEquals(ktToMps(289.7), ac.velocity!!, 0.001)
        assertEquals(329.27, ac.trueTrack!!, 0.0001)
        assertTrue(ac.verticalRate!! < 0)
        assertEquals(3, ac.category)
        assertFalse(ac.onGround)
    }

    @Test
    fun adsbRotorcraftCategory() {
        val ac = parseAdsbAircraft(parseJsonElement("""{"hex":"a8dheli","category":"A7","lat":45.5,"lon":-122.6}"""))
        assertNotNull(ac)
        assertEquals(8, ac!!.category)
        assertTrue(ac.isRotorcraft)
    }

    @Test
    fun adsbGroundString() {
        val ac = parseAdsbAircraft(
            parseJsonElement("""{"hex":"abc999","flight":"TAXI1","alt_baro":"ground","lat":45.5,"lon":-122.6}"""),
        )
        assertNotNull(ac)
        ac!!
        assertTrue(ac.onGround)
        assertEquals(0.0, ac.baroAltitude!!, 0.0)
    }

    @Test
    fun adsbPayloadAndTildeHex() {
        val payload = parseJsonElement(
            """{"ac":[{"hex":"~abc123","lat":45.4,"lon":-122.7,"alt_baro":1000},{"flight":"NOHEX"}],"total":2}""",
        )
        val aircraft = parseAdsbPayload(payload)
        assertEquals(1, aircraft.size)
        assertEquals("abc123", aircraft[0].icao24)
        assertEquals(emptyList<Aircraft>(), parseAdsbPayload(parseJsonElement("""{"aircraft":[]}""")))
    }
}
