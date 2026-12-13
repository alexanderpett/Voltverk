"""Cable entry and calculated operating values for one connection in the circuit draft."""

import tkinter as tk
from dataclasses import replace
from tkinter import ttk

from localization import tr

from cable_catalog import GENERAL, WIRE_A1, WIRE_B1
from cable_table import cable_manufacturer, cable_manufacturers
from cable_overview import METRIC_HINTS, cable_overview, installed_conductor_limit
from circuit_fields import cable_field_initial
from component_forms import SUGGESTIONS
from field_guidance import guided_input
from native_layout import ScrollableForm, ui_font


# The column arrangement follows the working sequence from installation to load results.
OPERATING = (
    ("iz_a", "Strømføringsevne, Iz", "A"),
    ("ib_a", "Laststrøm, Ib", "A"),
    ("conductor_limit_c", "Maks. ledertemperatur i drift", "°C"),
)
VOLTAGE_DROP = (
    ("total_drop_pct", "Til belastning", "%"),
    ("upstream_drop_pct", "Til kabelstart", "%"),
    ("segment_drop_pct", "Langs denne kabelen", "%"),
    ("max_drop_length_m", "Maks. lengde ved spenningsfall", "m"),
)
SUPPLY = (
    ("nominal_v", "Nominell spenning ved last", "V"),
    ("loss_kw", "Tap i kabel", "kW"),
)
ROUTE_LABELS = {
    "installation": "Forlegningsmåte",
    "cable_grouping": "Gruppering",
    "cable_e_circuits": "Flest kurser per bro eller stige",
    "cable_e_spacing": "Avstand mellom kabler",
    "cable_e_support": "Føring i ett lag (≥ 20 mm til vegg)",
    "cable_e_trays": "Antall broer / stiger",
    "cable_e_clearance": "Avstand til vegg og mellom broer",
}
SHORT_METHODS = {
    GENERAL: "Generell fast installasjon · B.4",
    WIRE_A1: "A1 · enkeltledere i isolert vegg",
    WIRE_B1: "B1 · enkeltledere i rør på vegg",
}


def number_text(value, places=2):
    if value is None:
        return tr("Uavklart")
    threshold = 10 ** -places
    if 0 < abs(value) < threshold:
        boundary = format(threshold, f".{places}f").replace(".", ",")
        return ("< " if value > 0 else "> −") + boundary
    text = format(value, f".{places}f").rstrip("0").rstrip(".")
    return text.replace(".", ",")


class CablePage:
    def __init__(self, editor, notebook):
        self.editor = editor
        self.main_page = ScrollableForm(notebook, horizontal=False)
        self.main_page.view = self.main_page.canvas
        self.main_page.help_text = tk.StringVar(self.main_page)
        notebook.add(self.main_page, text=tr("Kabel"))
        self.outputs = {}
        self.route_rows = {}
        self.body = ttk.Frame(self.main_page.content, padding=(10, 10))
        self.body.pack(fill="x")

        identity = ttk.Frame(self.body)
        identity.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 12))
        ttk.Label(identity, text=tr("Identifikasjon")).pack(side="left", padx=(0, 12))
        self.identifier = guided_input(identity, editor.tag, "tag", label=tr("Identifikasjon"),
                                       prompt=tr("Kabeltag"), width=34)
        self.identifier.pack(side="left")
        self.install = ttk.LabelFrame(self.body, text=tr("Referanseinstallasjonsmetode"), padding=8)
        self.install.columnconfigure(0, weight=1)
        self.operating = ttk.Frame(self.body, padding=(6, 8))
        self.operating.columnconfigure(0, weight=1)
        for row, metric in enumerate(OPERATING, start=3):
            self._output(self.operating, row, metric)
        self.rating_note = ttk.Label(self.operating, foreground="#765723", justify="left", width=1)
        self.rating_note.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        self.rating_note.bind("<Configure>", lambda e: self.rating_note.configure(wraplength=max(40, e.width)))
        self.voltage = ttk.Frame(self.body)
        drop = ttk.LabelFrame(self.voltage, text=tr("Spenningsfall"), padding=8)
        drop.pack(fill="x")
        drop.columnconfigure(0, weight=1)
        for row, metric in enumerate(VOLTAGE_DROP):
            self._output(drop, row, metric)
        supply = ttk.Frame(self.voltage, padding=(8, 8))
        supply.pack(fill="x")
        supply.columnconfigure(0, weight=1)
        for row, metric in enumerate(SUPPLY):
            self._output(supply, row, metric)
        self.pairs = ttk.Frame(supply)
        self.pairs.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(7, 0))

        self.product = ttk.LabelFrame(self.body, text=tr("Kabeltype / lederløsning"), padding=8)
        self.product.columnconfigure(1, weight=1)
        obj = editor.obj
        basis = obj["data"].get("cable_basis") or obj["data"].get("cable_product") or {}
        manufacturer = cable_manufacturer(basis)
        brands = cable_manufacturers(editor.session.project)
        initial = manufacturer or (tr("Ikke oppgitt") if basis else tr("Alle fabrikater"))
        choices = list(dict.fromkeys((initial, tr("Alle fabrikater"), *brands)))
        self.manufacturer = tk.StringVar(self.product, initial)
        ttk.Label(self.product, text=tr("Fabrikat")).grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.brand_box = ttk.Combobox(self.product, textvariable=self.manufacturer,
                                      state="readonly", values=choices, width=14)
        self.brand_box.grid(row=0, column=1, sticky="ew")
        self.brand_box.bind("<<ComboboxSelected>>", lambda _: editor.pick_cable())
        ttk.Button(self.product, text=tr("Valg av kabel…"), command=editor.pick_cable).grid(
            row=0, column=2, sticky="ew", padx=(6, 0))
        self.product_name = ttk.Label(self.product, justify="left", width=1)
        self.product_name.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(7, 0))
        self.product_name.configure(text=basis.get("name") or (
            tr("Manuelt angitte kabeldata") if any(obj["data"].get(k) is not None for k in ("area", "iz", "rho"))
            else tr("Ingen kabel valgt")))
        self.product_name.bind("<Configure>", lambda e: self.product_name.configure(wraplength=max(40, e.width)))
        self.data_button = ttk.Button(self.product, text=tr("Data…"), command=editor.cable_data)
        self.data_button.grid(row=1, column=2, sticky="e", pady=(7, 0))
        self.data_button.cable_navigation = True
        self.help = ttk.Label(self.body, textvariable=self.main_page.help_text, justify="left",
                              foreground="#48626d", width=1)
        self.help.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(9, 0))
        self.help.bind("<Configure>", lambda e: self.help.configure(wraplength=max(40, e.width)))
        self.columns = None
        self.body.bind("<Configure>", lambda e: self._arrange(e.width))
        self._arrange(editor.winfo_width())

    def _arrange(self, width):
        # At small widths keep voltage and product data reachable by vertical scrolling.
        column = max(270, ui_font(self.body).measure("0" * 30))
        count = 3 if width >= 3 * column + 40 else 2 if width >= 2 * column + 35 else 1
        if self.columns == count:
            return
        self.columns = count
        for i in range(3):
            self.body.columnconfigure(i, weight=int(i < count), uniform="cable" if i < count else "")
        positions = {
            3: ((1, 0, 1), (1, 1, 1), (1, 2, 1), (2, 0, 2)),
            2: ((1, 0, 1), (1, 1, 1), (2, 1, 1), (2, 0, 1)),
            1: ((1, 0, 1), (2, 0, 1), (4, 0, 1), (3, 0, 1)),
        }[count]
        for block, (row, col, span) in zip((self.install, self.operating, self.voltage, self.product), positions):
            block.grid(row=row, column=col, columnspan=span, sticky="new", padx=(0, 7), pady=(0, 6))

    def _output(self, parent, row, metric):
        key, title, unit = metric
        label = ttk.Label(parent, text=tr(title), justify="left", wraplength=150)
        label.grid(row=row, column=0, sticky="w", padx=(0, 5), pady=3)
        var = self.outputs[key] = tk.StringVar(parent, "—")
        cell = tk.Label(parent, textvariable=var, width=8, anchor="e", padx=3,
                        background="#e0eef1", foreground="#173642", borderwidth=0)
        cell.grid(row=row, column=1, sticky="ew", pady=3)
        ttk.Label(parent, text=unit, width=3).grid(row=row, column=2, sticky="w", padx=(4, 0))
        for widget in (cell, label):
            widget.bind("<Enter>", lambda _, k=key: self.main_page.help_text.set(tr(METRIC_HINTS.get(k, ""))))
            widget.bind("<Leave>", lambda _: self.main_page.help_text.set(""))

    def add_field(self, fields, field):
        key = field.key
        is_route = key in ROUTE_LABELS
        if is_route:
            row = list(ROUTE_LABELS).index(key)
            group = ttk.Frame(self.install)
            group.grid(row=row, column=0, sticky="ew", pady=(0, 4))
            group.columnconfigure(0, weight=1)
            self.route_rows[key] = group
            title = ROUTE_LABELS[key]
            ttk.Label(group, text=tr(title)).grid(row=0, column=0, sticky="w")
        else:
            row, title, unit = {
                "ambient_temp": (0, "Omgivelsestemperatur", "°C"),
                "cable_extra_factor": (1, "Annen korreksjonsfaktor", ""),
                "length": (2, "Lengde", "m"),
            }[key]
            group = self.operating
            ttk.Label(group, text=tr(title), wraplength=150).grid(row=row, column=0, sticky="w", padx=(0, 5), pady=3)
            if unit:
                ttk.Label(group, text=unit, width=3).grid(row=row, column=2, sticky="w", padx=(4, 0))
        basis = fields.data.get("cable_basis") or {}
        current = cable_field_initial(key, fields.data)
        if key == "installation":
            inherited = fields.input_context.get(key) or basis.get("installation")
            automatic = SHORT_METHODS.get(inherited, inherited) or tr("Fra matevei / kabeltabell")
            field = replace(field, choices=tuple(
                (value, (tr("Automatisk · {method}", method=tr(automatic)) if inherited else automatic) if not value
                 else SHORT_METHODS.get(value, name)) for value, name in field.choices))
        elif key == "cable_grouping" and basis.get("grouping"):
            field = replace(field, choices=tuple((v, name if v else tr("Automatisk · {method}", method=tr(str(basis["grouping"]))))
                                                  for v, name in field.choices))
        field = field.for_display()
        display = field.display(current)
        options = [name for _, name in field.choices] if field.choices else None
        if options is not None and current not in (None, "") and not display:
            display = str(current)
            options.insert(0, display)
        prompt = None
        hint = None
        if key == "cable_extra_factor":
            prompt = "1"
            hint = tr("Ekstra faktor som multipliseres med den samlede faktoren for tabell og forlegning. Tomt felt bruker 1.")
        if key == "cable_e_circuits":
            prompt = tr("Angi antall per bro eller stige")
            hint = tr("Oppgi det største antallet belastede kurser på én bro eller stige.")
            # Older grouping descriptions can refer to the whole route.
            grouping = fields.data.get("cable_grouping") or basis.get("grouping")
            method = (cable_field_initial("installation", fields.data)
                      or fields.input_context.get("installation") or basis.get("installation"))
            if current in (None, "") and method == "E" and grouping:
                prompt = tr("Tidligere gruppering · {grouping}", grouping=grouping)
                hint = tr("Tidligere gruppering «{grouping}» må kontrolleres. {hint}", grouping=grouping, hint=hint)
        if key == "ambient_temp" and current is None and basis.get("temperature") is not None:
            prompt = tr("{temp} · tabell", temp=str(basis["temperature"]).replace(".", ","))
        var = tk.StringVar(group, display)
        widget = guided_input(group, var, key, label=tr(title), choices=options, numeric=field.numeric,
                              data=fields.data, effective=fields.input_context, kind="edge",
                              suggestions=SUGGESTIONS.get(key, ()),
                              width=1 if is_route else 8, on_help=self.main_page.help_text.set,
                              prompt=prompt, hint=hint)
        if is_route:
            widget.grid(row=1, column=0, sticky="ew", pady=(1, 0))
        else:
            widget.grid(row=row, column=1, sticky="ew", pady=3)
        fields.fields[key] = field
        fields.variables[key] = var
        fields.widgets[key] = widget
        fields.original[key] = display
        fields.page_of[key] = self.main_page

    def finish(self, fields):
        def show_route(*_):
            field = fields.fields["installation"]
            value = field.read(fields.variables["installation"].get())
            if not value:
                value = fields.input_context.get("installation") or (fields.data.get("cable_basis") or {}).get("installation")
            for key, row in self.route_rows.items():
                visible = key == "installation" or (key != "cable_grouping") == (value == "E")
                if key == "cable_e_clearance":
                    visible = value == "E" and fields.variables["cable_e_trays"].get() not in ("", "1")
                if visible:
                    row.grid()
                else:
                    row.grid_remove()
        for key in ("installation", "cable_e_trays"):
            fields.variables[key].trace_add("write", show_route)
        show_route()
        self.main_page.bind_fields()

    def route_active(self, key):
        row = self.route_rows.get(key)
        return row is None or bool(row.winfo_manager())

    def show_results(self, project, edge, rows):
        result = (cable_overview(project, edge, rows) if rows is not None
                  else {"conductor_limit_c": installed_conductor_limit(edge["data"])})
        for key, value in self.outputs.items():
            places = 3 if key == "loss_kw" else 1 if key in ("conductor_limit_c", "max_drop_length_m") else 2
            value.set(number_text(result[key], places) if key in result else "—")
        reason = ""
        if rows is not None and result.get("iz_a") is None:
            rating = next((r for r in rows if (r["scope"], r["id"], r["key"]) ==
                           ("edge", edge["id"], "ampacity") and r["status"] == "pending"), {})
            reason = rating.get("detail", "").partition(" Grunnlag:")[0]
        self.rating_note.configure(text=tr(reason))
        for child in self.pairs.winfo_children():
            child.destroy()
        voltages = result.get("voltages") or {}
        ttk.Label(self.pairs, text=tr("Spenninger ved kabelenden"), foreground="#37535f").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 3))
        for row, (name, value) in enumerate(voltages.items(), 1):
            ttk.Label(self.pairs, text=name).grid(row=row, column=0, sticky="w", padx=(0, 14))
            ttk.Label(self.pairs, text=number_text(value) + " V").grid(row=row, column=1, sticky="e")
        if not voltages:
            ttk.Label(self.pairs, text="—").grid(row=1, column=0, sticky="w")
