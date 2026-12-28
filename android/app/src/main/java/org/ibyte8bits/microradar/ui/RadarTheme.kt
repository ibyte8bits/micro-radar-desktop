/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * Dark radar colour palette inspired by micro-radar-CYD.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.ui

import androidx.compose.material3.darkColorScheme
import androidx.compose.ui.graphics.Color

val Bg = Color(0xFF020805)
val Panel = Color(0xFF07140C)
val PanelAlt = Color(0xFF0B1C12)
val RadarBg = Color(0xFF031208)
val RingOuter = Color(0xFF00C800)
val RingMid = Color(0xFF007000)
val RingInner = Color(0xFF004000)
val Crosshair = Color(0xFF0A3A18)
val Sweep = Color(0xFF1CFF4A)
val Home = Color(0xFF7CFF7C)
val Text = Color(0xFFB6F5C0)
val TextDim = Color(0xFF5F9A6C)
val TextBright = Color(0xFFE8FFE9)
val Accent = Color(0xFF39FF6A)
val Select = Color(0xFFFFE066)
val Warn = Color(0xFFFFB347)
val Error = Color(0xFFFF6B6B)
val Button = Color(0xFF12351C)
val ButtonActive = Color(0xFF1D5A2E)
val EntryBg = Color(0xFF041008)
val TableBg = Color(0xFF06140B)
val TableSel = Color(0xFF1B4D28)
val StatusBg = Color(0xFF041008)

val RadarColorScheme = darkColorScheme(
    primary = Accent,
    onPrimary = Bg,
    background = Bg,
    onBackground = Text,
    surface = Panel,
    onSurface = Text,
    secondary = Accent,
    error = Error,
)
