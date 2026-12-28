/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * Radar canvas: rings, sweep, aircraft icons, trails, and hit testing.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.sp
import org.ibyte8bits.microradar.core.TrackedAircraft
import org.ibyte8bits.microradar.core.altitudeColorArgb
import org.ibyte8bits.microradar.core.formatAltitude
import org.ibyte8bits.microradar.core.mpsToKt
import org.ibyte8bits.microradar.core.normalizeHeading
import org.ibyte8bits.microradar.core.predictPosition
import org.ibyte8bits.microradar.core.projectToRadar
import org.ibyte8bits.microradar.core.verticalTrend
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin

private val PLANE_SHAPE = listOf(
    0.0f to -11.0f,
    2.2f to -4.0f,
    10.0f to 1.5f,
    10.0f to 3.6f,
    2.4f to 2.2f,
    2.0f to 7.0f,
    5.0f to 9.2f,
    5.0f to 10.6f,
    0.0f to 9.0f,
    -5.0f to 10.6f,
    -5.0f to 9.2f,
    -2.0f to 7.0f,
    -2.4f to 2.2f,
    -10.0f to 3.6f,
    -10.0f to 1.5f,
    -2.2f to -4.0f,
)

@Composable
fun RadarScope(
    homeLat: Double,
    homeLon: Double,
    radiusNm: Double,
    units: String,
    showSweep: Boolean,
    showLabels: Boolean,
    showTrails: Boolean,
    tracked: Map<String, TrackedAircraft>,
    selectedIcao: String?,
    onSelect: (String?) -> Unit,
    modifier: Modifier = Modifier,
) {
    var sweepDeg by remember { mutableFloatStateOf(0f) }
    LaunchedEffect(showSweep) {
        var last = 0L
        while (true) {
            withFrameNanos { now ->
                if (last != 0L) {
                    val dt = (now - last) / 1_000_000_000.0
                    sweepDeg = normalizeHeading(sweepDeg + dt * 45.0).toFloat()
                }
                last = now
            }
        }
    }
    val measurer = rememberTextMeasurer()
    val hitPoints = remember { mutableMapOf<String, Offset>() }

    Canvas(
        modifier = modifier
            .fillMaxSize()
            .pointerInput(tracked, selectedIcao) {
                detectTapGestures { tap ->
                    var nearest: String? = null
                    var best = 48f
                    for ((icao, point) in hitPoints) {
                        val dist = hypot(tap.x - point.x, tap.y - point.y)
                        if (dist < best) {
                            best = dist
                            nearest = icao
                        }
                    }
                    onSelect(nearest)
                }
            },
    ) {
        hitPoints.clear()
        val width = size.width
        val height = size.height
        if (width < 10f || height < 10f) return@Canvas
        val cx = width / 2f
        val cy = height / 2f
        val radius = max(20f, min(width, height) / 2f - 36f)

        drawCircle(RadarBg, radius = radius, center = Offset(cx, cy))
        drawCircle(RingOuter, radius = radius, center = Offset(cx, cy), style = Stroke(width = 3f))
        drawRings(cx, cy, radius, radiusNm, units, measurer)
        drawCrosshairs(cx, cy, radius)
        drawCompass(cx, cy, radius, measurer)
        if (showSweep) drawSweep(cx, cy, radius, sweepDeg)
        drawHome(cx, cy, measurer)

        val now = System.currentTimeMillis() / 1000.0
        val items = tracked.entries.sortedBy { it.key == selectedIcao }
        val labelBoxes = mutableListOf<FloatArray>()
        for ((icao, aircraft) in items) {
            drawAircraft(
                icao = icao,
                tracked = aircraft,
                now = now,
                homeLat = homeLat,
                homeLon = homeLon,
                radiusNm = radiusNm,
                units = units,
                showLabels = showLabels,
                showTrails = showTrails,
                selected = icao == selectedIcao,
                cx = cx,
                cy = cy,
                radius = radius,
                measurer = measurer,
                labelBoxes = labelBoxes,
                hitPoints = hitPoints,
            )
        }
    }
}

private fun DrawScope.drawRings(
    cx: Float,
    cy: Float,
    radius: Float,
    radiusNm: Double,
    units: String,
    measurer: androidx.compose.ui.text.TextMeasurer,
) {
    val rings = listOf(
        Triple(radius / 3f, RingInner, 1.5f),
        Triple(radius * 2f / 3f, RingMid, 1.5f),
        Triple(radius, RingOuter, 3f),
    )
    val style = TextStyle(color = TextDim, fontSize = 10.sp, fontFamily = FontFamily.Monospace)
    for ((ringR, color, width) in rings) {
        drawCircle(color, radius = ringR, center = Offset(cx, cy), style = Stroke(width = width))
        val labelNm = radiusNm * (ringR / radius)
        val text = if (units == "metric") {
            "${(labelNm * 1.852).toInt()} km"
        } else {
            "${labelNm.toInt()} NM"
        }
        val layout = measurer.measure(text, style)
        drawText(layout, topLeft = Offset(cx + 8f, cy - ringR + 4f))
    }
}

private fun DrawScope.drawCrosshairs(cx: Float, cy: Float, radius: Float) {
    drawLine(Crosshair, Offset(cx, cy - radius), Offset(cx, cy + radius), strokeWidth = 1.5f)
    drawLine(Crosshair, Offset(cx - radius, cy), Offset(cx + radius, cy), strokeWidth = 1.5f)
    val diag = radius * 0.98f
    for (angle in listOf(45.0, 135.0, 225.0, 315.0)) {
        val theta = Math.toRadians(angle)
        val x = cx + diag * sin(theta).toFloat()
        val y = cy - diag * cos(theta).toFloat()
        drawLine(Color(0xFF072414), Offset(cx, cy), Offset(x, y), strokeWidth = 1f)
    }
}

private fun DrawScope.drawCompass(
    cx: Float,
    cy: Float,
    radius: Float,
    measurer: androidx.compose.ui.text.TextMeasurer,
) {
    val style = TextStyle(
        color = Accent,
        fontSize = 12.sp,
        fontWeight = FontWeight.Bold,
        fontFamily = FontFamily.SansSerif,
    )
    val labels = listOf("N" to 0.0, "E" to 90.0, "S" to 180.0, "W" to 270.0)
    for ((text, angle) in labels) {
        val theta = Math.toRadians(angle)
        val inner = radius - 2f
        val outer = radius + 12f
        drawLine(
            Accent,
            Offset(cx + inner * sin(theta).toFloat(), cy - inner * cos(theta).toFloat()),
            Offset(cx + outer * sin(theta).toFloat(), cy - outer * cos(theta).toFloat()),
            strokeWidth = 3f,
        )
        val layout = measurer.measure(text, style)
        val lx = cx + (radius + 24f) * sin(theta).toFloat() - layout.size.width / 2f
        val ly = cy - (radius + 24f) * cos(theta).toFloat() - layout.size.height / 2f
        drawText(layout, topLeft = Offset(lx, ly))
    }
    for (angle in 0 until 360 step 30) {
        if (angle % 90 == 0) continue
        val theta = Math.toRadians(angle.toDouble())
        drawLine(
            RingMid,
            Offset(cx + (radius - 8f) * sin(theta).toFloat(), cy - (radius - 8f) * cos(theta).toFloat()),
            Offset(cx + radius * sin(theta).toFloat(), cy - radius * cos(theta).toFloat()),
            strokeWidth = 2f,
        )
    }
}

private fun DrawScope.drawSweep(cx: Float, cy: Float, radius: Float, sweepDeg: Float) {
    for (i in 18 downTo 1) {
        val angle = normalizeHeading(sweepDeg - i * 2.2)
        val theta = Math.toRadians(angle)
        val shade = 20 + (90 * (1.0 - i / 18.0)).toInt()
        val color = Color(0xFF000000.toInt() or (shade shl 8) or 0x18)
        drawLine(
            color,
            Offset(cx, cy),
            Offset(cx + radius * sin(theta).toFloat(), cy - radius * cos(theta).toFloat()),
            strokeWidth = 2f,
        )
    }
    val theta = Math.toRadians(sweepDeg.toDouble())
    drawLine(
        Sweep,
        Offset(cx, cy),
        Offset(cx + radius * sin(theta).toFloat(), cy - radius * cos(theta).toFloat()),
        strokeWidth = 3f,
        cap = StrokeCap.Round,
    )
}

private fun DrawScope.drawHome(
    cx: Float,
    cy: Float,
    measurer: androidx.compose.ui.text.TextMeasurer,
) {
    drawCircle(Home, radius = 6f, center = Offset(cx, cy), style = Stroke(width = 2.5f))
    drawLine(Home, Offset(cx - 11f, cy), Offset(cx + 11f, cy), strokeWidth = 2f)
    drawLine(Home, Offset(cx, cy - 11f), Offset(cx, cy + 11f), strokeWidth = 2f)
    val layout = measurer.measure(
        "HOME",
        TextStyle(color = Home, fontSize = 10.sp, fontFamily = FontFamily.SansSerif),
    )
    drawText(layout, topLeft = Offset(cx + 14f, cy + 8f))
}

private fun displayPosition(tracked: TrackedAircraft, now: Double): Pair<Double, Double>? {
    val state = tracked.state
    if (!state.hasPosition) return null
    var lat = state.latitude!!
    var lon = state.longitude!!
    val elapsed = max(0.0, now - tracked.lastSeen)
    if (
        !state.onGround &&
        state.trueTrack != null &&
        state.velocity != null &&
        elapsed < 20.0
    ) {
        val predicted = predictPosition(lat, lon, state.trueTrack, mpsToKt(state.velocity), elapsed)
        lat = predicted.first
        lon = predicted.second
    }
    return lat to lon
}

private fun DrawScope.drawAircraft(
    icao: String,
    tracked: TrackedAircraft,
    now: Double,
    homeLat: Double,
    homeLon: Double,
    radiusNm: Double,
    units: String,
    showLabels: Boolean,
    showTrails: Boolean,
    selected: Boolean,
    cx: Float,
    cy: Float,
    radius: Float,
    measurer: androidx.compose.ui.text.TextMeasurer,
    labelBoxes: MutableList<FloatArray>,
    hitPoints: MutableMap<String, Offset>,
) {
    val pos = displayPosition(tracked, now) ?: return
    val projected = projectToRadar(homeLat, homeLon, pos.first, pos.second, radiusNm, cx.toDouble(), cy.toDouble(), radius.toDouble())
    if (projected.distanceNm > radiusNm * 1.02) return
    val x = projected.x.toFloat()
    val y = projected.y.toFloat()
    val state = tracked.state
    val color = Color(altitudeColorArgb(state.altitudeM, state.onGround))

    if (showTrails && tracked.trail.isNotEmpty()) {
        val trail = tracked.trail.takeLast(16)
        val points = mutableListOf<Triple<Float, Float, Int>>()
        trail.forEachIndexed { idx, point ->
            val tp = projectToRadar(
                homeLat, homeLon, point.lat, point.lon, radiusNm,
                cx.toDouble(), cy.toDouble(), radius.toDouble(),
            )
            if (tp.distanceNm <= radiusNm * 1.05) {
                points += Triple(tp.x.toFloat(), tp.y.toFloat(), idx)
            }
        }
        for (i in 1 until points.size) {
            val fade = points[i].third / max(1, points.size - 1).toFloat()
            val trailColor = fadeColor(color, 0.35f + 0.65f * fade)
            drawLine(
                trailColor,
                Offset(points[i - 1].first, points[i - 1].second),
                Offset(points[i].first, points[i].second),
                strokeWidth = 3f,
            )
        }
    }

    val heading = (state.trueTrack ?: 0.0).toFloat()
    val scale = if (selected) 1.15f else 1.0f
    if (state.isRotorcraft) {
        drawRotorcraft(x, y, heading, color, scale)
    } else {
        rotate(heading, Offset(x, y)) {
            val path = Path()
            PLANE_SHAPE.forEachIndexed { index, (px, py) ->
                val sx = x + px * scale
                val sy = y + py * scale
                if (index == 0) path.moveTo(sx, sy) else path.lineTo(sx, sy)
            }
            path.close()
            drawPath(path, color)
            drawPath(path, if (selected) TextBright else color, style = Stroke(width = 1.2f))
        }
    }

    if (selected) {
        drawCircle(Select, radius = 18f, center = Offset(x, y), style = Stroke(width = 2.5f))
    }

    if (showLabels || selected) {
        val alt = formatAltitude(state.altitudeM, units, state.onGround)
        val trend = verticalTrend(state.verticalRate)
        val label = "${state.displayCallsign}\n$alt $trend"
        val style = TextStyle(
            color = if (selected) Select else color,
            fontSize = 10.sp,
            fontFamily = FontFamily.Monospace,
        )
        val layout = measurer.measure(label, style)
        val placed = placeLabel(x, y, layout.size.width.toFloat(), layout.size.height.toFloat(), labelBoxes)
        drawText(layout, topLeft = Offset(placed.first, placed.second))
    }
    hitPoints[icao] = Offset(x, y)
}

private fun DrawScope.drawRotorcraft(x: Float, y: Float, heading: Float, color: Color, scale: Float) {
    val r = 7f * scale
    drawCircle(color, radius = r, center = Offset(x, y), style = Stroke(width = 2.5f))
    val theta = Math.toRadians(heading.toDouble())
    drawLine(
        color,
        Offset(x, y),
        Offset(x + (sin(theta) * 14.0 * scale).toFloat(), y - (cos(theta) * 14.0 * scale).toFloat()),
        strokeWidth = 2.5f,
    )
    drawLine(color, Offset(x - 10f * scale, y), Offset(x + 10f * scale, y), strokeWidth = 2.5f)
}

private fun fadeColor(color: Color, factor: Float): Color {
    val f = factor.coerceIn(0.15f, 1f)
    return Color(color.red * f, color.green * f, color.blue * f, color.alpha)
}

private fun placeLabel(
    x: Float,
    y: Float,
    width: Float,
    height: Float,
    boxes: MutableList<FloatArray>,
): Pair<Float, Float> {
    val candidates = listOf(
        x + 14f to y + 10f,
        x + 14f to y - height - 4f,
        x - width - 14f to y + 10f,
        x - width - 14f to y - height - 4f,
        x + 14f to y + 30f,
        x + 14f to y - height - 24f,
        x - width - 14f to y + 30f,
        x - width - 14f to y - height - 24f,
    )
    for ((lx, ly) in candidates) {
        val box = floatArrayOf(lx, ly, lx + width, ly + height)
        if (boxes.none { overlaps(box, it) }) {
            boxes += box
            return lx to ly
        }
    }
    val fallback = candidates.first()
    boxes += floatArrayOf(fallback.first, fallback.second, fallback.first + width, fallback.second + height)
    return fallback
}

private fun overlaps(a: FloatArray, b: FloatArray): Boolean {
    return !(a[2] < b[0] || a[0] > b[2] || a[3] < b[1] || a[1] > b[3])
}
