/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.ui

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.ibyte8bits.microradar.core.AVIATION
import org.ibyte8bits.microradar.core.METRIC
import org.ibyte8bits.microradar.core.RadarSettings
import org.ibyte8bits.microradar.core.VALID_SOURCES
import org.ibyte8bits.microradar.core.displayRangeToNm
import org.ibyte8bits.microradar.core.nmToDisplayRange

@Composable
fun SettingsScreen(
    state: RadarUiState,
    onCancel: () -> Unit,
    onSave: (RadarSettings, String, String, String) -> Unit,
    onImportCredentials: (String) -> Unit,
) {
    val settings = state.settings
    var lat by remember { mutableStateOf("%.4f".format(settings.lat)) }
    var lon by remember { mutableStateOf("%.4f".format(settings.lon)) }
    var alt by remember { mutableStateOf("%.0f".format(settings.altM)) }
    var radius by remember {
        mutableStateOf("%.0f".format(nmToDisplayRange(settings.radiusNm, settings.units)))
    }
    var interval by remember { mutableStateOf("%.0f".format(settings.intervalS)) }
    var source by remember { mutableStateOf(settings.source) }
    var units by remember { mutableStateOf(settings.units) }
    var sweep by remember { mutableStateOf(settings.sweep) }
    var labels by remember { mutableStateOf(settings.labels) }
    var trails by remember { mutableStateOf(settings.trails) }
    var showGround by remember { mutableStateOf(settings.showGround) }
    var useGps by remember { mutableStateOf(settings.useGps) }
    var clientId by remember { mutableStateOf(state.openskyClientId) }
    var clientSecret by remember { mutableStateOf("") }
    var flightaware by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    val context = LocalContext.current
    val importer = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        try {
            val text = context.contentResolver.openInputStream(uri)?.bufferedReader()?.use { it.readText() }.orEmpty()
            onImportCredentials(text)
        } catch (_: Exception) {
            error = "Could not read credentials.json"
        }
    }

    Column(
        Modifier
            .fillMaxSize()
            .background(Panel)
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
    ) {
        Text("Radar Settings", color = Accent, fontSize = 22.sp)
        Spacer(Modifier.height(12.dp))
        ToggleRow("Use phone GPS", useGps) { useGps = it }
        Field("Home latitude", lat) { lat = it }
        Field("Home longitude", lon) { lon = it }
        Field("Home altitude (m)", alt) { alt = it }
        Field("Radar range (${if (units == METRIC) "km" else "NM"})", radius) { radius = it }
        Field("Poll interval (s)", interval) { interval = it }

        Text("Source", color = Text, modifier = Modifier.padding(top = 8.dp))
        Row(Modifier.padding(vertical = 4.dp)) {
            VALID_SOURCES.forEach { option ->
                SmallButton(option, active = source == option) { source = option }
                Spacer(Modifier.padding(2.dp))
            }
        }
        Text("Units", color = Text, modifier = Modifier.padding(top = 8.dp))
        Row {
            SmallButton("aviation", active = units == AVIATION) { units = AVIATION }
            Spacer(Modifier.padding(4.dp))
            SmallButton("metric", active = units == METRIC) { units = METRIC }
        }

        ToggleRow("Radar sweep", sweep) { sweep = it }
        ToggleRow("Aircraft labels", labels) { labels = it }
        ToggleRow("Position trails", trails) { trails = it }
        ToggleRow("Show ground traffic", showGround) { showGround = it }

        Spacer(Modifier.height(8.dp))
        Text("OpenSky client ID", color = Text)
        Field("", clientId) { clientId = it }
        Text("OpenSky client secret", color = Text)
        OutlinedTextField(
            value = clientSecret,
            onValueChange = { clientSecret = it },
            modifier = Modifier.fillMaxWidth(),
            visualTransformation = PasswordVisualTransformation(),
            placeholder = {
                Text(if (state.credentialsConfigured) "unchanged" else "client secret", color = TextDim)
            },
            colors = fieldColors(),
        )
        Spacer(Modifier.height(8.dp))
        SmallButton("Import credentials.json") {
            importer.launch(arrayOf("application/json", "text/plain", "*/*"))
        }
        if (state.credentialNotice.isNotEmpty()) {
            Text(state.credentialNotice, color = Accent, fontSize = 12.sp, modifier = Modifier.padding(top = 4.dp))
        }

        Spacer(Modifier.height(8.dp))
        Text("FlightAware API key (optional)", color = Text)
        OutlinedTextField(
            value = flightaware,
            onValueChange = { flightaware = it },
            modifier = Modifier.fillMaxWidth(),
            visualTransformation = PasswordVisualTransformation(),
            placeholder = {
                Text(if (state.flightawareConfigured) "unchanged" else "optional", color = TextDim)
            },
            colors = fieldColors(),
        )
        Text(
            "Credentials stay on this device in encrypted storage and are never logged.",
            color = TextDim,
            fontSize = 12.sp,
            modifier = Modifier.padding(top = 8.dp),
        )
        if (error.isNotEmpty()) {
            Text(error, color = Error, modifier = Modifier.padding(top = 6.dp))
        }
        Spacer(Modifier.height(16.dp))
        Row {
            SmallButton("Cancel", onClick = onCancel)
            Spacer(Modifier.padding(6.dp))
            SmallButton("Save") {
                try {
                    val parsedLat = lat.toDouble()
                    val parsedLon = lon.toDouble()
                    val parsedAlt = alt.toDouble()
                    val parsedRadius = radius.toDouble()
                    val parsedInterval = interval.toDouble()
                    onSave(
                        settings.copy(
                            lat = parsedLat,
                            lon = parsedLon,
                            altM = parsedAlt,
                            radiusNm = displayRangeToNm(parsedRadius, units),
                            source = source,
                            demo = source == "demo",
                            units = units,
                            intervalS = parsedInterval,
                            sweep = sweep,
                            labels = labels,
                            trails = trails,
                            showGround = showGround,
                            useGps = useGps,
                        ),
                        clientId,
                        clientSecret,
                        flightaware,
                    )
                } catch (_: Exception) {
                    error = "Latitude, longitude, range, altitude, and interval must be numbers."
                }
            }
        }
    }
}

@Composable
private fun Field(label: String, value: String, onChange: (String) -> Unit) {
    if (label.isNotEmpty()) {
        Text(label, color = Text, modifier = Modifier.padding(top = 8.dp))
    }
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        modifier = Modifier.fillMaxWidth(),
        colors = fieldColors(),
        singleLine = true,
    )
}

@Composable
private fun ToggleRow(label: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        Checkbox(
            checked = checked,
            onCheckedChange = onChange,
            colors = CheckboxDefaults.colors(checkedColor = Accent, uncheckedColor = TextDim),
        )
        Text(label, color = Text)
    }
}

@Composable
private fun fieldColors() = OutlinedTextFieldDefaults.colors(
    focusedTextColor = TextBright,
    unfocusedTextColor = TextBright,
    focusedBorderColor = Accent,
    unfocusedBorderColor = TextDim,
    cursorColor = Accent,
    focusedContainerColor = EntryBg,
    unfocusedContainerColor = EntryBg,
)
