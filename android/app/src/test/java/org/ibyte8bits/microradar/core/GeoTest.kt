/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class GeoTest {
    private val pdx = 45.5898 to -122.5951
    private val hio = 45.5404 to -122.9498

    @Test
    fun haversinePdxToHio() {
        val dist = haversineNm(pdx.first, pdx.second, hio.first, hio.second)
        assertTrue(dist > 13.0)
        assertTrue(dist < 17.0)
    }

    @Test
    fun zeroDistance() {
        assertEquals(0.0, haversineNm(45.0, -122.0, 45.0, -122.0), 1e-6)
    }

    @Test
    fun bearingNorthAndEast() {
        val north = destinationPoint(45.0, -122.0, 0.0, 10.0)
        val east = destinationPoint(45.0, -122.0, 90.0, 10.0)
        assertEquals(0.0, initialBearingDeg(45.0, -122.0, north.first, north.second), 0.5)
        assertEquals(90.0, initialBearingDeg(45.0, -122.0, east.first, east.second), 0.5)
        assertTrue(north.first > 45.0)
        assertTrue(east.second > -122.0)
    }

    @Test
    fun destinationRoundtripDistance() {
        val dest = destinationPoint(pdx.first, pdx.second, 217.0, 25.0)
        val dist = haversineNm(pdx.first, pdx.second, dest.first, dest.second)
        assertEquals(25.0, dist, 0.05)
        val bearing = initialBearingDeg(pdx.first, pdx.second, dest.first, dest.second)
        assertEquals(217.0, bearing, 0.6)
    }

    @Test
    fun normalizeHeadingWraps() {
        assertEquals(350.0, normalizeHeading(-10.0), 0.0001)
        assertEquals(10.0, normalizeHeading(370.0), 0.0001)
        assertEquals(0.0, normalizeHeading(360.0), 0.0001)
    }

    @Test
    fun bboxCoversRadius() {
        val box = bboxForRadius(pdx.first, pdx.second, 25.0)
        assertTrue(box.lamin < pdx.first)
        assertTrue(box.lamax > pdx.first)
        assertTrue(box.lomin < pdx.second)
        assertTrue(box.lomax > pdx.second)
        val north = destinationPoint(pdx.first, pdx.second, 0.0, 25.0)
        assertTrue(north.first >= box.lamin)
        assertTrue(north.first <= box.lamax)
    }

    @Test
    fun projectToRadarNorthAndEast() {
        val north = destinationPoint(pdx.first, pdx.second, 0.0, 12.5)
        val east = destinationPoint(pdx.first, pdx.second, 90.0, 12.5)
        val n = projectToRadar(pdx.first, pdx.second, north.first, north.second, 25.0, 100.0, 100.0, 80.0)
        assertEquals(12.5, n.distanceNm, 0.05)
        assertEquals(0.0, n.bearingDeg, 0.6)
        assertEquals(100.0, n.x, 1.0)
        assertTrue(n.y < 100.0)
        val e = projectToRadar(pdx.first, pdx.second, east.first, east.second, 25.0, 100.0, 100.0, 80.0)
        assertEquals(90.0, e.bearingDeg, 0.6)
        assertTrue(e.x > 100.0)
        assertEquals(100.0, e.y, 1.0)
    }

    @Test
    fun predictPositionMovesAlongTrack() {
        val moved = predictPosition(pdx.first, pdx.second, 90.0, 360.0, 10.0)
        val dist = haversineNm(pdx.first, pdx.second, moved.first, moved.second)
        assertEquals(1.0, dist, 0.05)
        assertTrue(moved.second > pdx.second)
    }

    @Test
    fun compassLabels() {
        assertEquals("N", compassLabel(0.0))
        assertEquals("E", compassLabel(90.0))
        assertEquals("S", compassLabel(180.0))
        assertEquals("W", compassLabel(270.0))
        assertEquals("NE", compassLabel(44.0))
    }

    @Test
    fun routePlausibilityAtPortland() {
        val hpn = 41.0670 to -73.7076
        val atl = 33.6407 to -84.4277
        val dfw = 32.8998 to -97.0403
        val oak = 37.7213 to -122.2208
        val sea = 47.4502 to -122.3088
        val sfo = 37.6213 to -122.3790
        assertFalse(routeIsPlausible(pdx.first, pdx.second, hpn.first, hpn.second, atl.first, atl.second))
        assertTrue(routeIsPlausible(pdx.first, pdx.second, pdx.first, pdx.second, dfw.first, dfw.second))
        assertTrue(routeIsPlausible(pdx.first, pdx.second, oak.first, oak.second, pdx.first, pdx.second))
        assertTrue(routeIsPlausible(pdx.first, pdx.second, sea.first, sea.second, sfo.first, sfo.second))
    }
}
