/**
 * Canvas radar: rings, sweep, aircraft icons, trails, and hit testing.
 *
 * Micro Radar Web
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 */

import { normalizeHeading, predictPosition, projectToRadar } from "./geo.js";
import { altitudeColor, formatAltitude, mpsToKt, verticalTrend } from "./units.js";
import { altitudeM, displayCallsign } from "./parse.js";

const PLANE_SHAPE = [
  [0.0, -11.0],
  [2.2, -4.0],
  [10.0, 1.5],
  [10.0, 3.6],
  [2.4, 2.2],
  [2.0, 7.0],
  [5.0, 9.2],
  [5.0, 10.6],
  [0.0, 9.0],
  [-5.0, 10.6],
  [-5.0, 9.2],
  [-2.0, 7.0],
  [-2.4, 2.2],
  [-10.0, 3.6],
  [-10.0, 1.5],
  [-2.2, -4.0],
];

function rotatePoints(points, headingDeg, cx, cy, scale = 1.0) {
  const theta = (headingDeg * Math.PI) / 180.0;
  const cosT = Math.cos(theta);
  const sinT = Math.sin(theta);
  return points.map(([x, y]) => {
    const xr = (x * cosT - y * sinT) * scale;
    const yr = (x * sinT + y * cosT) * scale;
    return [cx + xr, cy + yr];
  });
}

function fadeColor(hexColor, factor) {
  const hex = hexColor.replace("#", "");
  const r = parseInt(hex.slice(0, 2), 16);
  const g = parseInt(hex.slice(2, 4), 16);
  const b = parseInt(hex.slice(4, 6), 16);
  const f = Math.max(0.15, Math.min(1.0, factor));
  const to = (n) => Math.round(n * f).toString(16).padStart(2, "0");
  return `#${to(r)}${to(g)}${to(b)}`;
}

export class RadarView {
  constructor(canvas, onSelect) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.onSelect = onSelect;
    this.homeLat = 45.5898;
    this.homeLon = -122.5951;
    this.radiusNm = 20;
    this.units = "aviation";
    this.showSweep = true;
    this.showLabels = true;
    this.showTrails = true;
    this.selectedIcao = null;
    this.tracked = {};
    this.hitPoints = {};
    this.labelBoxes = [];
    this.sweepDeg = 0;
    this.lastAnim = Date.now() / 1000;
    this.dpr = 1;

    const tap = (event) => {
      const point = this.eventPoint(event);
      this.handleTap(point.x, point.y);
    };
    canvas.addEventListener("pointerup", tap);
    window.addEventListener("resize", () => this.resize());
    this.resize();
  }

  eventPoint(event) {
    const rect = this.canvas.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  }

  resize() {
    const rect = this.canvas.getBoundingClientRect();
    this.dpr = Math.max(1, window.devicePixelRatio || 1);
    const width = Math.max(1, Math.floor(rect.width));
    const height = Math.max(1, Math.floor(rect.height));
    this.canvas.width = Math.floor(width * this.dpr);
    this.canvas.height = Math.floor(height * this.dpr);
    this.cssWidth = width;
    this.cssHeight = height;
    this.redraw();
  }

  setHome(lat, lon) {
    this.homeLat = lat;
    this.homeLon = lon;
  }

  setTracked(tracked) {
    this.tracked = tracked;
  }

  setSelected(icao24) {
    this.selectedIcao = icao24;
  }

  tick() {
    const now = Date.now() / 1000;
    const dt = Math.max(0.0, now - this.lastAnim);
    this.lastAnim = now;
    this.sweepDeg = normalizeHeading(this.sweepDeg + dt * 45.0);
    this.redraw();
  }

  geometry() {
    const width = this.cssWidth || 1;
    const height = this.cssHeight || 1;
    const cx = width / 2.0;
    const cy = height / 2.0;
    const radius = Math.max(20.0, Math.min(width, height) / 2.0 - 28.0);
    return { cx, cy, radius };
  }

  displayPosition(tracked, now) {
    const state = tracked.state;
    if (state.latitude == null || state.longitude == null) return [null, null];
    let lat = state.latitude;
    let lon = state.longitude;
    const elapsed = Math.max(0.0, now - tracked.lastSeen);
    if (
      !state.onGround &&
      state.trueTrack != null &&
      state.velocity != null &&
      elapsed < 20.0
    ) {
      [lat, lon] = predictPosition(lat, lon, state.trueTrack, mpsToKt(state.velocity), elapsed);
    }
    return [lat, lon];
  }

  redraw() {
    const ctx = this.ctx;
    const width = this.cssWidth;
    const height = this.cssHeight;
    if (!width || !height) return;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    this.hitPoints = {};
    this.labelBoxes = [];
    const { cx, cy, radius } = this.geometry();

    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.fillStyle = "#031208";
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "#00c800";
    ctx.stroke();

    this.drawRings(cx, cy, radius);
    this.drawCrosshairs(cx, cy, radius);
    this.drawCompass(cx, cy, radius);
    if (this.showSweep) this.drawSweep(cx, cy, radius);
    this.drawHome(cx, cy);

    const now = Date.now() / 1000;
    const items = Object.entries(this.tracked);
    items.sort((a, b) => Number(a[0] === this.selectedIcao) - Number(b[0] === this.selectedIcao));
    for (const [icao, tracked] of items) {
      this.drawAircraft(icao, tracked, now, cx, cy, radius);
    }
  }

  drawRings(cx, cy, radius) {
    const ctx = this.ctx;
    const rings = [
      [radius / 3.0, "#004000", 1],
      [(radius * 2.0) / 3.0, "#007000", 1],
      [radius, "#00c800", 2],
    ];
    ctx.font = "8px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace";
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    for (const [ringR, color, width] of rings) {
      ctx.beginPath();
      ctx.arc(cx, cy, ringR, 0, Math.PI * 2);
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.stroke();
      const labelNm = this.radiusNm * (ringR / radius);
      const text =
        this.units === "metric" ? `${(labelNm * 1.852).toFixed(0)} km` : `${labelNm.toFixed(0)} NM`;
      ctx.fillStyle = "#5f9a6c";
      ctx.fillText(text, cx + 6, cy - ringR + 10);
    }
  }

  drawCrosshairs(cx, cy, radius) {
    const ctx = this.ctx;
    ctx.strokeStyle = "#0a3a18";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(cx, cy - radius);
    ctx.lineTo(cx, cy + radius);
    ctx.moveTo(cx - radius, cy);
    ctx.lineTo(cx + radius, cy);
    ctx.stroke();
    ctx.strokeStyle = "#072414";
    const diag = radius * 0.98;
    for (const angle of [45, 135, 225, 315]) {
      const theta = (angle * Math.PI) / 180.0;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx + diag * Math.sin(theta), cy - diag * Math.cos(theta));
      ctx.stroke();
    }
  }

  drawCompass(cx, cy, radius) {
    const ctx = this.ctx;
    ctx.font = "bold 10px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const labels = [
      ["N", 0],
      ["E", 90],
      ["S", 180],
      ["W", 270],
    ];
    for (const [text, angle] of labels) {
      const theta = (angle * Math.PI) / 180.0;
      ctx.strokeStyle = "#39ff6a";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(cx + (radius - 2) * Math.sin(theta), cy - (radius - 2) * Math.cos(theta));
      ctx.lineTo(cx + (radius + 10) * Math.sin(theta), cy - (radius + 10) * Math.cos(theta));
      ctx.stroke();
      ctx.fillStyle = "#39ff6a";
      ctx.fillText(text, cx + (radius + 20) * Math.sin(theta), cy - (radius + 20) * Math.cos(theta));
    }
    ctx.strokeStyle = "#007000";
    ctx.lineWidth = 1;
    for (let angle = 0; angle < 360; angle += 30) {
      if (angle % 90 === 0) continue;
      const theta = (angle * Math.PI) / 180.0;
      ctx.beginPath();
      ctx.moveTo(cx + (radius - 6) * Math.sin(theta), cy - (radius - 6) * Math.cos(theta));
      ctx.lineTo(cx + radius * Math.sin(theta), cy - radius * Math.cos(theta));
      ctx.stroke();
    }
  }

  drawSweep(cx, cy, radius) {
    const ctx = this.ctx;
    for (let i = 18; i > 0; i -= 1) {
      const angle = normalizeHeading(this.sweepDeg - i * 2.2);
      const theta = (angle * Math.PI) / 180.0;
      const shade = 20 + Math.round(90 * (1.0 - i / 18.0));
      ctx.strokeStyle = `#00${shade.toString(16).padStart(2, "0")}18`;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx + radius * Math.sin(theta), cy - radius * Math.cos(theta));
      ctx.stroke();
    }
    const theta = (this.sweepDeg * Math.PI) / 180.0;
    ctx.strokeStyle = "#1cff4a";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + radius * Math.sin(theta), cy - radius * Math.cos(theta));
    ctx.stroke();
  }

  drawHome(cx, cy) {
    const ctx = this.ctx;
    ctx.strokeStyle = "#7CFF7C";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(cx, cy, 5, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(cx - 9, cy);
    ctx.lineTo(cx + 9, cy);
    ctx.moveTo(cx, cy - 9);
    ctx.lineTo(cx, cy + 9);
    ctx.stroke();
    ctx.fillStyle = "#7CFF7C";
    ctx.font = "8px system-ui, sans-serif";
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    ctx.fillText("HOME", cx + 12, cy + 16);
  }

  drawAircraft(icao, tracked, now, cx, cy, radius) {
    const [lat, lon] = this.displayPosition(tracked, now);
    if (lat == null || lon == null) return;
    const projected = projectToRadar(
      this.homeLat,
      this.homeLon,
      lat,
      lon,
      this.radiusNm,
      cx,
      cy,
      radius
    );
    if (projected.distanceNm > this.radiusNm * 1.02) return;
    tracked.distanceNm = projected.distanceNm;
    const state = tracked.state;
    const color = altitudeColor(altitudeM(state), state.onGround);
    const selected = icao === this.selectedIcao;
    const ctx = this.ctx;

    if (this.showTrails && tracked.trail && tracked.trail.length) {
      const trail = tracked.trail.slice(-16);
      const points = [];
      trail.forEach((point, idx) => {
        const p = projectToRadar(
          this.homeLat,
          this.homeLon,
          point[0],
          point[1],
          this.radiusNm,
          cx,
          cy,
          radius
        );
        if (p.distanceNm <= this.radiusNm * 1.05) points.push({ ...p, idx, n: trail.length });
      });
      for (let i = 1; i < points.length; i += 1) {
        const fade = points[i].idx / Math.max(1, points[i].n - 1);
        ctx.strokeStyle = fadeColor(color, 0.35 + 0.65 * fade);
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(points[i - 1].x, points[i - 1].y);
        ctx.lineTo(points[i].x, points[i].y);
        ctx.stroke();
      }
    }

    const heading = state.trueTrack != null ? state.trueTrack : 0.0;
    const scale = selected ? 1.15 : 1.0;
    if (state.category === 8) {
      this.drawRotorcraft(projected.x, projected.y, heading, color, scale);
    } else {
      const coords = rotatePoints(PLANE_SHAPE, heading, projected.x, projected.y, scale);
      ctx.beginPath();
      ctx.moveTo(coords[0][0], coords[0][1]);
      for (let i = 1; i < coords.length; i += 1) ctx.lineTo(coords[i][0], coords[i][1]);
      ctx.closePath();
      ctx.fillStyle = color;
      ctx.fill();
      ctx.strokeStyle = selected ? "#e8ffe9" : color;
      ctx.lineWidth = 1;
      ctx.stroke();
    }

    if (selected) {
      ctx.beginPath();
      ctx.arc(projected.x, projected.y, 16, 0, Math.PI * 2);
      ctx.strokeStyle = "#ffe066";
      ctx.lineWidth = 2;
      ctx.stroke();
    }

    if (this.showLabels || selected) {
      const alt = formatAltitude(altitudeM(state), this.units, state.onGround);
      const trend = verticalTrend(state.verticalRate);
      const label = `${displayCallsign(state)}\n${alt} ${trend}`;
      const [lx, ly] = this.placeLabel(projected.x, projected.y, label);
      ctx.fillStyle = selected ? "#ffe066" : color;
      ctx.font = "8px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace";
      ctx.textAlign = "left";
      ctx.textBaseline = "top";
      const lines = label.split("\n");
      lines.forEach((line, i) => ctx.fillText(line, lx, ly + i * 11));
    }
    this.hitPoints[icao] = [projected.x, projected.y];
  }

  placeLabel(x, y, label) {
    const lines = label.split("\n");
    const width = Math.max(...lines.map((line) => line.length)) * 6.2;
    const height = 11.0 * lines.length;
    const candidates = [
      [x + 12, y + 10],
      [x + 12, y - height - 4],
      [x - width - 12, y + 10],
      [x - width - 12, y - height - 4],
      [x + 12, y + 28],
      [x + 12, y - height - 22],
      [x - width - 12, y + 28],
      [x - width - 12, y - height - 22],
      [x + 18, y + 42],
      [x - width - 18, y + 42],
    ];
    for (const [lx, ly] of candidates) {
      const box = [lx, ly, lx + width, ly + height];
      if (!this.labelBoxes.some((other) => this.boxesOverlap(box, other))) {
        this.labelBoxes.push(box);
        return [lx, ly];
      }
    }
    const [lx, ly] = candidates[0];
    this.labelBoxes.push([lx, ly, lx + width, ly + height]);
    return [lx, ly];
  }

  boxesOverlap(a, b) {
    return !(a[2] < b[0] || a[0] > b[2] || a[3] < b[1] || a[1] > b[3]);
  }

  drawRotorcraft(x, y, heading, color, scale) {
    const ctx = this.ctx;
    const r = 6.0 * scale;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.stroke();
    const theta = (heading * Math.PI) / 180.0;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + Math.sin(theta) * 12 * scale, y - Math.cos(theta) * 12 * scale);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(x - 8 * scale, y);
    ctx.lineTo(x + 8 * scale, y);
    ctx.stroke();
  }

  handleTap(x, y) {
    let nearest = null;
    let best = 22.0;
    for (const [icao, point] of Object.entries(this.hitPoints)) {
      const dist = Math.hypot(x - point[0], y - point[1]);
      if (dist < best) {
        best = dist;
        nearest = icao;
      }
    }
    this.selectedIcao = nearest;
    if (this.onSelect) this.onSelect(nearest);
    this.redraw();
  }
}
