/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.ibyte8bits.microradar.core.Aircraft
import org.ibyte8bits.microradar.core.DEFAULT_HOME_ALT_M
import org.ibyte8bits.microradar.core.DEFAULT_HOME_LAT
import org.ibyte8bits.microradar.core.DEFAULT_HOME_LON
import org.ibyte8bits.microradar.core.FetchResult
import org.ibyte8bits.microradar.core.FlightDataClient
import org.ibyte8bits.microradar.core.OpenskyCredentials
import org.ibyte8bits.microradar.core.RadarSettings
import org.ibyte8bits.microradar.core.RouteLookupClient
import org.ibyte8bits.microradar.core.TrackedAircraft
import org.ibyte8bits.microradar.core.UNKNOWN_AIRPORT
import org.ibyte8bits.microradar.core.destinationPoint
import org.ibyte8bits.microradar.core.displayAirport
import org.ibyte8bits.microradar.core.formatAltitude
import org.ibyte8bits.microradar.core.formatRange
import org.ibyte8bits.microradar.core.formatSpeed
import org.ibyte8bits.microradar.core.haversineNm
import org.ibyte8bits.microradar.core.initialBearingDeg
import org.ibyte8bits.microradar.core.mpsToKt
import org.ibyte8bits.microradar.core.normalizeCallsign
import org.ibyte8bits.microradar.core.parseCredentialsJson
import org.ibyte8bits.microradar.core.planeForSelectionLookup
import org.ibyte8bits.microradar.core.sanitizeSettings
import org.ibyte8bits.microradar.data.CredentialStore
import org.ibyte8bits.microradar.data.GeoFix
import org.ibyte8bits.microradar.data.LocationHelper
import org.ibyte8bits.microradar.data.OkHttpGateway
import org.ibyte8bits.microradar.data.SettingsStore
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

data class AircraftRow(
    val icao: String,
    val callsign: String,
    val orig: String,
    val dest: String,
    val alt: String,
    val spd: String,
    val hdg: String,
    val sortCallsign: String,
    val sortOrig: String,
    val sortDest: String,
    val sortAlt: Double,
    val sortSpd: Double,
    val sortHdg: Double,
)

data class RadarUiState(
    val settings: RadarSettings = RadarSettings(),
    val tracked: Map<String, TrackedAircraft> = emptyMap(),
    val selectedIcao: String? = null,
    val rows: List<AircraftRow> = emptyList(),
    val sortColumn: String = "callsign",
    val sortReverse: Boolean = false,
    val lastSource: String = "—",
    val lastUpdate: Double = 0.0,
    val lastError: String = "",
    val lastNotice: String = "",
    val paused: Boolean = false,
    val statusText: String = "Starting…",
    val detailsText: String = "Tap an aircraft on the radar or in the list.",
    val credentialsConfigured: Boolean = false,
    val openskyClientId: String = "",
    val flightawareConfigured: Boolean = false,
    val gpsActive: Boolean = false,
    val locationDenied: Boolean = false,
    val showSettings: Boolean = false,
    val credentialNotice: String = "",
)

class RadarViewModel(application: Application) : AndroidViewModel(application) {
    private val settingsStore = SettingsStore(application)
    private val credentialStore = CredentialStore(application)
    private val locationHelper = LocationHelper(application)
    private val http = OkHttpGateway()
    private val dataClient = FlightDataClient(http)
    private val routes = RouteLookupClient(http, adsbdbPauseMs = 120L)
    private val mutex = Mutex()

    private val _state = MutableStateFlow(RadarUiState())
    val state: StateFlow<RadarUiState> = _state.asStateFlow()

    private var pollJob: Job? = null
    private var gpsFix: GeoFix? = null
    private var forceRefresh = false
    private var pendingDemo = false
    private var settingsReady = false

    init {
        viewModelScope.launch {
            val loaded = settingsStore.settings.first()
            val creds = credentialStore.loadOpensky()
            val fa = credentialStore.loadFlightawareKey()
            dataClient.configureCredentials(creds)
            routes.flightawareApiKey = fa
            applyHome(loaded)
            _state.value = _state.value.copy(
                settings = loaded,
                credentialsConfigured = creds.configured,
                openskyClientId = creds.clientId,
                flightawareConfigured = fa.isNotBlank(),
            )
            settingsReady = true
            if (pendingDemo) {
                applyDemoLocked()
            }
            startPolling()
        }
    }

    fun onPermissionResult(granted: Boolean) {
        _state.value = _state.value.copy(locationDenied = !granted)
        if (granted && _state.value.settings.useGps) {
            startGps()
        } else if (!granted) {
            locationHelper.stopUpdates()
            gpsFix = null
            viewModelScope.launch { applyHome(_state.value.settings) }
        }
        refreshStatus()
    }

    fun startGpsIfNeeded() {
        if (_state.value.settings.useGps && locationHelper.hasPermission()) {
            startGps()
        }
    }

    private fun startGps() {
        gpsFix = locationHelper.lastKnown()
        locationHelper.startUpdates { fix ->
            gpsFix = fix
            viewModelScope.launch {
                applyHome(_state.value.settings)
                forceRefresh = true
            }
        }
        viewModelScope.launch { applyHome(_state.value.settings) }
        _state.value = _state.value.copy(gpsActive = gpsFix != null || locationHelper.hasPermission())
    }

    fun enableDemo() {
        pendingDemo = true
        if (!settingsReady) return
        viewModelScope.launch { applyDemoLocked() }
    }

    private suspend fun applyDemoLocked() {
        val next = sanitizeSettings(
            _state.value.settings.copy(source = "demo", demo = true, useGps = false),
        )
        settingsStore.save(next)
        applyHome(next)
        locationHelper.stopUpdates()
        gpsFix = null
        _state.value = _state.value.copy(settings = next, gpsActive = false)
        forceRefresh = true
        pendingDemo = false
    }

    fun openSettings() {
        _state.value = _state.value.copy(showSettings = true, credentialNotice = "")
    }

    fun closeSettings() {
        _state.value = _state.value.copy(showSettings = false)
    }

    fun saveSettings(
        settings: RadarSettings,
        clientId: String,
        clientSecret: String,
        flightawareKey: String,
    ) {
        viewModelScope.launch {
            val clean = sanitizeSettings(settings)
            settingsStore.save(clean)
            val existing = credentialStore.loadOpensky()
            val nextCreds = OpenskyCredentials(
                clientId = clientId.trim().ifEmpty { existing.clientId },
                clientSecret = clientSecret.ifBlank { existing.clientSecret },
            )
            credentialStore.saveOpensky(nextCreds)
            dataClient.configureCredentials(nextCreds)
            if (flightawareKey.isNotBlank()) {
                credentialStore.saveFlightawareKey(flightawareKey)
                routes.flightawareApiKey = flightawareKey.trim()
            }
            applyHome(clean)
            if (clean.useGps && locationHelper.hasPermission()) {
                startGps()
            } else {
                locationHelper.stopUpdates()
                gpsFix = null
            }
            _state.value = _state.value.copy(
                settings = clean,
                credentialsConfigured = nextCreds.configured,
                openskyClientId = nextCreds.clientId,
                flightawareConfigured = routes.flightawareApiKey.isNotBlank(),
                showSettings = false,
                gpsActive = clean.useGps && locationHelper.hasPermission(),
            )
            forceRefresh = true
            refreshTable()
            refreshDetails()
            refreshStatus()
        }
    }

    fun importCredentialsJson(text: String) {
        viewModelScope.launch {
            try {
                val creds = parseCredentialsJson(text)
                credentialStore.saveOpensky(creds)
                dataClient.configureCredentials(creds)
                _state.value = _state.value.copy(
                    credentialsConfigured = true,
                    openskyClientId = creds.clientId,
                    credentialNotice = "OpenSky credentials imported",
                )
                forceRefresh = true
            } catch (exc: Exception) {
                _state.value = _state.value.copy(
                    credentialNotice = exc.message ?: "Could not import credentials",
                )
            }
        }
    }

    fun togglePause() {
        _state.value = _state.value.copy(paused = !_state.value.paused)
        if (!_state.value.paused) forceRefresh = true
        refreshStatus()
    }

    fun requestRefresh() {
        forceRefresh = true
    }

    fun toggleUnits() {
        val current = _state.value.settings
        val next = current.copy(units = if (current.units == "metric") "aviation" else "metric")
        viewModelScope.launch {
            settingsStore.save(next)
            _state.value = _state.value.copy(settings = sanitizeSettings(next))
            refreshTable()
            refreshDetails()
            refreshStatus()
        }
    }

    fun setRadiusNm(radiusNm: Double) {
        val next = sanitizeSettings(_state.value.settings.copy(radiusNm = radiusNm))
        viewModelScope.launch {
            settingsStore.save(next)
            _state.value = _state.value.copy(settings = next)
            forceRefresh = true
            refreshStatus()
        }
    }

    fun sortBy(column: String) {
        val current = _state.value
        val reverse = if (current.sortColumn == column) !current.sortReverse else false
        _state.value = current.copy(sortColumn = column, sortReverse = reverse)
        refreshTable()
    }

    fun selectAircraft(icao24: String?) {
        _state.value = _state.value.copy(selectedIcao = icao24)
        refreshTable()
        refreshDetails()
        if (icao24 != null) {
            requestSelectedRoute()
        }
    }

    private fun startPolling() {
        pollJob?.cancel()
        pollJob = viewModelScope.launch {
            var nextDue = 0.0
            while (isActive) {
                val settings = _state.value.settings
                val now = System.currentTimeMillis() / 1000.0
                val paused = _state.value.paused
                if ((!paused || forceRefresh) && (forceRefresh || now >= nextDue)) {
                    forceRefresh = false
                    val home = currentHome(settings)
                    val result = withContext(Dispatchers.IO) {
                        dataClient.fetch(
                            lat = home.first,
                            lon = home.second,
                            radiusNm = settings.radiusNm,
                            source = settings.effectiveSource,
                            demoMode = settings.demo || settings.source == "demo",
                        )
                    }
                    ingest(result, settings, home)
                    var delayS = settings.intervalS
                    result.retryAfterS?.let { delayS = maxOf(delayS, it) }
                    nextDue = System.currentTimeMillis() / 1000.0 + delayS
                }
                delay(250)
            }
        }
    }

    private suspend fun ingest(
        result: FetchResult,
        settings: RadarSettings,
        home: Pair<Double, Double>,
    ) {
        mutex.withLock {
            val now = System.currentTimeMillis() / 1000.0
            val previous = _state.value.tracked
            val next = previous.toMutableMap()
            val seen = mutableSetOf<String>()
            for (aircraft in result.aircraft) {
                if (!aircraft.hasPosition) continue
                if (aircraft.onGround && !settings.showGround) continue
                val dist = haversineNm(home.first, home.second, aircraft.latitude!!, aircraft.longitude!!)
                if (dist > settings.radiusNm * 1.02) continue
                seen.add(aircraft.icao24)
                val tracked = next[aircraft.icao24]
                if (tracked == null) {
                    val created = TrackedAircraft(state = aircraft, lastSeen = now)
                    created.trail.addAll(seedTrail(aircraft, now))
                    applyCachedRoute(created, settings)
                    created.distanceNm = dist
                    created.bearingDeg = initialBearingDeg(
                        home.first, home.second, aircraft.latitude!!, aircraft.longitude!!,
                    )
                    next[aircraft.icao24] = created
                } else {
                    tracked.update(aircraft, now)
                    applyCachedRoute(tracked, settings)
                    tracked.distanceNm = dist
                    tracked.bearingDeg = initialBearingDeg(
                        home.first, home.second, aircraft.latitude!!, aircraft.longitude!!,
                    )
                }
            }
            if (result.aircraft.isNotEmpty() || result.error.isEmpty()) {
                val gone = next.keys.filter { it !in seen }
                gone.forEach { next.remove(it) }
                if (_state.value.selectedIcao != null && _state.value.selectedIcao !in next) {
                    _state.value = _state.value.copy(selectedIcao = null)
                }
            }
            _state.value = _state.value.copy(
                tracked = next,
                lastSource = result.source,
                lastUpdate = result.fetchedAt.takeIf { it > 0 } ?: now,
                lastError = result.error,
                lastNotice = result.notice,
            )
        }
        refreshTable()
        refreshDetails()
        refreshStatus()
    }

    private fun seedTrail(aircraft: Aircraft, now: Double): List<org.ibyte8bits.microradar.core.TrailPoint> {
        if (!aircraft.hasPosition) return emptyList()
        val points = mutableListOf<org.ibyte8bits.microradar.core.TrailPoint>()
        if (
            !aircraft.onGround &&
            aircraft.trueTrack != null &&
            aircraft.velocity != null &&
            aircraft.velocity > 1.0
        ) {
            val back = (aircraft.trueTrack + 180.0) % 360.0
            val speedKt = mpsToKt(aircraft.velocity)
            for (secondsAgo in listOf(36.0, 24.0, 12.0)) {
                val distNm = speedKt * (secondsAgo / 3600.0)
                val dest = destinationPoint(aircraft.latitude!!, aircraft.longitude!!, back, distNm)
                points += org.ibyte8bits.microradar.core.TrailPoint(dest.first, dest.second, now - secondsAgo)
            }
        }
        points += org.ibyte8bits.microradar.core.TrailPoint(aircraft.latitude!!, aircraft.longitude!!, now)
        return points
    }

    private fun applyCachedRoute(tracked: TrackedAircraft, settings: RadarSettings) {
        val demo = settings.demo || settings.source == "demo"
        if (demo) {
            tracked.state = applyRoute(tracked.state, null)
            return
        }
        val callsign = normalizeCallsign(tracked.state.callsign)
        val cached = if (callsign.isNotEmpty()) routes.cache.get(callsign) else null
        tracked.state = applyRoute(tracked.state, cached)
    }

    private fun applyRoute(
        state: Aircraft,
        route: org.ibyte8bits.microradar.core.RouteInfo?,
    ): Aircraft {
        if (route == null) {
            val origin = if (state.origin.isEmpty()) UNKNOWN_AIRPORT else displayAirport(state.origin)
            val dest = if (state.destination.isEmpty()) UNKNOWN_AIRPORT else displayAirport(state.destination)
            return state.copy(origin = origin, destination = dest)
        }
        return state.copy(
            origin = route.origin.ifEmpty { UNKNOWN_AIRPORT },
            destination = route.destination.ifEmpty { UNKNOWN_AIRPORT },
            originName = route.originName.ifEmpty { state.originName },
            destinationName = route.destinationName.ifEmpty { state.destinationName },
        )
    }

    private fun requestSelectedRoute() {
        val settings = _state.value.settings
        if (settings.demo || settings.source == "demo") return
        val icao = _state.value.selectedIcao ?: return
        val tracked = _state.value.tracked[icao] ?: return
        val plane = planeForSelectionLookup(
            mapOf(
                "callsign" to tracked.state.callsign,
                "lat" to tracked.state.latitude,
                "lng" to tracked.state.longitude,
            ),
        ) ?: return
        if (!tracked.state.hasPosition) return
        val cached = routes.cache.get(plane["callsign"].toString())
        if (cached != null) {
            tracked.state = applyRoute(tracked.state, cached)
            refreshTable()
            refreshDetails()
            return
        }
        viewModelScope.launch(Dispatchers.IO) {
            val found = routes.lookupOne(plane)
            withContext(Dispatchers.Main) {
                val current = _state.value.tracked[icao] ?: return@withContext
                if (found != null) {
                    current.state = applyRoute(current.state, found)
                }
                refreshTable()
                refreshDetails()
            }
        }
    }

    private fun refreshTable() {
        val current = _state.value
        val units = current.settings.units
        val rows = current.tracked.map { (icao, tracked) ->
            val state = tracked.state
            val origin = if (state.origin.isNotEmpty()) displayAirport(state.origin) else UNKNOWN_AIRPORT
            val dest = if (state.destination.isNotEmpty()) displayAirport(state.destination) else UNKNOWN_AIRPORT
            AircraftRow(
                icao = icao,
                callsign = state.displayCallsign,
                orig = origin,
                dest = dest,
                alt = formatAltitude(state.altitudeM, units, state.onGround),
                spd = formatSpeed(state.velocity, units),
                hdg = if (state.trueTrack == null) "—" else "${state.trueTrack.toInt()}°",
                sortCallsign = state.displayCallsign,
                sortOrig = origin,
                sortDest = dest,
                sortAlt = state.altitudeM ?: -1.0,
                sortSpd = state.velocity ?: -1.0,
                sortHdg = state.trueTrack ?: -1.0,
            )
        }.sortedWith { a, b ->
            val cmp = when (current.sortColumn) {
                "orig" -> a.sortOrig.compareTo(b.sortOrig)
                "dest" -> a.sortDest.compareTo(b.sortDest)
                "alt" -> a.sortAlt.compareTo(b.sortAlt)
                "spd" -> a.sortSpd.compareTo(b.sortSpd)
                "hdg" -> a.sortHdg.compareTo(b.sortHdg)
                else -> a.sortCallsign.compareTo(b.sortCallsign)
            }
            if (current.sortReverse) -cmp else cmp
        }
        _state.value = current.copy(rows = rows)
    }

    private fun refreshDetails() {
        val current = _state.value
        val icao = current.selectedIcao
        val tracked = icao?.let { current.tracked[it] }
        if (tracked == null) {
            _state.value = current.copy(detailsText = "Tap an aircraft on the radar or in the list.")
            return
        }
        val state = tracked.state
        val units = current.settings.units
        val origin = if (state.origin.isNotEmpty()) displayAirport(state.origin) else UNKNOWN_AIRPORT
        val dest = if (state.destination.isNotEmpty()) displayAirport(state.destination) else UNKNOWN_AIRPORT
        val originLine = if (state.originName.isNotEmpty() && origin != UNKNOWN_AIRPORT) {
            "$origin  ${state.originName}"
        } else origin
        val destLine = if (state.destinationName.isNotEmpty() && dest != UNKNOWN_AIRPORT) {
            "$dest  ${state.destinationName}"
        } else dest
        val typeBits = listOf(state.aircraftType, state.registration, state.originCountry).filter { it.isNotEmpty() }
        val text = buildString {
            appendLine("Callsign: ${state.displayCallsign}")
            appendLine("ICAO24:   ${state.icao24.uppercase()}")
            appendLine("Altitude: ${formatAltitude(state.altitudeM, units, state.onGround)}")
            appendLine("Speed:    ${formatSpeed(state.velocity, units)}")
            appendLine("Heading:  ${if (state.trueTrack == null) "—" else "${state.trueTrack.toInt()}°"}")
            appendLine("Squawk:   ${state.squawk.ifEmpty { "—" }}")
            appendLine("Origin:      $originLine")
            appendLine("Destination: $destLine")
            append("Type:     ${if (typeBits.isEmpty()) "—" else typeBits.joinToString(", ")}")
        }
        _state.value = current.copy(detailsText = text)
    }

    private fun refreshStatus() {
        val current = _state.value
        val paused = if (current.paused) "PAUSED · " else ""
        val stamp = if (current.lastUpdate > 0) {
            SimpleDateFormat("HH:mm:ss", Locale.US).format(Date((current.lastUpdate * 1000).toLong()))
        } else "—"
        val home = currentHome(current.settings)
        val parts = mutableListOf(
            "${paused}source ${current.lastSource}",
            "updated $stamp",
            "${current.tracked.size} aircraft",
            "home ${"%.4f".format(home.first)},${"%.4f".format(home.second)}",
            "range ${formatRange(current.settings.radiusNm, current.settings.units)}",
        )
        if (current.settings.useGps && current.gpsActive && gpsFix != null) {
            parts.add("GPS")
        } else if (current.settings.useGps && current.locationDenied) {
            parts.add("GPS denied · PDX default")
        }
        if (current.lastNotice.isNotEmpty()) parts.add(current.lastNotice)
        if (current.lastError.isNotEmpty()) parts.add(current.lastError)
        _state.value = current.copy(statusText = parts.joinToString("  ·  "))
    }

    private suspend fun applyHome(settings: RadarSettings) {
        val home = currentHome(settings)
        dataClient.configureHome(home.first, home.second)
        val gpsActive = settings.useGps && locationHelper.hasPermission() && gpsFix != null
        _state.value = _state.value.copy(gpsActive = gpsActive)
    }

    fun currentHome(settings: RadarSettings = _state.value.settings): Pair<Double, Double> {
        val fix = gpsFix
        return if (settings.useGps && fix != null) {
            fix.lat to fix.lon
        } else if (settings.useGps && !locationHelper.hasPermission()) {
            DEFAULT_HOME_LAT to DEFAULT_HOME_LON
        } else {
            settings.lat to settings.lon
        }
    }

    fun currentAlt(settings: RadarSettings = _state.value.settings): Double {
        val fix = gpsFix
        return if (settings.useGps && fix != null) fix.altM else settings.altM
    }

    override fun onCleared() {
        locationHelper.stopUpdates()
        pollJob?.cancel()
        super.onCleared()
    }
}

@Suppress("unused")
private val defaultAlt = DEFAULT_HOME_ALT_M
