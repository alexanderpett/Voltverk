"""Local, reversible defaults for the first launch. No project is opened or edited here."""

import locale
import sys
import tkinter as tk
from tkinter import ttk

from app_settings import (ALL_PRESETS, COUNTRIES, Choice, Region, _frequency, network_choices,
                          preferences)
from localization import LANGUAGES, set_language, tr
from native_layout import ScrollableForm, ui_font
from standard_basis import PROFILE_LABELS
from standard_profile_ui import STANDARDS, names


def system_locale():
    if sys.platform == "win32":
        import ctypes
        # Python's locale on Windows may be e.g. Norwegian Bokmål_Norway.
        kernel = ctypes.windll.kernel32
        display = locale.windows_locale.get(kernel.GetUserDefaultUILanguage())
        region = locale.windows_locale.get(kernel.GetUserDefaultLCID())
        if display and region and "_" in region:
            return display.partition("_")[0] + "_" + region.rpartition("_")[2]
        return display or region
    try:
        return locale.getlocale()[0]
    except ValueError:
        return None


def proposed(saved, locale_name):
    """Region proposes editable values only for fields missing from earlier installations."""
    raw = saved if isinstance(saved, dict) else {}
    tag = (locale_name or "nb_NO").split(".")[0].replace("-", "_")
    language, _, country = tag.partition("_")
    language = language.lower()
    if language in ("nn", "no"):
        language = "nb"
    if language not in LANGUAGES:
        language = "en"
    if not country:
        country = {"nb": "NO", "sv": "SE", "da": "DK", "de": "DE"}.get(language)
    country = (country or "INT").upper()
    if country not in COUNTRIES:
        country = "INT"
    return preferences({"language": language, "country": country, **raw})


class Welcome(tk.Toplevel):
    def __init__(self, parent, defaults):
        super().__init__(parent)
        self.withdraw()
        self.result = None
        self.defaults = defaults
        self.title("Voltverk")
        style = ttk.Style(self)
        style.configure("Welcome.TButton", background="#006e79", foreground="white", padding=(18, 7))
        style.map("Welcome.TButton", background=[("pressed", "#104855"), ("active", "#075968")])
        banner = tk.Frame(self, background="#182f3b", padx=24, pady=18)
        banner.pack(fill="x")
        title_font = ui_font(self).actual()["family"]
        self.heading = tk.Label(banner, background="#182f3b", foreground="white",
                                font=(title_font, 16, "bold"), anchor="w")
        self.heading.pack(fill="x")
        self.hint = tk.Label(banner, background="#182f3b", foreground="#d8e9ed", anchor="w", justify="left")
        self.hint.pack(fill="x", pady=(6, 0))
        banner.bind("<Configure>", lambda e: self.hint.configure(wraplength=max(100, e.width - 52)))

        bar = ttk.Frame(self, padding=(24, 12))
        bar.pack(side="bottom", fill="x")
        self.start = ttk.Button(bar, command=self.confirm, style="Welcome.TButton")
        self.start.pack(side="right")
        self.later = ttk.Button(bar, command=self.destroy)
        self.later.pack(side="right", padx=10)
        self.units = ttk.Label(bar, foreground="#45606c")
        self.units.pack(side="left")
        ttk.Separator(self).pack(side="bottom", fill="x")
        form = ScrollableForm(self, horizontal=False)
        form.pack(fill="both", expand=True)
        body = ttk.Frame(form.content, padding=(24, 18, 24, 6))
        body.pack(fill="x")
        body.columnconfigure(0, weight=1)
        self.profile = Choice(body, PROFILE_LABELS, defaults["standard_profile"])
        self.profile.bind("<<ComboboxSelected>>", self._visibility)
        self.custom = ttk.Combobox(body, values=STANDARDS)
        self.custom.set(defaults.get("standard", ""))
        self.network = Choice(body, network_choices(defaults), defaults["network"])
        self.network.bind("<<ComboboxSelected>>", self._visibility)
        self.region = Region(body, defaults, self.network, self.profile, self._country_changed)
        self.region.grid(row=0, column=0, sticky="ew", columnspan=2)
        self.region.language.bind("<<ComboboxSelected>>", self.relabel)
        self.frequency = ttk.Combobox(body, values=("50", "60"), width=10)
        decimal = "." if defaults["language"] == "en" else ","
        self.frequency.set(f'{defaults["frequency"]:g}'.replace(".", decimal))
        self.profile_label, self.network_label, self.frequency_label = (ttk.Label(body, takefocus=False) for _ in range(3))
        self.profile_label.grid(row=1, column=0, sticky="w", pady=(15, 4))
        self.profile.grid(row=2, column=0, sticky="ew", columnspan=2)
        self.custom.grid(row=3, column=0, sticky="ew", columnspan=2, pady=(7, 0))
        self.network_label.grid(row=4, column=0, sticky="w", pady=(15, 4))
        self.network.grid(row=5, column=0, sticky="ew")
        self.frequency_label.grid(row=4, column=1, sticky="w", padx=(16, 0), pady=(15, 4))
        self.frequency.grid(row=5, column=1, sticky="ew", padx=(16, 0))
        self.error = ttk.Label(body, wraplength=480, takefocus=False)
        self.error.grid(row=6, column=0, sticky="w", columnspan=2, pady=(10, 0))
        self.relabel()
        self._visibility()
        # Tab should follow the visible field order, then the footer buttons.
        self.region.lower()
        bar.lift()
        form.bind_fields()
        self.bind("<Return>", lambda e: self.destroy() if e.widget is self.later else self.confirm())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.update_idletasks()
        # There is no visible main window to centre against at this point.
        line = ui_font(self).metrics("linespace")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        width, height = min(sw - 36, max(590, 30 * line)), min(sh - 100, max(438, 16 * line + 164))
        self.geometry(f"{width}x{height}+{(sw - width) // 2}+{(sh - height) // 2 - 18}")
        self.minsize(min(width, 485), min(height, 310))
        self.deiconify()
        self.grab_set()
        self.region.language.focus_set()

    def relabel(self, _event=None):
        set_language(self.region.values()["language"])
        self.heading.configure(text=tr("Velkommen til Voltverk"))
        self.hint.configure(text=tr("Velg standardverdier for nye anlegg. Du kan endre dem i Innstillinger."))
        self.region.relabel()
        self.profile_label.configure(text=tr("Normprofil"))
        self.profile.relabel()
        self.network_label.configure(text=tr("Nettsystem"))
        self.network.relabel()
        self.frequency_label.configure(text=tr("Frekvens (Hz)"))
        self.units.configure(text=tr("Metrisk · m, mm², °C"))
        self.later.configure(text=tr("Senere"))
        self.start.configure(text=tr("Kom i gang"))
        self.error.configure(text=tr("Vurder nasjonale krav for hvert anlegg."), foreground="#45606c")

    def _country_changed(self, network, profile, use_profile):
        if network:
            self.network.select(network)
        if use_profile:
            self.profile.select(profile)
        self._visibility()

    def _visibility(self, _event=None):
        self.error.configure(text=tr("Vurder nasjonale krav for hvert anlegg."), foreground="#45606c")
        if self.profile.code == "custom":
            self.custom.grid()
        else:
            self.custom.grid_remove()
        dc = ALL_PRESETS[self.network.code]["system"] == "DC"
        self.network.grid_configure(columnspan=2 if dc else 1)
        for widget in (self.frequency_label, self.frequency):
            if dc:
                widget.grid_remove()
            else:
                widget.grid()

    def confirm(self):
        values = {**self.defaults, **self.region.values(), "setup_complete": True,
                  "standard_profile": self.profile.code, "network": self.network.code}
        if self.profile.code == "custom":
            selected = names(self.custom.get())
            if not selected:
                self.error.configure(foreground="#ac3327",
                                     text=tr("Velg minst én standard eller velg en annen normprofil."))
                self.custom.focus_set()
                return
            values["standard"] = "; ".join(selected)
        if ALL_PRESETS[self.network.code]["system"] != "DC":
            try:
                values["frequency"] = _frequency(self.frequency.get())
            except ValueError as exc:
                self.error.configure(foreground="#ac3327", text=str(exc))
                self.frequency.focus_set()
                return
        self.result = preferences(values)
        self.destroy()


def setup(root, saved):
    """Called only by the interactive launcher. ESC and Later leave setup pending."""
    original = preferences(saved)
    selected = original
    if not original["setup_complete"]:
        show_root = root.state() != "withdrawn"
        root.withdraw()
        try:
            window = Welcome(root, proposed(saved, system_locale()))
            root.wait_window(window)
            selected = window.result or original
        finally:
            if show_root:
                root.deiconify()
    set_language(selected["language"])
    return selected
