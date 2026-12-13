"""Per-user drawing preferences and the editable starting point for a new project."""

import math
import tkinter as tk
from tkinter import ttk

from native_layout import ScrollableForm, place_dialog
from project import new_project, start_supply
from standard_basis import DEFAULT_PROFILE, PROFILE_LABELS
from standard_profile_ui import ProfileEditor, patched
from upstream import LEGACY_DC_PRESETS, NETWORK_PRESETS


ALL_PRESETS = {**NETWORK_PRESETS, **LEGACY_DC_PRESETS}
LAYOUTS = {
    "": "Tom tegning",
    "network": "Foranliggende nett og første fordeling",
    "generator": "Generator og første fordeling",
    "transformer": "Nett, transformator og første fordeling",
    "dc": "DC-kilde og første fordeling",
}
AC_PRESET = "230 V IT · 3L + PE"
DC_PRESET = "110 V DC IT · isolert"
ROUTES = {"orthogonal": "Rettvinklet", "direct": "Direkte"}
WHEEL_MODES = ("Rull med hjulet, zoom med Ctrl", "Zoom med hjulet, rull med Ctrl")
DRAWING_DEFAULTS = {"wheel_zoom": False, "snap": True, "grid": True, "routing": "orthogonal"}


def _frequency(value):
    try:
        hz = float(str(value).strip().replace(",", "."))
    except ValueError:
        hz = 0
    if not math.isfinite(hz) or hz <= 0:
        raise ValueError("Oppgi en positiv frekvens i Hz.")
    return hz


def preferences(saved):
    """A damaged or obsolete preference must not prevent program startup."""
    saved = saved if isinstance(saved, dict) else {}
    result = dict(DRAWING_DEFAULTS)
    for key in ("wheel_zoom", "grid", "snap"):
        if type(saved.get(key)) is bool:
            result[key] = saved[key]
    for key, allowed, default in (
        ("routing", ROUTES, "orthogonal"), ("layout", LAYOUTS, "network"),
        ("network", NETWORK_PRESETS, AC_PRESET), ("standard_profile", PROFILE_LABELS, DEFAULT_PROFILE),
    ):
        value = saved.get(key)
        if key == "network" and isinstance(value, str) and value in LEGACY_DC_PRESETS:
            value = DC_PRESET if value == "110 V DC · isolert" else value
            allowed = ALL_PRESETS
        result[key] = value if isinstance(value, str) and value in allowed else default
    if result["standard_profile"] == "custom":
        custom = saved.get("standard")
        if isinstance(custom, str) and custom.strip():
            result["standard"] = custom.strip()
        else:
            result["standard_profile"] = DEFAULT_PROFILE
    dc = ALL_PRESETS[result["network"]]["system"] == "DC"
    if result["layout"] and (result["layout"] == "dc") != dc:
        result["layout"] = "dc" if dc else "network"
    try:
        result["frequency"] = _frequency(saved.get("frequency", 50))
    except ValueError:
        result["frequency"] = 50
    return result


def initial_project(saved):
    prefs = preferences(saved)
    project = new_project()
    defaults = project["settings"]["defaults"]
    network = ALL_PRESETS[prefs["network"]]
    defaults.update({key: network[key] for key in ("system", "voltage", "earthing")})
    if network["system"] != "DC":
        defaults["frequency"] = prefs["frequency"]
    defaults.update({key: prefs[key] for key in ("standard_profile", "standard") if key in prefs})
    return project


def configure_preferences(app, saved):
    app.preferences = preferences(saved)
    app.drawing.preferences = app.preferences
    app.drawing._schedule()


class ProjectDefaults(ttk.Frame):
    """Shared choices for a single new project or future projects on this PC."""

    def __init__(self, parent, saved):
        super().__init__(parent)
        defaults = preferences(saved)
        self.last_ac, self.last_dc = AC_PRESET, DC_PRESET
        self.presets = dict(NETWORK_PRESETS)
        if defaults["network"] in LEGACY_DC_PRESETS:
            self.presets[defaults["network"]] = LEGACY_DC_PRESETS[defaults["network"]]
        network = ttk.LabelFrame(self, text="Forsyning og tegning", padding=(12, 8))
        network.pack(fill="x", padx=10, pady=(5, 8))
        network.columnconfigure(1, weight=1)
        self.layout = ttk.Combobox(network, values=tuple(LAYOUTS.values()), state="readonly")
        self.network = ttk.Combobox(network, values=tuple(self.presets), state="readonly")
        self.frequency = ttk.Combobox(network, values=("50", "60"), width=9)
        self.frequency_label = ttk.Label(network, text="Frekvens (Hz)")
        for row, (label, widget) in enumerate((
            (ttk.Label(network, text="Start tegningen med"), self.layout),
            (ttk.Label(network, text="Nettsystem"), self.network),
            (self.frequency_label, self.frequency),
        )):
            label.grid(row=row, column=0, sticky="w", padx=(0, 14), pady=3)
            widget.grid(row=row, column=1, sticky="w" if row == 2 else "ew", pady=3)
        self.layout.set(LAYOUTS[defaults["layout"]])
        self.network.set(defaults["network"])
        self.frequency.set(f'{defaults["frequency"]:g}'.replace(".", ","))
        self.layout.bind("<<ComboboxSelected>>", self._layout_changed)
        self.network.bind("<<ComboboxSelected>>", self._network_changed)
        self._network_changed()
        self.norms = ProfileEditor(self, initial_project(defaults))
        self.norms.pack(fill="x")

    def _layout_changed(self, _event=None):
        if self.layout.get() == LAYOUTS["dc"]:
            self.network.set(self.last_dc)
        elif self.layout.get() != LAYOUTS[""]:
            self.network.set(self.last_ac)
        self._network_changed()

    def _network_changed(self, _event=None):
        code = self.network.get()
        if self.presets[code]["system"] == "DC":
            self.last_dc = code
            self.frequency.grid_remove()
            self.frequency_label.grid_remove()
            if self.layout.get() != LAYOUTS[""]:
                self.layout.set(LAYOUTS["dc"])
        else:
            self.last_ac = code
            self.frequency.grid()
            self.frequency_label.grid()
            if self.layout.get() == LAYOUTS["dc"]:
                self.layout.set(LAYOUTS["network"])

    def values(self):
        profile = patched(self.norms.data, self.norms.changes())
        values = {key: profile[key] for key in ("standard_profile", "standard") if key in profile}
        values.update(network=self.network.get(), layout=tuple(LAYOUTS)[self.layout.current()])
        if self.presets[values["network"]]["system"] != "DC":
            values["frequency"] = _frequency(self.frequency.get())
        return values

    def create(self, name):
        prefs = self.values()
        project = initial_project(prefs)
        project["name"] = name
        if prefs["layout"]:
            start_supply(project, prefs["layout"])
            source = project["nodes"][0]["data"]
            source.update(ALL_PRESETS[prefs["network"]], network_profile=prefs["network"])
            if "frequency" in prefs:
                source["frequency"] = prefs["frequency"]
        return project


def edit_preferences(app):
    w = tk.Toplevel(app.root)
    w.title("Innstillinger")
    w.transient(app.root)
    place_dialog(w, app.root, (720, 630), (555, 360))
    bar = ttk.Frame(w, padding=(12, 10))
    bar.pack(side="bottom", fill="x")
    book = ttk.Notebook(w)
    book.pack(fill="both", expand=True, padx=10, pady=(10, 0))
    form = ScrollableForm(book, horizontal=False)
    book.add(form, text="Nye anlegg")
    ttk.Label(form.content, text="Disse valgene gjelder nye prosjekter på denne maskinen.",
              foreground="#44616d").pack(anchor="w", padx=12, pady=(12, 5))
    w.defaults = ProjectDefaults(form.content, app.preferences)
    w.defaults.pack(fill="x")
    form.bind_fields()

    view = ttk.Frame(book, padding=16)
    book.add(view, text="Tegning og navigasjon")
    mouse = ttk.LabelFrame(view, text="Navigasjon", padding=12)
    mouse.pack(fill="x")
    mouse.columnconfigure(1, weight=1)
    ttk.Label(mouse, text="Musehjul").grid(row=0, column=0, sticky="w", padx=(0, 12))
    w.wheel = ttk.Combobox(mouse, state="readonly", values=WHEEL_MODES)
    w.wheel.grid(row=0, column=1, sticky="ew")
    w.wheel.current(int(app.preferences["wheel_zoom"]))
    ttk.Label(mouse, text="Panorer ved å holde musehjulet inne og dra.", foreground="#44616d").grid(
        row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))
    drawing = ttk.LabelFrame(view, text="Enlinjeskjema", padding=12)
    drawing.pack(fill="x", pady=12)
    drawing.columnconfigure(1, weight=1)
    ttk.Label(drawing, text="Nye forbindelser").grid(row=0, column=0, sticky="w", padx=(0, 12))
    w.route = ttk.Combobox(drawing, state="readonly", values=tuple(ROUTES.values()))
    w.route.grid(row=0, column=1, sticky="ew")
    w.route.set(ROUTES[app.preferences["routing"]])
    w.grid_visible = tk.BooleanVar(w, app.preferences["grid"])
    w.snap = tk.BooleanVar(w, app.preferences["snap"])
    for row, (label, variable) in enumerate((("Vis rutenett", w.grid_visible),
                                            ("Fest til rutenettet", w.snap)), 1):
        ttk.Checkbutton(drawing, text=label, variable=variable).grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(8, 0))

    error = ttk.Label(bar, foreground="#ac3327", wraplength=295)
    error.pack(side="left")

    def save():
        try:
            data = w.defaults.values()
        except ValueError as exc:
            book.select(form)
            error.configure(text=str(exc))
            return
        data.setdefault("frequency", app.preferences["frequency"])
        data.update(wheel_zoom=bool(w.wheel.current()), snap=w.snap.get(), grid=w.grid_visible.get(),
                    routing=tuple(ROUTES)[w.route.current()])
        configure_preferences(app, data)
        app.save_view_preferences()
        w.destroy()

    ttk.Button(bar, text="Lagre innstillinger", command=save).pack(side="right")
    ttk.Button(bar, text="Avbryt", command=w.destroy).pack(side="right", padx=6)
    w.bind("<Escape>", lambda _e: w.destroy())
    w.grab_set()
    return w
