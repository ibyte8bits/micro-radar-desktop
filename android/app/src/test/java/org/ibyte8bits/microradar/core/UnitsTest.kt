/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class UnitsTest {
    @Test
    fun conversions() {
        assertEquals(3280.84, mToFt(1000.0), 0.1)
        assertEquals(194.384, mpsToKt(100.0), 0.02)
    }

    @Test
    fun formatters() {
        assertEquals("GND", formatAltitude(0.0, "aviation", onGround = true))
        assertTrue(formatAltitude(3048.0, "aviation").endsWith("ft"))
        assertTrue(formatSpeed(100.0, "metric").endsWith("km/h"))
        assertTrue(formatDistance(10.0, "aviation").endsWith("NM"))
        assertTrue(formatDistance(10.0, "metric").endsWith("km"))
    }

    @Test
    fun altitudeBandsAndTrend() {
        assertEquals("ground", altitudeBand(null, onGround = true))
        assertEquals("low", altitudeBand(100.0))
        assertEquals("↑", verticalTrend(3.0))
        assertEquals("↓", verticalTrend(-3.0))
        assertEquals("→", verticalTrend(0.1))
    }

    @Test
    fun defaultAndroidRadiusIsTwentyNm() {
        assertEquals(20.0, DEFAULT_RADIUS_NM, 0.0)
        assertEquals(AVIATION, normalizeUnits("aviation"))
        assertEquals(METRIC, normalizeUnits("metric"))
    }
}
