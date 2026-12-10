"""Design basis and operating-state editors."""

from copy import deepcopy
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
from engineering import SWITCHES, state_of
from equipment_types import NAMES
from ups_operation import MODES, operating_mode
from field_guidance import fill_iec_overload, guided_input
from standard_profile_ui import ProfileEditor, patched


def edit_basis(app):
    if not app.inspector.flush():
        return
    data = app.project["settings"].get("defaults", {})
    w = tk.Toplevel(app.root)
    w.title("Prosjektets beregningsgrunnlag")
    w.transient(app.root)
    from native_layout import ScrollableForm, place_dialog
    place_dialog(w, app.root, (710, 665))
    bar = ttk.Frame(w, padding=(10, 6))
    bar.pack(side="bottom", fill="x")
    book = ttk.Notebook(w)
    book.pack(fill="both", expand=True, padx=8, pady=(8, 0))
    standards = ScrollableForm(book, horizontal=False)
    book.add(standards, text="Normgrunnlag")
    w.norms = ProfileEditor(standards.content, app.project)
    w.norms.pack(fill="x")
    form = ScrollableForm(book)
    book.add(form, text="Elektriske data og egne krav")
    f = form.content
    f.configure(padding=16)
    network = ttk.LabelFrame(f, text="Nettdata", padding=10)
    network.pack(fill="x")
    criteria = ttk.LabelFrame(f, text="Dimensjoneringskriterier", padding=10)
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
            initial[k] = systems.get(val, "") if k == "system" else "; ".join(val) if isinstance(val, list) else str(val)
            vs[k] = tk.StringVar(f, value=initial[k])
            caption = ttk.Label(group, text=label)
            caption.grid(row=row, column=0, sticky="w", pady=3, padx=(0, 12))
            if k == "system":
                widget = ttk.Combobox(group, name=k, values=tuple(systems.values()), state="readonly", textvariable=vs[k])
            else:
                widget = guided_input(group, vs[k], k, name=k, label=label, project=app.project, data=data,
                                      numeric=k in ("voltage", "frequency", "time_limit", "endpoint_time_limit", "i2_factor", "drop_limit", "ambient_temp"),
                                      width=35)
            widget.grid(row=row, column=1, sticky="ew")
            widgets[k] = (caption, widget)

    def show_system_fields(*_):
        for widget in widgets["frequency"]:
            if vs["system"].get() == systems["DC"]:
                widget.grid_remove()
            else:
                widget.grid()

    vs["system"].trace_add("write", show_system_fields)
    show_system_fields()
    choices = ttk.Frame(criteria)
    choices.grid(row=len(criteria_fields), column=0, columnspan=2, sticky="w", pady=4)

    ttk.Button(choices, text="Bruk 1,45 × Iz (IEC)", command=lambda: fill_iec_overload(vs)).pack(side="left")

    def reset_overload():
        for key in ("i2_factor", "i2_rule_ref"):
            vs[key].set("")

    ttk.Button(choices, text="Følg profilens I₂-krav", command=reset_overload).pack(side="left", padx=5)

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
            messagebox.showerror("Normgrunnlag", str(exc), parent=w)
            return
        out = patched(data, profile_patch)
        try:
            for k, var in vs.items():
                if var.get() == initial[k] or (k == "frequency" and vs["system"].get() == systems["DC"]):
                    continue
                raw = var.get().strip()
                if k == "system":
                    raw = next(key for key, title in systems.items() if title == raw)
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
            messagebox.showerror(
                "Beregningsgrunnlag", "Kontroller tallverdien i feltet " + dict(fields)[k], parent=w
            )
            return
        if out != data:
            if app.record() is False:
                return False
            app.project["settings"]["defaults"] = out
            app.update_all()
        w.destroy()

    ttk.Button(bar, text="Bruk", command=save).pack(side="right", padx=5)
    ttk.Button(bar, text="Avbryt", command=w.destroy).pack(side="right")
    form.bind_fields()
    standards.bind_fields()
    w.grab_set()


def create_project(app):
    from native_layout import ScrollableForm, place_dialog
    from project import new_project

    project = new_project()
    dialog = tk.Toplevel(app.root)
    dialog.title("Nytt prosjekt")
    dialog.transient(app.root)
    place_dialog(dialog, app.root, (660, 475), (465, 325))
    footer = ttk.Frame(dialog, padding=8)
    footer.pack(side="bottom", fill="x")
    form = ScrollableForm(dialog, horizontal=False)
    form.pack(fill="both", expand=True)
    row = ttk.Frame(form.content, padding=(10, 10, 10, 3))
    row.pack(fill="x")
    ttk.Label(row, text="Prosjektnavn").pack(side="left", padx=(0, 8))
    name = ttk.Entry(row, width=20)
    name.pack(side="left", fill="x", expand=True)
    name.insert(0, "Ny installasjon")
    name.select_range(0, "end")
    start_row = ttk.Frame(form.content, padding=(10, 4))
    start_row.pack(fill="x")
    ttk.Label(start_row, text="Start tegningen med").pack(side="left", padx=(0, 8))
    layouts = {
        "Tom tegning": "",
        "Foranliggende nett og første lavspenningsfordeling": "network",
        "Generator og første lavspenningsfordeling": "generator",
        "Nett, transformator og første lavspenningsfordeling": "transformer",
        "DC-kilde og første fordeling": "dc",
    }
    layout = ttk.Combobox(start_row, state="readonly", values=tuple(layouts), width=24)
    layout.pack(side="left", fill="x", expand=True)
    layout.current(0)
    dialog.norms = ProfileEditor(form.content, project)
    dialog.norms.pack(fill="x")
    error = ttk.Label(footer, foreground="#9b3426")
    error.pack(side="left")

    def create():
        if not name.get().strip():
            error.configure(text="Angi et prosjektnavn.")
            name.focus_set()
            return
        try:
            delta = dialog.norms.changes()
        except ValueError as exc:
            error.configure(text=str(exc))
            return
        project["name"] = name.get().strip()
        if delta:
            settings = project["settings"]
            settings["defaults"] = patched(settings.get("defaults", {}), delta)
        source_type = layouts[layout.get()]
        if source_type:
            from project import start_supply

            start_supply(project, source_type)
        dialog.destroy()
        app.switch(project)
        if source_type:
            app.editor_select(("node", project["nodes"][0]["id"]))
            app.note("Dobbeltklikk på matingen for å velge fordelingssystem og legge inn kjente nettdata.")

    ttk.Button(footer, text="Avbryt", command=dialog.destroy).pack(side="right")
    ttk.Button(footer, text="Opprett prosjekt", command=create).pack(side="right", padx=5)
    name.bind("<Return>", lambda _e: create())
    dialog.bind("<Escape>", lambda _e: dialog.destroy())
    form.bind_fields()
    dialog.grab_set()
    name.focus_set()


def edit_scenarios(app):
    if not app.inspector.flush():
        return
    project = app.project
    cfg = project["settings"]
    saved = deepcopy(cfg.get("scenarios", {}))
    cases = deepcopy(saved)
    fallback = "Grunnstilling"
    selected = tk.StringVar(value=cfg.get("scenario") or fallback)
    w = tk.Toplevel(app.root)
    w.title("Driftsscenario og koblingstilstand")
    w.transient(app.root)
    f = ttk.Frame(w, padding=14)
    f.pack(fill="both", expand=True)
    ttk.Label(f, text="Driftsscenario", font=("Segoe UI", 14, "bold")).pack(anchor="w")
    tools = ttk.Frame(f)
    tools.pack(fill="x", pady=8)
    cb = ttk.Combobox(tools, textvariable=selected, values=[fallback, *cases], state="readonly")
    cb.pack(side="left")

    def new():
        name = simpledialog.askstring("Nytt driftsscenario", "Navn på driftsscenario", parent=w)
        if not name or not name.strip():
            return
        name = name.strip()
        if name == fallback or name in cases:
            messagebox.showinfo("Driftsscenario", "Velg et unikt navn.", parent=w)
            return
        cases[name] = deepcopy(cases.get(selected.get(), {}))
        selected.set(name)
        draw()

    def remove():
        name = selected.get()
        if name in cases and messagebox.askyesno("Slett scenario", f"Fjerne «{name}»?", parent=w):
            del cases[name]
            selected.set(fallback)
            draw()

    ttk.Button(tools, text="Nytt…", command=new).pack(side="left", padx=4)
    ttk.Button(tools, text="Slett", command=remove).pack(side="left")
    tree = ttk.Treeview(f, columns=("role", "state"), height=11, selectmode="browse")
    tree.pack(fill="both", expand=True)
    for key, l in (("#0", "Apparat"), ("role", "Type"), ("state", "Stilling")):
        tree.heading(key, text=l)
        tree.column(key, width=150)
    selectable = [n for n in project["nodes"] if n["kind"] in SWITCHES or n["kind"] == "ups"]

    def draw(*_):
        cb.configure(values=[fallback, *cases])
        tree.delete(*tree.get_children())
        preview = dict(
            project,
            settings={
                **cfg,
                "scenarios": cases,
                "scenario": selected.get() if selected.get() != fallback else "",
            },
        )
        for n in selectable:
            tree.insert(
                "",
                "end",
                iid=n["id"],
                text=n["data"].get("tag") or n["name"],
                values=(
                    NAMES[n["kind"]],
                    MODES.get(operating_mode(preview, n), "Ikke valgt") if n["kind"] == "ups" else
                    {"open": "Åpen / ute", "closed": "Lukket / inne"}.get(
                        state_of(preview, n), "Uavklart"
                    ),
                ),
            )

    def setstate(s):
        sel = tree.selection()
        if not sel:
            return
        if selected.get() == fallback:
            new()
            if selected.get() == fallback:
                return
        ups = app.item(("node", sel[0]))["kind"] == "ups"
        if ups and s not in MODES or not ups and s in MODES:
            return
        cases[selected.get()][sel[0]] = s
        draw()
        tree.selection_set(sel)

    cb.bind("<<ComboboxSelected>>", draw)
    draw()
    bar = ttk.Frame(f)
    bar.pack(fill="x", pady=7)
    first, second = ttk.Button(bar), ttk.Button(bar)
    first.pack(side="left")
    second.pack(side="left")

    def actions(*_):
        sel = tree.selection()
        ups = bool(sel and app.item(("node", sel[0]))["kind"] == "ups")
        for button, text, state in (
            (first, "Normaldrift" if ups else "Åpne / koble ut", "ups_normal" if ups else "open"),
            (second, "Via bypass" if ups else "Lukk / koble inn", "ups_bypass" if ups else "closed"),
        ):
            button.configure(text=text, command=lambda s=state: setstate(s),
                             state="normal" if sel else "disabled")
    tree.bind("<<TreeviewSelect>>", actions)
    actions()

    def save():
        if app.record() is False:
            return False
        cfg.update(scenarios=cases, scenario="" if selected.get() == fallback else selected.get())
        app.checking = True
        app.update_all()
        w.destroy()
        app.note("Beregnet driftsscenario: " + selected.get())

    ttk.Button(bar, text="Bruk scenario", command=save).pack(side="right")
    ttk.Button(bar, text="Avbryt", command=w.destroy).pack(side="right")
    w.grab_set()
