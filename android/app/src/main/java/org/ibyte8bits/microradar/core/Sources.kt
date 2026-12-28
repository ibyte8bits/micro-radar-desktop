/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * Flight data sources: OpenSky, adsb.lol, airplanes.live, demo, and fallback.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.core

const val OPENSKY_STATES_URL = "https://opensky-network.org/api/states/all"
const val ADSB_LOL_URL = "https://api.adsb.lol/v2/lat/%s/lon/%s/dist/%s"
const val AIRPLANES_LIVE_URL = "https://api.airplanes.live/v2/point/%s/%s/%s"

class FlightDataClient(
    private val http: HttpClient,
    private val clock: () -> Double = { System.currentTimeMillis() / 1000.0 },
) {
    var tokenManager: TokenManager = TokenManager(http = http, clock = clock)
        private set
    var demo: DemoFeed = DemoFeed()
        private set
    private var openskyBackoffUntil = 0.0

    fun configureHome(lat: Double, lon: Double) {
        demo = DemoFeed(lat, lon)
    }

    fun configureCredentials(credentials: OpenskyCredentials): String {
        tokenManager = TokenManager(credentials, http, clock)
        return if (credentials.configured) "OpenSky credentials loaded" else ""
    }

    fun fetch(
        lat: Double,
        lon: Double,
        radiusNm: Double,
        source: String,
        demoMode: Boolean = false,
    ): FetchResult {
        val src = (source.ifBlank { "auto" }).trim().lowercase()
        if (demoMode || src == "demo") {
            val now = clock()
            val aircraft = filterRadius(demo.snapshot(now), lat, lon, radiusNm)
            return FetchResult(aircraft, "demo", now, notice = "Demo traffic around home")
        }

        if (src == "opensky") {
            val result = fetchOpensky(lat, lon, radiusNm)
            if (result.error.isNotEmpty() && result.aircraft.isEmpty()) {
                val fallback = fetchAdsbChain(lat, lon, radiusNm)
                if (fallback.aircraft.isNotEmpty() || fallback.error.isEmpty()) {
                    return fallback.copy(
                        notice = (result.notice.ifEmpty { result.error }) + " · fell back to " + fallback.source,
                        rateLimited = result.rateLimited,
                    )
                }
            }
            return result
        }

        if (src == "adsb.lol") return fetchAdsbLol(lat, lon, radiusNm)
        if (src == "airplanes.live") return fetchAirplanesLive(lat, lon, radiusNm)

        if (tokenManager.configured && clock() >= openskyBackoffUntil) {
            val result = fetchOpensky(lat, lon, radiusNm)
            if (result.aircraft.isNotEmpty() || (result.error.isEmpty() && !result.rateLimited)) {
                return result
            }
            val fallback = fetchAdsbChain(lat, lon, radiusNm)
            return fallback.copy(
                notice = (result.notice.ifEmpty { result.error }.ifEmpty { "OpenSky unavailable" }) +
                    " · using " + fallback.source,
                rateLimited = result.rateLimited,
            )
        }

        if (clock() < openskyBackoffUntil) {
            val fallback = fetchAdsbChain(lat, lon, radiusNm)
            return fallback.copy(
                notice = "OpenSky cooling down · using " + fallback.source,
                rateLimited = true,
            )
        }

        val result = fetchOpensky(lat, lon, radiusNm)
        if (result.aircraft.isNotEmpty() && !result.rateLimited) {
            return result
        }
        val fallback = fetchAdsbChain(lat, lon, radiusNm)
        val notice = when {
            result.rateLimited -> "OpenSky anonymous rate limit · using " + fallback.source
            result.error.isNotEmpty() -> "OpenSky unavailable · using " + fallback.source
            else -> fallback.notice.ifEmpty { "Using free ADS-B feed" }
        }
        return fallback.copy(notice = notice, rateLimited = result.rateLimited)
    }

    private fun filterRadius(
        aircraft: List<Aircraft>,
        lat: Double,
        lon: Double,
        radiusNm: Double,
    ): List<Aircraft> {
        val limit = radiusNm * 1.02
        return aircraft.filter { item ->
            if (!item.hasPosition) return@filter false
            haversineNm(lat, lon, item.latitude!!, item.longitude!!) <= limit
        }
    }

    private data class RequestBits(
        val response: HttpResponse,
        val retryAfter: Double?,
        val remaining: String?,
    )

    private fun requestJson(
        url: String,
        params: Map<String, String> = emptyMap(),
        headers: Map<String, String> = emptyMap(),
    ): RequestBits {
        val response = http.get(url, params, headers)
        val rawRetry = response.header("X-Rate-Limit-Retry-After-Seconds")
            ?: response.header("Retry-After")
        val retryAfter = rawRetry?.toDoubleOrNull()
        val remaining = response.header("X-Rate-Limit-Remaining")
        return RequestBits(response, retryAfter, remaining)
    }

    private fun fetchOpensky(lat: Double, lon: Double, radiusNm: Double): FetchResult {
        val now = clock()
        val box = bboxForRadius(lat, lon, radiusNm)
        val params = mapOf(
            "lamin" to String.format("%.4f", box.lamin),
            "lomin" to String.format("%.4f", box.lomin),
            "lamax" to String.format("%.4f", box.lamax),
            "lomax" to String.format("%.4f", box.lomax),
            "extended" to "1",
        )
        var headers = emptyMap<String, String>()
        var authenticated = false
        val bits: RequestBits
        try {
            if (tokenManager.configured) {
                headers = tokenManager.headers()
                authenticated = headers.isNotEmpty()
            }
            bits = requestJson(OPENSKY_STATES_URL, params, headers)
        } catch (exc: RuntimeException) {
            return FetchResult(
                emptyList(),
                "opensky",
                now,
                error = exc.message ?: "OpenSky request failed",
                authenticated = false,
            )
        } catch (exc: Exception) {
            return FetchResult(
                emptyList(),
                "opensky",
                now,
                error = "OpenSky request failed: ${exc.javaClass.simpleName}",
                authenticated = authenticated,
            )
        }

        var response = bits.response
        var retryAfter = bits.retryAfter
        var remaining = bits.remaining

        if (response.code == 401 && tokenManager.configured) {
            tokenManager.clear()
            try {
                headers = tokenManager.headers()
                val retry = requestJson(OPENSKY_STATES_URL, params, headers)
                response = retry.response
                retryAfter = retry.retryAfter
                remaining = retry.remaining
                authenticated = headers.isNotEmpty()
            } catch (_: Exception) {
                return FetchResult(
                    emptyList(),
                    "opensky",
                    now,
                    error = "OpenSky authentication failed",
                    authenticated = false,
                )
            }
        }

        if (response.code == 429) {
            val wait = retryAfter ?: 60.0
            openskyBackoffUntil = clock() + wait
            return FetchResult(
                emptyList(),
                "opensky",
                now,
                error = "OpenSky rate limited",
                notice = "OpenSky rate limited, retry in ${wait.toInt()}s",
                rateLimited = true,
                retryAfterS = wait,
                authenticated = authenticated,
            )
        }

        if (response.code >= 400) {
            return FetchResult(
                emptyList(),
                "opensky",
                now,
                error = "OpenSky HTTP ${response.code}",
                authenticated = authenticated,
            )
        }

        val payload = parseJsonElement(response.body)
            ?: return FetchResult(
                emptyList(),
                "opensky",
                now,
                error = "OpenSky returned invalid JSON",
                authenticated = authenticated,
            )

        val aircraft = filterRadius(parseOpenskyPayload(payload), lat, lon, radiusNm)
        val notice = if (remaining != null) "OpenSky credits left: $remaining" else ""
        return FetchResult(
            aircraft,
            "opensky",
            clock(),
            notice = notice,
            authenticated = authenticated,
        )
    }

    private fun fetchAdsbChain(lat: Double, lon: Double, radiusNm: Double): FetchResult {
        val primary = fetchAdsbLol(lat, lon, radiusNm)
        if (primary.aircraft.isNotEmpty() || primary.error.isEmpty()) {
            return primary
        }
        val secondary = fetchAirplanesLive(lat, lon, radiusNm)
        if (secondary.aircraft.isNotEmpty() || secondary.error.isEmpty()) {
            return secondary.copy(notice = (primary.error + " · using airplanes.live").trim(' ', '·'))
        }
        return primary.copy(error = "${primary.error}; ${secondary.error}")
    }

    private fun fetchAdsbLol(lat: Double, lon: Double, radiusNm: Double): FetchResult {
        val radius = radiusNm.coerceIn(1.0, 250.0)
        val url = ADSB_LOL_URL.format(
            String.format("%.4f", lat),
            String.format("%.4f", lon),
            String.format("%.0f", radius),
        )
        return fetchAdsb(url, "adsb.lol", lat, lon, radiusNm)
    }

    private fun fetchAirplanesLive(lat: Double, lon: Double, radiusNm: Double): FetchResult {
        val radius = radiusNm.coerceIn(1.0, 250.0)
        val url = AIRPLANES_LIVE_URL.format(
            String.format("%.4f", lat),
            String.format("%.4f", lon),
            String.format("%.0f", radius),
        )
        return fetchAdsb(url, "airplanes.live", lat, lon, radiusNm)
    }

    private fun fetchAdsb(
        url: String,
        source: String,
        lat: Double,
        lon: Double,
        radiusNm: Double,
    ): FetchResult {
        val now = clock()
        val bits = try {
            requestJson(url)
        } catch (exc: Exception) {
            return FetchResult(
                emptyList(),
                source,
                now,
                error = "$source request failed: ${exc.javaClass.simpleName}",
            )
        }
        val response = bits.response
        if (response.code == 429) {
            val wait = bits.retryAfter ?: 15.0
            return FetchResult(
                emptyList(),
                source,
                now,
                error = "$source rate limited",
                notice = "$source rate limited, retry in ${wait.toInt()}s",
                rateLimited = true,
                retryAfterS = wait,
            )
        }
        if (response.code >= 400) {
            var detail = ""
            val payload = parseJsonElement(response.body).asObject()
            val message = payload?.str("message").orEmpty()
            if (message.isNotEmpty()) detail = ": $message"
            return FetchResult(
                emptyList(),
                source,
                now,
                error = "$source HTTP ${response.code}$detail",
            )
        }
        val payload = parseJsonElement(response.body)
            ?: return FetchResult(emptyList(), source, now, error = "$source returned invalid JSON")
        val aircraft = filterRadius(parseAdsbPayload(payload), lat, lon, radiusNm)
        return FetchResult(aircraft, source, clock())
    }
}
