/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import org.ibyte8bits.microradar.core.METRIC
import org.ibyte8bits.microradar.core.formatRange
import org.ibyte8bits.microradar.core.nmToDisplayRange
import org.ibyte8bits.microradar.core.rangePresets
import org.ibyte8bits.microradar.core.displayRangeToNm

@Composable
fun RadarApp(viewModel: RadarViewModel) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    if (state.showSettings) {
        SettingsScreen(
            state = state,
            onCancel = viewModel::closeSettings,
            onSave = viewModel::saveSettings,
            onImportCredentials = viewModel::importCredentialsJson,
        )
        return
    }
    val home = viewModel.currentHome(state.settings)
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(Bg),
    ) {
        HeaderBar(state, viewModel)
        BoxWithConstraints(modifier = Modifier.weight(1f).fillMaxWidth()) {
            val landscape = maxWidth > maxHeight
            if (landscape) {
                Row(Modifier.fillMaxSize().padding(horizontal = 8.dp)) {
                    RadarPane(state, home, viewModel, Modifier.weight(1.15f).fillMaxHeight())
                    Spacer(Modifier.width(8.dp))
                    SidePane(state, viewModel, Modifier.weight(1f).fillMaxHeight())
                }
            } else {
                Column(Modifier.fillMaxSize().padding(horizontal = 8.dp)) {
                    RadarPane(state, home, viewModel, Modifier.weight(1.15f).fillMaxWidth())
                    SidePane(state, viewModel, Modifier.weight(1f).fillMaxWidth())
                }
            }
        }
        StatusBanner(state)
    }
}

@Composable
private fun HeaderBar(state: RadarUiState, viewModel: RadarViewModel) {
    Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp)) {
        Text("Flight Tracker", color = Accent, fontSize = 22.sp, fontWeight = FontWeight.Bold)
        Text("micro-radar  ·  inspired by micro-radar-CYD", color = TextDim, fontSize = 12.sp)
        Spacer(Modifier.height(8.dp))
        Row(
            modifier = Modifier.horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("Range", color = TextDim, fontSize = 12.sp)
            val presets = rangePresets(state.settings.units)
            val current = nmToDisplayRange(state.settings.radiusNm, state.settings.units)
            presets.forEach { value ->
                val selected = kotlin.math.abs(value - current) < 0.6
                SmallButton(
                    text = "${value.toInt()} ${if (state.settings.units == METRIC) "km" else "NM"}",
                    active = selected,
                ) {
                    viewModel.setRadiusNm(displayRangeToNm(value, state.settings.units))
                }
            }
            SmallButton(if (state.settings.units == METRIC) "m / km/h / km" else "ft / kt / NM") {
                viewModel.toggleUnits()
            }
            SmallButton(if (state.paused) "Resume" else "Pause") { viewModel.togglePause() }
            SmallButton("Refresh") { viewModel.requestRefresh() }
            SmallButton("Settings") { viewModel.openSettings() }
        }
    }
}

@Composable
private fun RadarPane(
    state: RadarUiState,
    home: Pair<Double, Double>,
    viewModel: RadarViewModel,
    modifier: Modifier,
) {
    Box(modifier.background(RadarBg)) {
        RadarScope(
            homeLat = home.first,
            homeLon = home.second,
            radiusNm = state.settings.radiusNm,
            units = state.settings.units,
            showSweep = state.settings.sweep,
            showLabels = state.settings.labels,
            showTrails = state.settings.trails,
            tracked = state.tracked,
            selectedIcao = state.selectedIcao,
            onSelect = viewModel::selectAircraft,
        )
    }
}

@Composable
private fun SidePane(state: RadarUiState, viewModel: RadarViewModel, modifier: Modifier) {
    Column(modifier.background(Panel).padding(6.dp)) {
        Text(
            "Nearby aircraft",
            color = Accent,
            fontWeight = FontWeight.Bold,
            modifier = Modifier.padding(horizontal = 6.dp, vertical = 4.dp),
        )
        AircraftTable(state, viewModel, Modifier.weight(1f).fillMaxWidth())
        Column(
            Modifier
                .fillMaxWidth()
                .background(PanelAlt)
                .padding(8.dp)
                .verticalScroll(rememberScrollState()),
        ) {
            Text("Selected flight", color = Accent, fontWeight = FontWeight.Bold, fontSize = 13.sp)
            Text(
                state.detailsText,
                color = Text,
                fontFamily = FontFamily.Monospace,
                fontSize = 12.sp,
                modifier = Modifier.padding(top = 4.dp),
            )
        }
        Row(
            Modifier.fillMaxWidth().padding(top = 4.dp, start = 4.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            LegendDot("GND", 0xFF9AA0A6)
            LegendDot("<2k", 0xFFFF7A45)
            LegendDot("<10k", 0xFFFFD24A)
            LegendDot("<20k", 0xFF7DFF6B)
            LegendDot("<30k", 0xFF4AD2FF)
            LegendDot("30k+", 0xFFD28CFF)
        }
    }
}

@Composable
private fun LegendDot(label: String, argb: Long) {
    Text("● $label", color = androidx.compose.ui.graphics.Color(argb), fontSize = 10.sp)
}

@Composable
private fun AircraftTable(state: RadarUiState, viewModel: RadarViewModel, modifier: Modifier) {
    Column(modifier.background(TableBg)) {
        Row(
            Modifier
                .fillMaxWidth()
                .background(PanelAlt)
                .padding(horizontal = 6.dp, vertical = 4.dp),
        ) {
            HeaderCell("Callsign", 1.3f, state, viewModel, "callsign")
            HeaderCell("Orig", 0.7f, state, viewModel, "orig")
            HeaderCell("Dest", 0.7f, state, viewModel, "dest")
            HeaderCell("Alt", 0.9f, state, viewModel, "alt")
            HeaderCell("Speed", 0.9f, state, viewModel, "spd")
            HeaderCell("Hdg", 0.6f, state, viewModel, "hdg")
        }
        LazyColumn(Modifier.fillMaxSize()) {
            items(state.rows, key = { it.icao }) { row ->
                val selected = row.icao == state.selectedIcao
                Row(
                    Modifier
                        .fillMaxWidth()
                        .background(if (selected) TableSel else TableBg)
                        .clickable { viewModel.selectAircraft(row.icao) }
                        .padding(horizontal = 6.dp, vertical = 6.dp),
                ) {
                    Cell(row.callsign, 1.3f, selected)
                    Cell(row.orig, 0.7f, selected)
                    Cell(row.dest, 0.7f, selected)
                    Cell(row.alt, 0.9f, selected)
                    Cell(row.spd, 0.9f, selected)
                    Cell(row.hdg, 0.6f, selected)
                }
            }
        }
    }
}

@Composable
private fun androidx.compose.foundation.layout.RowScope.HeaderCell(
    title: String,
    weight: Float,
    state: RadarUiState,
    viewModel: RadarViewModel,
    column: String,
) {
    val marker = if (state.sortColumn == column) if (state.sortReverse) " ↓" else " ↑" else ""
    Text(
        title + marker,
        color = Accent,
        fontFamily = FontFamily.Monospace,
        fontWeight = FontWeight.Bold,
        fontSize = 11.sp,
        modifier = Modifier.weight(weight).clickable { viewModel.sortBy(column) },
    )
}

@Composable
private fun androidx.compose.foundation.layout.RowScope.Cell(text: String, weight: Float, selected: Boolean) {
    Text(
        text,
        color = if (selected) TextBright else Text,
        fontFamily = FontFamily.Monospace,
        fontSize = 11.sp,
        modifier = Modifier.weight(weight),
        maxLines = 1,
    )
}

@Composable
private fun StatusBanner(state: RadarUiState) {
    val color = when {
        state.lastError.isNotEmpty() -> Error
        state.paused -> Warn
        else -> Text
    }
    Text(
        state.statusText,
        color = color,
        fontFamily = FontFamily.Monospace,
        fontSize = 11.sp,
        modifier = Modifier
            .fillMaxWidth()
            .background(StatusBg)
            .padding(horizontal = 10.dp, vertical = 8.dp),
    )
}

@Composable
fun SmallButton(text: String, active: Boolean = false, onClick: () -> Unit) {
    Button(
        onClick = onClick,
        colors = ButtonDefaults.buttonColors(
            containerColor = if (active) ButtonActive else Button,
            contentColor = TextBright,
        ),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 10.dp, vertical = 4.dp),
    ) {
        Text(text, fontSize = 12.sp)
    }
}

@Suppress("unused")
private fun unusedRange(state: RadarUiState) = formatRange(state.settings.radiusNm, state.settings.units)
