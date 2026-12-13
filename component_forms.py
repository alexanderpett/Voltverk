"""Navigation and electrical context shared by the component property editors."""

from tkinter import ttk

from localization import tr


class ComponentNotebook(ttk.Notebook):
    """Keep the drawing object's main page beside a single advanced topic selector."""

    def __init__(self, master, open_inspector):
        super().__init__(master)
        self.primary = None
        self.primary_title = ""
        self.topics = {}
        self.active_topic = ""
        self.advanced = ttk.Frame(self)
        header = ttk.Frame(self.advanced, padding=(8, 5))
        header.pack(fill="x")
        ttk.Label(header, text=tr("Emne")).pack(side="left", padx=(0, 6))
        self.chooser = ttk.Combobox(header, state="readonly", width=32)
        self.chooser.pack(side="left", fill="x", expand=True)
        self.chooser.bind("<<ComboboxSelected>>", self._choose_topic)
        self.inspector_button = ttk.Button(header, text=tr("Arv og kontrollvalg…"), command=open_inspector)
        self.inspector_button.pack(side="right", padx=(8, 0))
        self.content = ttk.Frame(self.advanced)
        self.content.pack(fill="both", expand=True)

    def page_parent(self):
        return self.content if self.primary is not None else self

    def add(self, child, **options):
        title = options["text"]
        if self.primary is None:
            self.primary = child
            self.primary_title = title
            options["text"] = tr(title)
            super().add(child, **options)
            return
        if not self.topics:
            super().add(self.advanced, text=tr("Avansert"))
        self.topics[title] = child
        self.chooser.configure(values=tuple(tr(name) for name in self.topics))
        if not self.active_topic:
            self._display(title)

    def _choose_topic(self, _event):
        index = self.chooser.current()
        if index >= 0:
            self.open_title(tuple(self.topics)[index])

    def _display(self, title):
        if self.active_topic:
            self.topics[self.active_topic].pack_forget()
        self.active_topic = title
        self.chooser.current(tuple(self.topics).index(title))
        self.topics[title].pack(fill="both", expand=True)

    def current_title(self):
        selected = super().select()
        if selected == str(self.advanced):
            return self.active_topic
        return self.primary_title if selected else ""

    def open_title(self, title):
        if title not in self.topics:
            return False
        changed = self.active_topic != title
        already_open = super().select() == str(self.advanced)
        if changed:
            self._display(title)
        super().select(self.advanced)
        if changed and already_open:
            self.event_generate("<<ComponentTopicChanged>>", when="tail")
        return True

    def select(self, tab_id=None):
        # Field validation and keyboard navigation select the page owning a field.
        if tab_id is not None:
            for title, page in self.topics.items():
                if tab_id is page or tab_id == str(page):
                    self.open_title(title)
                    return
        return super().select(tab_id)


AC_SUPPLY = {"frequency", "phase", "pf", "feedthrough_pf", "input_pf", "x_ohm_km",
             "ln_voltage", "ext_pf", "ext_x_ohm_km", "ext_fault_x_km", "mesh_motor_ref",
             "network_pair", "network_neutral", "network_secondary", "network_vector_group"}
AC_OUTPUT = {"output_frequency", "output_ln_voltage", "output_network_neutral", "output_network_secondary"}
AC_FAULT = {"ac_fault_mode", "ac_fault_ref", "ac_r_min", "ac_r_max", "ac_x_min", "ac_x_max",
            "ac_cmin", "ac_cmax"}
DC_FAULT = {"dc_umin", "dc_rmax", "dc_ref"}
DC_TRIP = {"trip_a", "trip_s", "trip_ref", "shock_selv_dc", "shock_pelv_dc"}


def inactive_fields(fields, read, kind, inherited, data):
    """Classify keys from live choices. Unknown supply permits further data entry."""
    def selected(key, fallback=None):
        if key not in fields:
            return data.get(key) or fallback
        raw = read(key)
        for value, caption in fields[key].choices:
            if caption == raw:
                return value or fallback
        return raw or fallback

    supply = selected("system", inherited.get("system"))
    output = selected("output_system") if kind in {"transformer", "ups", "vfd", "inverter"} else supply
    bypass = selected("ups_bypass_mode")
    earthing = str(selected("earthing", inherited.get("earthing")) or "").strip().upper()
    ads_mode = selected("shock_ads_mode")
    method = selected("shock_method")
    neutral = selected("network_neutral", inherited.get("network_neutral"))
    output_neutral = selected("output_network_neutral")
    inactive = set()
    if supply == "DC":
        inactive.update(AC_SUPPLY)
        inactive.update({"ac_fault_standard", "skip_ac_fault", "skip_loop_fault", "ac_r_cold", "ac_r_hot"})
        inactive.update(k for k in fields if k.startswith(("ac_breaking_", "ac_cable_", "bound_", "loop_",
                                                           "neutral_", "mesh_op_", "network_motor_")))
    elif supply in {"AC1", "AC3"}:
        inactive.update(DC_TRIP)
        inactive.update({"fault_ref", "fault_standard", "skip_fault"})
        inactive.update(k for k in fields if k.startswith("dc_") and k not in DC_FAULT)
    if output == "DC":
        inactive.update(AC_FAULT | AC_OUTPUT)
    elif output in {"AC1", "AC3"}:
        inactive.update(DC_FAULT)
    if neutral == "none":
        inactive.add("ln_voltage")
    if output_neutral == "none":
        inactive.add("output_ln_voltage")
    if bypass == "absent":
        inactive.update(k for k in fields if k.startswith(("ups_bypass_", "ups_static_", "ups_charger_", "ups_withstand_")))
        inactive.discard("ups_bypass_mode")
        inactive.add("ups_transfer_ms")
    if "shock_method" in fields:
        for alternative in ("ads", "insulation", "separation", "selv", "pelv"):
            if alternative != method:
                prefix = "shock_" + alternative
                inactive.update(k for k in fields if k == prefix or k.startswith(prefix + "_"))
        if ads_mode == "overcurrent" or earthing.startswith(("IT", "TN", "DC")):
            inactive.update(k for k in fields if k.startswith("shock_ads_tt_"))
        if earthing.startswith(("TT", "TN", "DC")):
            inactive.update(k for k in fields if k.startswith("shock_ads_it_"))
    return inactive.intersection(fields)


CONTEXT_CHOICES = ("system", "output_system", "network_neutral", "output_network_neutral", "ups_bypass_mode",
                   "inherit_settings", "earthing", "shock_ads_mode", "shock_method")


def inherited_network(project, selection, obj, effective, *, inherit=None):
    """Resolve the actual inherited system if a local override is cleared in a draft."""
    keys = ("system", "network_neutral", "earthing", "voltage", "frequency", "installation", "ambient_temp")
    if inherit is None:
        inherit = obj["data"].get("inherit_settings", True)
    if inherit == obj["data"].get("inherit_settings", True) and not any(k in obj["data"] for k in keys):
        return effective
    from engineering import resolve_settings

    scope, ident = selection
    collection = "nodes" if scope == "node" else "edges"
    data = {k: v for k, v in obj["data"].items() if k not in keys}
    data["inherit_settings"] = inherit
    draft = dict(project, **{collection: [dict(item, data=data) if item["id"] == ident else item
                                          for item in project[collection]]})
    return resolve_settings(draft, scope, ident)


def refresh_inheritance(project, obj, inputs, inherited, context):
    """Keep placeholder values and red highlights on the same side of an AC/DC change."""
    from field_guidance import inherited_context

    relevant = ("system", "voltage", "frequency", "earthing", "ambient_temp", "installation")
    available = inherited_context(inherited, project, obj["id"])
    if "system" in inputs:
        field, var, _ = inputs["system"]
        try:
            system = field.read(var.get())
        except ValueError:
            system = None
        upstream = inherited.get("system")
        if system and upstream and (system == "DC") != (upstream == "DC"):
            for key in ("voltage", "frequency", "earthing"):
                available.pop(key, None)
                available["_sources"].pop(key, None)
    # The guided inputs retain a reference to this dictionary.
    for key in relevant:
        context.pop(key, None)
        context["_sources"].pop(key, None)
        if key in available:
            context[key] = available[key]
        if key in available["_sources"]:
            context["_sources"][key] = available["_sources"][key]
        if key in inputs:
            inputs[key][2].refresh_guidance()


# Editable lists, not product defaults. Never add a value to the drawing merely
# because the user opens a field, a tab or a profile.
SUGGESTIONS = {
    "device_class": ("Automatsikring", "Jordfeilautomat", "Effektbryter", "Smeltesikring", "Automatsikring DC",
                     "Elektronisk vern DC"),
    "poles": ("1", "2", "3", "4"),
    "rating": ("6", "10", "13", "16", "20", "25", "32", "40", "50", "63", "80", "100", "125", "160", "250", "400", "630"),
    "residual_ma": ("10", "30", "100", "300", "500"),
    "rcd_type": ("A", "F", "B", "AC"),
    "board_temperature_c": ("20", "25", "30", "35", "40", "45", "50", "55"),
    "capacity": ("63", "100", "125", "160", "250", "400", "630", "800", "1000", "1250", "1600", "2000", "2500", "3200"),
    "enclosure": ("IP20", "IP23", "IP31", "IP44", "IP54", "IP55", "IP65", "IP66", "IP67"),
    "cable_e_circuits": tuple(str(n) for n in range(1, 13)),
    "cable_e_trays": ("1", "2", "3", "4", "5", "6"),
    "cable_extra_factor": ("1",),
    "design_demand_factor": ("1", "0,9", "0,8", "0,7", "0,6", "0,5"),
}
for _power_factor in ("pf", "input_pf", "feedthrough_pf"):
    SUGGESTIONS[_power_factor] = ("1", "0,95", "0,9", "0,85", "0,8", "0,75", "0,7")


def switch_state_field(field, kind, data=None):
    """Show the engine's normal position without storing an override."""
    from dataclasses import replace
    if field.key != "state":
        return field
    if kind == "breaker" and data and data.get("device_class") == "Elektronisk vern DC":
        return replace(field, label="Kanalens normalstilling", choices=(
            ("", "På · standard"), ("closed", "På"), ("open", "Av"), ("unknown", "Uavklart"),
        ))
    default = "Åpen" if kind == "bus_tie" else "Lukket"
    return replace(field, choices=(("", f"{default} · standard"), *field.choices[1:]))


def _mark_missing(widget, missing):
    """Highlight a required blank, including the overlaid hint in guided_input."""
    if getattr(widget, "missing_input", False) == missing:
        return
    widget.missing_input = missing
    ghost = getattr(widget, "prompt_widget", None)
    if missing:
        widget.previous_style = widget.cget("style")
        name = "Missing." + widget.winfo_class()
        style = ttk.Style(widget)
        if not style.configure(name):
            style.configure(name, fieldbackground="#fff0ed", foreground="#972717",
                            bordercolor="#bf382f", lightcolor="#bf382f", darkcolor="#bf382f")
            style.map(name, fieldbackground=[("!disabled", "#fff0ed")],
                      foreground=[("!disabled", "#972717")], bordercolor=[("!disabled", "#bf382f")])
        widget.configure(style=name)
        if ghost:
            widget.prompt_colors = {"fg": ghost.cget("fg"), "bg": ghost.cget("bg")}
            ghost.configure(fg="#972717", bg="#fff0ed")
    else:
        widget.configure(style=widget.previous_style)
        if ghost:
            ghost.configure(**widget.prompt_colors)


def show_required(inputs, kind, data, inherited, inactive):
    """Use the live draft and actual inherited values, not placeholder text.

    These hints cover basic design inputs and selected options. They never
    block saving an incomplete design or replace the calculation checks.
    """
    from equipment_types import gear_type

    def read(key):
        if key not in inputs:
            return data.get(key)
        field, variable, _ = inputs[key]
        try:
            return field.read(variable.get())
        except (ValueError, KeyError):
            return "invalid"

    fallback = {k: inherited.get(k) for k in ("system", "voltage", "frequency", "earthing")}
    required = {"system", "voltage", "frequency"}
    if kind in ("source", "board"):
        required.add("earthing")
        if (read("system") or fallback["system"]) == "DC":
            required.update(("network_ground", "dc_mid_conductor", "dc_bank_current_a", "dc_bank_ref"))
    if kind == "board":
        required.update(("capacity", "existing_a"))
    if kind in ("load", "motor", "lamp", "socket"):
        required.update(("kw", "pf"))
    if kind in ("breaker", "motor_protection", "rcd"):
        required.add("rating")
    if gear_type(kind, data) in ("rcbo", "rcd"):
        required.update(("residual_ma", "rcd_type"))
    if read("adjustable_ir") is True:
        required.add("ir_a")
        if "magnetic_setting_a" in inputs:
            required.add("magnetic_setting_a")
    if read("feedthrough_kw") not in (None, ""):
        required.add("feedthrough_pf")
    if read("state") in ("unknown", "invalid"):
        required.add("state")
    if kind in ("transformer", "ups", "vfd", "inverter"):
        required.update(("output_system", "output_voltage", "output_frequency", "efficiency",
                         "input_pf", "input_ref", "output_ref", "rated_kva"))
        if kind == "transformer":
            fallback["output_frequency"] = read("frequency") or fallback["frequency"]
    if kind == "edge" and data.get("kind", "cable") == "cable":
        basis = data.get("cable_basis") or {}
        for key in ("installation", "ambient_temp"):
            fallback[key] = inherited.get(key)
            if fallback[key] in (None, ""):
                fallback[key] = basis.get("temperature" if key == "ambient_temp" else key)
        required.update(("length", "area", "iz", "installation", "ambient_temp"))
        if (read("system") or fallback["system"]) == "DC":
            required.add("dc_return_path")
        if (read("installation") or fallback["installation"]) == "E":
            required.update(("cable_e_circuits", "cable_e_spacing", "cable_e_support", "cable_e_trays"))
            if read("cable_e_trays") not in (None, "", 1):
                required.add("cable_e_clearance")
        if read("cable_factor") not in (None, ""):
            required.add("cable_factor_ref")
    for key, (_, _, widget) in inputs.items():
        if key in required and key not in inactive:
            value = read(key)
            if value in (None, ""):
                value = fallback.get(key)
            _mark_missing(widget, value in (None, "", "invalid", "unknown"))
        elif getattr(widget, "missing_input", False):
            _mark_missing(widget, False)
