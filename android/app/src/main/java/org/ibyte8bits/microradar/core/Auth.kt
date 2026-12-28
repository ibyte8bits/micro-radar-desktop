/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * OpenSky OAuth2 client-credentials token handling.
 * Secrets are never logged.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.core

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

const val TOKEN_URL =
    "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
const val TOKEN_REFRESH_MARGIN_S = 30.0
const val DEFAULT_EXPIRES_IN_S = 1800.0

val CLIENT_ID_KEYS = listOf(
    "clientId",
    "client_id",
    "opensky-id",
    "opensky_id",
    "opensky_client_id",
    "id",
)

val CLIENT_SECRET_KEYS = listOf(
    "clientSecret",
    "client_secret",
    "opensky-secret",
    "opensky_secret",
    "opensky_client_secret",
    "secret",
    "apiKey",
    "api_key",
)

class CredentialsError(message: String) : Exception(message)

data class OpenskyCredentials(
    val clientId: String,
    val clientSecret: String,
) {
    val configured: Boolean get() = clientId.isNotBlank() && clientSecret.isNotBlank()

    override fun toString(): String = "OpenskyCredentials(configured=$configured)"
}

private fun firstPresent(data: JsonObject, keys: List<String>): String {
    for (key in keys) {
        val value = data.str(key)
        if (value.isNotEmpty()) return value
    }
    return ""
}

fun parseCredentialsJson(text: String): OpenskyCredentials {
    val element = parseJsonElement(text)
        ?: throw CredentialsError("Credentials file must contain a JSON object")
    val obj = element.asObject()
        ?: throw CredentialsError("Credentials file must contain a JSON object")
    val clientId = firstPresent(obj, CLIENT_ID_KEYS)
    val clientSecret = firstPresent(obj, CLIENT_SECRET_KEYS)
    if (clientId.isEmpty() || clientSecret.isEmpty()) {
        throw CredentialsError("Credentials file must include clientId and clientSecret")
    }
    return OpenskyCredentials(clientId, clientSecret)
}

class TokenManager(
    private val credentials: OpenskyCredentials = OpenskyCredentials("", ""),
    private val http: HttpClient,
    private val clock: () -> Double = { System.currentTimeMillis() / 1000.0 },
    private val tokenUrl: String = TOKEN_URL,
) {
    private var token: String? = null
    private var expiresAt: Double? = null

    val configured: Boolean get() = credentials.configured

    fun clear() {
        token = null
        expiresAt = null
    }

    fun getToken(): String? {
        if (!configured) return null
        val now = clock()
        val cached = token
        val expiry = expiresAt
        if (cached != null && expiry != null && now < expiry) {
            return cached
        }
        return refresh()
    }

    fun headers(): Map<String, String> {
        val value = getToken() ?: return emptyMap()
        return mapOf("Authorization" to "Bearer $value")
    }

    private fun refresh(): String {
        val response = try {
            http.postForm(
                tokenUrl,
                mapOf(
                    "grant_type" to "client_credentials",
                    "client_id" to credentials.clientId,
                    "client_secret" to credentials.clientSecret,
                ),
            )
        } catch (_: Exception) {
            clear()
            throw RuntimeException("OpenSky token request failed")
        }
        if (response.code >= 400) {
            clear()
            throw RuntimeException("OpenSky token request failed")
        }
        val payload = parseJsonElement(response.body).asObject()
        val access = payload?.get("access_token")?.let {
            try {
                it.jsonPrimitive.contentOrNull
            } catch (_: Exception) {
                null
            }
        }
        if (access.isNullOrBlank()) {
            clear()
            throw RuntimeException("OpenSky token response missing access_token")
        }
        var expiresIn = DEFAULT_EXPIRES_IN_S
        val rawExpires = payload["expires_in"]
        if (rawExpires != null) {
            expiresIn = try {
                rawExpires.jsonPrimitive.doubleOrNull
                    ?: rawExpires.jsonPrimitive.contentOrNull?.toDoubleOrNull()
                    ?: DEFAULT_EXPIRES_IN_S
            } catch (_: Exception) {
                DEFAULT_EXPIRES_IN_S
            }
        }
        token = access
        expiresAt = clock() + maxOf(5.0, expiresIn - TOKEN_REFRESH_MARGIN_S)
        return access
    }
}
