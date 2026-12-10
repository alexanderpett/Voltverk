"""Navigation and electrical context shared by the component property editors."""

from tkinter import ttk


class ComponentNotebook(ttk.Notebook):
    """Keep the drawing object's main page beside a single advanced topic selector."""

    def __init__(self, master, open_inspector):
        super().__init__(master)
        self.primary = None
        self.topics = {}
        self.active_topic = ""
        self.advanced = ttk.Frame(self)
        header = ttk.Frame(self.advanced, padding=(8, 5))
        header.pack(fill="x")
        ttk.Label(header, text="Emne").pack(side="left", padx=(0, 6))
        self.chooser = ttk.Combobox(header, state="readonly", width=32)
        self.chooser.pack(side="left", fill="x", expand=True)
        self.chooser.bind("<<ComboboxSelected>>", lambda _: self.open_title(self.chooser.get()))
        self.inspector_button = ttk.Button(header, text="Arv og kontrollvalg…", command=open_inspector)
        self.inspector_button.pack(side="right", padx=(8, 0))
        self.content = ttk.Frame(self.advanced)
        self.content.pack(fill="both", expand=True)

    def page_parent(self):
        return self.content if self.primary is not None else self

    def add(self, child, **options):
        title = options["text"]
        if self.primary is None:
            self.primary = child
            super().add(child, **options)
            return
        if not self.topics:
            super().add(self.advanced, text="Avansert")
        self.topics[title] = child
        self.chooser.configure(values=tuple(self.topics))
        if not self.active_topic:
            self._display(title)

    def _display(self, title):
        if self.active_topic:
            self.topics[self.active_topic].pack_forget()
        self.active_topic = title
        self.chooser.set(title)
        self.topics[title].pack(fill="both", expand=True)

    def current_title(self):
        selected = super().select()
        if selected == str(self.advanced):
            return self.active_topic
        return self.tab(selected, "text") if selected else ""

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
    keys = ("system", "network_neutral", "earthing", "voltage", "frequency")
    if inherit is None:
        inherit = obj["data"].get("inherit_settings", True)
    if inherit == obj["data"].get("inherit_settings", True) and not any(obj["data"].get(k) for k in keys):
        return effective
    from engineering import resolve_settings

    scope, ident = selection
    collection = "nodes" if scope == "node" else "edges"
    data = {k: v for k, v in obj["data"].items() if k not in keys}
    data["inherit_settings"] = inherit
    draft = dict(project, **{collection: [dict(item, data=data) if item["id"] == ident else item
                                          for item in project[collection]]})
    return resolve_settings(draft, scope, ident)
