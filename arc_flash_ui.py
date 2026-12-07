"""Optional arc-flash study on the project's single-line diagram."""

import math
import re
import webbrowser
import tkinter as tk
from tkinter import messagebox, ttk

from arc_flash import PROTECTORS
from drawing import Drawing, MIN_ZOOM
from native_layout import ScrollableForm, place_dialog, wrap_at_width

INK = "#183343"
MUTED = "#506471"
PAPER = "#f0f4f5"
WHITE = "#ffffff"
PPE_COLORS = {
    "PPE 0": ("#174e58", "#d9edef"),
    "PPE 1": ("#255e3a", "#dbefdf"),
    "PPE 2": ("#674800", "#fff0b9"),
    "PPE 3": ("#78360f", "#ffdfbf"),
    "PPE 4": ("#842a34", "#f9d4d6"),
    "Over PPE 4": ("#ffffff", "#712435"),
}
STUDY_KINDS = {"board"} | PROTECTORS
NEUTRAL = ("#465b66", "#e4e9eb")
STATUS = {"pass": "Innenfor", "fail": "Over grensen", "pending": "Uavklart", "calculated": "Uten grense",
          "offline": "Frakoblet", "disabled": "Av", "off": "Av"}
CASES = {"min_full": "Min · normal", "min_reduced": "Min · redusert",
         "max_full": "Maks · normal", "max_reduced": "Maks · redusert",
         "extra_full": "Ekstra · normal", "extra_reduced": "Ekstra · redusert"}
SIDES = {"bus": "Samleskinne", "line": "Tilførselsside", "load": "Lastside"}
ELECTRODES = {
    "VCB": "VCB · vertikal i kapsling", "VCBB": "VCBB · vertikal mot barriere",
    "HCB": "HCB · horisontal i kapsling", "VOA": "VOA · vertikal i friluft",
    "HOA": "HOA · horisontal i friluft",
}


def number_text(value, digits=2):
    if value is None:
        return "—"
    value_text = f"{value:,.{digits}f}"
    if digits:
        value_text = value_text.rstrip("0").rstrip(".")
    return value_text.replace(",", " ").replace(".", ",")


def energy_text(value, limit=None):
    if value is None:
        return "—"
    for threshold in (1.2, 4, 8, 25, 40, limit):
        if threshold is not None and value != threshold and round(value, 2) == threshold:
            return ("> " if value > threshold else "< ") + number_text(threshold)
    return number_text(value)


def site_energy(site, limit):
    if site.get("energy_cal_cm2") is not None:
        return energy_text(site["energy_cal_cm2"], limit)
    known = site.get("known_energy_cal_cm2")
    return energy_text(known, limit) + " (del)" if known is not None else "—"


def positive(text, label):
    if not text.strip():
        return None
    try:
        value = float(text.strip().replace(",", "."))
    except ValueError:
        value = None
    if value is None or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{label} må være et positivt, endelig tall.")
    return value


def options(project):
    data = project.get("settings", {}).get("arc_flash", {})
    return data if isinstance(data, dict) else {}


def enabled(project):
    return options(project).get("enabled") is True


def scope_name(study):
    return study.get("scenario") or "Grunnstilling"


def study_point(project, uid):
    return next((n for n in project["nodes"] if n["id"] == uid), None)


class ArcDrawing(Drawing):
    """Use the editor's routes, equipment symbols, transforms and caption collision handling."""

    def __init__(self, master, on_select):
        super().__init__(master, on_select, None, None, None, lambda _message: None)
        self.sites = {}
        self.limit = None

    def fit(self):
        super().fit()
        if self._pending_fit or not self.project["nodes"]:
            return
        # Captions include full equipment names and study results, with variable
        # font widths. Fit their painted bounds, including labels on the right.
        for _ in range(3):
            if self._queued is not None:
                self.after_cancel(self._queued)
            self._paint()
            bounds = self.bbox(*self._objects) if self._objects else None
            if not bounds:
                return
            x1, y1, x2, y2 = bounds
            width, height = self.winfo_width(), self.winfo_height()
            if x1 >= 12 and y1 >= 12 and x2 <= width - 12 and y2 <= height - 12:
                return
            factor = max(MIN_ZOOM / self.zoom, min(1, (width - 32) / max(x2 - x1, 1),
                                                 (height - 32) / max(y2 - y1, 1)))
            ox, oy = self.offset
            self.zoom *= factor
            self.offset = (width / 2 + (ox - (x1 + x2) / 2) * factor,
                           height / 2 + (oy - (y1 + y2) / 2) * factor)
        self._schedule()

    def _press(self, event):
        self.focus_set()
        hit = self._hit(event.x, event.y)
        if hit and hit[0] in ("node", "port"):
            self.on_select(("node", hit[1]))
            self._gesture = None
        else:
            self._start_pan(event)
        return "break"

    def _release(self, event):
        self._finish_pan(event)
        return "break"

    def _double_click(self, event):
        return self._press(event)

    def _node_caption(self, node, name, label, x, y):
        uid = node["id"]
        site = self.sites.get(uid)
        if not site:
            return super()._node_caption(node, name, label, x, y)
        obj = ("node", uid)
        self._objects[self._text(x, y - 9, name, 12.4, INK, True, anchor="w")] = obj
        status = "Innenfor ved prøvde strømmer" if site["status"] == "pass" else STATUS.get(site["status"], "Uavklart")
        energy = site.get("energy_cal_cm2")
        ppe = site.get("ppe")
        if energy is None and site.get("known_energy_cal_cm2") is not None:
            caption = f"{energy_text(site['known_energy_cal_cm2'], self.limit)} cal/cm² · Delresultat"
        elif energy is None:
            caption = status
        else:
            caption = f"{energy_text(energy, self.limit)} cal/cm²" + (f"  ·  {ppe}" if ppe else "")
        foreground, background = PPE_COLORS.get(ppe, NEUTRAL)
        text = self._text(x + 3, y + 6, caption, 11.6, foreground, True, anchor="w")
        left, top, right, bottom = self.bbox(text)
        bg = self.create_rectangle(left - 3, top - 1, right + 3, bottom + 1, fill=background,
                                   width=0, tags=(self._caption_tag,))
        self.tag_lower(bg, text)
        self.addtag_withtag("arc-badge", text)
        self._objects[bg] = self._objects[text] = obj
        point = SIDES.get(site.get("side"), label)
        lower = f"{point}  ·  {status}" if energy is not None or site.get("known_energy_cal_cm2") is not None else point
        self._objects[self._text(x, y + 21, lower, 10.6, "#942f32" if site["status"] == "fail" else MUTED,
                                 anchor="w")] = obj
        self._earth_labels(node["data"].get("earth_roles"), x, y + 37, obj)


def open_study(app):
    if not app.inspector.flush():
        return
    if not enabled(app.project):
        return configure_project(app, activate=True)
    if app.arc_window is None:
        app.arc_window = ArcWindow(app)
    app.arc_window.window.deiconify()
    app.arc_window.window.lift()
    return app.arc_window


def refresh_module(app):
    active = enabled(app.project)
    if active and not app.arc_button.winfo_manager():
        app.arc_button.pack(side="left", padx=2)
    elif not active:
        app.arc_button.pack_forget()
    if app.arc_window is not None:
        if active:
            app.arc_window.refresh()
        else:
            app.arc_window.close()


def configure_project(app, *, activate=False):
    if not app.inspector.flush():
        return
    project = app.project
    parent = app.arc_window.window if app.arc_window else app.root
    dialog = tk.Toplevel(parent)
    dialog.title("Prosjektvalg for lysbuestudien")
    dialog.transient(parent)
    frame = ttk.Frame(dialog, padding=18)
    frame.pack(fill="both", expand=True)
    active = tk.BooleanVar(dialog, enabled(project) or (activate and not app.is_reader()))
    limit = tk.StringVar(dialog, value=str(options(project).get("limit_cal_cm2") or "").replace(".", ","))
    check = ttk.Checkbutton(frame, text="Aktiver lysbuestudie for dette prosjektet", variable=active)
    check.pack(anchor="w")
    ttk.Label(frame, text="Maksimal hendelsesenergi ved arbeidsavstand (cal/cm²)").pack(anchor="w", pady=(13, 2))
    entry = ttk.Entry(frame, textvariable=limit, width=18)
    entry.pack(anchor="w")
    ttk.Label(frame, text="Angi f.eks. 8. Et tomt felt gir en studie uten prosjektgrense.",
              foreground=MUTED).pack(anchor="w", pady=(3, 12))

    def apply():
        try:
            maximum = positive(limit.get(), "Prosjektgrensen")
        except ValueError as error:
            messagebox.showerror("Prosjektgrense", str(error), parent=dialog)
            return
        if app.is_reader() or project is not app.project:
            dialog.destroy()
            return
        cfg = dict(options(project), enabled=active.get())
        if maximum is None:
            cfg.pop("limit_cal_cm2", None)
        else:
            cfg["limit_cal_cm2"] = maximum
        if cfg != options(project):
            if app.record() is False:
                return
            project["settings"]["arc_flash"] = cfg
        dialog.destroy()
        app.update_all()
        if activate and cfg["enabled"]:
            open_study(app)

    bar = ttk.Frame(frame)
    bar.pack(fill="x")
    ttk.Button(bar, text="Lukk" if app.is_reader() else "Avbryt", command=dialog.destroy).pack(side="right")
    if app.is_reader():
        check.state(["disabled"])
        entry.state(["readonly"])
    else:
        ttk.Button(bar, text="Bruk", command=apply).pack(side="right", padx=4)
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    dialog.grab_set()
    return dialog


def make_table(parent, columns, height):
    frame = ttk.Frame(parent)
    table = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=height, selectmode="browse")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    table.grid(row=0, column=0, sticky="nsew")
    for key, name, width in columns:
        table.heading(key, text=name, anchor="w")
        table.column(key, width=width, minwidth=min(width, 43), anchor="w")
    vbar = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
    vbar.grid(row=0, column=1, sticky="ns")
    hbar = ttk.Scrollbar(frame, orient="horizontal", command=table.xview)
    hbar.grid(row=1, column=0, sticky="ew")
    table.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)
    return frame, table


def wrapping_text(parent, **options):
    # Listen on the label itself: switching study points replaces these widgets.
    label = ttk.Label(parent, wraplength=285, justify="left", **options)
    label.bind("<Configure>", lambda event: label.configure(wraplength=max(80, event.width - 4)))
    label.pack(fill="x", pady=(2, 5))
    return label


class ArcWindow:
    def __init__(self, app):
        self.app = app
        window = self.window = tk.Toplevel(app.root)
        window.title("Lysbuestudie · Voltverk")
        window.transient(app.root)
        window.protocol("WM_DELETE_WINDOW", self.close)
        place_dialog(window, app.root, (1280, 810), (790, 520))
        selected = app.selection
        self.uid = selected[1] if selected and selected[0] == "node" else None
        self.project = app.project
        self.all_result = None
        head = tk.Frame(window, background=INK, padx=15, pady=9)
        head.pack(fill="x")
        tk.Label(head, text="Lysbuestudie", font=("TkDefaultFont", 16, "bold"), fg=WHITE, bg=INK).pack(side="left")
        self.scenario_label = tk.Label(head, foreground="#d2e6ea", background=INK)
        self.scenario_label.pack(side="left", padx=16)
        ttk.Button(head, text="Tilbake til tegning", command=self.close).pack(side="right")
        bar = ttk.Frame(window, padding=(10, 7))
        bar.pack(fill="x")
        self.summary = ttk.Label(bar, font=("TkDefaultFont", 10, "bold"))
        self.summary.pack(side="left")
        ttk.Button(bar, text="Prosjektvalg…", command=lambda: configure_project(app)).pack(side="right")
        self.scenario_button = ttk.Button(bar, text="Driftsscenario…", command=app.scenarios)
        self.scenario_button.pack(side="right", padx=4)
        body = tk.PanedWindow(window, orient="horizontal", sashwidth=5, bd=0, bg="#d4dfe3", opaqueresize=False)
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        body.add(left, minsize=350, stretch="always")
        top = tk.Frame(left, bg=PAPER, padx=9, pady=5)
        top.pack(fill="x")
        tk.Label(top, text="Enlinjeskjema", bg=PAPER, fg=INK, font=("TkDefaultFont", 10, "bold")).pack(side="left")
        for text, command in (("Tilpass", lambda: self.drawing.fit()), ("+", lambda: self.drawing.zoom_by(1.2)),
                              ("−", lambda: self.drawing.zoom_by(1 / 1.2))):
            ttk.Button(top, text=text, width=6 if text == "Tilpass" else 3, command=command).pack(side="right")
        self.drawing = ArcDrawing(left, lambda item: self.select_point(item[1]))
        self.drawing.pack(fill="both", expand=True)
        legend = tk.Frame(left, bg=PAPER, padx=8, pady=5)
        legend.pack(fill="x")
        items = [tk.Label(legend, text="NFEA · cal/cm²", fg=MUTED, bg=PAPER)]
        bounds = ("PPE 0 ≤ 1,2", "PPE 1 ≤ 4", "PPE 2 ≤ 8", "PPE 3 ≤ 25", "PPE 4 ≤ 40", "Over 40")
        for ppe, caption in zip(PPE_COLORS, bounds):
            ink, fill = PPE_COLORS[ppe]
            items.append(tk.Label(legend, text=caption, fg=ink, bg=fill, padx=4))
        items.append(tk.Label(legend, text="Uavklart", fg=NEUTRAL[0], bg=NEUTRAL[1], padx=4))

        def arrange_legend(event):
            width = max(200, event.width - 16)
            row = col = used = 0
            for item in items:
                need = item.winfo_reqwidth() + 2
                if used and used + need > width:
                    row, col, used = row + 1, 0, 0
                item.grid(row=row, column=col, padx=1, pady=1, sticky="w")
                col += 1
                used += need
        legend.bind("<Configure>", arrange_legend)
        site_frame, self.site_table = make_table(left, [
            ("name", "Arbeidssted", 115), ("side", "Feilsted", 85), ("energy", "cal/cm²", 65),
            ("ppe", "NFEA", 55), ("status", "Prosjektgrense", 85)], 4)
        site_frame.pack(fill="x")
        self.site_table.bind("<<TreeviewSelect>>", self.choose_table_point)

        self.book = ttk.Notebook(body)
        body.add(self.book, minsize=325, width=515, stretch="never")
        point = ScrollableForm(self.book, horizontal=False)
        self.book.add(point, text="Valgt arbeidssted")
        self.details = ttk.Frame(point.content, padding=12)
        self.details.pack(fill="both", expand=True)
        self.overview = ttk.Frame(self.book, padding=10)
        self.book.add(self.overview, text="Alle driftsbilder")
        ttk.Label(self.overview, text="Prosjektkontroll", font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        self.all_button = ttk.Button(self.overview, text="Kontroller alle driftsbilder", command=self.run_all)
        self.all_button.pack(anchor="w", pady=7)
        self.all_summary = ttk.Label(self.overview, text="", justify="left")
        self.all_summary.pack(fill="x", pady=(0, 7))
        wrap_at_width(self.all_summary, self.overview, allowance=20)
        all_frame, self.all_table = make_table(self.overview, [
            ("case", "Driftsbilde", 95), ("site", "Arbeidssted", 100), ("energy", "cal/cm²", 55),
            ("status", "Grense", 80)], 7)
        all_frame.pack(fill="both", expand=True)
        window.bind("<F5>", lambda _event: self.refresh())
        self.refresh()
        self.drawing.fit()

    def close(self):
        self.app.arc_window = None
        self.window.destroy()

    def refresh(self):
        from arc_flash import study

        if self.project is not self.app.project:
            self.project = self.app.project
            self.uid = None
        result = self.result = study(self.project, self.app.results if self.app.checking else None)
        self.sites = {site["id"]: site for site in result["sites"]}
        if not self.uid or not study_point(self.project, self.uid):
            self.uid = next(iter(self.sites), None)
        elif self.uid not in self.sites and study_point(self.project, self.uid)["kind"] not in PROTECTORS:
            self.uid = next(iter(self.sites), None)
        limit = result.get("limit_cal_cm2")
        self.scenario_label.configure(text=scope_name(result))
        self.scenario_button.state(["disabled"] if self.app.is_reader() else ["!disabled"])
        state_text = STATUS.get(result["status"], "Uavklart")
        if result["status"] == "pass":
            state_text += " ved undersøkte strømmer"
        if limit is not None:
            summary = f"Prosjektgrense {number_text(limit)} cal/cm²  ·  {state_text}"
        elif options(self.project).get("limit_cal_cm2") not in (None, ""):
            summary = "Ugyldig prosjektgrense · Uavklart"
        else:
            summary = "Ingen prosjektgrense angitt"
        self.summary.configure(text=summary)
        self.drawing.sites = self.sites
        self.drawing.limit = limit
        self.drawing.set_model(self.project, ("node", self.uid) if self.uid else None)
        self.site_table.delete(*self.site_table.get_children())
        for uid, site in self.sites.items():
            self.site_table.insert("", "end", iid=uid, values=(site["name"], SIDES.get(site.get("side"), "—"),
                site_energy(site, limit), site.get("ppe") or "—",
                STATUS.get(site["status"], "Uavklart")))
        self.select_point(self.uid)
        self.all_result = None
        self.all_table.delete(*self.all_table.get_children())
        self.all_summary.configure(text="Kontrollen omfatter grunnstilling og lagrede driftsbilder.")

    def choose_table_point(self, _event):
        ids = self.site_table.selection()
        if ids and ids[0] != self.uid:
            self.select_point(ids[0], reveal=True)

    def select_point(self, uid, *, reveal=False):
        self.uid = uid
        self.drawing.set_selected([("node", uid)] if uid else [])
        if uid in self.sites:
            self.site_table.selection_set(uid)
            self.site_table.see(uid)
        elif self.site_table.selection():
            self.site_table.selection_remove(*self.site_table.selection())
        if reveal:
            self.drawing.reveal(("node", uid))
        self.show_details()

    def run_all(self):
        from arc_flash import all_scenarios

        self.all_result = result = all_scenarios(self.project)
        worst = None
        pending = 0
        self.all_table.delete(*self.all_table.get_children())
        for scenario in result["scenarios"]:
            for site in scenario["sites"]:
                energy = site.get("known_energy_cal_cm2")
                pending += site["status"] != "offline" and not site.get("complete")
                if energy is not None and (worst is None or energy > worst[0]):
                    worst = (energy, site["name"], scope_name(scenario))
                self.all_table.insert("", "end", values=(scope_name(scenario), site["name"],
                    site_energy(site, scenario.get("limit_cal_cm2")), STATUS.get(site["status"], "Uavklart")))
        state = STATUS.get(result["status"], "Uavklart")
        if result["status"] == "pass":
            state += " ved prøvde strømmer"
        lines = [f"{state} · {pending} uavklarte kombinasjoner av arbeidssted og driftsbilde."]
        if worst:
            prefix = "Høyeste kjente delresultat" if pending else "Høyeste energi ved undersøkte strømmer"
            lines.append(f"{prefix} {energy_text(worst[0])} cal/cm² ved {worst[1]} i {worst[2]}.")
        self.all_summary.configure(text="\n".join(lines))

    def show_details(self):
        self.case_table = None
        for widget in self.details.winfo_children():
            widget.destroy()
        node = study_point(self.project, self.uid)
        target = self.details
        if not node:
            ttk.Label(target, text="Velg et arbeidssted i tegningen eller listen.", wraplength=300).pack(anchor="w")
            return
        self.book.select(0)
        ttk.Label(target, text=node.get("name") or node["id"], font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        site = self.sites.get(self.uid)
        if node["kind"] in STUDY_KINDS:
            edit = ttk.Button(target, text="Studiegrunnlag…", command=self.edit_site)
            edit.pack(anchor="w", pady=(5, 9))
        if not site:
            explanation = ("Velg en side av vernet i studiegrunnlaget for å legge til arbeidsstedet."
                           if node["kind"] in PROTECTORS else "Velg en fordeling eller et vern i tegningen.")
            ttk.Label(target, text=explanation, wraplength=300).pack(anchor="w")
            return

        energy = site.get("energy_cal_cm2")
        limit = self.result.get("limit_cal_cm2")
        ppe = site.get("ppe")
        fg, bg = PPE_COLORS.get(ppe, NEUTRAL)
        card = tk.Frame(target, bg=bg, padx=9, pady=7)
        card.pack(fill="x")
        tk.Label(card, text=(f"{energy_text(energy, limit)} cal/cm²" if energy is not None else
                            STATUS.get(site["status"], "Uavklart")), bg=bg, fg=fg,
                 font=("TkDefaultFont", 15, "bold")).pack(side="left")
        if ppe:
            tk.Label(card, text="NFEA · " + ppe, font=("TkDefaultFont", 11, "bold"), bg=bg, fg=fg).pack(side="right")
        limit_status = STATUS.get(site["status"], "Uavklart")
        if site["status"] == "pass":
            limit_status += " ved prøvde strømmer"
        if limit is not None:
            ttk.Label(target, text=f"Prosjektgrense {number_text(limit)} cal/cm² · {limit_status}",
                      foreground="#962d32" if site["status"] == "fail" else INK).pack(anchor="w", pady=(5, 2))
        known = site.get("known_energy_cal_cm2")
        if energy is None and known is not None:
            ttk.Label(target, text=f"Høyeste kjente delresultat {energy_text(known, limit)} cal/cm²",
                      foreground=MUTED).pack(anchor="w")
        if site.get("reason"):
            wrapping_text(target, text=site["reason"], foreground=MUTED)

        info = ttk.Frame(target)
        info.pack(fill="x", pady=7)
        info.columnconfigure(1, weight=1)
        cases = site.get("cases") or []
        governing = next((c for c in cases if c["id"] == site.get("worst_case")), {})
        fields = [
            ("Metode", site.get("method")),
            ("Feilsted", SIDES.get(site.get("side"))),
            ("Forsyning / vern", " / ".join(str(v) for v in (site.get("source_id"), site.get("device_id")) if v)),
            ("Nett", f"{number_text(site.get('voltage_v'))} V · {number_text(site.get('frequency_hz'))} Hz"),
            ("Ik₃ min / maks", f"{number_text(site.get('ik_min_ka'), 3)} / {number_text(site.get('ik_max_ka'), 3)} kA"),
            ("Arbeidsavstand", f"{number_text(site.get('working_distance_mm'))} mm"),
            ("Lysbuegrense ved 1,2 cal/cm²", f"{number_text(site.get('boundary_mm'))} mm"),
            ("Dimensjonerende tilfelle", CASES.get(governing.get("id"), governing.get("label"))),
        ]
        for row, (key, value) in enumerate(fields):
            ttk.Label(info, text=key, foreground=MUTED).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=1)
            ttk.Label(info, text=value or "—", wraplength=145).grid(row=row, column=1, sticky="w", pady=1)
        if cases:
            heading = ttk.Frame(target)
            heading.pack(fill="x", pady=(7, 2))
            ttk.Label(heading, text="Lysbuestrøm og utkobling", font=("TkDefaultFont", 10, "bold")).pack(side="left")
            cframe, table = make_table(target, [
                ("c", "Tilfelle", 126), ("ik", "Ik₃, kA", 64), ("ia", "Iarc, kA", 70),
                ("sec", "Tid, s", 60), ("energy", "cal/cm²", 72)], min(len(cases), 6))
            cframe.pack(fill="x")
            details = tk.StringVar(self.window)
            self.case_table = table
            for c in cases:
                table.insert("", "end", iid=c["id"], values=(CASES.get(c["id"], c.get("label", c["id"])),
                    number_text(c.get("bolted_ka"), 3), number_text(c.get("arcing_ka"), 3),
                    number_text(c.get("duration_s"), 4), energy_text(c.get("energy_cal_cm2"), limit)))

            wrapping_text(target, textvariable=details, foreground=MUTED)
            link = ttk.Button(target, text="Åpne tidsgrunnlag")

            def describe(_event=None):
                chosen = table.selection()
                case = next((c for c in cases if c["id"] in chosen), {})
                reference = str(case.get("time_ref") or "")
                url = re.search(r"https?://[^\s<>]+", reference)
                if url:
                    link.configure(command=lambda href=url.group().rstrip(").,;"): webbrowser.open(href))
                    link.pack(anchor="w", pady=2)
                    reference = (reference[:url.start()] + reference[url.end():]).strip(" ·,;")
                else:
                    link.pack_forget()
                distance = case.get("boundary_mm")
                tokens = [str(case["label"])] if case.get("label") and case.get("id") not in CASES else []
                if distance is not None:
                    tokens.append(f"Lysbuegrense {number_text(distance)} mm")
                tokens.extend(str(v) for v in (reference, case.get("reason")) if v)
                details.set(" · ".join(tokens))
            table.bind("<<TreeviewSelect>>", describe)
            table.selection_set(site.get("worst_case") or cases[0]["id"])
            describe()
        if site.get("source_ref"):
            wrapping_text(target, text="Kortslutningsgrunnlag · " + str(site["source_ref"]), foreground=MUTED)

    def edit_site(self):
        node = study_point(self.project, self.uid)
        if node and node["kind"] in STUDY_KINDS:
            return SiteDialog(self, node)


class SiteDialog:
    def __init__(self, view, node):
        from arc_flash import config_for_scenario

        self.view = view
        self.project = view.project
        self.node = node
        self.cfg = config_for_scenario(self.project, node["id"])
        w = self.window = tk.Toplevel(view.window)
        w.title("Studiegrunnlag · " + (node.get("name") or node["id"]))
        w.transient(view.window)
        place_dialog(w, view.window, (590, 560), (425, 385))
        self.fields = {}
        self.enums = {}
        self.numbers = {}
        self.manual_fields = []
        reader = view.app.is_reader()
        head = ttk.Frame(w, padding=(12, 9))
        head.pack(fill="x")
        ttk.Label(head, text=node.get("name") or node["id"], font=("TkDefaultFont", 13, "bold")).pack(side="left")
        ttk.Label(head, text=scope_name(view.result), foreground=MUTED).pack(side="right")
        bar = ttk.Frame(w, padding=8)
        bar.pack(side="bottom", fill="x")
        ttk.Button(bar, text="Lukk" if reader else "Avbryt", command=w.destroy).pack(side="right")
        if not reader:
            self.save_button = ttk.Button(bar, text="Lagre", command=self.save)
            self.save_button.pack(side="right", padx=4)
            if node["kind"] in PROTECTORS and "arc_flash" in node["data"]:
                ttk.Button(bar, text="Fjern arbeidssted…", command=self.remove_site).pack(side="left")
        tabs = ttk.Notebook(w)
        tabs.pack(fill="both", expand=True, padx=8)
        locations = ScrollableForm(tabs, horizontal=False)
        timings = ScrollableForm(tabs, horizontal=False)
        tabs.add(locations, text="Arbeidssted")
        tabs.add(timings, text="Utkoblingstid")
        position, clearing = locations.content, timings.content
        for container in (position, clearing):
            container.columnconfigure(1, weight=1)
        if node["kind"] in PROTECTORS:
            self.choice(position, 0, "side", "Feilsted på vernet", {k: SIDES[k] for k in ("line", "load")}, "")
        else:
            ttk.Label(position, text="Feilsted").grid(row=0, column=0, sticky="w", padx=5, pady=4)
            ttk.Label(position, text="Samleskinne").grid(row=0, column=1, sticky="w", padx=5)
        self.choice(position, 1, "electrode", "Elektrodekonfigurasjon", ELECTRODES, "")
        self.entry(position, 2, "gap_mm", "Elektrodeavstand (mm)")
        self.entry(position, 3, "working_distance_mm", "Arbeidsavstand til overkropp (mm)")
        for row, key, text in [(4, "height_mm", "Kapslingshøyde (mm)"), (5, "width_mm", "Kapslingsbredde (mm)"),
                               (6, "depth_mm", "Kapslingsdybde (mm)"),
                               (7, "extra_bolted_ka", "Ekstra trefaset feilstrøm (kA)")]:
            self.entry(position, row, key, text)
        guide = ttk.Label(position, text="Oppgi innvendige mål for det aktuelle feltet ved kapslede elektroder. "
                          "Et ekstra strømpunkt kan prøves nær et verntrinn mellom minste og største feilstrøm.",
                          foreground=MUTED)
        guide.grid(row=8, column=0, columnspan=2, sticky="ew", padx=5, pady=8)
        wrap_at_width(guide, position, allowance=18)
        self.choice(clearing, 0, "time_mode", "Utkoblingsgrunnlag",
                    {"curve": "Vernets dokumenterte kurve", "manual": "Dokumenterte totale brytetider"}, "curve")
        self.entry(clearing, 1, "time_ref", "Dokumentreferanse", numeric=False)
        for row, (prefix, label) in enumerate(CASES.items(), 2):
            self.entry(clearing, row, prefix + "_s", label + " (s)")
        self.confirm = tk.BooleanVar(w)
        self.confirm_button = ttk.Checkbutton(clearing, variable=self.confirm, text="Bekreft tidene for dette driftsbildet")
        self.confirm_button.grid(row=8, column=0, columnspan=2, sticky="w", padx=5, pady=6)
        helptext = ttk.Label(clearing, text="Oppgi øvre total brytetid ved hver beregnet lysbuestrøm. "
                             "Lagre geometrien først for å lese strømverdiene i arbeidsstedets resultattabell.",
                             foreground=MUTED)
        helptext.grid(row=9, column=0, columnspan=2, sticky="ew", padx=5, pady=4)
        wrap_at_width(helptext, clearing, allowance=18)
        self.fields["time_mode"].trace_add("write", self.update_manual)
        self.update_manual()
        for form in (locations, timings):
            form.bind_fields()
        w.bind("<Escape>", lambda _event: w.destroy())
        w.grab_set()

    def entry(self, parent, row, key, label, *, numeric=True):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=5, pady=3)
        val = self.cfg.get(key)
        text = str(val) if val is not None else ""
        if numeric:
            text = text.replace(".", ",")
            self.numbers[key] = label
        var = self.fields[key] = tk.StringVar(self.window, text)
        entry = ttk.Entry(parent, name=key, textvariable=var)
        entry.grid(row=row, column=1, sticky="ew", padx=5, pady=3)
        if self.view.app.is_reader():
            entry.state(["readonly"])
        if key in ("time_ref",) or key.endswith("_s"):
            self.manual_fields.append(entry)

    def choice(self, parent, row, key, label, mapping, default):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=5, pady=3)
        var = self.fields[key] = tk.StringVar(self.window, mapping.get(self.cfg.get(key, default), ""))
        self.enums[key] = mapping
        box = ttk.Combobox(parent, textvariable=var, values=list(mapping.values()), width=24, state="readonly")
        box.grid(row=row, column=1, sticky="ew", padx=5, pady=3)
        if self.view.app.is_reader():
            box.state(["disabled"])

    def update_manual(self, *_):
        active = self.fields["time_mode"].get() == self.enums["time_mode"]["manual"]
        for item in self.manual_fields:
            item.state(["!disabled"] if active else ["disabled"])
        self.confirm_button.state(["!disabled"] if active and not self.view.app.is_reader() else ["disabled"])
        if not active:
            self.confirm.set(False)

    def remove_site(self):
        app = self.view.app
        if app.is_reader() or app.project is not self.project or self.node["kind"] not in PROTECTORS:
            return
        if not messagebox.askyesno("Fjern arbeidssted", "Fjerne lysbuedata for dette vernet i alle driftsbilder?",
                                   parent=self.window):
            return
        if app.record() is False:
            return
        self.node["data"].pop("arc_flash", None)
        self.window.destroy()
        app.update_all()

    def save(self):
        from arc_flash import save_site_config

        app = self.view.app
        if app.is_reader() or app.project is not self.project:
            self.window.destroy()
            return
        flat = dict(self.cfg)
        try:
            for key, var in self.fields.items():
                raw = var.get()
                if key in self.enums:
                    value = next((k for k, label in self.enums[key].items() if label == raw), "")
                elif key in self.numbers:
                    value = positive(raw, self.numbers[key])
                else:
                    value = raw.strip()
                if value in (None, ""):
                    flat.pop(key, None)
                else:
                    flat[key] = value
            cfg = save_site_config(self.project, self.node["id"], flat, confirm=self.confirm.get())
        except ValueError as error:
            messagebox.showerror("Studiegrunnlag", str(error), parent=self.window)
            return
        if cfg != self.node["data"].get("arc_flash"):
            if app.record() is False:
                return
            self.node["data"]["arc_flash"] = cfg
        self.window.destroy()
        app.update_all()
