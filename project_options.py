"""Design basis and operating-state editors."""

from copy import deepcopy
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
from engineering import SWITCHES, state_of
from equipment_types import DRAW_TOOLS, NAMES, source_caption
from localization import tr
from ups_operation import MODES, operating_mode
from field_guidance import fill_iec_overload, guided_input
from standard_profile_ui import ProfileEditor, patched


def edit_basis(app):
    from app_settings import Choice

    if not app.inspector.flush():
        return
    data = app.project["settings"].get("defaults", {})
    w = tk.Toplevel(app.root)
    w.title(tr("Prosjektets beregningsgrunnlag"))
    w.transient(app.root)
    from native_layout import ScrollableForm, place_dialog, ui_font
    line = ui_font(w).metrics("linespace")
    place_dialog(w, app.root, (max(710, line * 43), max(665, line * 33)))
    bar = ttk.Frame(w, padding=(10, 6))
    bar.pack(side="bottom", fill="x")
    book = ttk.Notebook(w)
    book.pack(fill="both", expand=True, padx=8, pady=(8, 0))
    standards = ScrollableForm(book, horizontal=False)
    book.add(standards, text=tr("Normgrunnlag"))
    w.norms = ProfileEditor(standards.content, app.project)
    w.norms.pack(fill="x")
    form = ScrollableForm(book)
    book.add(form, text=tr("Elektriske data og egne krav"))
    f = form.content
    f.configure(padding=16)
    network = ttk.LabelFrame(f, text=tr("Nettdata"), padding=10)
    network.pack(fill="x")
    criteria = ttk.LabelFrame(f, text=tr("Dimensjoneringskriterier"), padding=10)
    criteria.pack(fill="x", pady=(10, 0))
    for block in (network, criteria):
        block.columnconfigure(1, weight=1)
    network_fields = (
        ("system", "Strømart og faseantall"),
        ("voltage", "Nominell spenning Un (V)"),
        ("frequency", "Frekvens (Hz)"),
        ("earthing", "Fordelingssystem"),
        ("ambient_temp", "Omgivelsestemperatur for kabler (°C)"),
    )
    criteria_fields = (
        ("i2_factor", "Overbelastning · grensefaktor for I₂/Iz"),
        ("i2_rule_ref", "Kravreferanse for I₂/Iz"),
        ("drop_limit", "Grense for spenningsfall (%)"),
        ("drop_ref", "Kravreferanse for spenningsfall"),
        ("time_limit", "Registrert feiltype · tillatt brytetid (s)"),
        ("time_rule_ref", "Kravreferanse for registrert feiltype"),
        ("endpoint_time_limit", "Kortslutning ved kursende · tillatt brytetid (s)"),
        ("endpoint_time_ref", "Kravreferanse for kortslutning ved kursende"),
    )
    vs = {}
    initial = {}
    systems = {"": "Ikke angitt", "AC1": "Enfase vekselstrøm", "AC3": "Trefase vekselstrøm", "DC": "Likestrøm"}
    if data.get("system") and data["system"] not in systems:
        systems[data["system"]] = str(data["system"])
    widgets = {}
    for group, fields in ((network, network_fields), (criteria, criteria_fields)):
        for row, (k, label) in enumerate(fields):
            val = data.get(k, "")
            vs[k] = tk.StringVar(f, value="; ".join(val) if isinstance(val, list) else str(val))
            caption = ttk.Label(group, text=tr(label))
            caption.grid(row=row, column=0, sticky="w", pady=3, padx=(0, 12))
            if k == "system":
                widget = Choice(group, systems, val or "", name=k, textvariable=vs[k])
            else:
                widget = guided_input(group, vs[k], k, name=k, label=tr(label), project=app.project, data=data,
                                      numeric=k in ("voltage", "frequency", "time_limit", "endpoint_time_limit", "i2_factor", "drop_limit", "ambient_temp"),
                                      width=35)
            widget.grid(row=row, column=1, sticky="ew")
            widgets[k] = (caption, widget)
            initial[k] = vs[k].get()

    system = widgets["system"][1]

    def show_system_fields(*_):
        for widget in widgets["frequency"]:
            if system.code == "DC":
                widget.grid_remove()
            else:
                widget.grid()

    vs["system"].trace_add("write", show_system_fields)
    show_system_fields()
    choices = ttk.Frame(criteria)
    choices.grid(row=len(criteria_fields), column=0, columnspan=2, sticky="w", pady=4)

    ttk.Button(choices, text=tr("Bruk 1,45 × Iz (IEC)"), command=lambda: fill_iec_overload(vs)).pack(side="left")

    def reset_overload():
        for key in ("i2_factor", "i2_rule_ref"):
            vs[key].set("")

    ttk.Button(choices, text=tr("Følg profilens I₂-krav"), command=reset_overload).pack(side="left", padx=5)

    w.norms.rule_preview = lambda: {
        key: vs[key].get().strip() or None for key in ("i2_factor", "i2_rule_ref")
        if vs[key].get() != initial[key]
    }
    book.bind("<<NotebookTabChanged>>", lambda _e: w.norms.refresh_preview() if book.select() == str(standards) else None)

    def save():
        import math

        try:
            profile_patch = w.norms.changes()
        except ValueError as exc:
            book.select(standards)
            messagebox.showerror(tr("Normgrunnlag"), str(exc), parent=w)
            return
        out = patched(data, profile_patch)
        try:
            for k, var in vs.items():
                if var.get() == initial[k] or (k == "frequency" and system.code == "DC"):
                    continue
                raw = system.code if k == "system" else var.get().strip()
                if not raw:
                    out.pop(k, None)
                    continue
                if k == "ambient_temp":
                    from cable_catalog import ambient_value
                    out[k] = ambient_value(raw)
                elif k in ("voltage", "frequency", "time_limit", "endpoint_time_limit", "i2_factor", "drop_limit"):
                    val = float(raw.replace(",", "."))
                    if not math.isfinite(val) or val < 0 or (k != "drop_limit" and val == 0):
                        raise ValueError
                    out[k] = val
                else:
                    out[k] = raw
        except ValueError:
            caption, widget = widgets[k]
            messagebox.showerror(tr("Beregningsgrunnlag"),
                                 tr("Kontroller tallverdien i feltet {field}", field=caption.cget("text")), parent=w)
            widget.focus_set()
            return
        if out != data:
            if app.record() is False:
                return False
            app.project["settings"]["defaults"] = out
            app.update_all()
        w.destroy()

    ttk.Button(bar, text=tr("Bruk"), command=save).pack(side="right", padx=5)
    ttk.Button(bar, text=tr("Avbryt"), command=w.destroy).pack(side="right")
    form.bind_fields()
    standards.bind_fields()
    w.grab_set()


def create_project(app):
    from app_settings import ProjectDefaults
    from native_layout import ScrollableForm, place_dialog, ui_font

    dialog = tk.Toplevel(app.root)
    dialog.title(tr("Nytt prosjekt"))
    dialog.transient(app.root)
    line = ui_font(dialog).metrics("linespace")
    place_dialog(dialog, app.root, (max(690, line * 41), max(620, line * 33)), (510, 350))
    footer = ttk.Frame(dialog, padding=10)
    footer.pack(side="bottom", fill="x")
    form = ScrollableForm(dialog, horizontal=False)
    form.pack(fill="both", expand=True)
    row = ttk.Frame(form.content, padding=(10, 12, 10, 6))
    row.pack(fill="x")
    ttk.Label(row, text=tr("Prosjektnavn")).pack(side="left", padx=(0, 8))
    name = ttk.Entry(row, width=20)
    name.pack(side="left", fill="x", expand=True)
    name.insert(0, tr("Ny installasjon"))
    name.select_range(0, "end")
    dialog.defaults = ProjectDefaults(form.content, app.preferences)
    dialog.defaults.pack(fill="x")
    dialog.norms = dialog.defaults.norms
    error = ttk.Label(footer, foreground="#9b3426", wraplength=260)
    error.pack(side="left")

    def create():
        if not name.get().strip():
            error.configure(text=tr("Angi et prosjektnavn."))
            name.focus_set()
            return
        try:
            project = dialog.defaults.create(name.get().strip())
        except ValueError as exc:
            error.configure(text=str(exc))
            return
        dialog.destroy()
        app.switch(project)
        if project["nodes"]:
            app.editor_select(("node", project["nodes"][0]["id"]))
            app.note(tr("Dobbeltklikk på matingen for å kontrollere nettdata og registrere feilstrømmer."))

    ttk.Button(footer, text=tr("Opprett prosjekt"), command=create).pack(side="right")
    ttk.Button(footer, text=tr("Avbryt"), command=dialog.destroy).pack(side="right", padx=5)
    name.bind("<Return>", lambda _e: create())
    dialog.bind("<Escape>", lambda _e: dialog.destroy())
    form.bind_fields()
    dialog.grab_set()
    name.focus_set()


def activate_scenario(app, name, *, scenarios=None):
    """One undo step for a case change, with or without edits to its states."""
    if not app.inspector.flush():
        return False
    settings = app.project["settings"]
    saved = settings.get("scenarios", {})
    cases = saved if scenarios is None else scenarios
    if name and name not in cases:
        return False
    if name != settings.get("scenario", "") or cases != saved:
        if app.record() is False:
            return False
        settings.update(scenarios=cases, scenario=name)
    app.checking = True
    app.update_all()
    app.note(tr("Beregnet driftsscenario · {name}", name=name or tr("Grunnstilling")))
    return True


def _mode_status(project, node):
    """Use the stored state for filtering, independent of the displayed language."""
    if node["kind"] == "ups":
        code = operating_mode(project, node)
        return tr(MODES.get(code, "Velg driftsform")), code not in MODES
    code = state_of(project, node)
    labels = {"open": "Åpen / ute", "closed": "Lukket / inne"}
    return tr(labels.get(code, "Velg stilling")), code not in labels


def edit_scenarios(app):
    from native_layout import place_dialog, show_tree_labels, ui_font

    if not app.inspector.flush():
        return
    project = app.project
    cfg = project["settings"]
    cases = deepcopy(cfg.get("scenarios", {}))
    base = dict(project, settings={**cfg, "scenario": "", "scenarios": {}})
    fallback = tr("Grunnstilling")
    while fallback in cases:
        fallback = "— " + fallback
    nodes = {n["id"]: n for n in project["nodes"] if n["kind"] in SWITCHES or n["kind"] == "ups"}
    w = tk.Toplevel(app.root)
    w.title(tr("Driftsscenario og koblingstilstand"))
    w.transient(app.root)
    line = ui_font(w).metrics("linespace")
    place_dialog(w, app.root, (max(900, line * 50), max(600, line * 33)), (635, 410))
    page = ttk.Frame(w, padding=12)
    page.pack(fill="both", expand=True)
    page.columnconfigure(0, weight=1)
    page.rowconfigure(3, weight=1)
    tools = tk.Frame(page, bg="#172f3d", padx=12, pady=10)
    tools.grid(row=0, column=0, sticky="ew")
    tools.columnconfigure(1, weight=1)
    tk.Label(tools, text=tr("Driftsscenario"), font=("TkDefaultFont", 12, "bold"),
             background="#172f3d", foreground="white").grid(
        row=0, column=0, sticky="w", padx=(0, 14))
    selected = tk.StringVar(w, cfg.get("scenario") or fallback)
    w.choice = ttk.Combobox(tools, textvariable=selected, state="readonly", width=18)
    w.choice.grid(row=0, column=1, sticky="ew")
    summary = ttk.Frame(page)
    summary.grid(row=1, column=0, sticky="ew", pady=(9, 4))
    visible_count = ttk.Label(summary, foreground="#44616d")
    visible_count.pack(side="left", padx=(0, 16))
    override_count = ttk.Label(summary, foreground="#09687a", background="#e0f1f7", padding=(7, 4))
    override_count.pack(side="left")
    missing_count = ttk.Label(summary, padding=(7, 4))
    missing_count.pack(side="left", padx=8)
    filters = ttk.Frame(page, padding=(0, 6))
    filters.grid(row=2, column=0, sticky="ew")
    filters.columnconfigure(1, weight=1)
    ttk.Label(filters, text=tr("Søk etter apparat eller kurs")).grid(row=0, column=0, padx=(0, 8))
    query = tk.StringVar(w)
    ttk.Entry(filters, textvariable=query, width=16).grid(row=0, column=1, sticky="ew")
    w.filter = ttk.Combobox(filters, values=(tr("Alle apparater"), tr("Egne stillinger"), tr("Mangler stilling")),
                            width=23, state="readonly")
    w.filter.current(0)
    w.filter.grid(row=0, column=2, sticky="e", padx=(10, 0))
    table = ttk.Frame(page)
    table.grid(row=3, column=0, sticky="nsew")
    table.columnconfigure(0, weight=1)
    table.rowconfigure(0, weight=1)
    tree = w.tree = ttk.Treeview(table, columns=("role", "base", "state"), height=10, selectmode="extended")
    for key, label, width in (("#0", "Apparat", 185), ("role", "Type", 136),
                              ("base", "Grunnstilling", 145), ("state", "Valgt scenario", 158)):
        tree.heading(key, text=tr(label), anchor="w")
        tree.column(key, width=max(width, line * 9), minwidth=max(110, line * 7), anchor="w")
    tree.tag_configure("missing", foreground="#a32c23", background="#fff0ec")
    tree.tag_configure("override", foreground="#114d67", background="#e0f1f7")
    tree.tag_configure("alternate", background="#f4f7f9")
    tree.grid(row=0, column=0, sticky="nsew")
    ys = ttk.Scrollbar(table, command=tree.yview)
    ys.grid(row=0, column=1, sticky="ns")
    xs = ttk.Scrollbar(table, orient="horizontal", command=tree.xview)
    xs.grid(row=1, column=0, sticky="ew")
    def scroll_width(start, end):
        xs.set(start, end)
        if float(start) <= 0 and float(end) >= 1:
            xs.grid_remove()
        else:
            xs.grid()

    tree.configure(xscrollcommand=scroll_width, yscrollcommand=ys.set)
    show_tree_labels(tree, app.help_bubbles.get)
    bar = ttk.Frame(page, padding=(0, 8))
    bar.grid(row=4, column=0, sticky="ew")
    first, second, reset = ttk.Button(bar), ttk.Button(bar), ttk.Button(bar)
    for button in (first, second, reset):
        button.pack(side="left", padx=(0, 5))
    footer = ttk.Frame(page)
    footer.grid(row=5, column=0, sticky="ew")
    status = ttk.Label(footer, foreground="#44616d", wraplength=310)
    status.pack(side="left")

    def new():
        name = simpledialog.askstring(tr("Nytt driftsscenario"), tr("Navn på driftsscenario"), parent=w)
        if not name or not name.strip():
            return
        name = name.strip()
        if name.casefold() in {s.casefold() for s in (fallback, *cases)}:
            messagebox.showinfo(tr("Driftsscenario"), tr("Velg et unikt navn."), parent=w)
            return
        cases[name] = deepcopy(cases.get(selected.get(), {}))
        selected.set(name)
        draw()

    def remove():
        name = selected.get()
        if name in cases and messagebox.askyesno(tr("Slett scenario"), tr("Fjerne «{name}»?", name=name), parent=w):
            del cases[name]
            selected.set(fallback)
            draw()

    ttk.Button(tools, text=tr("Nytt…"), command=new).grid(row=0, column=2, padx=(8, 4))
    delete = ttk.Button(tools, text=tr("Slett"), command=remove)
    delete.grid(row=0, column=3)

    def draw(*_):
        w.choice.configure(values=[fallback, *cases])
        active = selected.get() if selected.get() != fallback else ""
        delete.configure(state="normal" if active else "disabled")
        previous = tree.selection()
        tree.delete(*tree.get_children())
        preview = dict(project, settings={**cfg, "scenarios": cases, "scenario": active})
        overrides = cases.get(active, {})
        shown = changed = missing = 0
        category = w.filter.current()
        terms = query.get().casefold().split()
        for uid, node in nodes.items():
            data = node["data"]
            title = data.get("tag") or node["name"]
            device = data.get("device_class")
            if node["kind"] == "source":
                kind = tr(source_caption(data))
            elif device:
                kind = tr(device) if device in DRAW_TOOLS.values() else device
            else:
                kind = tr(NAMES[node["kind"]])
            mode, needs_state = _mode_status(preview, node)
            missing += needs_state
            changed += uid in overrides
            if (category == 1 and uid not in overrides) or (category == 2 and not needs_state):
                continue
            searchable = " ".join(map(str, (title, node["name"], data.get("course_no", ""), kind))).casefold()
            if not all(term in searchable for term in terms):
                continue
            tag = ("missing" if needs_state else "override" if uid in overrides
                   else "alternate" if shown % 2 else "")
            tree.insert("", "end", iid=uid, text=title, values=(kind, _mode_status(base, node)[0], mode),
                        tags=(tag,) if tag else ())
            shown += 1
        remaining = [uid for uid in previous if tree.exists(uid)]
        if remaining:
            tree.selection_set(remaining)
            tree.see(remaining[0])
        visible_count.configure(text=tr("Viser {shown} av {total}", shown=shown, total=len(nodes)))
        override_count.configure(text=tr("1 egen stilling") if changed == 1 else tr("{count} egne stillinger", count=changed))
        if missing:
            missing_count.configure(text=tr("{count} mangler stilling", count=missing),
                                    foreground="#a32c23", background="#fff0ec")
        else:
            missing_count.configure(text="")
        actions()

    def setstate(state):
        ids = tree.selection()
        if not ids:
            return
        if selected.get() == fallback:
            new()
            if selected.get() == fallback:
                return
        values = cases[selected.get()]
        for uid in ids:
            if state is None:
                values.pop(uid, None)
            elif (nodes[uid]["kind"] == "ups") == (state in MODES):
                values[uid] = state
        draw()

    def actions(*_):
        ids = tree.selection()
        types = {nodes[uid]["kind"] == "ups" for uid in ids}
        ups = types == {True}
        for button, text, state in (
            (first, "Normaldrift" if ups else "Åpne / koble ut", "ups_normal" if ups else "open"),
            (second, "Via bypass" if ups else "Lukk / koble inn", "ups_bypass" if ups else "closed"),
        ):
            button.configure(text=tr(text), command=lambda s=state: setstate(s),
                             state="normal" if len(types) == 1 else "disabled")
        overrides = cases.get(selected.get(), {})
        reset.configure(text=tr("Følg grunnstilling"), command=lambda: setstate(None),
                        state="normal" if any(uid in overrides for uid in ids) else "disabled")
        if not nodes:
            text = tr("Legg til en mating, bryter eller UPS i tegningen.")
        elif len(types) > 1:
            text = tr("Velg brytere og UPS hver for seg.")
        elif ids:
            text = tr("{count} valgt", count=len(ids))
        else:
            text = tr("Velg ett eller flere apparater for å endre stilling.")
        status.configure(text=text)

    def save():
        active = "" if selected.get() == fallback else selected.get()
        if activate_scenario(app, active, scenarios=cases):
            w.destroy()

    ttk.Button(footer, text=tr("Bruk scenario"), command=save).pack(side="right")
    ttk.Button(footer, text=tr("Avbryt"), command=w.destroy).pack(side="right", padx=6)
    tree.bind("<<TreeviewSelect>>", actions)
    query.trace_add("write", draw)
    w.choice.bind("<<ComboboxSelected>>", draw)
    w.filter.bind("<<ComboboxSelected>>", draw)
    w.bind("<Escape>", lambda _e: w.destroy())
    draw()
    w.grab_set()
    return w
