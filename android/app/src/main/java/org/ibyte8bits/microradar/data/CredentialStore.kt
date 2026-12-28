/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * OpenSky and FlightAware secrets live in EncryptedSharedPreferences
 * and are never written to logs.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.data

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKeys
import org.ibyte8bits.microradar.core.OpenskyCredentials

class CredentialStore(context: Context) {
    private val prefs: SharedPreferences

    init {
        val masterKeyAlias = MasterKeys.getOrCreate(MasterKeys.AES256_GCM_SPEC)
        prefs = EncryptedSharedPreferences.create(
            "micro_radar_secrets",
            masterKeyAlias,
            context,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
        )
    }

    fun loadOpensky(): OpenskyCredentials {
        return OpenskyCredentials(
            clientId = prefs.getString(KEY_CLIENT_ID, "").orEmpty(),
            clientSecret = prefs.getString(KEY_CLIENT_SECRET, "").orEmpty(),
        )
    }

    fun saveOpensky(credentials: OpenskyCredentials) {
        prefs.edit()
            .putString(KEY_CLIENT_ID, credentials.clientId.trim())
            .putString(KEY_CLIENT_SECRET, credentials.clientSecret.trim())
            .apply()
    }

    fun loadFlightawareKey(): String = prefs.getString(KEY_FLIGHTAWARE, "").orEmpty()

    fun saveFlightawareKey(key: String) {
        prefs.edit().putString(KEY_FLIGHTAWARE, key.trim()).apply()
    }

    companion object {
        private const val KEY_CLIENT_ID = "opensky_client_id"
        private const val KEY_CLIENT_SECRET = "opensky_client_secret"
        private const val KEY_FLIGHTAWARE = "flightaware_api_key"
    }
}
