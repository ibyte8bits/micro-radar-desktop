/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.data

import android.content.Context
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.doublePreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import org.ibyte8bits.microradar.core.RadarSettings
import org.ibyte8bits.microradar.core.sanitizeSettings

private val Context.settingsDataStore by preferencesDataStore(name = "micro_radar_settings")

class SettingsStore(private val context: Context) {
    val settings: Flow<RadarSettings> = context.settingsDataStore.data.map { prefs ->
        sanitizeSettings(
            RadarSettings(
                lat = prefs[LAT] ?: RadarSettings().lat,
                lon = prefs[LON] ?: RadarSettings().lon,
                altM = prefs[ALT] ?: RadarSettings().altM,
                radiusNm = prefs[RADIUS] ?: RadarSettings().radiusNm,
                source = prefs[SOURCE] ?: RadarSettings().source,
                units = prefs[UNITS] ?: RadarSettings().units,
                intervalS = prefs[INTERVAL] ?: RadarSettings().intervalS,
                sweep = prefs[SWEEP] ?: true,
                labels = prefs[LABELS] ?: true,
                trails = prefs[TRAILS] ?: true,
                showGround = prefs[SHOW_GROUND] ?: false,
                useGps = prefs[USE_GPS] ?: true,
                demo = prefs[DEMO] ?: false,
            ),
        )
    }

    suspend fun save(settings: RadarSettings) {
        val clean = sanitizeSettings(settings)
        context.settingsDataStore.edit { prefs ->
            prefs[LAT] = clean.lat
            prefs[LON] = clean.lon
            prefs[ALT] = clean.altM
            prefs[RADIUS] = clean.radiusNm
            prefs[SOURCE] = clean.source
            prefs[UNITS] = clean.units
            prefs[INTERVAL] = clean.intervalS
            prefs[SWEEP] = clean.sweep
            prefs[LABELS] = clean.labels
            prefs[TRAILS] = clean.trails
            prefs[SHOW_GROUND] = clean.showGround
            prefs[USE_GPS] = clean.useGps
            prefs[DEMO] = clean.demo
        }
    }

    companion object {
        private val LAT = doublePreferencesKey("lat")
        private val LON = doublePreferencesKey("lon")
        private val ALT = doublePreferencesKey("alt_m")
        private val RADIUS = doublePreferencesKey("radius_nm")
        private val SOURCE = stringPreferencesKey("source")
        private val UNITS = stringPreferencesKey("units")
        private val INTERVAL = doublePreferencesKey("interval")
        private val SWEEP = booleanPreferencesKey("sweep")
        private val LABELS = booleanPreferencesKey("labels")
        private val TRAILS = booleanPreferencesKey("trails")
        private val SHOW_GROUND = booleanPreferencesKey("show_ground")
        private val USE_GPS = booleanPreferencesKey("use_gps")
        private val DEMO = booleanPreferencesKey("demo")
    }
}
