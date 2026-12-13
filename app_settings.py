"""Per-user drawing preferences and the editable starting point for a new project."""

import math
import tkinter as tk
from tkinter import ttk

from localization import LANGUAGES, get_language, tr
from native_layout import ScrollableForm, place_dialog, ui_font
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
COUNTRIES = {"NO": "Norge", "SE": "Sverige", "DK": "Danmark", "DE": "Tyskland", "INT": "Internasjonalt"}
IEC_PRESET = "400 V TN-S · 3L + N + PE"
DC_PRESET = "110 V DC IT · isolert"
ROUTES = {"orthogonal": "Rettvinklet", "direct": "Direkte"}
WHEEL_MODES = ("Rull med hjulet, zoom med Ctrl", "Zoom med hjulet, rull med Ctrl")
DRAWING_DEFAULTS = {"wheel_zoom": False, "snap": True, "grid": True, "routing": "orthogonal"}


def suggestion(country):
    """Editable starting points only. National deviations require separate assessment."""
    return ((AC_PRESET, DEFAULT_PROFILE) if country == "NO" else (IEC_PRESET, "iec"))


def _frequency(value):
    try:
        hz = float(str(value).strip().replace(",", "."))
    except ValueError:
        hz = 0
    if not math.isfinite(hz) or hz <= 0:
        raise ValueError(tr("Oppgi en positiv frekvens i Hz."))
    return hz


def preferences(saved):
    """A damaged or obsolete preference must not prevent program startup."""
    saved = saved if isinstance(saved, dict) else {}
    result = dict(DRAWING_DEFAULTS)
    result["setup_complete"] = saved.get("setup_complete") is True
    country = saved.get("country")
    result["country"] = country if isinstance(country, str) and country in COUNTRIES else "NO"
    preset, profile = suggestion(result["country"])
    for key in ("wheel_zoom", "grid", "snap"):
        if type(saved.get(key)) is bool:
            result[key] = saved[key]
    for key, allowed, default in (
        ("language", LANGUAGES, "nb"),
        ("routing", ROUTES, "orthogonal"), ("layout", LAYOUTS, "network"),
        ("network", NETWORK_PRESETS, preset), ("standard_profile", PROFILE_LABELS, profile),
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
            result["standard_profile"] = profile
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


class Choice(ttk.Combobox):
    """Store the option ID, even after a language switch or a translation collision."""

    def __init__(self, parent, options, value, **kwargs):
        super().__init__(parent, state="readonly", **kwargs)
        self.options = tuple(options)
        self.labels = tuple(options.values())
        self.relabel(value)

    def relabel(self, value=None):
        code = self.code if value is None else value
        labels = tuple(map(tr, self.labels))
        self.configure(values=labels if len(set(labels)) == len(labels) else self.labels)
        self.select(code)

    @property
    def code(self):
        index = self.current()
        if index < 0:
            raise ValueError(tr("Velg en verdi fra listen."))
        return self.options[index]

    def select(self, code):
        self.current(self.options.index(code))


def network_choices(saved):
    preset = saved["network"]
    codes = [*NETWORK_PRESETS]
    if preset in LEGACY_DC_PRESETS:
        codes.append(preset)
    return {code: code for code in codes}


class Region(ttk.Frame):
    """Identical country and language controls in the welcome screen and settings."""

    def __init__(self, parent, defaults, network, profile, change_country):
        super().__init__(parent)
        self.change_country = change_country
        self.network, self.profile = network, profile
        self.manual = set()
        for control in (network, profile):
            control.bind("<<ComboboxSelected>>", lambda e: self.manual.add(e.widget), add="+")
        self.columnconfigure((0, 1), weight=1, uniform="region")
        self.language_label = ttk.Label(self, takefocus=False)
        self.country_label = ttk.Label(self, takefocus=False)
        self.language = ttk.Combobox(self, values=tuple(LANGUAGES.values()), state="readonly", width=12)
        self.language.current(tuple(LANGUAGES).index(defaults["language"]))
        self.previous = defaults["country"]
        self.country = Choice(self, COUNTRIES, self.previous, width=12)
        self.country.bind("<<ComboboxSelected>>", self._changed)
        for col, label, box in ((0, self.language_label, self.language), (1, self.country_label, self.country)):
            pad = (0, 8) if col == 0 else (8, 0)
            label.grid(row=0, column=col, sticky="w", padx=pad, pady=(0, 4))
            box.grid(row=1, column=col, sticky="ew", padx=pad)
        self.relabel()

    def relabel(self):
        self.language_label.configure(text=tr("Språk"))
        self.country_label.configure(text=tr("Land eller område"))
        self.country.relabel()

    def _changed(self, _event):
        network, profile = suggestion(self.country.code)
        old_network, old_profile = suggestion(self.previous)
        use_network = self.network not in self.manual and self.network.code == old_network
        use_profile = self.profile not in self.manual and self.profile.current() == tuple(PROFILE_LABELS).index(old_profile)
        self.change_country(network if use_network else None, profile, use_profile)
        self.previous = self.country.code

    def values(self):
        return dict(language=tuple(LANGUAGES)[self.language.current()], country=self.country.code)


class ProjectDefaults(ttk.Frame):
    """Shared choices for a single new project or future projects on this PC."""

    def __init__(self, parent, saved):
        super().__init__(parent)
        defaults = preferences(saved)
        self.last_ac, self.last_dc = suggestion(defaults["country"])[0], DC_PRESET
        network = ttk.LabelFrame(self, text=tr("Forsyning og tegning"), padding=(12, 8))
        network.pack(fill="x", padx=10, pady=(5, 8))
        network.columnconfigure(1, weight=1)
        self.layout = Choice(network, LAYOUTS, defaults["layout"])
        self.network = Choice(network, network_choices(defaults), defaults["network"])
        self.frequency = ttk.Combobox(network, values=("50", "60"), width=9)
        self.frequency_label = ttk.Label(network, text=tr("Frekvens (Hz)"))
        for row, (label, widget) in enumerate((
            (ttk.Label(network, text=tr("Start tegningen med")), self.layout),
            (ttk.Label(network, text=tr("Nettsystem")), self.network),
            (self.frequency_label, self.frequency),
        )):
            label.grid(row=row, column=0, sticky="w", padx=(0, 14), pady=3)
            widget.grid(row=row, column=1, sticky="w" if row == 2 else "ew", pady=3)
        decimal = "." if get_language() == "en" else ","
        self.frequency.set(f'{defaults["frequency"]:g}'.replace(".", decimal))
        self.layout.bind("<<ComboboxSelected>>", self._layout_changed)
        self.network.bind("<<ComboboxSelected>>", self._network_changed)
        self._network_changed()
        self.norms = ProfileEditor(self, initial_project(defaults), default_profile=suggestion(defaults["country"])[1])
        self.norms.pack(fill="x")

    def _layout_changed(self, _event=None):
        if self.layout.code == "dc":
            self.network.select(self.last_dc)
        elif self.layout.code:
            self.network.select(self.last_ac)
        self._network_changed()

    def _network_changed(self, _event=None):
        code = self.network.code
        if ALL_PRESETS[code]["system"] == "DC":
            self.last_dc = code
            self.frequency.grid_remove()
            self.frequency_label.grid_remove()
            if self.layout.code:
                self.layout.select("dc")
        else:
            self.last_ac = code
            self.frequency.grid()
            self.frequency_label.grid()
            if self.layout.code == "dc":
                self.layout.select("network")

    def change_country(self, network, profile, use_profile):
        self.norms.default_profile = profile
        if network:
            self.network.select(network)
            self._network_changed()
        if use_profile:
            self.norms.choice.set(self.norms.labels[profile])
            self.norms._choose()

    def values(self):
        profile = patched(self.norms.data, self.norms.changes())
        values = {key: profile[key] for key in ("standard_profile", "standard") if key in profile}
        values.update(network=self.network.code, layout=self.layout.code)
        if ALL_PRESETS[values["network"]]["system"] != "DC":
            values["frequency"] = _frequency(self.frequency.get())
        return values

    def create(self, name):
        prefs = self.values()
        project = initial_project(prefs)
        project["name"] = name
        if prefs["layout"]:
            start_supply(project, prefs["layout"])
            # Only newly generated labels. Never translate a saved or user-provided name.
            for node in project["nodes"]:
                node["name"] = tr(node["name"])
            source = project["nodes"][0]["data"]
            source.update(ALL_PRESETS[prefs["network"]], network_profile=prefs["network"])
            if "frequency" in prefs:
                source["frequency"] = prefs["frequency"]
        return project


def edit_preferences(app):
    w = tk.Toplevel(app.root)
    w.title(tr("Innstillinger"))
    w.transient(app.root)
    line = ui_font(w).metrics("linespace")
    place_dialog(w, app.root, (max(720, line * 41), max(630, line * 33)), (555, 360))
    bar = ttk.Frame(w, padding=(12, 10))
    bar.pack(side="bottom", fill="x")
    book = ttk.Notebook(w)
    book.pack(fill="both", expand=True, padx=10, pady=(10, 0))
    form = ScrollableForm(book)
    book.add(form, text=tr("Nye anlegg"))
    ttk.Label(form.content, text=tr("Disse valgene gjelder nye prosjekter på denne maskinen."),
              foreground="#44616d").pack(anchor="w", padx=12, pady=(12, 5))
    w.defaults = ProjectDefaults(form.content, app.preferences)
    w.region = Region(form.content, app.preferences, w.defaults.network, w.defaults.norms.choice,
                      w.defaults.change_country)
    w.region.pack(fill="x", padx=12, pady=(0, 6))
    restart = ttk.Label(form.content, foreground="#175264", wraplength=max(510, line * 28))
    restart.pack(fill="x", padx=12)

    def changed(_event=None):
        selected = w.region.values()["language"]
        message = tr("Metrisk · m, mm², °C")
        if selected != get_language():
            message += "   ·   " + tr("Språket endres neste gang du starter Voltverk.")
        restart.configure(text=message)

    changed()
    w.region.language.bind("<<ComboboxSelected>>", changed)
    w.defaults.pack(fill="x")
    form.bind_fields()

    navigation = ScrollableForm(book)
    book.add(navigation, text=tr("Tegning og navigasjon"))
    view = ttk.Frame(navigation.content, padding=16)
    view.pack(fill="x")
    mouse = ttk.LabelFrame(view, text=tr("Navigasjon"), padding=12)
    mouse.pack(fill="x")
    mouse.columnconfigure(1, weight=1)
    ttk.Label(mouse, text=tr("Musehjul")).grid(row=0, column=0, sticky="w", padx=(0, 12))
    w.wheel = ttk.Combobox(mouse, state="readonly", values=tuple(map(tr, WHEEL_MODES)))
    w.wheel.grid(row=0, column=1, sticky="ew")
    w.wheel.current(int(app.preferences["wheel_zoom"]))
    ttk.Label(mouse, text=tr("Panorer ved å holde musehjulet inne og dra."), foreground="#44616d").grid(
        row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))
    drawing = ttk.LabelFrame(view, text=tr("Enlinjeskjema"), padding=12)
    drawing.pack(fill="x", pady=12)
    drawing.columnconfigure(1, weight=1)
    ttk.Label(drawing, text=tr("Nye forbindelser")).grid(row=0, column=0, sticky="w", padx=(0, 12))
    w.route = ttk.Combobox(drawing, state="readonly", values=tuple(map(tr, ROUTES.values())))
    w.route.grid(row=0, column=1, sticky="ew")
    w.route.current(tuple(ROUTES).index(app.preferences["routing"]))
    w.grid_visible = tk.BooleanVar(w, app.preferences["grid"])
    w.snap = tk.BooleanVar(w, app.preferences["snap"])
    for row, (label, variable) in enumerate((("Vis rutenett", w.grid_visible),
                                            ("Fest til rutenettet", w.snap)), 1):
        ttk.Checkbutton(drawing, text=tr(label), variable=variable).grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(8, 0))

    navigation.bind_fields()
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
        data.update(w.region.values(), setup_complete=True)
        data.update(wheel_zoom=bool(w.wheel.current()), snap=w.snap.get(), grid=w.grid_visible.get(),
                    routing=tuple(ROUTES)[w.route.current()])
        configure_preferences(app, data)
        app.save_view_preferences()
        w.destroy()

    ttk.Button(bar, text=tr("Lagre innstillinger"), command=save).pack(side="right")
    ttk.Button(bar, text=tr("Avbryt"), command=w.destroy).pack(side="right", padx=6)
    w.bind("<Escape>", lambda _e: w.destroy())
    w.grab_set()
    return w
