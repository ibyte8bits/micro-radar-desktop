"""Main Tkinter application window."""

from __future__ import annotations

import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import theme
from .config import save_config
from .geo import destination_point, haversine_nm, initial_bearing_deg
from .models import TrackedAircraft
from .radar import RadarView
from .routes import (
    UNKNOWN_AIRPORT,
    RouteLookupClient,
    RouteLookupWorker,
    normalize_airport_code,
    normalize_callsign,
    plane_for_selection_lookup,
)
from .tracker import FlightTracker
from .usage import UsageCounter
from .units import (
    AVIATION,
    METRIC,
    display_range_to_nm,
    format_altitude,
    format_range,
    format_speed,
    mps_to_kt,
    nm_to_display_range,
    range_presets,
)

TABLE_COLUMNS = (
    ("callsign", "Callsign", 92, "w"),
    ("orig", "Orig", 52, "center"),
    ("dest", "Dest", 52, "center"),
    ("alt", "Alt", 78, "center"),
    ("spd", "Speed", 72, "center"),
    ("hdg", "Hdg", 48, "center"),
)


def _style_option_menu(menu: tk.OptionMenu) -> None:
    menu.configure(
        bg=theme.BUTTON,
        fg=theme.TEXT_BRIGHT,
        activebackground=theme.BUTTON_ACTIVE,
        activeforeground=theme.TEXT_BRIGHT,
        highlightthickness=0,
        relief="flat",
        bd=0,
        padx=8,
        pady=2,
        anchor="w",
    )
    menu["menu"].configure(
        bg=theme.PANEL,
        fg=theme.TEXT_BRIGHT,
        activebackground=theme.TABLE_SEL,
        activeforeground=theme.TEXT_BRIGHT,
    )


class AircraftTable(tk.Frame):
    """Dark sortable Treeview with aligned Callsign/Orig/Dest/Alt/Speed/Hdg columns."""

    COLUMNS = TABLE_COLUMNS

    def __init__(
        self,
        master: tk.Misc,
        on_select: Callable[[str], None],
        on_sort: Callable[[str], None],
    ) -> None:
        super().__init__(master, bg=theme.PANEL)
        self.on_select = on_select
        self.on_sort = on_sort
        self.selected: Optional[str] = None
        self._rows: List[dict] = []
        self._suppress_select = False

        self._configure_style(master)
        columns = tuple(col[0] for col in self.COLUMNS)
        self.tree = ttk.Treeview(
            self,
            columns=columns,
            show="headings",
            selectmode="browse",
            style="Radar.Treeview",
        )
        for key, title, width, anchor in self.COLUMNS:
            self.tree.heading(key, text=title, command=lambda c=key: self.on_sort(c))
            self.tree.column(key, width=width, minwidth=width, anchor=anchor, stretch=True)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

    def _configure_style(self, master: tk.Misc) -> None:
        style = ttk.Style(master)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Radar.Treeview",
            background=theme.TABLE_BG,
            fieldbackground=theme.TABLE_BG,
            foreground=theme.TEXT,
            rowheight=22,
            borderwidth=0,
            relief="flat",
            font=("DejaVu Sans Mono", 9),
        )
        style.configure(
            "Radar.Treeview.Heading",
            background=theme.PANEL_ALT,
            foreground=theme.ACCENT,
            relief="flat",
            borderwidth=0,
            font=("DejaVu Sans Mono", 9, "bold"),
        )
        style.map(
            "Radar.Treeview",
            background=[("selected", theme.TABLE_SEL)],
            foreground=[("selected", theme.TEXT_BRIGHT)],
        )
        style.map(
            "Radar.Treeview.Heading",
            background=[("active", theme.BUTTON_ACTIVE)],
            foreground=[("active", theme.TEXT_BRIGHT)],
        )
        try:
            style.layout("Radar.Treeview", style.layout("Treeview"))
            style.layout("Radar.Treeview.Heading", style.layout("Treeview.Heading"))
        except tk.TclError:
            pass

    def set_rows(self, rows: Sequence[dict], selected: Optional[str]) -> None:
        self._rows = list(rows)
        self.selected = selected
        self._suppress_select = True
        try:
            existing = set(self.tree.get_children())
            wanted = []
            for row in rows:
                icao = row["icao"]
                values = tuple(row[key] for key, _title, _width, _anchor in self.COLUMNS)
                if icao in existing:
                    self.tree.item(icao, values=values)
                else:
                    self.tree.insert("", "end", iid=icao, values=values)
                wanted.append(icao)
            for icao in existing:
                if icao not in wanted:
                    self.tree.delete(icao)
            for index, icao in enumerate(wanted):
                self.tree.move(icao, "", index)
            if selected and self.tree.exists(selected):
                self.tree.selection_set(selected)
                self.tree.see(selected)
            else:
                current = self.tree.selection()
                if current:
                    self.tree.selection_remove(*current)
        finally:
            self._suppress_select = False

    def _on_tree_select(self, _event=None) -> None:
        if self._suppress_select:
            return
        selection = self.tree.selection()
        if not selection:
            return
        self.selected = selection[0]
        self.on_select(self.selected)

    def exists(self, icao: str) -> bool:
        return bool(self.tree.exists(icao))

    def selection_set(self, icao: str) -> None:
        self.selected = icao
        if self.tree.exists(icao):
            self._suppress_select = True
            try:
                self.tree.selection_set(icao)
            finally:
                self._suppress_select = False

    def selection(self) -> Tuple[str, ...]:
        return tuple(self.tree.selection())

    def selection_remove(self, *_args) -> None:
        self.selected = None
        current = self.tree.selection()
        if current:
            self._suppress_select = True
            try:
                self.tree.selection_remove(*current)
            finally:
                self._suppress_select = False

    def see(self, icao: str) -> None:
        if self.tree.exists(icao):
            self.tree.see(icao)


class SettingsDialog(tk.Toplevel):
    def __init__(self, master: "RadarApp") -> None:
        super().__init__(master)
        self.master_app = master
        self.title("Radar Settings")
        self.configure(bg=theme.PANEL)
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        cfg = master.config_data
        self.vars = {
            "lat": tk.StringVar(value=f"{cfg['lat']:.4f}"),
            "lon": tk.StringVar(value=f"{cfg['lon']:.4f}"),
            "alt_m": tk.StringVar(value=f"{cfg['alt_m']:.0f}"),
            "radius": tk.StringVar(
                value=f"{nm_to_display_range(cfg['radius_nm'], cfg['units']):.0f}"
            ),
            "source": tk.StringVar(value=cfg["source"]),
            "credentials": tk.StringVar(value=cfg.get("credentials") or ""),
            "units": tk.StringVar(value=cfg["units"]),
            "interval": tk.StringVar(value=f"{cfg['interval']:.0f}"),
            "sweep": tk.BooleanVar(value=cfg["sweep"]),
            "labels": tk.BooleanVar(value=cfg["labels"]),
            "trails": tk.BooleanVar(value=cfg["trails"]),
            "show_ground": tk.BooleanVar(value=cfg["show_ground"]),
            "flightaware_api_key": tk.StringVar(value=cfg.get("flightaware_api_key") or ""),
        }

        body = tk.Frame(self, bg=theme.PANEL, padx=16, pady=12)
        body.pack(fill="both", expand=True)

        rows = [
            ("Home latitude", "lat"),
            ("Home longitude", "lon"),
            ("Home altitude (m)", "alt_m"),
            ("Radar range", "radius"),
            ("Poll interval (s)", "interval"),
            ("OpenSky credentials.json", "credentials"),
        ]
        for idx, (label, key) in enumerate(rows):
            tk.Label(body, text=label, bg=theme.PANEL, fg=theme.TEXT, anchor="w").grid(
                row=idx, column=0, sticky="w", pady=4, padx=(0, 10)
            )
            entry = tk.Entry(
                body,
                textvariable=self.vars[key],
                bg=theme.ENTRY_BG,
                fg=theme.TEXT_BRIGHT,
                insertbackground=theme.ACCENT,
                relief="flat",
                width=36,
            )
            entry.grid(row=idx, column=1, sticky="ew", pady=4)
            if key == "credentials":
                tk.Button(
                    body,
                    text="Browse",
                    command=self._browse,
                    bg=theme.BUTTON,
                    fg=theme.TEXT_BRIGHT,
                    activebackground=theme.BUTTON_ACTIVE,
                    relief="flat",
                ).grid(row=idx, column=2, padx=(8, 0))

        tk.Label(body, text="FlightAware API key", bg=theme.PANEL, fg=theme.TEXT, anchor="w").grid(
            row=6, column=0, sticky="w", pady=4, padx=(0, 10)
        )
        tk.Entry(
            body,
            textvariable=self.vars["flightaware_api_key"],
            bg=theme.ENTRY_BG,
            fg=theme.TEXT_BRIGHT,
            insertbackground=theme.ACCENT,
            relief="flat",
            width=36,
            show="*",
        ).grid(row=6, column=1, sticky="ew", pady=4)

        tk.Label(body, text="Source", bg=theme.PANEL, fg=theme.TEXT, anchor="w").grid(
            row=7, column=0, sticky="w", pady=4
        )
        source = tk.OptionMenu(
            body,
            self.vars["source"],
            "auto",
            "opensky",
            "adsb.lol",
            "airplanes.live",
            "demo",
        )
        _style_option_menu(source)
        source.grid(row=7, column=1, sticky="ew", pady=4)

        tk.Label(body, text="Units", bg=theme.PANEL, fg=theme.TEXT, anchor="w").grid(
            row=8, column=0, sticky="w", pady=4
        )
        units = tk.OptionMenu(body, self.vars["units"], AVIATION, METRIC)
        _style_option_menu(units)
        units.grid(row=8, column=1, sticky="ew", pady=4)

        checks = tk.Frame(body, bg=theme.PANEL)
        checks.grid(row=9, column=0, columnspan=3, sticky="w", pady=(8, 4))
        for text, key in (
            ("Radar sweep", "sweep"),
            ("Aircraft labels", "labels"),
            ("Position trails", "trails"),
            ("Show ground traffic", "show_ground"),
        ):
            tk.Checkbutton(
                checks,
                text=text,
                variable=self.vars[key],
                bg=theme.PANEL,
                fg=theme.TEXT,
                selectcolor=theme.ENTRY_BG,
                activebackground=theme.PANEL,
                activeforeground=theme.ACCENT,
            ).pack(anchor="w")

        hint = tk.Label(
            body,
            text="Credentials and the FlightAware key stay on this machine and are never logged.",
            bg=theme.PANEL,
            fg=theme.TEXT_DIM,
            wraplength=420,
            justify="left",
        )
        hint.grid(row=10, column=0, columnspan=3, sticky="w", pady=(4, 2))
        usage = tk.Label(
            body,
            text=master.usage.summary(),
            bg=theme.PANEL,
            fg=theme.TEXT_DIM,
            wraplength=420,
            justify="left",
        )
        usage.grid(row=11, column=0, columnspan=3, sticky="w", pady=(0, 8))

        buttons = tk.Frame(body, bg=theme.PANEL)
        buttons.grid(row=12, column=0, columnspan=3, sticky="e")
        tk.Button(
            buttons,
            text="Cancel",
            command=self.destroy,
            bg=theme.BUTTON,
            fg=theme.TEXT,
            relief="flat",
            padx=12,
        ).pack(side="right", padx=(8, 0))
        tk.Button(
            buttons,
            text="Save",
            command=self._save,
            bg=theme.BUTTON_ACTIVE,
            fg=theme.TEXT_BRIGHT,
            relief="flat",
            padx=12,
        ).pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.wait_visibility()
        self.focus_set()

    def _browse(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="Select OpenSky credentials.json",
            filetypes=(("JSON files", "*.json"), ("All files", "*.*")),
        )
        if path:
            self.vars["credentials"].set(path)

    def _save(self) -> None:
        try:
            lat = float(self.vars["lat"].get())
            lon = float(self.vars["lon"].get())
            alt_m = float(self.vars["alt_m"].get())
            radius_display = float(self.vars["radius"].get())
            interval = float(self.vars["interval"].get())
        except ValueError:
            messagebox.showerror("Invalid settings", "Latitude, longitude, range, altitude, and interval must be numbers.", parent=self)
            return
        units = self.vars["units"].get()
        source = self.vars["source"].get()
        self.master_app.apply_settings(
            {
                "lat": lat,
                "lon": lon,
                "alt_m": alt_m,
                "radius_nm": display_range_to_nm(radius_display, units),
                "source": source,
                "demo": source == "demo",
                "credentials": self.vars["credentials"].get().strip(),
                "units": units,
                "interval": interval,
                "sweep": bool(self.vars["sweep"].get()),
                "labels": bool(self.vars["labels"].get()),
                "trails": bool(self.vars["trails"].get()),
                "show_ground": bool(self.vars["show_ground"].get()),
                "flightaware_api_key": self.vars["flightaware_api_key"].get().strip(),
            }
        )
        self.destroy()


class RadarApp(tk.Tk):
    def __init__(self, config_data: Dict) -> None:
        super().__init__()
        self.config_data = dict(config_data)
        self.title("Flight Tracker — micro-radar")
        self.configure(bg=theme.BG)
        self.minsize(860, 560)
        self.geometry("1280x720")
        self.tracked: Dict[str, TrackedAircraft] = {}
        self.selected_icao: Optional[str] = None
        self.sort_column = "callsign"
        self.sort_reverse = False
        self.last_result_source = "—"
        self.last_update = 0.0
        self.last_error = ""
        self.last_notice = ""
        self.fullscreen = bool(self.config_data.get("fullscreen"))
        self.tracker = FlightTracker()
        self.usage = UsageCounter()
        self.routes = RouteLookupWorker(
            RouteLookupClient(
                flightaware_api_key=str(self.config_data.get("flightaware_api_key") or ""),
                usage=self.usage,
            )
        )

        self._build_ui()
        self._bind_keys()
        self._apply_runtime_to_widgets()
        if self.fullscreen:
            self.attributes("-fullscreen", True)

        self.tracker.start(self.config_data)
        self.routes.start()
        self.after(80, self._poll_results)
        self.after(50, self._animate)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        header = tk.Frame(self, bg=theme.BG, padx=10, pady=8)
        header.pack(fill="x")
        title_box = tk.Frame(header, bg=theme.BG)
        title_box.pack(side="left")
        tk.Label(
            title_box,
            text="Flight Tracker",
            bg=theme.BG,
            fg=theme.ACCENT,
            font=("DejaVu Sans", 18, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_box,
            text="micro-radar  ·  inspired by micro-radar-CYD",
            bg=theme.BG,
            fg=theme.TEXT_DIM,
            font=("DejaVu Sans", 9),
        ).pack(anchor="w")

        controls = tk.Frame(header, bg=theme.BG)
        controls.pack(side="right")

        tk.Label(controls, text="Range", bg=theme.BG, fg=theme.TEXT_DIM).pack(side="left", padx=(0, 4))
        self.range_var = tk.StringVar()
        self.range_menu = tk.OptionMenu(controls, self.range_var, "25 NM")
        _style_option_menu(self.range_menu)
        self.range_menu.pack(side="left", padx=(0, 8))
        self.range_var.trace_add("write", lambda *_args: self._on_range_changed())

        self.units_btn = tk.Button(
            controls,
            text="ft / kt / NM",
            command=self._toggle_units,
            bg=theme.BUTTON,
            fg=theme.TEXT_BRIGHT,
            activebackground=theme.BUTTON_ACTIVE,
            relief="flat",
            padx=8,
        )
        self.units_btn.pack(side="left", padx=3)

        self.pause_btn = tk.Button(
            controls,
            text="Pause",
            command=self._toggle_pause,
            bg=theme.BUTTON,
            fg=theme.TEXT_BRIGHT,
            activebackground=theme.BUTTON_ACTIVE,
            relief="flat",
            padx=8,
        )
        self.pause_btn.pack(side="left", padx=3)

        tk.Button(
            controls,
            text="Refresh",
            command=self.tracker.request_refresh,
            bg=theme.BUTTON,
            fg=theme.TEXT_BRIGHT,
            activebackground=theme.BUTTON_ACTIVE,
            relief="flat",
            padx=8,
        ).pack(side="left", padx=3)

        tk.Button(
            controls,
            text="Settings",
            command=self._open_settings,
            bg=theme.BUTTON,
            fg=theme.TEXT_BRIGHT,
            activebackground=theme.BUTTON_ACTIVE,
            relief="flat",
            padx=8,
        ).pack(side="left", padx=3)

        tk.Button(
            controls,
            text="Fullscreen",
            command=self._toggle_fullscreen,
            bg=theme.BUTTON,
            fg=theme.TEXT_BRIGHT,
            activebackground=theme.BUTTON_ACTIVE,
            relief="flat",
            padx=8,
        ).pack(side="left", padx=3)

        self.body = tk.PanedWindow(self, orient="horizontal", bg=theme.BG, sashwidth=6, sashrelief="flat")
        self.body.pack(fill="both", expand=True, padx=8, pady=(0, 4))

        radar_frame = tk.Frame(self.body, bg=theme.RADAR_BG)
        self.radar = RadarView(radar_frame, on_select=self._select_aircraft)
        self.radar.pack(fill="both", expand=True)
        self.body.add(radar_frame, stretch="always", minsize=360)

        side = tk.Frame(self.body, bg=theme.PANEL)
        self.body.add(side, stretch="never", minsize=420)

        tk.Label(
            side,
            text="Nearby aircraft",
            bg=theme.PANEL,
            fg=theme.ACCENT,
            font=("DejaVu Sans", 11, "bold"),
            anchor="w",
            padx=8,
            pady=6,
        ).pack(fill="x")

        self.table = AircraftTable(side, on_select=self._on_table_select, on_sort=self._sort_by)
        self.table.pack(fill="both", expand=True, padx=6)

        details = tk.Frame(side, bg=theme.PANEL_ALT, padx=10, pady=8)
        details.pack(fill="x", padx=6, pady=6)
        tk.Label(
            details,
            text="Selected flight",
            bg=theme.PANEL_ALT,
            fg=theme.ACCENT,
            font=("DejaVu Sans", 10, "bold"),
            anchor="w",
        ).pack(fill="x")
        self.details_var = tk.StringVar(value="Click an aircraft on the radar or in the table.")
        self.details_label = tk.Label(
            details,
            textvariable=self.details_var,
            bg=theme.PANEL_ALT,
            fg=theme.TEXT,
            justify="left",
            anchor="nw",
            font=("DejaVu Sans Mono", 9),
            wraplength=400,
        )
        self.details_label.pack(fill="x", pady=(4, 0))
        self.usage_var = tk.StringVar(value=self.usage.summary())
        tk.Label(
            details,
            textvariable=self.usage_var,
            bg=theme.PANEL_ALT,
            fg=theme.TEXT_DIM,
            justify="left",
            anchor="w",
            font=("DejaVu Sans", 8),
        ).pack(fill="x", pady=(6, 0))
        self.flightaware_btn = tk.Button(
            details,
            text="Open in FlightAware",
            command=self._open_flightaware,
            bg=theme.BUTTON,
            fg=theme.TEXT_BRIGHT,
            activebackground=theme.BUTTON_ACTIVE,
            relief="flat",
            padx=8,
            pady=2,
            state="disabled",
        )
        self.flightaware_btn.pack(anchor="w", pady=(6, 0))

        legend = tk.Frame(side, bg=theme.PANEL, padx=8, pady=4)
        legend.pack(fill="x")
        tk.Label(legend, text="Altitude", bg=theme.PANEL, fg=theme.TEXT_DIM).pack(side="left")
        for label, color in (
            ("GND", "#9aa0a6"),
            ("<2k", "#ff7a45"),
            ("<10k", "#ffd24a"),
            ("<20k", "#7dff6b"),
            ("<30k", "#4ad2ff"),
            ("30k+", "#d28cff"),
        ):
            tk.Label(legend, text="● " + label, bg=theme.PANEL, fg=color, font=("DejaVu Sans", 8)).pack(
                side="left", padx=3
            )

        self.status = tk.Label(
            self,
            text="Starting…",
            bg=theme.STATUS_BG,
            fg=theme.TEXT,
            anchor="w",
            padx=10,
            pady=5,
            font=("DejaVu Sans Mono", 9),
        )
        self.status.pack(fill="x", side="bottom")

        self.bind("<Configure>", self._on_resize)

    def _bind_keys(self) -> None:
        self.bind("<F11>", lambda _e: self._toggle_fullscreen())
        self.bind("<Escape>", self._on_escape)
        self.bind("<space>", lambda _e: self._toggle_pause())
        self.bind("<F5>", lambda _e: self.tracker.request_refresh())

    def _apply_runtime_to_widgets(self) -> None:
        units = self.config_data["units"]
        presets = range_presets(units)
        labels = []
        for value in presets:
            labels.append(f"{value:.0f} {'km' if units == METRIC else 'NM'}")
        current = nm_to_display_range(self.config_data["radius_nm"], units)
        current_label = f"{current:.0f} {'km' if units == METRIC else 'NM'}"
        if current_label not in labels:
            labels.append(current_label)
        menu = self.range_menu["menu"]
        menu.delete(0, "end")
        for label in labels:
            menu.add_command(label=label, command=lambda value=label: self.range_var.set(value))
        if self.range_var.get() != current_label:
            self.range_var.set(current_label)
        self.units_btn.configure(text="m / km/h / km" if units == METRIC else "ft / kt / NM")
        self.radar.home_lat = self.config_data["lat"]
        self.radar.home_lon = self.config_data["lon"]
        self.radar.radius_nm = self.config_data["radius_nm"]
        self.radar.units = units
        self.radar.show_sweep = self.config_data["sweep"]
        self.radar.show_labels = self.config_data["labels"]
        self.radar.show_trails = self.config_data["trails"]

    def apply_settings(self, updates: Dict) -> None:
        self.config_data.update(updates)
        if self.config_data.get("source") == "demo":
            self.config_data["demo"] = True
        elif updates.get("demo") is False or (
            "source" in updates and updates.get("source") != "demo"
        ):
            self.config_data["demo"] = False
        self._apply_runtime_to_widgets()
        self.routes.client.flightaware_api_key = str(
            self.config_data.get("flightaware_api_key") or ""
        ).strip()
        self.tracker.update_settings(self.config_data)
        self.tracker.request_refresh()
        if self.config_data.get("_save", True):
            try:
                save_config(self.config_data)
            except OSError as exc:
                self.last_error = f"Could not save config: {exc}"
        self._refresh_table()
        self._update_details()
        self._update_status()

    def _on_range_changed(self, _event=None) -> None:
        text = (self.range_var.get() or "").split()
        if not text:
            return
        try:
            value = float(text[0])
        except ValueError:
            return
        radius_nm = display_range_to_nm(value, self.config_data["units"])
        if abs(radius_nm - float(self.config_data["radius_nm"])) < 0.05:
            return
        self.apply_settings({"radius_nm": radius_nm})

    def _toggle_units(self) -> None:
        new_units = METRIC if self.config_data["units"] == AVIATION else AVIATION
        self.apply_settings({"units": new_units})

    def _toggle_pause(self) -> None:
        if self.tracker.paused:
            self.tracker.resume()
            self.pause_btn.configure(text="Pause")
        else:
            self.tracker.pause()
            self.pause_btn.configure(text="Resume")
        self._update_status()

    def _toggle_fullscreen(self) -> None:
        self.fullscreen = not self.fullscreen
        self.attributes("-fullscreen", self.fullscreen)
        self.config_data["fullscreen"] = self.fullscreen

    def _on_escape(self, _event=None) -> None:
        if self.fullscreen:
            self._toggle_fullscreen()
            return
        self._select_aircraft(None)

    def _open_settings(self) -> None:
        SettingsDialog(self)

    def _on_resize(self, event: tk.Event) -> None:
        if event.widget is not self:
            return
        # Keep a usable side panel on Pi-sized screens without crowding the radar.
        width = self.winfo_width()
        if width < 1000:
            try:
                self.body.paneconfigure(self.body.panes()[1], minsize=280)
            except tk.TclError:
                pass

    def _poll_results(self) -> None:
        result = self.tracker.poll_result()
        while result is not None:
            self._ingest(result)
            result = self.tracker.poll_result()
        route_update = self.routes.poll_result()
        routes_changed = False
        while route_update is not None:
            self._apply_routes(route_update)
            routes_changed = True
            route_update = self.routes.poll_result()
        if routes_changed:
            self._refresh_table()
            self._update_details()
        self.after(120, self._poll_results)

    def _ingest(self, result) -> None:
        now = time.time()
        self.last_result_source = result.source
        self.last_update = result.fetched_at or now
        self.last_error = result.error
        self.last_notice = result.notice
        show_ground = bool(self.config_data.get("show_ground"))
        seen = set()
        for aircraft in result.aircraft:
            if not aircraft.has_position:
                continue
            if aircraft.on_ground and not show_ground:
                continue
            dist = haversine_nm(
                self.config_data["lat"],
                self.config_data["lon"],
                aircraft.latitude,  # type: ignore[arg-type]
                aircraft.longitude,  # type: ignore[arg-type]
            )
            if dist > self.config_data["radius_nm"] * 1.02:
                continue
            seen.add(aircraft.icao24)
            tracked = self.tracked.get(aircraft.icao24)
            if tracked is None:
                tracked = TrackedAircraft(state=aircraft, last_seen=now)
                tracked.trail.extend(self._seed_trail(aircraft, now))
                self.tracked[aircraft.icao24] = tracked
            else:
                tracked.update(aircraft, now)
            self._apply_cached_route(tracked)
            tracked.distance_nm = dist
            tracked.bearing_deg = initial_bearing_deg(
                self.config_data["lat"],
                self.config_data["lon"],
                aircraft.latitude,  # type: ignore[arg-type]
                aircraft.longitude,  # type: ignore[arg-type]
            )
        # Drop aircraft that disappeared, unless this was an error with no data.
        if result.aircraft or not result.error:
            for icao in list(self.tracked):
                if icao not in seen:
                    del self.tracked[icao]
                    if self.selected_icao == icao:
                        self.selected_icao = None
        self.radar.set_home(self.config_data["lat"], self.config_data["lon"])
        self.radar.radius_nm = self.config_data["radius_nm"]
        self.radar.set_tracked(self.tracked)
        self.radar.set_selected(self.selected_icao)
        self._refresh_table()
        self._update_details()
        self._update_status()

    def _display_airport(self, code: str) -> str:
        normalized = normalize_airport_code(code)
        return normalized if normalized else UNKNOWN_AIRPORT

    def _apply_route_to_state(self, state, route) -> None:
        if route is None:
            if not state.origin:
                state.origin = UNKNOWN_AIRPORT
            else:
                state.origin = self._display_airport(state.origin)
            if not state.destination:
                state.destination = UNKNOWN_AIRPORT
            else:
                state.destination = self._display_airport(state.destination)
            return
        state.origin = route.origin or UNKNOWN_AIRPORT
        state.destination = route.destination or UNKNOWN_AIRPORT
        if route.origin_name:
            state.origin_name = route.origin_name
        if route.destination_name:
            state.destination_name = route.destination_name

    def _apply_cached_route(self, tracked: TrackedAircraft) -> None:
        state = tracked.state
        # Demo traffic already carries 3-letter routes.
        if self.config_data.get("demo") or self.config_data.get("source") == "demo":
            self._apply_route_to_state(state, None)
            return
        callsign = normalize_callsign(state.callsign)
        cached = self.routes.cached(callsign) if callsign else None
        if cached is not None:
            self._apply_route_to_state(state, cached)
        else:
            self._apply_route_to_state(state, None)

    def _apply_routes(self, routes: Dict) -> None:
        for tracked in self.tracked.values():
            callsign = normalize_callsign(tracked.state.callsign)
            route = routes.get(callsign)
            if route is not None:
                self._apply_route_to_state(tracked.state, route)

    def _request_selected_route(self) -> None:
        if self.config_data.get("demo") or self.config_data.get("source") == "demo":
            return
        if not self.selected_icao or self.selected_icao not in self.tracked:
            return
        tracked = self.tracked[self.selected_icao]
        state = tracked.state
        plane = plane_for_selection_lookup(
            {
                "callsign": state.callsign,
                "lat": state.latitude,
                "lng": state.longitude,
            }
        )
        if plane is None or not state.has_position:
            return
        cached = self.routes.cached(plane["callsign"])
        if cached is not None:
            self._apply_route_to_state(state, cached)
            return
        self.routes.request([plane])

    def _seed_trail(self, aircraft, now: float):
        if not aircraft.has_position:
            return []
        points = []
        if (
            not aircraft.on_ground
            and aircraft.true_track is not None
            and aircraft.velocity
            and aircraft.velocity > 1.0
        ):
            back_bearing = (aircraft.true_track + 180.0) % 360.0
            speed_kt = mps_to_kt(aircraft.velocity)
            for seconds_ago in (36, 24, 12):
                dist_nm = speed_kt * (seconds_ago / 3600.0)
                lat, lon = destination_point(
                    aircraft.latitude, aircraft.longitude, back_bearing, dist_nm
                )
                points.append((lat, lon, now - seconds_ago))
        points.append((aircraft.latitude, aircraft.longitude, now))
        return points

    def _animate(self) -> None:
        self.radar.tick()
        self.after(50, self._animate)

    def _visible_rows(self):
        rows = []
        units = self.config_data["units"]
        for icao, tracked in self.tracked.items():
            state = tracked.state
            origin = self._display_airport(state.origin) if state.origin else UNKNOWN_AIRPORT
            destination = (
                self._display_airport(state.destination) if state.destination else UNKNOWN_AIRPORT
            )
            rows.append(
                {
                    "icao": icao,
                    "callsign": state.display_callsign,
                    "orig": origin,
                    "dest": destination,
                    "alt": format_altitude(state.altitude_m, units, state.on_ground),
                    "spd": format_speed(state.velocity, units),
                    "hdg": "—" if state.true_track is None else f"{state.true_track:.0f}°",
                    "sort": {
                        "callsign": state.display_callsign,
                        "orig": origin,
                        "dest": destination,
                        "alt": state.altitude_m if state.altitude_m is not None else -1,
                        "spd": state.velocity if state.velocity is not None else -1,
                        "hdg": state.true_track if state.true_track is not None else -1,
                    },
                }
            )
        key = self.sort_column
        rows.sort(key=lambda row: row["sort"].get(key, row["callsign"]), reverse=self.sort_reverse)
        return rows

    def _refresh_table(self) -> None:
        self.table.set_rows(self._visible_rows(), self.selected_icao)

    def _sort_by(self, column: str) -> None:
        if self.sort_column == column:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column = column
            self.sort_reverse = False
        self._refresh_table()

    def _on_table_select(self, icao24: Optional[str] = None) -> None:
        if not icao24:
            selection = self.table.selection()
            if not selection:
                return
            icao24 = selection[0]
        # Treeview refresh can re-fire <<TreeviewSelect>> for the same row.
        if icao24 == self.selected_icao:
            return
        self._select_aircraft(icao24, from_table=True)

    def _select_aircraft(self, icao24: Optional[str], from_table: bool = False) -> None:
        self.selected_icao = icao24
        self.radar.set_selected(icao24)
        if not from_table:
            if icao24 and self.table.exists(icao24):
                self.table.selection_set(icao24)
                self.table.see(icao24)
            else:
                self.table.selection_remove(*self.table.selection())
        self._request_selected_route()
        self._refresh_table()
        self._update_details()
        self.radar.redraw()

    def _selected_callsign(self) -> str:
        if not self.selected_icao or self.selected_icao not in self.tracked:
            return ""
        return normalize_callsign(self.tracked[self.selected_icao].state.callsign)

    def _open_flightaware(self) -> None:
        callsign = self._selected_callsign()
        if not callsign:
            return
        webbrowser.open(f"https://www.flightaware.com/live/flight/{callsign}")

    def _update_flightaware_button(self) -> None:
        enabled = bool(self._selected_callsign())
        self.flightaware_btn.configure(state="normal" if enabled else "disabled")
        self.usage_var.set(self.usage.summary())

    def _update_details(self) -> None:
        if not self.selected_icao or self.selected_icao not in self.tracked:
            self.details_var.set("Click an aircraft on the radar or in the table.")
            self._update_flightaware_button()
            return
        tracked = self.tracked[self.selected_icao]
        state = tracked.state
        units = self.config_data["units"]
        origin = self._display_airport(state.origin) if state.origin else UNKNOWN_AIRPORT
        destination = (
            self._display_airport(state.destination) if state.destination else UNKNOWN_AIRPORT
        )
        origin_line = origin
        if state.origin_name and origin != UNKNOWN_AIRPORT:
            origin_line = f"{origin}  {state.origin_name}"
        dest_line = destination
        if state.destination_name and destination != UNKNOWN_AIRPORT:
            dest_line = f"{destination}  {state.destination_name}"
        type_bits = []
        if state.aircraft_type:
            type_bits.append(state.aircraft_type)
        if state.registration:
            type_bits.append(state.registration)
        if state.origin_country:
            type_bits.append(state.origin_country)
        text = (
            f"Callsign: {state.display_callsign}\n"
            f"ICAO24:   {state.icao24.upper()}\n"
            f"Altitude: {format_altitude(state.altitude_m, units, state.on_ground)}\n"
            f"Speed:    {format_speed(state.velocity, units)}\n"
            f"Heading:  {'—' if state.true_track is None else f'{state.true_track:.0f}°'}\n"
            f"Squawk:   {state.squawk or '—'}\n"
            f"Origin:      {origin_line}\n"
            f"Destination: {dest_line}\n"
            f"Type:     {', '.join(type_bits) if type_bits else '—'}"
        )
        self.details_var.set(text)
        self._update_flightaware_button()

    def _update_status(self) -> None:
        paused = "PAUSED · " if self.tracker.paused else ""
        stamp = "—"
        if self.last_update:
            stamp = time.strftime("%H:%M:%S", time.localtime(self.last_update))
        count = len(self.tracked)
        home = f"{self.config_data['lat']:.4f},{self.config_data['lon']:.4f}"
        rng = format_range(self.config_data["radius_nm"], self.config_data["units"])
        parts = [
            f"{paused}source {self.last_result_source}",
            f"updated {stamp}",
            f"{count} aircraft",
            f"home {home}",
            f"range {rng}",
        ]
        if self.last_notice:
            parts.append(self.last_notice)
        if self.last_error:
            parts.append(self.last_error)
        color = theme.ERROR if self.last_error else (theme.WARN if self.tracker.paused else theme.TEXT)
        self.status.configure(text="  ·  ".join(parts), fg=color)

    def _on_close(self) -> None:
        if self.config_data.get("_save", True):
            try:
                save_config(self.config_data)
            except OSError:
                pass
        self.tracker.stop()
        self.routes.stop()
        self.destroy()


def run_app(config_data: Dict) -> None:
    app = RadarApp(config_data)
    app.mainloop()
