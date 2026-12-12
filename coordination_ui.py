"""Desktop workspace for series-device settings and documented current/time comparisons."""

import tkinter as tk
from copy import deepcopy
from math import isfinite
from tkinter import ttk

from coordination_cable import CableReadout, critical, current_record, field, index_rows
from coordination_plot import (
    DC_PENS, PENS,
    VISUAL_LABELS,
    device_letter,
    engineering_value,
    plot,
)
from native_layout import ScrollableForm, place_dialog, ui_font, wrap_at_width
from time_current import (
    no,
    positive,
    reference_currents,
    resolve_device,
)

SETTING_LABELS = {
    "ir_a": "Langtidsutløser Ir",
    "tr_s": "Langtidsforsinkelse tr",
    "isd_a": "Korttidsutløser Isd",
    "short_delay_s": "Korttidsforsinkelse tsd",
    "short_i2t": "Korttidsfunksjon I²t",
    "ii_a": "Momentanutløser Ii",
    "magnetic_setting_a": "Magnetisk utløser Ii",
}
MARGIN_LABELS = {
    "gap": "Tidsavstand",
    "touch": "Berøring",
    "overlap": "Overlapp",
    "reversed": "Omvendt tidsrekkefølge",
    "unavailable": "Uten dekning",
}
TABLE_LABELS = {
    "within": "Innenfor tabellgrense",
    "exceeds": "Over tabellgrensen",
    "pending": "Uavklart",
}
PROBE_HINT = "Klikk i diagrammet eller skriv en avlesningsstrøm i ampere."


def setting_label(key, value):
    if value is None:
        return "Ikke angitt"
    if isinstance(value, str) and value.lower() in ("off", "on"):
        return "Av" if value.lower() == "off" else "På"
    if isinstance(value, (int, float)):
        unit = " s" if key.endswith("_s") else " A" if key.endswith("_a") else ""
        return f"{value:g}".replace(".", ",") + unit
    return str(value)


def probe_current(value):
    text = str(value).rsplit(" · ", 1)[-1].strip().casefold().replace(" ", "").replace(",", ".")
    kilo = text.endswith("ka")
    if kilo:
        text = text[:-2]
    elif text.endswith("a"):
        text = text[:-1]
    try:
        a = float(text) * (1000 if kilo else 1)
        return a if isfinite(a) and a > 0 else None
    except (OverflowError, ValueError):
        return None


def node_name(node):
    return str(node["data"].get("tag") or node.get("name") or node["id"])


def browse_text(parent):
    area = tk.Text(
        parent,
        wrap="word",
        height=4,
        font="TkDefaultFont",
        padx=8,
        pady=5,
        background="white",
        foreground="#293e49",
        relief="flat",
    )
    scroll = ttk.Scrollbar(parent, command=area.yview)
    area.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    area.pack(side="left", fill="both", expand=True)
    return area


def set_text(area, lines):
    area.configure(state="normal")
    area.delete("1.0", "end")
    area.insert("1.0", "\n".join(str(x) for x in lines))
    area.configure(state="disabled")


class CoordinationWindow(tk.Toplevel):
    def __init__(self, master, project, selection, profiles, rows=None, *, read_only=False):
        super().__init__(master)
        self.withdraw()
        self.title("Strøm–tid og selektivitet · Voltverk")
        self.transient(master.winfo_toplevel())
        place_dialog(self, master, (1240, 810), (750, 540))
        self.original, self.draft = project, deepcopy(project)
        self.installed = {node["id"]: node for node in project["nodes"]}
        self.selection, self.profiles = selection, list(profiles)
        self.initial_scenario = project.get("settings", {}).get("scenario", "")
        self.view_scenario = self.initial_scenario
        self.read_only, self.answer = read_only, None
        self.context, self.devices, self.series, self.origins = {}, [], [], []
        self.settings, self.hidden = {}, set()
        self.probe = None
        self.pair_details = {}
        self.focus_device = None
        self.cable_context = {}
        self._pending_draw = None
        self._probe_job = None
        self.status = tk.StringVar(self)
        self.pointer = tk.StringVar(self)
        self.cut = tk.StringVar(self)
        self.show_load = tk.BooleanVar(self, True)
        self.guides = tk.BooleanVar(self, True)
        self.multiples = tk.BooleanVar(self, True)
        self.dc_overlay = None
        self.dc_choices = []
        self.dc_marks = [tk.StringVar(self), tk.StringVar(self)]
        self._dc_focus = None
        self.view_mode = tk.StringVar(self, "series")
        self._make_widgets()
        # The caller may have just flushed a changed rule into the project. Its
        # previously displayed result rows have no binding to this snapshot.
        self._load_context()
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda _: self.cancel())
        self.deiconify()

    def _make_widgets(self):
        top = tk.Frame(self, bg="#183542", padx=14, pady=9)
        top.pack(fill="x")
        self.heading = tk.Label(
            top, bg="#183542", fg="white", font=("TkDefaultFont", 14, "bold"), anchor="w"
        )
        self.heading.pack(side="left", fill="x", expand=True)
        self.scenario_picker = ttk.Combobox(top, state="readonly", width=24)
        self.scenario_values = ["", *self.draft.get("settings", {}).get("scenarios", {})]
        self.scenario_picker.configure(values=["Normalstilling", *self.scenario_values[1:]])
        self.scenario_picker.current(self.scenario_values.index(self.initial_scenario))
        self.scenario_picker.pack(side="right")
        tk.Label(top, text="Driftsscenario", bg="#183542", fg="white").pack(side="right", padx=7)
        self.scenario_picker.bind("<<ComboboxSelected>>", self._change_scenario)

        footer = ttk.Frame(self, padding=(10, 5))
        footer.pack(side="bottom", fill="x")
        ttk.Button(footer, text="Lukk" if self.read_only else "Avbryt", command=self.cancel).pack(
            side="right"
        )
        self.apply_button = ttk.Button(
            footer, text="Bruk innstillinger", command=self.accept, state="disabled"
        )
        if not self.read_only:
            self.apply_button.pack(side="right", padx=5)
        text = ttk.Label(
            footer, textvariable=self.status, foreground="#375663", justify="left", wraplength=640
        )
        text.pack(side="left", fill="x", expand=True)
        wrap_at_width(text, footer, 0.58, 12)
        self.cables = CableReadout(self, self._cable_selected, self._show_cable_basis)
        self.cables.pack(side="bottom", fill="x")
        ttk.Separator(self).pack(side="bottom", fill="x", padx=8)
        outer = ttk.Panedwindow(self, orient="horizontal")
        outer.pack(fill="both", expand=True, padx=8, pady=(7, 0))
        self.sidebar = ScrollableForm(outer, horizontal=False)
        self.sidebar.canvas.configure(
            width=min(330, max(245, ui_font(self).measure("Langtidsforsinkelse tr     10,0 × Ir    ")))
        )
        outer.add(self.sidebar, weight=0)
        sidebar = self.sidebar.content
        sidebar.columnconfigure(0, weight=1)
        ttk.Label(sidebar, text="Vern i mateveien", font=("TkDefaultFont", 10, "bold")).grid(
            row=0, sticky="w", padx=7, pady=(5, 3)
        )
        controls = ttk.Frame(sidebar)
        controls.grid(row=1, sticky="ew", padx=4)
        for title, mode in (("Hele vernkjeden", "series"), ("Bare valgt", "single")):
            ttk.Radiobutton(
                controls,
                text=title,
                variable=self.view_mode,
                value=mode,
                command=lambda m=mode: self.change_view(m),
            ).pack(side="left")
        self.chain_frame = ttk.Frame(sidebar)
        self.chain_frame.grid(row=2, sticky="ew", padx=7)
        ttk.Separator(sidebar).grid(row=3, sticky="ew", pady=8)
        ttk.Label(
            sidebar,
            text="Juster vern" if not self.read_only else "Verninnstillinger",
            font=("TkDefaultFont", 10, "bold"),
        ).grid(row=4, sticky="w", padx=7)
        self.device_picker = ttk.Combobox(sidebar, state="readonly", width=24)
        self.device_picker.grid(row=5, sticky="ew", padx=7, pady=4)
        self.device_picker.bind("<<ComboboxSelected>>", self._select_device)
        self.device_spec = ttk.Label(sidebar, wraplength=218, justify="left")
        self.device_spec.grid(row=6, sticky="ew", padx=7, pady=(0, 5))
        self.setting_box = ttk.Frame(sidebar)
        self.setting_box.grid(row=8, sticky="ew", padx=7)
        self.setting_box.columnconfigure(1, weight=1)
        self.setting_hint = ttk.Label(sidebar, wraplength=216, justify="left", foreground="#50606c")
        self.setting_hint.grid(row=9, sticky="ew", padx=7, pady=(4, 8))
        self.dc_box = ttk.Frame(sidebar)
        self.dc_box.grid(row=7, sticky="ew", padx=7)
        self.dc_box.columnconfigure(0, weight=1)
        ttk.Separator(self.dc_box).grid(row=0, sticky="ew", pady=4)
        ttk.Label(self.dc_box, text="Sammenlign DC-vern", font=("TkDefaultFont", 10, "bold")).grid(
            row=1, sticky="w", pady=3)
        self.compare_picker = ttk.Combobox(self.dc_box, state="readonly", width=20)
        self.compare_picker.grid(row=2, sticky="ew")
        self.compare_picker.bind("<<ComboboxSelected>>", self._compare_changed)
        markers = ttk.Frame(self.dc_box)
        markers.grid(row=3, sticky="ew", pady=5)
        for i, label in enumerate(("Innkoblingsstrøm", "Ik i kabelenden")):
            ttk.Label(markers, text=label).grid(row=i, column=0, sticky="w", pady=2)
            entry = ttk.Entry(markers, width=7, textvariable=self.dc_marks[i])
            entry.grid(row=i, column=1, padx=4)
            ttk.Label(markers, text="A").grid(row=i, column=2)
            self.dc_marks[i].trace_add("write", self._schedule_markers)
        self.mark_info = ttk.Label(self.dc_box, text="Kun markører i diagrammet.", wraplength=220,
                                   foreground="#50606c")
        self.mark_info.grid(row=4, sticky="w", pady=(0, 6))
        ttk.Separator(self.dc_box).grid(row=5, sticky="ew", pady=(0, 3))
        self.dc_box.grid_remove()
        self.right = ttk.Panedwindow(outer, orient="vertical")
        outer.add(self.right, weight=1)
        chart = ttk.Frame(self.right)
        self.right.add(chart, weight=4)
        tools = ttk.Frame(chart)
        tools.pack(fill="x", padx=5, pady=(3, 4))
        ttk.Checkbutton(
            tools, text="Last- og strømgrenser", variable=self.show_load, command=self.schedule_draw
        ).pack(side="left")
        self.motor_picker = ttk.Combobox(tools, state="readonly", width=16)
        self.motor_picker.pack(side="left", padx=4)
        self.motor_picker.bind("<<ComboboxSelected>>", lambda _: self.schedule_draw())
        self.guide_button = ttk.Checkbutton(tools, text="Antatt forløp", variable=self.guides, command=self.schedule_draw)
        self.guide_button.pack(side="left", padx=2)
        self.axis_button = ttk.Checkbutton(tools, text="× In", variable=self.multiples, command=self.schedule_draw)
        self.axis_button.pack(side="left", padx=2)
        ttk.Label(tools, textvariable=self.pointer, anchor="e").pack(side="right", fill="x", expand=True)
        self.probe_result = tk.StringVar(self)
        result = ttk.Label(chart, textvariable=self.probe_result, anchor="w", foreground="#234753")
        result.pack(side="bottom", fill="x", padx=6, pady=(2, 0))
        wrap_at_width(result, chart, 1, 12)
        self.canvas = tk.Canvas(
            chart,
            width=400,
            height=315,
            background="#f7f9fa",
            highlightthickness=1,
            highlightbackground="#bfccd2",
            takefocus=True,
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.schedule_draw())

        book = ttk.Notebook(self.right, height=166)
        self.right.add(book, weight=1)
        grid = ttk.Frame(book, padding=(3, 2))
        source_page = ttk.Frame(book)
        book.add(grid, text="Selektivitet")
        self.book = book
        self.pair_page = ttk.Panedwindow(book, orient="horizontal")
        book.add(self.pair_page, text="Avstand per strøm")
        samples = ttk.Frame(self.pair_page)
        self.pair_page.add(samples, weight=1)
        self.samples = ttk.Treeview(
            samples, columns=("amps", "delta", "ratio"), show="headings", height=4, selectmode="browse"
        )
        for key, label, width in (
            ("amps", "I [A]", 76),
            ("delta", "Δt [s]", 68),
            ("ratio", "t↑ / t↓", 64),
        ):
            self.samples.heading(key, text=label)
            self.samples.column(key, width=width, minwidth=44, anchor="e")
        sample_scroll = ttk.Scrollbar(samples, command=self.samples.yview)
        self.samples.configure(yscrollcommand=sample_scroll.set)
        sample_scroll.pack(side="right", fill="y")
        self.samples.pack(fill="both", expand=True)
        for seq in ("<Double-1>", "<Return>"):
            self.samples.bind(seq, self._read_sample)
        refs = ttk.Frame(self.pair_page)
        self.pair_page.add(refs, weight=2)
        self.pair_text = browse_text(refs)
        self.residual_page = ttk.Frame(book)
        self.residual_note = ttk.Label(self.residual_page, wraplength=600, foreground="#365766")
        self.residual_note.pack(side="bottom", fill="x", padx=8)
        wrap_at_width(self.residual_note, self.residual_page, allowance=15)
        self.residual_canvas = tk.Canvas(self.residual_page, height=200, width=320, highlightthickness=0,
                                         background="#f7f9fa")
        self.residual_canvas.pack(fill="both", expand=True)
        self.residual_canvas.bind("<Configure>", lambda _: self.schedule_draw())
        self.source_page = source_page
        book.add(source_page, text="Grunnlag")
        book.bind("<<NotebookTabChanged>>", self._describe_pair)
        book.bind("<<NotebookTabChanged>>", lambda _: self.schedule_draw(), add="+")
        self.source_text = browse_text(source_page)
        self.test_page = ttk.Frame(book, padding=3)
        self.test_table = ttk.Treeview(
            self.test_page,
            columns=("test", "amp", "ratio", "time", "outcome"),
            show="headings",
            height=4,
            selectmode="browse",
        )
        for key, name, width in (
            ("test", "Prøve", 58),
            ("amp", "Prøvestrøm [A]", 108),
            ("ratio", "Strøm [× In]", 90),
            ("time", "Tidsvilkår [s]", 122),
            ("outcome", "Respons", 140),
        ):
            self.test_table.heading(key, text=name, anchor="w")
            self.test_table.column(key, width=width, minwidth=45, anchor="w")
        self.test_detail = ttk.Label(self.test_page, justify="left", foreground="#344b57")
        self.test_detail.pack(side="bottom", fill="x", pady=2)
        wrap_at_width(self.test_detail, self.test_page, 1, 12)
        test_scroll = ttk.Scrollbar(self.test_page, command=self.test_table.yview)
        self.test_table.configure(yscrollcommand=test_scroll.set)
        test_scroll.pack(side="right", fill="y")
        self.test_table.pack(fill="both", expand=True)
        self.test_table.bind("<<TreeviewSelect>>", self._test_detail)
        for seq in ("<Double-1>", "<Return>"):
            self.test_table.bind(seq, self._read_test)
        self.tests = {}
        probe = ttk.Frame(grid)
        probe.pack(fill="x", pady=2)
        ttk.Label(probe, text="Avlesningsstrøm").pack(side="left")
        self.current_input = ttk.Combobox(probe, width=16, textvariable=self.cut)
        self.current_input.pack(side="left", padx=5)
        ttk.Label(probe, text="A").pack(side="left")
        self.cut.trace_add("write", self._schedule_probe)
        table_box = ttk.Frame(grid)
        table_box.pack(fill="both", expand=True)
        columns = (
            ("pair", "Ned / opp", 93),
            ("down", "Ned maks [s]", 90),
            ("up", "Opp min [s]", 88),
            ("delta", "Δt [s]", 65),
            ("curve", "Kurveavstand", 100),
            ("catalog", "Produsenttabell", 128),
        )
        self.table = ttk.Treeview(
            table_box, columns=[c[0] for c in columns], show="headings", height=3, selectmode="browse"
        )
        self.table.column("#0", width=0, stretch=False)
        for status, color in (
            ("overlap", "#9c3d24"),
            ("reversed", "#9c3d24"),
            ("touch", "#915000"),
            ("unavailable", "#53636e"),
        ):
            self.table.tag_configure(status, foreground=color)
        for key, title, width in columns:
            self.table.heading(key, text=title, anchor="w")
            self.table.column(key, width=width, minwidth=55, stretch=True, anchor="w")
        table_box.columnconfigure(0, weight=1)
        table_box.rowconfigure(0, weight=1)
        self.table.grid(row=0, column=0, sticky="nsew")
        ys = ttk.Scrollbar(table_box, orient="vertical", command=self.table.yview)
        xs = ttk.Scrollbar(table_box, orient="horizontal", command=self.table.xview)
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        self.table.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.table.bind("<<TreeviewSelect>>", self._describe_pair)
        self.table.bind("<Double-1>", lambda _: self._pair_popup())
        self.table.bind("<Return>", lambda _: self._pair_popup())
        ttk.Button(probe, text="Grunnlag for vernpar…", command=self._pair_popup).pack(side="right")
        self.pair_summary = ttk.Label(grid, foreground="#354d59", anchor="w", wraplength=700)
        self.pair_summary.pack(fill="x", pady=(1, 0))
        wrap_at_width(self.pair_summary, grid, 1, 14)

    def _scenario_project(self):
        return {
            **self.draft,
            "settings": {**self.draft.get("settings", {}), "scenario": self.view_scenario},
        }

    def _change_scenario(self, _event=None):
        self.view_scenario = self.scenario_values[self.scenario_picker.current()]
        self._load_context()

    def _load_context(self):
        from protection_study import study_context

        model = self._scenario_project()
        self._cache_evaluation()
        self.context = study_context(model, self.selection, self.checks)
        self.cable_context = self.context
        selected = self.context.get("device")
        if selected and self.context.get("active"):
            self.zone_contexts[selected["id"]] = self.context
        self.devices = list(self.context.get("chain") or ([selected] if selected else []))
        self.heading.configure(
            text="Strøm–tid · " + (node_name(selected) if selected else "Valgt krets")
        )
        self.hidden.intersection_update(node["id"] for node in self.devices)
        if self.focus_device not in {node["id"] for node in self.devices}:
            self.focus_device = self.devices[0]["id"] if self.devices else None
        self.device_picker.configure(
            values=[f"{device_letter(i)}  ·  {node_name(n)}" for i, n in enumerate(self.devices)]
        )
        if self.devices:
            self.device_picker.current(
                next(i for i, n in enumerate(self.devices) if n["id"] == self.focus_device)
            )
        else:
            self.device_picker.set("")
        self.motors = self.context.get("motors", [])
        self.motor_picker.configure(
            values=["Skjul motorstart", *["Motorstart · " + m["name"] for m in self.motors]],
            state="readonly" if self.motors else "disabled",
        )
        selected_motor = next(
            (i for i, m in enumerate(self.motors, 1) if m["id"] == self.selection[1]), None
        )
        self.motor_picker.current(selected_motor or (1 if self.motors else 0))
        self._update_models()
        self.change_view(self.view_mode.get())
        self._select_device()
        options = self._probe_choices()
        initial = positive(self.cable_context.get("ik_max_a")) or (
            options[len(options) // 2] if options else None
        )
        self.cut.set(self._fmt_current(initial) if initial else "")
        self._probe_update()
        self.update_status()

    def _probe_choices(self):
        options = [
            v
            for v in (
                self.cable_context.get("ik_min_a"),
                self.cable_context.get("ik_max_a"),
                self.cable_context.get("load_a"),
            )
            if positive(v)
        ]
        from protection_curves import comparison_currents

        for idx in range(len(self.series) - 1):
            options.extend(comparison_currents(self.series[idx + 1][1], self.series[idx][1]))
        options = sorted(set(options))
        prefixes = [
            (title, self.cable_context.get(field))
            for title, field in (
                ("IB", "load_a"),
                ("Iz", "iz_a"),
                ("Ik min", "ik_min_a"),
                ("Ik maks", "ik_max_a"),
            )
        ]
        marked = [title + " · " + self._fmt_current(a) + " A" for title, a in prefixes if positive(a)]
        self.current_input.configure(values=[*marked, *[self._fmt_current(v) for v in options[:120]]])
        return options

    def _cache_evaluation(self):
        from engineering import evaluate
        from protection_picker import invalidate_replaced_time_bindings

        model = self._scenario_project()
        changed = {n["id"] for n in model["nodes"] if n["data"] != self.installed[n["id"]]["data"]}
        if changed:
            # Use the same evidence bindings as an accepted edit. Reverting a dial in
            # the draft must still recover the original documents and project state.
            model = deepcopy(model)
            for n in model["nodes"]:
                if n["id"] in changed:
                    invalidate_replaced_time_bindings(model, self.installed[n["id"]], n["data"])
        self.review_project = model
        self.checks = evaluate(model)
        self.cable_values = index_rows(self.checks)
        self.endpoint_values = {}
        for row in self.checks:
            if row["scope"] == "edge" and row["key"] == "endpoint_protection" and row["status"] != "skipped":
                self.endpoint_values.setdefault(row["id"], []).append(row)
        self.edges = {e["id"]: e for e in model["edges"]}
        self.zone_contexts = {}

    def _cable_zone(self):
        from protection_study import study_context

        uid = self.focus_device
        if uid not in self.zone_contexts:
            selection = ("node", uid) if uid else self.selection
            self.zone_contexts[uid] = study_context(self.review_project, selection, self.checks)
        self.zone = self.zone_contexts[uid]
        ids = self.zone.get("protected_cables", [])
        chosen = self.selection[1] if self.selection and self.selection[0] == "edge" else None
        # Retain a directly selected cable even in a disconnected or unresolved circuit.
        if not uid and chosen in self.edges and self.edges[chosen]["data"].get("kind") != "wire":
            ids = [chosen]
        device = self.zone.get("device")
        self.cables.set_zone([self.edges[i] for i in ids if i in self.edges], uid,
                             node_name(device) if device else "", self.cable_values, chosen)

    def _cable_selected(self):
        from protection_study import conductor_limits

        self.cable_context = dict(self.zone)
        ident = self.cables.selected
        if ident:
            checks = self.cable_values.get(ident, {})
            amp = critical(checks.get("ampacity", []))
            prot = critical(checks.get("protection", []))
            if amp.get("status") == "skipped":
                amp = {}
            if prot.get("status") == "skipped":
                prot = {}
            ib = current_record(prot, "ib_a", "actual")
            iz = current_record(prot, "iz_a", "limit")
            if iz is None:
                iz = field(amp, "iz_a", "limit")
            # Only rows and thermal data for the selected cable belong on this overlay.
            self.cable_context.update(
                load_a=ib if ib is not None else field(amp, "ib_a", "actual"),
                iz_a=iz if iz is not None else (amp.get("cable_capacity") or {}).get("iz_a"),
                conductor_limits=conductor_limits([self.edges[ident]]),
            )
            cases = self.endpoint_values.get(ident, [])
            if cases:
                known = [r for r in cases if positive(r.get("ik_min_a"))]
                least = min(known, key=lambda r: r["ik_min_a"], default={})
                self.cable_context.update(ik_min_a=least.get("ik_min_a"), ik_min_kind=least.get("fault_type"))
                missing = sorted({r["fault_type"] for r in cases if not positive(r.get("ik_min_a"))})
                if missing:
                    self.cable_context["notes"] = [*self.zone.get("notes", ()),
                        f"Ik min ved {self.cables.choice.get()} er uavklart for {', '.join(missing)}."]
            elif len(self.zone.get("protected_cables", ())) > 1:
                self.cable_context.update(ik_min_a=None, ik_min_kind=None)
        self._source_details()
        self._probe_choices()
        self.schedule_draw()

    def _show_cable_basis(self):
        self.book.select(self.source_page)
        self.source_text.yview_moveto(0)
        self.source_text.focus_set()

    @staticmethod
    def _fmt_current(a):
        return f"{a:.10g}".replace(".", ",")

    def _update_models(self):
        from protection_curves import curve_evidence
        from protection_picker import (
            characteristic_data,
            invalidate_replaced_time_bindings,
        )

        self.series, self.origins, self.plot_sources = [], [], []
        for idx, node in enumerate(self.devices):
            resolved, origin = resolve_device(node, self.profiles)
            data = {**node["data"], **resolved}
            installed = self.installed[node["id"]]
            if node["data"] != installed["data"]:
                baseline, _ = resolve_device(installed, self.profiles)
                # Do not detach evidence in the actual draft until OK. Reverting a trial
                # dial to its initial position can recover the original data on screen.
                snapshot = {**installed, "data": {**installed["data"], **baseline}}
                invalidate_replaced_time_bindings({}, snapshot, data)
            terminal = self.context["terminal_by_device"].get(node["id"], self.context)
            evidence_data = characteristic_data(data, terminal)
            self.plot_sources.append(evidence_data)
            self.series.append(
                (device_letter(idx), curve_evidence(evidence_data, terminal.get("system")), data)
            )
            self.origins.append(origin)

    def change_view(self, mode):
        self.view_mode.set(mode)
        if mode == "single":
            self.hidden = {n["id"] for n in self.devices if n["id"] != self.focus_device}
        elif mode == "series":
            self.hidden.clear()
        self._draw_device_list()
        self.schedule_draw()

    def _draw_device_list(self):
        for child in self.chain_frame.winfo_children():
            child.destroy()
        if not self.devices:
            ttk.Label(self.chain_frame, text="Ingen entydig aktiv vernkjede.", wraplength=220).pack(
                anchor="w"
            )
        self.chain_frame.columnconfigure(1, weight=1)
        for idx, node in enumerate(self.devices):
            uid = node["id"]
            var = tk.BooleanVar(self, uid not in self.hidden)

            def show(key=uid, value=var):
                if value.get():
                    self.hidden.discard(key)
                else:
                    self.hidden.add(key)
                self.view_mode.set("custom" if self.hidden else "series")
                self.schedule_draw()

            ttk.Checkbutton(self.chain_frame, variable=var, command=show).grid(
                row=2 * idx, column=0, sticky="w"
            )
            name = str(node.get("name") or "")
            ident = node_name(node)
            caption = (
                f"{ident} · {name}" if name and ident not in name and name != ident else name or ident
            )
            text = f"{device_letter(idx)}   {caption}"
            pens = DC_PENS if self.series[idx][2].get("dc_trip_points") else PENS
            b = tk.Label(
                self.chain_frame,
                text=text,
                font=("TkDefaultFont", 9, "bold"),
                foreground=pens[idx % len(pens)][0],
                cursor="hand2",
                anchor="w",
                justify="left",
                wraplength=230,
            )
            b.grid(row=2 * idx, column=1, sticky="w", pady=(3, 0))
            b.bind("<Button-1>", lambda _e, i=idx: self._focus_index(i))
            model = str(self.series[idx][2].get("model") or "")
            if model:
                desc = ttk.Label(
                    self.chain_frame,
                    text=model.split(" · ")[0],
                    foreground="#435962",
                    wraplength=215,
                    cursor="hand2",
                )
                desc.grid(row=2 * idx + 1, column=1, sticky="w")
                desc.bind("<Button-1>", lambda _e, i=idx: self._focus_index(i))

    def _focus_index(self, index):
        self.device_picker.current(index)
        self._select_device()

    def _schedule_markers(self, *_):
        self.schedule_draw()

    def _compare_changed(self, event=None):
        index = self.compare_picker.current()
        self.dc_overlay = self.dc_choices[index-1] if 0 < index <= len(self.dc_choices) else None
        self.schedule_draw()

    def _comparison_choices(self, data):
        from vern_electronic import display_points
        active = bool(data.get("dc_trip_points") and self.context.get("system") == "DC")
        if not active:
            if not self.motor_picker.winfo_manager():
                self.motor_picker.pack(side="left", before=self.guide_button, padx=4)
            self.dc_box.grid_remove()
            self.axis_button.pack_forget()
            self.dc_overlay = self._dc_focus = None
            return
        if not self.motors:
            self.motor_picker.pack_forget()
        if not self.axis_button.winfo_manager():
            self.axis_button.pack(side="left", after=self.guide_button, padx=2)
        self.dc_box.grid()
        if self._dc_focus != self.focus_device:
            self.dc_overlay = None
            self._dc_focus = self.focus_device
            for var in self.dc_marks:
                var.set("")
        self.dc_choices = sorted((r for r in self.profiles if r.get("kind") == "breaker"
            and r["data"].get("dc_trip_points") and display_points(r["data"], "DC")
            and not r.get("installed") and
            (r["data"].get("order_code"), r["data"].get("rating")) != (data.get("order_code"),data.get("rating"))),
            key=lambda r: (r["data"].get("model",""),r["data"]["rating"]))
        names = ["Ingen ekstra kurve"]
        for row in self.dc_choices:
            d = row["data"]
            model = str(d.get("model") or row["name"]).replace(" 24DC/0.5-10A NO-R", "")
            names.append(f"{model} · {no(d['rating'])} A")
        self.compare_picker.configure(values=names)
        if self.dc_overlay not in self.dc_choices:
            self.dc_overlay = None
        self.compare_picker.current(1+self.dc_choices.index(self.dc_overlay) if self.dc_overlay else 0)

    def _select_device(self, _event=None):
        from protection_characteristics import setting_options, setting_ranges
        from vern_settings import product_fields
        from vern_settings_ui import ProductSettings

        for widget in self.setting_box.winfo_children():
            widget.destroy()
        self.settings = {}
        idx = self.device_picker.current()
        if idx < 0:
            self._comparison_choices({})
            self._update_tests(None)
            self.device_spec.configure(text="")
            self.setting_hint.configure(text="")
            self._cable_zone()
            return
        node = self.devices[idx]
        focus_changed = self.focus_device != node["id"]
        self.focus_device = node["id"]
        if self.view_mode.get() == "single" and focus_changed:
            self.change_view("single")
        elif focus_changed:
            self.schedule_draw()
        self._update_tests(idx)
        data = self.series[idx][2]
        details = list(
            dict.fromkeys(str(data[k]) for k in ("manufacturer", "model", "trip_unit") if data.get(k))
        )
        if data.get("trip_unit") and any(
            str(data["trip_unit"]) in item for item in details if item != data["trip_unit"]
        ):
            details.remove(str(data["trip_unit"]))
        if positive(data.get("rating")):
            details.append("In " + no(positive(data["rating"])) + " A")
        self.device_spec.configure(text=" · ".join(details))
        self._comparison_choices(data)
        options = setting_options(data, self.context.get("system"))
        ranges = setting_ranges(data, self.context.get("system"))
        channel_fields = product_fields(node["data"])
        if channel_fields:
            panel = ProductSettings(self.setting_box, node["data"], self.change_product,
                                    compact=True, read_only=self.read_only)
            panel.grid(row=0, column=0, columnspan=2, sticky="ew")
            self.settings.update(panel.widgets)
            self.product_panel = panel
        for r, (key, values) in enumerate(options.items()):
            caption = SETTING_LABELS.get(key, key)
            if key in ranges:
                lo, hi = ranges[key]
                caption += f"\n{no(lo)}–{no(hi)} A"
            ttk.Label(self.setting_box, text=caption, wraplength=126).grid(
                row=r, column=0, sticky="w", padx=(0, 5), pady=3
            )
            current = node["data"].get(key)
            labels = [no(v) if key in ranges else setting_label(key, v) for v in values]
            combo = ttk.Combobox(
                self.setting_box,
                state="disabled" if self.read_only or not values else "normal" if key in ranges else "readonly",
                values=labels,
                width=10,
            )
            combo.set(no(positive(current)) if key in ranges and positive(current) else setting_label(key, current))
            if key in ranges and not self.read_only:
                for event in ("<Return>", "<FocusOut>"):
                    combo.bind(event, lambda _e, k=key, c=combo: self._typed_setting(k, c))
            combo.grid(row=r, column=1, sticky="ew", pady=2)
            combo.bind(
                "<<ComboboxSelected>>",
                lambda _e, k=key, c=combo, vs=values: self.change_setting(k, vs[c.current()]),
            )
            self.settings[key] = combo
        if not options and not channel_fields:
            for r, (name, val) in enumerate(reference_currents(data)):
                ttk.Label(self.setting_box, text=name).grid(row=r, column=0, sticky="w", pady=1)
                ttk.Label(self.setting_box, text=no(val) + " A").grid(row=r, column=1, sticky="w")
        hint = "" if options else "Ingen dokumenterte justeringstrinn for dette vernet."
        channel_settings = data.get("dc_settings_a")
        if channel_fields:
            hint = "Fast merkestrøm for denne artikkelen."
            if len(channel_settings) > 1 and "rating" in self.settings:
                hint = "Velg kanalens strøm for å flytte kurven."
            elif len(channel_settings) > 1:
                hint = "Fast kanalstrøm for valgt utførelse."
        if ranges:
            hint = "Skriv inn avlest verdi i A og trykk Enter. Listen viser yttergrensene."
        if data.get("order_code") == "C63N32D630" and options:
            from nsx630_characteristic import PRESETS, FINE
            matches = [f"{io} A × {no(f)}" for io in PRESETS for f in FINE
                       if round(io * f, 2) == positive(data.get("ir_a"))]
            if matches:
                hint = "Io og fininnstilling for valgt Ir · " + " eller ".join(matches)
        if options and any(not values for values in options.values()):
            hint = "Velg grunninnstilling før avhengige trinn."
        self.setting_hint.configure(text=hint)
        if options and not self.read_only and any(node["data"].get(k) in (None, "") for k in options):
            ttk.Button(
                self.setting_box, text="Fyll inn prøveinnstillinger", command=self.trial_defaults
            ).grid(row=len(options), column=0, columnspan=2, sticky="ew", pady=(6, 2))
        self._cable_zone()
        self.sidebar.bind_fields()

    def _update_tests(self, idx):
        selected = self.test_table.selection()
        self.test_table.delete(*self.test_table.get_children())
        tests = self.series[idx][1].mcb_tests if idx is not None else ()
        from curve_continuation import residual_points
        self.residual_data = self.plot_sources[idx] if idx is not None else {}
        if self.context.get("system") != "DC" and residual_points(self.residual_data):
            if str(self.residual_page) not in self.book.tabs():
                self.book.add(self.residual_page, text="Jordfeil · IΔ")
            self.residual_note.configure(text=self.residual_data.get("residual_conditions", ""))
        elif str(self.residual_page) in self.book.tabs():
            self.book.forget(self.residual_page)
        self.tests = {t.label: t for t in tests}
        if not tests:
            if str(self.test_page) in self.book.tabs():
                self.book.forget(self.test_page)
            return
        from vern_reference import point_title

        title = point_title(tests, self.series[idx][1].system)
        if str(self.test_page) not in self.book.tabs():
            self.book.insert(0, self.test_page, text=title)
            if self.view_mode.get() == "single" or len(self.devices) == 1:
                self.book.select(self.test_page)
        else:
            self.book.tab(self.test_page, text=title)
        dc = self.series[idx][1].system == "DC"
        amps = positive(self.series[idx][2].get("rating")) if dc else None
        self.test_table.configure(displaycolumns=("#all" if amps else ("test", "amp", "time", "outcome")))
        self.test_table.heading("test", text="Trinn" if amps else "Prøve")
        self.test_table.heading("amp", text="Strøm [A]" if amps else "Prøvestrøm [A]")
        from curve_steps import steps
        declared = {s.label: s for s in steps(self.series[idx][1], self.plot_sources[idx])}
        for t in tests:
            lower = "≤" if t.lower_inclusive else "<"
            upper = "≤" if t.upper_inclusive else "<"
            if t.lower_s == t.upper_s:
                constraint = engineering_value(t.upper_s)
            elif t.lower_s and t.upper_s:
                constraint = (
                    f"{engineering_value(t.lower_s)} {lower} t {upper} {engineering_value(t.upper_s)}"
                )
            elif t.lower_s:
                constraint = f"{engineering_value(t.lower_s)} {lower} t"
            else:
                constraint = f"t {upper} {engineering_value(t.upper_s)}"
            boundary = "> " if t.above_threshold else ""
            ratio = boundary + engineering_value(t.current_a / amps) if amps else ""
            item = declared.get(t.label)
            response = t.outcome
            if item and item.typical and item.low != item.high and not item.limit:
                response = "Typisk " + engineering_value(item.time) + " s"
            self.test_table.insert(
                "",
                "end",
                iid=t.label,
                values=(t.label, boundary + engineering_value(t.current_a), ratio, constraint, response),
            )
        self.test_table.selection_set(
            selected[0] if selected and selected[0] in self.tests else tests[0].label
        )
        self._test_detail()

    def _test_detail(self, _event=None):
        sel = self.test_table.selection()
        t = self.tests.get(sel[0]) if sel else None
        self.test_detail.configure(text=t.condition if t else "")

    def _read_test(self, _event=None):
        sel = self.test_table.selection()
        if sel and sel[0] in self.tests:
            self.cut.set(self._fmt_current(self.tests[sel[0]].current_a))
            self._probe_update()

    def _typed_setting(self, key, box):
        if self.settings.get(key) is not box or not box.winfo_exists() or self.read_only:
            return
        value = box.get().strip().removesuffix("A").strip()
        current = self.devices[self.device_picker.current()]["data"].get(key)
        if value == "Ikke angitt" and current is None:
            return
        if not positive(value) or positive(value) != positive(current):
            self.change_setting(key, value)
        if box.winfo_exists():
            box.set(engineering_value(positive(current)) if current else "Ikke angitt")

    def change_product(self, key, value):
        if self.read_only or self.focus_device is None:
            return False
        from vern_settings import apply_product_setting
        node = self.devices[self.device_picker.current()]
        node["data"] = apply_product_setting(node["data"], key, value, self.profiles)
        self._cache_evaluation()
        self._update_models()
        self._draw_device_list()
        self._select_device()
        self._probe_update()
        self.update_status()

    def change_setting(self, key, value):
        if self.read_only or self.focus_device is None:
            return
        from protection_characteristics import apply_setting

        idx = self.device_picker.current()
        node = self.devices[idx]
        old = self.series[idx][2]
        try:
            after = apply_setting(old, key, value)
        except (ValueError, TypeError) as exc:
            self.status.set(str(exc))
            return
        # Only changed settings (including linked pickups) become instance data. Catalogue
        # lookups, derived defaults and references read for plotting stay unchanged.
        if old == after:
            return
        for k in old.keys() - after.keys():
            node["data"].pop(k, None)
        node["data"].update({k: v for k, v in after.items() if v != old.get(k)})
        self._cache_evaluation()
        self._update_models()
        self._select_device()
        self._probe_update()
        self.update_status()

    def trial_defaults(self):
        """Fill only missing dials on explicit request, relative to the user's chosen Ir."""
        from protection_characteristics import (
            apply_setting,
            setting_defaults,
            setting_options,
        )

        if self.read_only or self.focus_device is None:
            return
        index = self.device_picker.current()
        settings = self.series[index][2]
        defaults = setting_defaults(settings)
        new = dict(settings)
        for key, value in defaults.items():
            if new.get(key) not in (None, ""):
                continue
            if value in setting_options(new, self.context.get("system")).get(key, ()):
                new = apply_setting(new, key, value)
        node = self.devices[index]
        node["data"].update({key: value for key, value in new.items() if value != settings.get(key)})
        self._cache_evaluation()
        self._update_models()
        self._select_device()
        self._probe_update()
        self.update_status()
        self.status.set("Prøveinnstillinger i utkastet. Bekreft de faktiske innstillingene før bruk.")

    def update_status(self):
        changed = any(
            n["data"] != base["data"] for n, base in zip(self.draft["nodes"], self.original["nodes"])
        )
        self.apply_button.configure(state="normal" if changed and not self.read_only else "disabled")
        if self.read_only:
            self.status.set("Lesetilgang · " + PROBE_HINT)
        elif changed:
            self.status.set("Utkast · Bruk innstillinger for å bekrefte endringene.")
        elif self.context.get("coupled") or not self.context.get("active", True):
            self.status.set(next(iter(self.context.get("notes", [])), "Ingen entydig aktiv matevei."))
        else:
            self.status.set(PROBE_HINT)

    def _source_details(self):
        idx = self.device_picker.current()
        c = self.cable_context
        lines = [*self.cables.details, "", f"Driftsscenario · {c.get('scenario') or 'Normalstilling'}"]
        if idx >= 0:
            label, curve, data = self.series[idx]
            lines.extend([f"{label} · {node_name(self.devices[idx])}", self.origins[idx]])
            if data.get("curve_conditions"):
                lines.append(data["curve_conditions"])
            from curve_rescale import rescaled_display
            lines.extend(curve.notes)
            if data.get("dc_trip_points"):
                from vern_settings import product_notes
                lines.extend(product_notes(data))
                lines.append("Ved × In bruker hvert vern sin egen kanalstrøm. Strømmerkene gjelder valgt vern.")
            if rescaled_display(self.plot_sources[idx], curve.system):
                lines.append("Kaldt termisk tidsbånd er skalert etter Ir. Kun for visning.")
            lines.append("Stiplede fortsettelser er antatt. De gir ingen brytetid for selektivitet eller lysbue.")
            for band in curve.bands:
                lines.extend(["", band.name, str(band.reference), str(band.conditions)])
                lines.extend(f"{no(a)} A    {no(lo)}–{no(hi)} s" for a, lo, hi in band.points)
            for item in curve.transitions:
                lines.extend(
                    [
                        "",
                        item.name + " · " + VISUAL_LABELS[item.kind],
                        str(item.conditions),
                        str(item.reference),
                    ]
                )
            for test in curve.mcb_tests:
                boundary = "> " if test.above_threshold else ""
                lines.append(f"{test.label} · {boundary}{engineering_value(test.current_a)} A · {test.condition}")
            if curve.mcb_tests:
                lines.extend(dict.fromkeys(t.reference for t in curve.mcb_tests))
            for th in curve.thresholds:
                lines.append(f"{th.name} · {no(th.lo_a)}–{no(th.hi_a)} A · {th.reference}")
            for limit in curve.limits:
                lines.append(
                    f"{limit.name} · {no(limit.low_a)}–{no(limit.high_a)} A / {no(limit.max_s)} s · {limit.reference}"
                )
            lines.extend(["", *filter(None, (data.get("equipment_ref"), data.get("curve_ref")))])
        if c.get("conductor_limits"):
            lines.extend(["", "Kortslutningsholdfasthet · strømmen i den aktuelle lederen"])
            for item in c["conductor_limits"]:
                lines.append(
                    f"{item['label']} · kS = {no(item['ks_a_sqrt_s'])} A√s · 0,1–5 s · {item['reference']}"
                )
        if c.get("loads"):
            lines.extend(
                ["", "Registrerte laster", *[f"{name} · {no(a)} A" for _, name, a in c["loads"]]]
            )
        for m in c.get("motors", []):
            lines.extend(["", f"Motorstart · {m['name']}", m.get("ref", "")])
        lines.extend(["", *c.get("notes", [])])
        set_text(self.source_text, filter(lambda s: s is not None, lines))

    def _schedule_probe(self, *_):
        if self._probe_job is not None:
            self.after_cancel(self._probe_job)
        self._probe_job = self.after(110, self._probe_update)

    def _probe_update(self):
        from protection_curves import TableResult, margin_at, table_assessment

        if self._probe_job is not None:
            self.after_cancel(self._probe_job)
            self._probe_job = None
        self.probe = probe_current(self.cut.get())
        selection = self.table.selection()
        self.table.delete(*self.table.get_children())
        self.pair_details = {}
        self.pair_indices = {}
        indices = [(i, i + 1) for i in range(len(self.series) - 1)]
        indices.extend((0, i) for i in range(2, len(self.series)))
        for d, u in indices:
            lr, down, down_data = self.series[d]
            ur, up, up_data = self.series[u]
            pair = f"{lr}/{ur}"
            self.pair_indices[pair] = (d, u)
            margin = margin_at(up, down, self.probe) if self.probe else None
            if u == d + 1:
                # Manufacturer tables concern the fault level at this pair’s downstream
                # terminal, independently of where the diagram probe is placed.
                local = self.context["terminal_by_device"].get(self.devices[d]["id"], {})
                tab = table_assessment(up_data, down_data, local)
            else:
                local = {}
                tab = TableResult(
                    "pending",
                    None,
                    "",
                    "Vernparet har mellomliggende vern. Vurder tabellgrensen mellom nabovern.",
                )
            table_status = TABLE_LABELS.get(tab.status, tab.status)
            limit = f"{no(tab.limit_a / 1000)} kA" if tab.limit_a else ""
            curve_status = MARGIN_LABELS.get(margin.status, margin.status) if margin else "Velg strøm"
            down_time = no(margin.downstream_max_s if margin else None)
            up_time = no(margin.upstream_min_s if margin else None)
            delta = no(margin.delta_s if margin else None)
            self.table.insert(
                "",
                "end",
                iid=pair,
                tags=(margin.status if margin else "unavailable",),
                values=(
                    f"{lr}  /  {ur}",
                    down_time,
                    up_time,
                    delta,
                    curve_status,
                    table_status + (f" · {limit}" if limit else ""),
                ),
            )
            evidence = f"{node_name(self.devices[d])} ↓   /   {node_name(self.devices[u])} ↑"
            detail = [
                evidence,
                "Δt er oppstrømsvernets nedre tidsgrense minus nedstrømsvernets øvre tidsgrense ved avlesningsstrømmen.",
            ]
            if margin:
                detail.append(f"{no(self.probe)} A · {curve_status} · {margin.reason}")
                if margin.delta_s is not None:
                    detail.append(
                        f"Nedstrøms øvre tid {down_time} s. Oppstrøms nedre tid {up_time} s. "
                        f"Δt {delta} s. Tidsforhold {no(margin.ratio)}."
                    )
            detail.extend(
                [f"Produsenttabell · {table_status}" + (f" · {limit}" if limit else ""), tab.reason]
            )
            if local:
                detail.append(
                    f"Ik maks ved {node_name(self.devices[d])}: {no(local.get('ik_max_a'))} A."
                )
            if tab.reference:
                detail.append(str(tab.reference))
            self.pair_details[pair] = detail
        if self.pair_details:
            chosen = next(
                (k for k in selection if k in self.pair_details), next(iter(self.pair_details))
            )
            self.table.selection_set(chosen)
        self._describe_pair()
        self.schedule_draw()

    def _describe_pair(self, _event=None):
        pair = self.table.selection()
        if self.cut.get() and not self.probe:
            text = "Skriv en positiv avlesningsstrøm i A eller kA."
        elif pair and pair[0] in self.pair_details:
            detail = self.pair_details[pair[0]]
            text = detail[0] + " · " + next((s for s in detail if s.startswith("Produsenttabell")), "")
        else:
            text = "To vern i samme aktive matevei kreves for å sammenligne tider."
        self.pair_summary.configure(text=text)
        if self.book.select() == str(self.pair_page):
            self.samples.delete(*self.samples.get_children())
            details = self.pair_details.get(pair[0], []) if pair else []
            set_text(self.pair_text, details or ["Velg to vern i samme matevei."])
            if details:
                from protection_curves import comparison_currents, margin_at

                d, u = self.pair_indices[pair[0]]
                down, up = self.series[d][1], self.series[u][1]
                checks = (self.probe, self.context.get("ik_min_a"), self.context.get("ik_max_a"))
                for current in comparison_currents(up, down, checks):
                    margin = margin_at(up, down, current)
                    self.samples.insert(
                        "",
                        "end",
                        iid=str(current),
                        values=(no(current), no(margin.delta_s), no(margin.ratio)),
                    )

    def _read_sample(self, _event=None):
        selected = self.samples.selection()
        if selected:
            self.cut.set(self._fmt_current(float(selected[0])))
            self._probe_update()

    def _pair_popup(self):
        self.book.select(self.pair_page)
        self._describe_pair()

    def _read_device(self):
        idx = self.device_picker.current()
        if idx < 0 or not self.probe:
            self.probe_result.set("")
            return
        letter, curve, _data = self.series[idx]
        prefix = f"{letter} {node_name(self.devices[idx])}   ·   {engineering_value(float(f'{self.probe:.6g}'))} A   ·   "
        values = []
        for band in curve.bands:
            interval = band.at(self.probe)
            if interval:
                lo, hi = (engineering_value(float(f"{v:.4g}")) for v in interval)
                values.append(f"{band.name}  {lo}–{hi} s")
        for limit in curve.limits:
            if limit.low_a <= self.probe <= limit.high_a:
                values.append(f"{limit.name} ≤ {engineering_value(limit.max_s)} s")
        if not values and curve.mcb_tests:
            from equipment_library import test_time
            from math import isclose

            for point in curve.mcb_tests:
                if isclose(point.current_a, self.probe, rel_tol=1e-9):
                    if point.above_threshold:
                        values.append(f"{point.label} · trinnet gjelder først over angitt terskel")
                    else:
                        seconds = test_time(point)
                        name = "IEC-prøve " if curve.reference_windows else ""
                        values.append(f"{name}{point.label} · {point.outcome} · {seconds}")
            if not values and curve.reference_windows:
                values.append("IEC-referanse · ingen dokumentert brytetid")
        if _data.get("dc_trip_points"):
            from curve_steps import reading
            result = reading(curve, self.plot_sources[idx], self.probe, engineering_value)
            if result:
                if not values or any("først over" in v for v in values):
                    values.insert(0, result)
                elif any("Overlastområde" in v for v in values):
                    values = [result]
        if not values and not curve.bands:
            from curve_rescale import rescaled_display
            points = rescaled_display(self.plot_sources[idx], curve.system)
            if points and points[0][0] <= self.probe <= points[-1][0]:
                values.append("Termisk bånd skalert etter Ir · kun grafisk visning")
        if not values:
            zones = [
                item.name
                for item in curve.transitions
                if item.points[0][0] <= self.probe <= item.points[-1][0]
            ]
            if zones:
                values.append(zones[0] + " · tid uavklart")
            else:
                values.append("Ingen dokumentert tid ved denne strømmen")
        self.probe_result.set(prefix + "   ·   ".join(values))

    def schedule_draw(self):
        if self._pending_draw is None:
            self._pending_draw = self.after_idle(self._draw)

    def _draw(self):
        # An immediate readout/redraw can precede an already queued idle draw.
        if self._pending_draw is not None:
            self.after_cancel(self._pending_draw)
        self._pending_draw = None
        self._read_device()
        motor = self.motor_picker.current()
        from coordination_plot import residual_plot
        if self.residual_page.winfo_ismapped():
            residual_plot(self.residual_canvas, [self.residual_data], guides=self.guides.get())
        drawn = [(name, curve, source) for (name, curve, _), source in zip(self.series, self.plot_sources)]
        markers = []
        notes = []
        if self.dc_box.winfo_manager():
            if self.dc_overlay:
                from protection_curves import curve_evidence
                from protection_picker import characteristic_data
                row = self.dc_overlay["data"]
                row = characteristic_data(row, self.cable_context)
                curve = curve_evidence(row, self.cable_context.get("system"))
                if curve.mcb_tests:
                    letter = device_letter(len(drawn))
                    drawn.append((letter, curve, row))
                else:
                    notes.append("Sammenligningsvernet passer ikke til dette nettet.")
            for var, label, color, dash in zip(self.dc_marks, ("Innkobling", "Ik ende"),
                                                ("#c52723", "#d8700c"), ((), (6, 3))):
                if var.get().strip():
                    value = positive(var.get())
                    if not value or value > 1e12:
                        notes.append(label + " · oppgi en positiv strøm i A.")
                    else:
                        markers.append((label, value, color, dash))
            if markers and not self.show_load.get():
                notes.append("Slå på Last- og strømgrenser for å se markørene.")
            self.mark_info.configure(text=" ".join(notes) if notes else "Kun markører i diagrammet.",
                                     foreground="#a03f18" if notes else "#50606c")
        relative = plot(
            self.canvas,
            drawn,
            self.cable_context,
            motor=self.motors[motor - 1] if 0 < motor <= len(self.motors) else None,
            current=self.probe,
            focus=self.device_picker.current(),
            readout=self.pointer,
            on_pick=lambda a: self.cut.set(self._fmt_current(a)),
            overlays=self.show_load.get(),
            guides=self.guides.get(),
            multiples=self.multiples.get(),
            extra_markers=markers,
            hidden={i for i, n in enumerate(self.devices) if n["id"] in self.hidden},
        )
        if self.probe and len(drawn) > len(self.series) and relative is not None:
            from decimal import Decimal
            from curve_steps import reading

            name, comparison, extra = drawn[-1]
            amps = self.probe
            if relative:
                # Decimal avoids crossing a strict threshold on a change of
                # reference current, e.g. 5.2 A / 4 A × 6 A at the 1.3 mark.
                base = drawn[self.device_picker.current()][2]["rating"]
                amps = float(Decimal(str(amps)) * Decimal(str(extra["rating"])) / Decimal(str(base)))
            detail = reading(comparison, extra, amps, engineering_value) or "Ingen dokumentert tid"
            label = f"{name}   ·   {engineering_value(float(f'{amps:.6g}'))} A   ·   {detail}"
            self.probe_result.set(self.probe_result.get() + "      |      " + label)

    def accept(self):
        if self.read_only:
            self.cancel()
            return
        from protection_picker import invalidate_replaced_time_bindings

        changed = False
        for base, node in zip(self.original["nodes"], self.draft["nodes"]):
            if node["data"] != base["data"]:
                invalidate_replaced_time_bindings(self.draft, base, node["data"])
                changed = True
        self.answer = self.draft if changed else None
        self.destroy()

    def cancel(self):
        self.answer = None
        self.destroy()

    def destroy(self):
        for job in (self._pending_draw, self._probe_job):
            if job is not None:
                self.after_cancel(job)
        super().destroy()
