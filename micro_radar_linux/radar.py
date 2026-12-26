"""Tkinter radar canvas: rings, sweep, aircraft icons, trails, and hit testing."""

from __future__ import annotations

import math
import time
import tkinter as tk
from typing import Callable, Dict, List, Optional, Tuple

from . import theme
from .config import DEFAULT_HOME_LAT, DEFAULT_HOME_LON
from .geo import normalize_heading, predict_position, project_to_radar
from .models import TrackedAircraft
from .units import altitude_color, format_altitude, vertical_trend

# Nose-up aircraft silhouette in local pixels, rotated by heading.
PLANE_SHAPE = (
    (0.0, -11.0),
    (2.2, -4.0),
    (10.0, 1.5),
    (10.0, 3.6),
    (2.4, 2.2),
    (2.0, 7.0),
    (5.0, 9.2),
    (5.0, 10.6),
    (0.0, 9.0),
    (-5.0, 10.6),
    (-5.0, 9.2),
    (-2.0, 7.0),
    (-2.4, 2.2),
    (-10.0, 3.6),
    (-10.0, 1.5),
    (-2.2, -4.0),
)


def rotate_points(
    points: Tuple[Tuple[float, float], ...], heading_deg: float, cx: float, cy: float, scale: float = 1.0
) -> List[float]:
    theta = math.radians(heading_deg)
    cos_t = math.cos(theta)
    sin_t = math.sin(theta)
    flat: List[float] = []
    for x, y in points:
        xr = (x * cos_t - y * sin_t) * scale
        yr = (x * sin_t + y * cos_t) * scale
        flat.extend((cx + xr, cy + yr))
    return flat


class RadarView(tk.Canvas):
    def __init__(
        self,
        master: tk.Misc,
        on_select: Optional[Callable[[Optional[str]], None]] = None,
        **kwargs,
    ) -> None:
        super().__init__(
            master,
            background=theme.RADAR_BG,
            highlightthickness=0,
            **kwargs,
        )
        self.on_select = on_select
        self.home_lat = DEFAULT_HOME_LAT
        self.home_lon = DEFAULT_HOME_LON
        self.radius_nm = 25.0
        self.units = "aviation"
        self.show_sweep = True
        self.show_labels = True
        self.show_trails = True
        self.selected_icao: Optional[str] = None
        self.tracked: Dict[str, TrackedAircraft] = {}
        self._hit_points: Dict[str, Tuple[float, float]] = {}
        self._label_boxes: List[Tuple[float, float, float, float]] = []
        self._sweep_deg = 0.0
        self._last_anim = time.time()
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Button-1>", self._on_click)

    def set_home(self, lat: float, lon: float) -> None:
        self.home_lat = lat
        self.home_lon = lon

    def set_tracked(self, tracked: Dict[str, TrackedAircraft]) -> None:
        self.tracked = tracked

    def set_selected(self, icao24: Optional[str]) -> None:
        self.selected_icao = icao24

    def tick(self) -> None:
        now = time.time()
        dt = max(0.0, now - self._last_anim)
        self._last_anim = now
        # One revolution every 8 seconds, similar to a lively desk radar.
        self._sweep_deg = normalize_heading(self._sweep_deg + dt * 45.0)
        self.redraw()

    def _geometry(self) -> Tuple[float, float, float]:
        width = max(1, self.winfo_width())
        height = max(1, self.winfo_height())
        cx = width / 2.0
        cy = height / 2.0
        radius = max(20.0, min(width, height) / 2.0 - 28.0)
        return cx, cy, radius

    def _display_position(self, tracked: TrackedAircraft, now: float) -> Tuple[Optional[float], Optional[float]]:
        state = tracked.state
        if not state.has_position:
            return None, None
        lat = state.latitude
        lon = state.longitude
        elapsed = max(0.0, now - tracked.last_seen)
        if (
            not state.on_ground
            and state.true_track is not None
            and state.velocity is not None
            and elapsed < 20.0
        ):
            speed_kt = state.velocity * 1.943844492
            lat, lon = predict_position(lat, lon, state.true_track, speed_kt, elapsed)  # type: ignore[arg-type]
        return lat, lon

    def redraw(self) -> None:
        self.delete("all")
        self._hit_points.clear()
        self._label_boxes.clear()
        width = self.winfo_width()
        height = self.winfo_height()
        if width < 10 or height < 10:
            return
        cx, cy, radius = self._geometry()
        self.create_oval(
            cx - radius,
            cy - radius,
            cx + radius,
            cy + radius,
            fill=theme.RADAR_BG,
            outline=theme.RING_OUTER,
            width=2,
        )
        self._draw_rings(cx, cy, radius)
        self._draw_crosshairs(cx, cy, radius)
        self._draw_compass(cx, cy, radius)
        if self.show_sweep:
            self._draw_sweep(cx, cy, radius)
        self._draw_home(cx, cy)
        now = time.time()
        # Draw unselected first so the selection ring sits on top.
        items = list(self.tracked.items())
        items.sort(key=lambda pair: pair[0] == self.selected_icao)
        for icao, tracked in items:
            self._draw_aircraft(icao, tracked, now, cx, cy, radius)

    def _draw_rings(self, cx: float, cy: float, radius: float) -> None:
        rings = (
            (radius / 3.0, theme.RING_INNER, 1),
            (radius * 2.0 / 3.0, theme.RING_MID, 1),
            (radius, theme.RING_OUTER, 2),
        )
        for ring_r, color, width in rings:
            self.create_oval(
                cx - ring_r,
                cy - ring_r,
                cx + ring_r,
                cy + ring_r,
                outline=color,
                width=width,
            )
            label_nm = self.radius_nm * (ring_r / radius)
            if self.units == "metric":
                text = f"{label_nm * 1.852:.0f} km"
            else:
                text = f"{label_nm:.0f} NM"
            self.create_text(
                cx + 6,
                cy - ring_r + 10,
                text=text,
                fill=theme.TEXT_DIM,
                anchor="w",
                font=("DejaVu Sans Mono", 8),
            )

    def _draw_crosshairs(self, cx: float, cy: float, radius: float) -> None:
        self.create_line(cx, cy - radius, cx, cy + radius, fill=theme.CROSSHAIR)
        self.create_line(cx - radius, cy, cx + radius, cy, fill=theme.CROSSHAIR)
        # Subtle 45-degree ticks.
        diag = radius * 0.98
        for angle in (45, 135, 225, 315):
            theta = math.radians(angle)
            x = cx + diag * math.sin(theta)
            y = cy - diag * math.cos(theta)
            self.create_line(cx, cy, x, y, fill="#072414")

    def _draw_compass(self, cx: float, cy: float, radius: float) -> None:
        font = ("DejaVu Sans", 10, "bold")
        labels = (("N", 0), ("E", 90), ("S", 180), ("W", 270))
        for text, angle in labels:
            theta = math.radians(angle)
            inner = radius - 2
            outer = radius + 10
            x1 = cx + inner * math.sin(theta)
            y1 = cy - inner * math.cos(theta)
            x2 = cx + outer * math.sin(theta)
            y2 = cy - outer * math.cos(theta)
            self.create_line(x1, y1, x2, y2, fill=theme.ACCENT, width=2)
            lx = cx + (radius + 20) * math.sin(theta)
            ly = cy - (radius + 20) * math.cos(theta)
            self.create_text(lx, ly, text=text, fill=theme.ACCENT, font=font)
        for angle in range(0, 360, 30):
            if angle % 90 == 0:
                continue
            theta = math.radians(angle)
            x1 = cx + (radius - 6) * math.sin(theta)
            y1 = cy - (radius - 6) * math.cos(theta)
            x2 = cx + radius * math.sin(theta)
            y2 = cy - radius * math.cos(theta)
            self.create_line(x1, y1, x2, y2, fill=theme.RING_MID)

    def _draw_sweep(self, cx: float, cy: float, radius: float) -> None:
        # Trailing fan of lines behind the sweep head.
        for i in range(18, 0, -1):
            angle = normalize_heading(self._sweep_deg - i * 2.2)
            theta = math.radians(angle)
            x = cx + radius * math.sin(theta)
            y = cy - radius * math.cos(theta)
            shade = 20 + int(90 * (1.0 - i / 18.0))
            color = f"#00{shade:02x}18"
            self.create_line(cx, cy, x, y, fill=color)
        theta = math.radians(self._sweep_deg)
        x = cx + radius * math.sin(theta)
        y = cy - radius * math.cos(theta)
        self.create_line(cx, cy, x, y, fill=theme.SWEEP, width=2)

    def _draw_home(self, cx: float, cy: float) -> None:
        self.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, outline=theme.HOME, width=2)
        self.create_line(cx - 9, cy, cx + 9, cy, fill=theme.HOME)
        self.create_line(cx, cy - 9, cx, cy + 9, fill=theme.HOME)
        self.create_text(cx + 12, cy + 12, text="HOME", fill=theme.HOME, anchor="w", font=("DejaVu Sans", 8))

    def _draw_aircraft(
        self,
        icao: str,
        tracked: TrackedAircraft,
        now: float,
        cx: float,
        cy: float,
        radius: float,
    ) -> None:
        lat, lon = self._display_position(tracked, now)
        if lat is None or lon is None:
            return
        x, y, dist, _bearing = project_to_radar(
            self.home_lat, self.home_lon, lat, lon, self.radius_nm, cx, cy, radius
        )
        if dist > self.radius_nm * 1.02:
            return
        tracked.distance_nm = dist
        state = tracked.state
        color = altitude_color(state.altitude_m, state.on_ground)
        selected = icao == self.selected_icao

        if self.show_trails and tracked.trail:
            points = []
            trail = tracked.trail[-16:]
            for idx, (tlat, tlon, _ts) in enumerate(trail):
                tx, ty, tdist, _ = project_to_radar(
                    self.home_lat, self.home_lon, tlat, tlon, self.radius_nm, cx, cy, radius
                )
                if tdist <= self.radius_nm * 1.05:
                    points.append((tx, ty, idx, len(trail)))
            for i in range(1, len(points)):
                fade = points[i][2] / max(1, points[i][3] - 1)
                trail_color = self._fade_color(color, 0.35 + 0.65 * fade)
                self.create_line(
                    points[i - 1][0],
                    points[i - 1][1],
                    points[i][0],
                    points[i][1],
                    fill=trail_color,
                    width=2,
                )

        heading = state.true_track if state.true_track is not None else 0.0
        scale = 1.15 if selected else 1.0
        if state.category == 8:
            self._draw_rotorcraft(x, y, heading, color, scale)
        else:
            coords = rotate_points(PLANE_SHAPE, heading, x, y, scale)
            self.create_polygon(coords, fill=color, outline=theme.TEXT_BRIGHT if selected else color)

        if selected:
            self.create_oval(x - 16, y - 16, x + 16, y + 16, outline=theme.SELECT, width=2)

        if self.show_labels or selected:
            alt = format_altitude(state.altitude_m, self.units, state.on_ground)
            trend = vertical_trend(state.vertical_rate)
            label = f"{state.display_callsign}\n{alt} {trend}"
            lx, ly = self._place_label(x, y, label)
            self.create_text(
                lx,
                ly,
                text=label,
                fill=theme.SELECT if selected else color,
                anchor="nw",
                font=("DejaVu Sans Mono", 8),
            )
        self._hit_points[icao] = (x, y)

    def _place_label(self, x: float, y: float, label: str) -> Tuple[float, float]:
        lines = label.splitlines() or [label]
        width = max(len(line) for line in lines) * 6.2
        height = 11.0 * len(lines)
        candidates = (
            (x + 12, y + 10),
            (x + 12, y - height - 4),
            (x - width - 12, y + 10),
            (x - width - 12, y - height - 4),
            (x + 12, y + 28),
            (x + 12, y - height - 22),
            (x - width - 12, y + 28),
            (x - width - 12, y - height - 22),
            (x + 18, y + 42),
            (x - width - 18, y + 42),
        )
        for lx, ly in candidates:
            box = (lx, ly, lx + width, ly + height)
            if not any(self._boxes_overlap(box, other) for other in self._label_boxes):
                self._label_boxes.append(box)
                return lx, ly
        lx, ly = candidates[0]
        self._label_boxes.append((lx, ly, lx + width, ly + height))
        return lx, ly

    @staticmethod
    def _boxes_overlap(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> bool:
        return not (a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3])

    def _draw_rotorcraft(self, x: float, y: float, heading: float, color: str, scale: float) -> None:
        r = 6.0 * scale
        self.create_oval(x - r, y - r, x + r, y + r, outline=color, width=2)
        theta = math.radians(heading)
        self.create_line(
            x,
            y,
            x + math.sin(theta) * 12 * scale,
            y - math.cos(theta) * 12 * scale,
            fill=color,
            width=2,
        )
        self.create_line(x - 8 * scale, y, x + 8 * scale, y, fill=color)

    def _fade_color(self, hex_color: str, factor: float) -> str:
        hex_color = hex_color.lstrip("#")
        r = int(hex_color[0:2], 16)
        g = int(hex_color[2:4], 16)
        b = int(hex_color[4:6], 16)
        factor = max(0.15, min(1.0, factor))
        return f"#{int(r * factor):02x}{int(g * factor):02x}{int(b * factor):02x}"

    def _on_click(self, event: tk.Event) -> None:
        nearest = None
        best = 18.0
        for icao, (x, y) in self._hit_points.items():
            dist = math.hypot(event.x - x, event.y - y)
            if dist < best:
                best = dist
                nearest = icao
        self.selected_icao = nearest
        if self.on_select:
            self.on_select(nearest)
        self.redraw()
