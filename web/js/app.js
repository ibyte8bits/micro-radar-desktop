/**
 * Micro Radar web application.
 *
 * Micro Radar Web
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 */

import { loadConfig, saveConfig, sanitizeConfig } from "./config.js";
import { destinationPoint, haversineNm, initialBearingDeg } from "./geo.js";
import { altitudeM, displayCallsign, hasPosition } from "./parse.js";
import { RadarView } from "./radar.js";
import { UNKNOWN_AIRPORT, normalizeAirportCode, normalizeCallsign } from "./routes.js";
import { FlightDataClient } from "./sources.js";
import {
  AVIATION,
  METRIC,
  displayRangeToNm,
  formatAltitude,
  formatRange,
  formatSpeed,
  mpsToKt,
  nmToDisplayRange,
  rangePresets,
} from "./units.js";

const COLUMNS = [
  ["callsign", "Callsign"],
  ["orig", "Orig"],
  ["dest", "Dest"],
  ["alt", "Alt"],
  ["spd", "Speed"],
  ["hdg", "Hdg"],
];

function $(id) {
  return document.getElementById(id);
}

function seedTrail(aircraft, now) {
  if (!hasPosition(aircraft)) return [];
  const points = [];
  if (
    !aircraft.onGround &&
    aircraft.trueTrack != null &&
    aircraft.velocity &&
    aircraft.velocity > 1.0
  ) {
    const back = (aircraft.trueTrack + 180.0) % 360.0;
    const speedKt = mpsToKt(aircraft.velocity);
    for (const secondsAgo of [36, 24, 12]) {
      const distNm = speedKt * (secondsAgo / 3600.0);
      const [lat, lon] = destinationPoint(aircraft.latitude, aircraft.longitude, back, distNm);
      points.push([lat, lon, now - secondsAgo]);
    }
  }
  points.push([aircraft.latitude, aircraft.longitude, now]);
  return points;
}

function updateTracked(tracked, aircraft, now) {
  if (hasPosition(aircraft)) {
    const point = [aircraft.latitude, aircraft.longitude, now];
    const last = tracked.trail[tracked.trail.length - 1];
    if (!last || last[0] !== point[0] || last[1] !== point[1]) tracked.trail.push(point);
    if (tracked.trail.length > 24) tracked.trail = tracked.trail.slice(-24);
  }
  if (!aircraft.origin && tracked.state.origin) {
    aircraft.origin = tracked.state.origin;
    aircraft.originName = tracked.state.originName;
  }
  if (!aircraft.destination && tracked.state.destination) {
    aircraft.destination = tracked.state.destination;
    aircraft.destinationName = tracked.state.destinationName;
  }
  tracked.state = aircraft;
  tracked.lastSeen = now;
}

class RadarApp {
  constructor() {
    this.config = loadConfig();
    this.tracked = {};
    this.selectedIcao = null;
    this.sortColumn = "callsign";
    this.sortReverse = false;
    this.lastSource = "—";
    this.lastUpdate = 0;
    this.lastError = "";
    this.lastNotice = "";
    this.paused = false;
    this.nextDue = 0;
    this.client = new FlightDataClient();
    this.radar = new RadarView($("radar"), (icao) => this.selectAircraft(icao));
    this.bindUi();
    this.applyConfigToUi();
    this.client.configureHome(this.config.lat, this.config.lon);
    this.loop();
    this.animate();
    this.registerWorker();
  }

  bindUi() {
    $("pauseBtn").addEventListener("click", () => this.togglePause());
    $("refreshBtn").addEventListener("click", () => {
      this.nextDue = 0;
    });
    $("settingsBtn").addEventListener("click", () => this.openSettings());
    $("unitsBtn").addEventListener("click", () => this.toggleUnits());
    $("rangeSelect").addEventListener("change", () => this.onRangeChanged());
    $("settingsForm").addEventListener("submit", (event) => {
      event.preventDefault();
      this.saveSettingsFromForm();
    });
    $("cancelSettings").addEventListener("click", () => this.closeSettings());
    $("gpsBtn").addEventListener("click", () => this.useGps());
    $("settingsOverlay").addEventListener("click", (event) => {
      if (event.target === $("settingsOverlay")) this.closeSettings();
    });
    document.querySelectorAll("#aircraftTable th[data-sort]").forEach((th) => {
      th.addEventListener("click", () => this.sortBy(th.dataset.sort));
    });
    window.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        if (!$("settingsOverlay").hidden) this.closeSettings();
        else this.selectAircraft(null);
      }
      if (event.key === " " && event.target === document.body) {
        event.preventDefault();
        this.togglePause();
      }
    });
  }

  applyConfigToUi() {
    const units = this.config.units;
    const select = $("rangeSelect");
    const presets = rangePresets(units);
    const current = nmToDisplayRange(this.config.radiusNm, units);
    const labels = presets.map((value) => `${value.toFixed(0)} ${units === METRIC ? "km" : "NM"}`);
    const currentLabel = `${current.toFixed(0)} ${units === METRIC ? "km" : "NM"}`;
    if (!labels.includes(currentLabel)) labels.push(currentLabel);
    select.innerHTML = "";
    for (const label of labels) {
      const option = document.createElement("option");
      option.value = label;
      option.textContent = label;
      select.appendChild(option);
    }
    select.value = currentLabel;
    $("unitsBtn").textContent = units === METRIC ? "m / km/h / km" : "ft / kt / NM";
    this.radar.homeLat = this.config.lat;
    this.radar.homeLon = this.config.lon;
    this.radar.radiusNm = this.config.radiusNm;
    this.radar.units = units;
    this.radar.showSweep = this.config.sweep;
    this.radar.showLabels = this.config.labels;
    this.radar.showTrails = this.config.trails;
    this.radar.resize();
  }

  persist() {
    this.config = saveConfig(this.config);
  }

  onRangeChanged() {
    const text = ($("rangeSelect").value || "").split(" ")[0];
    const value = Number(text);
    if (!Number.isFinite(value)) return;
    const radiusNm = displayRangeToNm(value, this.config.units);
    if (Math.abs(radiusNm - this.config.radiusNm) < 0.05) return;
    this.config.radiusNm = radiusNm;
    this.persist();
    this.applyConfigToUi();
    this.nextDue = 0;
  }

  toggleUnits() {
    this.config.units = this.config.units === AVIATION ? METRIC : AVIATION;
    this.persist();
    this.applyConfigToUi();
    this.refreshTable();
    this.updateDetails();
    this.updateStatus();
  }

  togglePause() {
    this.paused = !this.paused;
    $("pauseBtn").textContent = this.paused ? "Resume" : "Pause";
    if (!this.paused) this.nextDue = 0;
    this.updateStatus();
  }

  openSettings() {
    const cfg = this.config;
    $("latInput").value = cfg.lat.toFixed(4);
    $("lonInput").value = cfg.lon.toFixed(4);
    $("altInput").value = cfg.altM.toFixed(0);
    $("radiusInput").value = nmToDisplayRange(cfg.radiusNm, cfg.units).toFixed(0);
    $("intervalInput").value = cfg.interval.toFixed(0);
    $("sourceInput").value = cfg.source;
    $("unitsInput").value = cfg.units;
    $("proxyInput").value = cfg.proxyMode;
    $("openskyIdInput").value = cfg.openskyClientId;
    $("openskySecretInput").value = cfg.openskyClientSecret;
    $("airplanesKeyInput").value = cfg.airplanesLiveApiKey;
    $("sweepInput").checked = cfg.sweep;
    $("labelsInput").checked = cfg.labels;
    $("trailsInput").checked = cfg.trails;
    $("groundInput").checked = cfg.showGround;
    $("gpsStatus").textContent = "";
    $("settingsOverlay").hidden = false;
  }

  closeSettings() {
    $("settingsOverlay").hidden = true;
  }

  saveSettingsFromForm() {
    const units = $("unitsInput").value;
    const radiusDisplay = Number($("radiusInput").value);
    const next = sanitizeConfig({
      ...this.config,
      lat: Number($("latInput").value),
      lon: Number($("lonInput").value),
      altM: Number($("altInput").value),
      radiusNm: displayRangeToNm(radiusDisplay, units),
      interval: Number($("intervalInput").value),
      source: $("sourceInput").value,
      units,
      proxyMode: $("proxyInput").value,
      openskyClientId: $("openskyIdInput").value,
      openskyClientSecret: $("openskySecretInput").value,
      airplanesLiveApiKey: $("airplanesKeyInput").value,
      sweep: $("sweepInput").checked,
      labels: $("labelsInput").checked,
      trails: $("trailsInput").checked,
      showGround: $("groundInput").checked,
    });
    if (![next.lat, next.lon, next.altM, next.radiusNm, next.interval].every(Number.isFinite)) {
      $("gpsStatus").textContent = "Latitude, longitude, range, altitude, and interval must be numbers.";
      return;
    }
    this.config = next;
    this.persist();
    this.client.configureHome(this.config.lat, this.config.lon);
    this.client.clearToken();
    this.client.proxyAvailable = null;
    this.applyConfigToUi();
    this.closeSettings();
    this.nextDue = 0;
    this.refreshTable();
    this.updateDetails();
    this.updateStatus();
  }

  useGps() {
    if (!navigator.geolocation) {
      $("gpsStatus").textContent = "This browser does not support location.";
      return;
    }
    $("gpsStatus").textContent = "Requesting location permission…";
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        $("latInput").value = pos.coords.latitude.toFixed(4);
        $("lonInput").value = pos.coords.longitude.toFixed(4);
        if (pos.coords.altitude != null && Number.isFinite(pos.coords.altitude)) {
          $("altInput").value = pos.coords.altitude.toFixed(0);
        }
        $("gpsStatus").textContent = "Location filled in. Save to use it as home.";
      },
      (err) => {
        $("gpsStatus").textContent = `Location unavailable: ${err.message}`;
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 30000 }
    );
  }

  async loop() {
    const tick = async () => {
      const now = Date.now() / 1000;
      if ((!this.paused && now >= this.nextDue) || this.nextDue === 0) {
        if (!this.paused || this.nextDue === 0) {
          await this.pollOnce();
        }
      }
      window.setTimeout(tick, 250);
    };
    tick();
  }

  async pollOnce() {
    this.nextDue = Date.now() / 1000 + this.config.interval;
    try {
      const result = await this.client.fetchAircraft(this.config);
      this.ingest(result);
      if (result.retryAfterS) {
        this.nextDue = Date.now() / 1000 + Math.max(this.config.interval, result.retryAfterS);
      }
    } catch (err) {
      this.lastError = err && err.message ? err.message : "Poll failed";
      this.updateStatus();
    }
  }

  ingest(result) {
    const now = Date.now() / 1000;
    this.lastSource = result.source;
    this.lastUpdate = result.fetchedAt || now;
    this.lastError = result.error || "";
    this.lastNotice = result.notice || "";
    const showGround = Boolean(this.config.showGround);
    const seen = new Set();
    for (const aircraft of result.aircraft) {
      if (!hasPosition(aircraft)) continue;
      if (aircraft.onGround && !showGround) continue;
      const dist = haversineNm(
        this.config.lat,
        this.config.lon,
        aircraft.latitude,
        aircraft.longitude
      );
      if (dist > this.config.radiusNm * 1.02) continue;
      seen.add(aircraft.icao24);
      let tracked = this.tracked[aircraft.icao24];
      if (!tracked) {
        tracked = { state: aircraft, lastSeen: now, trail: seedTrail(aircraft, now) };
        this.tracked[aircraft.icao24] = tracked;
      } else {
        updateTracked(tracked, aircraft, now);
      }
      this.applyCachedRoute(tracked);
      tracked.distanceNm = dist;
      tracked.bearingDeg = initialBearingDeg(
        this.config.lat,
        this.config.lon,
        aircraft.latitude,
        aircraft.longitude
      );
    }
    if (result.aircraft.length || !result.error) {
      for (const icao of Object.keys(this.tracked)) {
        if (!seen.has(icao)) {
          delete this.tracked[icao];
          if (this.selectedIcao === icao) this.selectedIcao = null;
        }
      }
    }
    this.radar.setHome(this.config.lat, this.config.lon);
    this.radar.radiusNm = this.config.radiusNm;
    this.radar.setTracked(this.tracked);
    this.radar.setSelected(this.selectedIcao);
    this.refreshTable();
    this.updateDetails();
    this.updateStatus();
  }

  displayAirport(code) {
    const normalized = normalizeAirportCode(code);
    return normalized || UNKNOWN_AIRPORT;
  }

  applyRouteToState(state, route) {
    if (!route) {
      state.origin = state.origin ? this.displayAirport(state.origin) : UNKNOWN_AIRPORT;
      state.destination = state.destination ? this.displayAirport(state.destination) : UNKNOWN_AIRPORT;
      return;
    }
    state.origin = route.origin || UNKNOWN_AIRPORT;
    state.destination = route.destination || UNKNOWN_AIRPORT;
    if (route.originName) state.originName = route.originName;
    if (route.destinationName) state.destinationName = route.destinationName;
  }

  applyCachedRoute(tracked) {
    const state = tracked.state;
    if (this.config.source === "demo") {
      this.applyRouteToState(state, null);
      return;
    }
    const callsign = normalizeCallsign(state.callsign);
    const cached = callsign ? this.client.routeCache.get(callsign) : null;
    if (cached) this.applyRouteToState(state, cached);
    else this.applyRouteToState(state, null);
  }

  async requestSelectedRoute() {
    if (this.config.source === "demo") return;
    if (!this.selectedIcao || !this.tracked[this.selectedIcao]) return;
    const state = this.tracked[this.selectedIcao].state;
    const callsign = normalizeCallsign(state.callsign);
    if (!callsign || !hasPosition(state)) return;
    const cached = this.client.routeCache.get(callsign);
    if (cached) {
      this.applyRouteToState(state, cached);
      this.refreshTable();
      this.updateDetails();
      return;
    }
    const route = await this.client.lookupRoute(
      { callsign, lat: state.latitude, lng: state.longitude },
      this.config
    );
    if (this.tracked[this.selectedIcao]) {
      this.applyRouteToState(this.tracked[this.selectedIcao].state, route);
      this.refreshTable();
      this.updateDetails();
    }
  }

  visibleRows() {
    const units = this.config.units;
    const rows = Object.entries(this.tracked).map(([icao, tracked]) => {
      const state = tracked.state;
      const origin = state.origin ? this.displayAirport(state.origin) : UNKNOWN_AIRPORT;
      const destination = state.destination ? this.displayAirport(state.destination) : UNKNOWN_AIRPORT;
      return {
        icao,
        callsign: displayCallsign(state),
        orig: origin,
        dest: destination,
        alt: formatAltitude(altitudeM(state), units, state.onGround),
        spd: formatSpeed(state.velocity, units),
        hdg: state.trueTrack == null ? "—" : `${state.trueTrack.toFixed(0)}°`,
        sort: {
          callsign: displayCallsign(state),
          orig: origin,
          dest: destination,
          alt: altitudeM(state) != null ? altitudeM(state) : -1,
          spd: state.velocity != null ? state.velocity : -1,
          hdg: state.trueTrack != null ? state.trueTrack : -1,
        },
      };
    });
    const key = this.sortColumn;
    rows.sort((a, b) => {
      const av = a.sort[key] ?? a.callsign;
      const bv = b.sort[key] ?? b.callsign;
      if (av < bv) return this.sortReverse ? 1 : -1;
      if (av > bv) return this.sortReverse ? -1 : 1;
      return 0;
    });
    return rows;
  }

  refreshTable() {
    const body = $("aircraftBody");
    const rows = this.visibleRows();
    body.innerHTML = "";
    for (const row of rows) {
      const tr = document.createElement("tr");
      tr.dataset.icao = row.icao;
      if (row.icao === this.selectedIcao) tr.classList.add("selected");
      for (const [key] of COLUMNS) {
        const td = document.createElement("td");
        td.textContent = row[key];
        tr.appendChild(td);
      }
      tr.addEventListener("click", () => this.selectAircraft(row.icao));
      body.appendChild(tr);
    }
    $("listCount").textContent = `${rows.length}`;
  }

  sortBy(column) {
    if (this.sortColumn === column) this.sortReverse = !this.sortReverse;
    else {
      this.sortColumn = column;
      this.sortReverse = false;
    }
    this.refreshTable();
  }

  selectAircraft(icao24) {
    this.selectedIcao = icao24;
    this.radar.setSelected(icao24);
    this.requestSelectedRoute();
    this.refreshTable();
    this.updateDetails();
    this.radar.redraw();
  }

  updateDetails() {
    const box = $("details");
    if (!this.selectedIcao || !this.tracked[this.selectedIcao]) {
      box.textContent = "Tap an aircraft on the radar or in the list.";
      $("flightawareLink").hidden = true;
      return;
    }
    const state = this.tracked[this.selectedIcao].state;
    const units = this.config.units;
    const origin = state.origin ? this.displayAirport(state.origin) : UNKNOWN_AIRPORT;
    const destination = state.destination ? this.displayAirport(state.destination) : UNKNOWN_AIRPORT;
    const originLine =
      state.originName && origin !== UNKNOWN_AIRPORT ? `${origin}  ${state.originName}` : origin;
    const destLine =
      state.destinationName && destination !== UNKNOWN_AIRPORT
        ? `${destination}  ${state.destinationName}`
        : destination;
    const typeBits = [state.aircraftType, state.registration, state.originCountry].filter(Boolean);
    box.textContent = [
      `${displayCallsign(state)}  ${state.icao24.toUpperCase()}`,
      `${formatAltitude(altitudeM(state), units, state.onGround)}  ${formatSpeed(state.velocity, units)}  ${
        state.trueTrack == null ? "—" : `${state.trueTrack.toFixed(0)}°`
      }  sq ${state.squawk || "—"}`,
      `${originLine} → ${destLine}`,
      typeBits.length ? typeBits.join(" · ") : "",
    ]
      .filter(Boolean)
      .join("\n");
    const callsign = normalizeCallsign(state.callsign);
    const link = $("flightawareLink");
    if (callsign) {
      link.hidden = false;
      link.href = `https://www.flightaware.com/live/flight/${encodeURIComponent(callsign)}`;
    } else {
      link.hidden = true;
    }
  }

  updateStatus() {
    const paused = this.paused ? "PAUSED · " : "";
    const stamp = this.lastUpdate
      ? new Date(this.lastUpdate * 1000).toLocaleTimeString()
      : "—";
    const parts = [
      `${paused}source ${this.lastSource}`,
      `updated ${stamp}`,
      `${Object.keys(this.tracked).length} aircraft`,
      `home ${this.config.lat.toFixed(4)},${this.config.lon.toFixed(4)}`,
      `range ${formatRange(this.config.radiusNm, this.config.units)}`,
    ];
    if (this.lastNotice) parts.push(this.lastNotice);
    if (this.lastError) parts.push(this.lastError);
    const status = $("status");
    status.textContent = parts.join("  ·  ");
    status.classList.toggle("error", Boolean(this.lastError));
    status.classList.toggle("warn", this.paused && !this.lastError);
  }

  animate() {
    const frame = () => {
      this.radar.tick();
      window.requestAnimationFrame(frame);
    };
    window.requestAnimationFrame(frame);
  }

  registerWorker() {
    if (!("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  }
}

window.addEventListener("DOMContentLoaded", () => {
  window.radarApp = new RadarApp();
});
