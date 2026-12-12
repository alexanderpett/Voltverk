"""Optional arc-flash study on the project's single-line diagram."""

import math
import re
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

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


def limit_text(limit):
    return str(limit).removesuffix(".0").replace(".", ",")


def energy_text(value, limit=None):
    if value is None:
        return "—"
    for threshold in (limit, 1.2, 4, 8, 25, 40):
        if threshold is not None and round(value, 2) == round(threshold, 2):
            if value == threshold:
                return limit_text(threshold)
            return ("> " if value > threshold else "< ") + limit_text(threshold)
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
        app.shell.pack_forget()
        app.arc_window.window.pack(fill="both", expand=True)
        app.arc_window.drawing.fit()
    if app.ribbon.tab != "Hendelsesenergi" or app.ribbon.collapsed:
        app.ribbon.show("Hendelsesenergi")
    app.arc_window.drawing.focus_set()
    app.note("Velg et arbeidssted for å se hendelsesenergi. Esc går tilbake til enlinjeskjemaet.")
    return app.arc_window


def refresh_module(app):
    active = enabled(app.project)
    if app.arc_window is not None:
        if active:
            app.arc_window.refresh()
        else:
            app.arc_window.close()


def configure_project(app, *, activate=False, site_window=None):
    if not app.inspector.flush():
        return
    project = app.project
    parent = site_window or (app.arc_window.window if app.arc_window else app.root)
    previous_focus = parent.focus_get()
    dialog = tk.Toplevel(parent)
    dialog.title("Prosjektgrense for lysbuestudien")
    dialog.transient(parent.winfo_toplevel())
    frame = ttk.Frame(dialog, padding=18)
    frame.pack(fill="both", expand=True)
    dialog.active_var = tk.BooleanVar(dialog, enabled(project) or (activate and not app.is_reader()))
    saved = options(project)
    # An existing project may deliberately have no limit. Suggest 8 only on initial setup.
    initial_limit = saved.get("limit_cal_cm2", 8 if not saved and not app.is_reader() else "")
    dialog.limit_var = tk.StringVar(dialog, value=limit_text(initial_limit) if initial_limit is not None else "")
    if site_window is None:
        check = ttk.Checkbutton(frame, text="Aktiver lysbuestudie for dette prosjektet", variable=dialog.active_var)
        check.pack(anchor="w")
        if app.is_reader():
            check.state(["disabled"])
    ttk.Label(frame, text="Maksimal hendelsesenergi ved arbeidsavstand (cal/cm²)").pack(anchor="w", pady=(13, 2))
    entry = ttk.Entry(frame, textvariable=dialog.limit_var, width=18)
    entry.pack(anchor="w")
    ttk.Label(frame, text="Grensen gjelder alle arbeidssteder og driftsbilder.\nLa feltet stå tomt for en studie uten grense.",
              foreground=MUTED).pack(anchor="w", pady=(3, 12))

    def close():
        dialog.destroy()
        if site_window is not None and site_window.winfo_exists():
            site_window.grab_set()
            target = site_window
            if previous_focus is not None and previous_focus.winfo_exists() and previous_focus.winfo_toplevel() == site_window:
                target = previous_focus
            target.focus_force()

    def apply():
        try:
            maximum = positive(dialog.limit_var.get(), "Prosjektgrensen")
        except ValueError as error:
            messagebox.showerror("Prosjektgrense", str(error), parent=dialog)
            return
        if app.is_reader() or project is not app.project:
            close()
            return
        cfg = dict(options(project), enabled=dialog.active_var.get())
        if maximum is None:
            cfg.pop("limit_cal_cm2", None)
        else:
            cfg["limit_cal_cm2"] = maximum
        if cfg != options(project):
            if app.record() is False:
                return
            project["settings"]["arc_flash"] = cfg
        close()
        app.update_all()
        if activate and cfg["enabled"]:
            open_study(app)

    bar = ttk.Frame(frame)
    bar.pack(fill="x")
    ttk.Button(bar, text="Lukk" if app.is_reader() else "Avbryt", command=close).pack(side="right")
    if app.is_reader():
        entry.state(["readonly"])
    else:
        ttk.Button(bar, text="Bruk", command=apply).pack(side="right", padx=4)
    dialog.protocol("WM_DELETE_WINDOW", close)
    dialog.bind("<Escape>", lambda _event: close())
    dialog.grab_set()
    entry.focus_set()
    entry.selection_range(0, "end")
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
        window = self.window = tk.Frame(app.root, bg=WHITE)
        self.previous_tab = app.ribbon.tab
        selected = app.selection
        self.uid = selected[1] if selected and selected[0] == "node" else None
        self.project = app.project
        self.all_result = None
        bar = app.view_bar(window, study=True)
        self.back_button = bar.switch
        ttk.Button(bar, text="Prosjektgrense…", command=app.arc_limit).pack(side="right", padx=8)
        self.summary = tk.Label(bar, font=("TkDefaultFont", 10, "bold"), bg="#e7edf0", fg=INK)
        self.summary.configure(width=1, anchor="w")
        self.summary.pack(side="left", padx=10, fill="x", expand=True)
        self.summary.bind("<Configure>", lambda e: self.fit_summary(e.width))
        body = tk.PanedWindow(window, orient="horizontal", sashwidth=5, bd=0, bg="#d4dfe3", opaqueresize=False)
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        body.add(left, minsize=350, stretch="always")
        top = tk.Frame(left, bg=PAPER, padx=9, pady=5)
        top.pack(fill="x")
        self.picker = ttk.Combobox(top, state="readonly", width=14, exportselection=False)
        self.picker.bind("<<ComboboxSelected>>", self.choose_site)
        heading = tk.Label(top, text="Arbeidssteder", bg=PAPER, fg=INK, font=("TkDefaultFont", 10, "bold"))
        for text, command in (("Tilpass", lambda: self.drawing.fit()), ("+", lambda: self.drawing.zoom_by(1.2)),
                              ("−", lambda: self.drawing.zoom_by(1 / 1.2))):
            ttk.Button(top, text=text, width=6 if text == "Tilpass" else 3, command=command).pack(side="right")
        self.drawing = ArcDrawing(left, lambda item: self.select_point(item[1]))
        self.drawing.bind("<Escape>", lambda _event: (app.show_diagram(), "break")[1])
        legend = tk.Frame(left, bg=PAPER, padx=8, pady=5)
        items = [tk.Label(legend, text="NFEA · cal/cm²", fg=MUTED, bg=PAPER)]
        bounds = ("PPE 0 ≤ 1,2", "PPE 1 ≤ 4", "PPE 2 ≤ 8", "PPE 3 ≤ 25", "PPE 4 ≤ 40", "Over 40")
        for ppe, caption in zip(PPE_COLORS, bounds):
            ink, fill = PPE_COLORS[ppe]
            items.append(tk.Label(legend, text=caption, fg=ink, bg=fill, padx=4))
        items.append(tk.Label(legend, text="Uavklart", fg=NEUTRAL[0], bg=NEUTRAL[1], padx=4))

        site_frame, self.site_table = make_table(left, [
            ("name", "Arbeidssted", 115), ("side", "Feilsted", 85), ("energy", "cal/cm²", 65),
            ("ppe", "NFEA", 55), ("status", "Prosjektgrense", 115)], 3)
        self.drawing.pack(fill="both", expand=True)
        self.site_table.bind("<<TreeviewSelect>>", self.choose_table_point)

        def arrange(event):
            # Reserve usable drawing height before allocating the summary table.
            # At high DPI keep every site reachable through a compact selector.
            width = max(180, event.width - 16)
            row = col = used = 0
            for item in items:
                need = item.winfo_reqwidth() + 2
                if used and used + need > width:
                    row, col, used = row + 1, 0, 0
                item.grid(row=row, column=col, padx=1, pady=1, sticky="w")
                col += 1
                used += need
            room = event.height - top.winfo_reqheight() - 150
            legend_height = 10 + (row + 1) * (items[0].winfo_reqheight() + 2)
            table = room >= legend_height + site_frame.winfo_reqheight()
            for widget in (heading, self.picker, site_frame, legend):
                widget.pack_forget()
            if table:
                heading.pack(side="left")
                site_frame.pack(side="bottom", fill="x", before=self.drawing)
            else:
                self.picker.pack(side="left", fill="x", expand=True, padx=(0, 5))
            if room >= legend_height:
                legend.pack(side="bottom", fill="x", before=self.drawing)
        left.bind("<Configure>", arrange)

        self.book = ttk.Notebook(body)
        body.add(self.book, minsize=325, width=min(550, max(415, app.root.winfo_width() * 43 // 100)),
                 stretch="never")
        point = ScrollableForm(self.book, horizontal=False)
        large_text = app.root.winfo_fpixels("1i") >= 144
        self.book.add(point, text="Arbeidssted" if large_text else "Valgt arbeidssted")
        self.details = ttk.Frame(point.content, padding=12)
        self.details.pack(fill="both", expand=True)
        self.overview = ttk.Frame(self.book, padding=10)
        self.book.add(self.overview, text="Driftsbilder" if large_text else "Alle driftsbilder")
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
        self.refresh()

    def close(self, *, restore_tab=True):
        from ribbon import FAVORITES
        app = self.app
        if app.arc_window is not self:
            return
        app.arc_window = None
        self.window.destroy()
        app.shell.pack(fill="both", expand=True)
        if restore_tab and app.ribbon.tab == "Hendelsesenergi":
            app.ribbon.show(self.previous_tab if self.previous_tab != "Hendelsesenergi" else FAVORITES)
        app.drawing.focus_set()
        app.note("Enlinjeskjema")

    def refresh(self):
        from arc_flash import study

        viewing_results = self.book.select() == str(self.overview) and self.all_result is not None
        changed_project = self.project is not self.app.project
        if changed_project:
            self.project = self.app.project
            self.uid = None
        result = self.result = study(self.project, self.app.results if self.app.checking else None)
        self.sites = {site["id"]: site for site in result["sites"]}
        if not self.uid or not study_point(self.project, self.uid):
            self.uid = next(iter(self.sites), None)
        elif self.uid not in self.sites and study_point(self.project, self.uid)["kind"] not in PROTECTORS:
            self.uid = next(iter(self.sites), None)
        limit = result.get("limit_cal_cm2")
        self.drawing.preferences = self.app.preferences
        state_text = STATUS.get(result["status"], "Uavklart")
        if result["status"] == "pass":
            state_text += " ved undersøkte strømmer"
        if limit is not None:
            summary = f"Prosjektgrense {limit_text(limit)} cal/cm²  ·  {state_text}"
        elif options(self.project).get("limit_cal_cm2") not in (None, ""):
            summary = "Ugyldig prosjektgrense · Uavklart"
        else:
            summary = "Ingen prosjektgrense angitt"
        self.summary_text = summary
        self.fit_summary(self.summary.winfo_width())
        self.drawing.sites = self.sites
        self.drawing.limit = limit
        self.drawing.set_model(self.project, ("node", self.uid) if self.uid else None)
        if changed_project:
            self.drawing.fit()
        self.site_table.delete(*self.site_table.get_children())
        for uid, site in self.sites.items():
            self.site_table.insert("", "end", iid=uid, values=(site["name"], SIDES.get(site.get("side"), "—"),
                site_energy(site, limit), site.get("ppe") or "—",
                STATUS.get(site["status"], "Uavklart")))
        self.picker.configure(values=[site["name"] for site in self.sites.values()])
        self.select_point(self.uid, open_details=False)
        if viewing_results:
            self.run_all()
        else:
            self.all_result = None
            self.all_table.delete(*self.all_table.get_children())
            self.all_summary.configure(text="Kontrollen omfatter grunnstilling og lagrede driftsbilder.")

    def fit_summary(self, width):
        import tkinter.font as tkfont
        limit = self.result.get("limit_cal_cm2")
        font = tkfont.Font(root=self.window, font=self.summary["font"])
        short = f"{limit_text(limit)} cal/cm²" if limit is not None else "Uten grense"
        self.summary.configure(text=self.summary_text if font.measure(self.summary_text) + 5 <= width else short)

    def choose_site(self, _event):
        index = self.picker.current()
        if 0 <= index < len(self.sites):
            self.select_point(tuple(self.sites)[index], reveal=True)

    def choose_table_point(self, _event):
        ids = self.site_table.selection()
        if ids and ids[0] != self.uid:
            self.select_point(ids[0], reveal=True)

    def select_point(self, uid, *, reveal=False, open_details=True):
        self.uid = uid
        self.drawing.set_selected([("node", uid)] if uid else [])
        self.picker.set("")
        if uid in self.sites:
            self.picker.current(tuple(self.sites).index(uid))
            self.site_table.selection_set(uid)
            self.site_table.see(uid)
        elif self.site_table.selection():
            self.site_table.selection_remove(*self.site_table.selection())
        if reveal:
            self.drawing.reveal(("node", uid))
        if open_details:
            self.book.select(0)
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
            energy = energy_text(worst[0], self.result.get("limit_cal_cm2"))
            lines.append(f"{prefix} {energy} cal/cm² ved {worst[1]} i {worst[2]}.")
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
        reading = tk.Label(card, text=(f"{energy_text(energy, limit)} cal/cm²" if energy is not None else
                            STATUS.get(site["status"], "Uavklart")), bg=bg, fg=fg,
                 font=("TkDefaultFont", 15, "bold"))
        reading.pack(side="left")
        if ppe:
            badge = tk.Label(card, text="NFEA · " + ppe, font=("TkDefaultFont", 11, "bold"), bg=bg, fg=fg)
            badge.pack(side="right")

            def arrange_badge(event):
                stacked = event.width < reading.winfo_reqwidth() + badge.winfo_reqwidth() + 24
                reading.pack_configure(side="top" if stacked else "left", anchor="w")
                badge.pack_configure(side="top" if stacked else "right", anchor="w")
            card.bind("<Configure>", arrange_badge)
        limit_status = STATUS.get(site["status"], "Uavklart")
        if site["status"] == "pass":
            limit_status += " ved prøvde strømmer"
        if limit is not None:
            ttk.Label(target, text=f"Prosjektgrense {limit_text(limit)} cal/cm² · {limit_status}",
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
            ("Forsyning", site.get("source_id")),
            ("Oppstrøms vern", " · ".join(str(v) for v in
                                         (site.get("device_id"), site.get("device_model")) if v)),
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
            ttk.Label(heading, text="Lysbuestrøm, brytetid og hendelsesenergi", font=("TkDefaultFont", 10, "bold")).pack(side="left")
            cframe, table = make_table(target, [
                ("c", "Tilfelle", 126), ("ik", "Ik₃ (kA)", 68), ("ia", "Iarc (kA)", 78),
                ("sec", "Brytetid (ms)", 108), ("energy", "cal/cm²", 70)], min(len(cases), 6))
            cframe.pack(fill="x")
            details = tk.StringVar(self.window)
            self.case_table = table
            for c in cases:
                table.insert("", "end", iid=c["id"], values=(CASES.get(c["id"], c.get("label", c["id"])),
                    number_text(c.get("bolted_ka"), 3), number_text(c.get("arcing_ka"), 3),
                    number_text(c["duration_s"] * 1000, 2) if c.get("duration_s") is not None else "—",
                    energy_text(c.get("energy_cal_cm2"), limit)))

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
                if case.get("time_stage"):
                    tokens.append("Verntrinn " + case["time_stage"])
                if distance is not None:
                    tokens.append(f"Lysbuegrense {number_text(distance)} mm")
                tokens.extend(str(v) for v in (reference, case.get("reason")) if v)
                details.set(" · ".join(tokens))
            table.bind("<<TreeviewSelect>>", describe)
            table.selection_set(site.get("worst_case") or cases[0]["id"])
            describe()
        if site.get("device_ik_max_a") and site.get("ik_min_ka") and site.get("ik_max_ka"):
            ttk.Button(target, text="Eksporter tidsgrunnlag for vern…",
                       command=self.export_catalogue_times).pack(anchor="w", pady=4)
        if site.get("source_ref"):
            wrapping_text(target, text="Kortslutningsgrunnlag · " + str(site["source_ref"]), foreground=MUTED)

    def export_catalogue_times(self):
        from arc_flash_catalog import audit_site, write_csv

        try:
            audit = audit_site(self.project, self.uid)
            path = filedialog.asksaveasfilename(parent=self.window, title="Eksporter tidsgrunnlag for vern",
                                                defaultextension=".csv", initialfile="Lysbue-verndekning.csv",
                                                filetypes=[("CSV-fil", "*.csv")])
            if path:
                write_csv(path, audit)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Tidsgrunnlag for vern", str(exc), parent=self.window)

    def edit_site(self):
        node = study_point(self.project, self.uid)
        if node and node["kind"] in STUDY_KINDS:
            return SiteDialog(self, node)


class SiteDialog:
    # Examples for editable form fields. Calculations only see saved project data.
    EXAMPLE = dict(electrode="VCB", gap_mm=32, working_distance_mm=610, width_mm=508,
                   height_mm=508, depth_mm=508)
    ENCLOSURE = ("width_mm", "height_mm", "depth_mm")
    CAPTIONS = dict(electrode="elektroder", gap_mm="elektrodeavstand", working_distance_mm="arbeidsavstand",
                    width_mm="bredde", height_mm="høyde", depth_mm="dybde")

    def __init__(self, view, node):
        from arc_flash import config_for_scenario

        self.view = view
        self.project = view.project
        self.node = node
        self.cfg = config_for_scenario(self.project, node["id"])
        self.reader = view.app.is_reader()
        self.proposed = {k for k in self.EXAMPLE if self.cfg.get(k) in (None, "")} if not self.reader else set()
        self.values = dict(self.cfg, **{k: self.EXAMPLE[k] for k in self.proposed})
        self.fields = {}
        self.enums = {}
        self.numbers = {}
        self.initial_text = {}
        w = self.window = tk.Toplevel(view.window)
        w.title("Studiegrunnlag · " + (node.get("name") or node["id"]))
        w.transient(view.window.winfo_toplevel())
        place_dialog(w, view.window.winfo_toplevel(), (720, 370), (380, 310))
        bar = ttk.Frame(w, padding=(12, 8))
        bar.pack(side="bottom", fill="x")
        ttk.Button(bar, text="Lukk" if self.reader else "Avbryt", command=w.destroy).pack(side="right")
        if not self.reader:
            self.save_button = ttk.Button(bar, text="Lagre", command=self.save)
            self.save_button.pack(side="right", padx=4)
            if node["kind"] in PROTECTORS and "arc_flash" in node["data"]:
                ttk.Button(bar, text="Fjern arbeidssted…", command=self.remove_site).pack(side="left")
        head = ttk.Frame(w, padding=(14, 8))
        head.pack(fill="x")
        ttk.Label(head, text=node.get("name") or node["id"], font=("TkDefaultFont", 13, "bold")).pack(side="left")
        ttk.Button(head, text="Prosjektgrense…", command=lambda: configure_project(view.app, site_window=w)).pack(side="right")
        ttk.Label(head, text=scope_name(view.result), foreground=MUTED).pack(side="right", padx=8)
        self.tabs = ttk.Notebook(w)
        self.tabs.pack(fill="both", expand=True, padx=8)
        locations = self.locations = ScrollableForm(self.tabs, horizontal=False)
        timings = self.timings = ScrollableForm(self.tabs, horizontal=False)
        self.tabs.add(locations, text="Konstruksjonsdata")
        self.tabs.add(timings, text="Utkoblingstid")
        position = locations.content
        position.columnconfigure(0, weight=1)
        self.dimensions = ttk.Frame(position, padding=(10, 6))
        self.dimensions.grid(row=0, column=0, sticky="nw")
        form = self.dimensions
        ttk.Label(form, text="Beregningsmetode", foreground=MUTED).grid(row=0, column=0, sticky="w", pady=4)
        ttk.Label(form, text="IEEE 1584:2018").grid(row=0, column=1, columnspan=2, sticky="w", padx=(8, 0))
        if node["kind"] in PROTECTORS:
            sides = {k: SIDES[k] for k in ("line", "load")}
            if not self.reader:
                sides = {"": "Velg side …", **sides}
            self.choice(form, 1, "side", "Feilsted på vernet", sides, width=18)
        self.electrode_box = self.choice(form, 2, "electrode", "Elektroder", ELECTRODES, width=24)
        self.entry(form, 3, "gap_mm", "Elektrodeavstand", unit="mm")
        self.entry(form, 4, "working_distance_mm", "Arbeidsavstand", unit="mm")
        self.enclosure = ttk.LabelFrame(position, padding=(8, 6))
        for key in self.ENCLOSURE:
            self.entry_var(key, self.CAPTIONS[key].capitalize(), numeric=True)
        self.example_note = ttk.Label(position, foreground=MUTED, wraplength=580, justify="left")
        position.bind("<Configure>", self.layout_geometry, add="+")
        for group in (self.dimensions, self.enclosure, self.example_note):
            group.bind("<Configure>", locations._fit, add="+")
        for key in self.EXAMPLE:
            self.fields[key].trace_add("write", self.update_geometry)
        self.electrode_box.bind("<<ComboboxSelected>>", self.update_geometry, add="+")
        self.update_geometry()

        clearing = timings.content
        clearing.columnconfigure(0, weight=1)
        basis = ttk.Frame(clearing, padding=(10, 6))
        basis.grid(row=0, column=0, sticky="ew")
        self.choice(basis, 0, "time_mode", "Utkoblingsgrunnlag",
                    {"curve": "Vernets dokumenterte kurve", "manual": "Dokumenterte totale brytetider"},
                    default="" if self.reader else "curve")
        self.extra_enabled = tk.BooleanVar(w, bool(self.cfg.get("extra_bolted_ka")))
        self.extra_check = ttk.Checkbutton(basis, text="Prøv en ekstra trefaset feilstrøm",
                                           variable=self.extra_enabled)
        self.extra_check.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 3))
        if self.reader:
            self.extra_check.state(["disabled"])
        self.extra_input = ttk.Frame(basis)
        self.extra_input.grid(row=2, column=0, columnspan=3, sticky="w")
        self.entry(self.extra_input, 0, "extra_bolted_ka", "Ekstra Ik₃", unit="kA")

        self.manual_frame = ttk.LabelFrame(clearing, text=" Dokumenterte totale brytetider ", padding=(8, 4))
        self.manual_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=(1, 6))
        for column in (1, 2):
            self.manual_frame.columnconfigure(column, weight=1, uniform="times")
        for col, lbl in enumerate(("Tilfelle", "Normal strøm (s)", "Redusert strøm (s)")):
            ttk.Label(self.manual_frame, text=lbl, foreground=MUTED).grid(row=0, column=col, sticky="w", padx=3)
        self.extra_times = []
        for row, (prefix, label) in enumerate((("min", "Ik₃ min"), ("max", "Ik₃ maks"), ("extra", "Ekstra Ik₃")), 1):
            title = ttk.Label(self.manual_frame, text=label)
            title.grid(row=row, column=0, sticky="w", padx=3)
            row_widgets = [title]
            for col, variation in enumerate(("full", "reduced"), 1):
                entry = self.input(self.manual_frame, f"{prefix}_{variation}_s", f"Brytetid, {label}", numeric=True)
                entry.grid(row=row, column=col, sticky="ew", padx=3, pady=2)
                row_widgets.append(entry)
            if prefix == "extra":
                self.extra_times = row_widgets
        ttk.Label(self.manual_frame, text="Dokumentreferanse").grid(row=4, column=0, sticky="w", padx=3, pady=4)
        ref = self.input(self.manual_frame, "time_ref", "Dokumentreferanse", numeric=False)
        ref.grid(row=4, column=1, columnspan=2, sticky="ew", padx=3)
        self.confirm = tk.BooleanVar(w)
        self.confirm_button = ttk.Checkbutton(self.manual_frame, variable=self.confirm,
                                             text="Bekreft tidene for dette driftsbildet")
        self.confirm_button.grid(row=5, column=0, columnspan=3, sticky="w", padx=3, pady=4)
        if self.reader:
            self.confirm_button.state(["disabled"])
        self.fields["time_mode"].trace_add("write", self.update_manual)
        self.fields["extra_bolted_ka"].trace_add("write", self.update_manual)
        self.extra_enabled.trace_add("write", self.update_manual)
        for group in (basis, self.manual_frame):
            group.bind("<Configure>", timings._fit, add="+")
            group.bind("<Unmap>", timings._fit, add="+")
        self.update_manual()
        for section in (locations, timings):
            section.bind_fields()
        w.bind("<Escape>", lambda _event: w.destroy())
        w.grab_set()

    def entry_var(self, key, label, *, numeric):
        if key in self.fields:
            return self.fields[key]
        value = self.values.get(key)
        text = "" if value is None else str(value)
        if numeric:
            if isinstance(value, float) and value.is_integer():
                text = str(int(value))
            text = text.replace(".", ",")
            self.numbers[key] = label
        self.initial_text[key] = text
        self.fields[key] = tk.StringVar(self.window, text)
        return self.fields[key]

    def input(self, parent, key, label, *, numeric):
        var = self.entry_var(key, label, numeric=numeric)
        entry = ttk.Entry(parent, name=key, textvariable=var, width=8 if numeric else 21)
        if self.reader:
            entry.state(["readonly"])
        return entry

    def entry(self, parent, row, key, label, *, unit):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=4)
        field = ttk.Frame(parent)
        field.grid(row=row, column=1, columnspan=2, sticky="w", padx=(8, 0), pady=3)
        self.input(field, key, label, numeric=True).pack(side="left")
        ttk.Label(field, text=unit, foreground=MUTED).pack(side="left", padx=(4, 0))

    def choice(self, parent, row, key, label, mapping, default="", width=27):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=4)
        display = mapping.get(self.values.get(key, default), "")
        self.initial_text[key] = display
        var = self.fields[key] = tk.StringVar(self.window, display)
        self.enums[key] = mapping
        box = ttk.Combobox(parent, textvariable=var, values=list(mapping.values()), width=width, state="readonly")
        box.grid(row=row, column=1, columnspan=2, sticky="w", padx=(8, 0), pady=3)
        if self.reader:
            box.state(["disabled"])
        return box

    def is_enclosed(self):
        return self.fields["electrode"].get() in (ELECTRODES["VCB"], ELECTRODES["VCBB"], ELECTRODES["HCB"])

    def layout_geometry(self, _event=None):
        parent = self.dimensions.master
        width = parent.winfo_width()
        if width > 1:
            self.electrode_box.configure(width=20 if width < 415 else 24)
        if self.enclosure.winfo_children() and self.is_enclosed():
            stack = width > 1 and width < self.dimensions.winfo_reqwidth() + self.enclosure.winfo_reqwidth() + 24
            self.enclosure.grid(row=1 if stack else 0, column=0 if stack else 1, sticky="nw",
                                padx=(10, 10), pady=(5, 4))
        else:
            self.enclosure.grid_forget()
        if self.example_note.cget("text"):
            self.example_note.configure(wraplength=max(260, width - 24))
            self.example_note.grid(row=2, column=0, columnspan=2, sticky="ew", padx=10, pady=4)
        else:
            self.example_note.grid_remove()

    def update_geometry(self, *_):
        enclosed = self.is_enclosed()
        controls = self.enclosure.winfo_children()
        if enclosed and not controls:
            self.enclosure.configure(text=" Kapsling · innvendige mål ")
            for row, key in enumerate(self.ENCLOSURE):
                self.entry(self.enclosure, row, key, self.CAPTIONS[key].capitalize(), unit="mm")
            self.locations.bind_fields()
        elif not enclosed and controls:
            self.enclosure.grid_forget()
            for control in controls:
                control.destroy()
            self.enclosure.configure(text="")
        relevant = set(self.EXAMPLE)
        if not enclosed:
            relevant.difference_update(self.ENCLOSURE)
        offered = [k for k in self.EXAMPLE if k in relevant and k in self.proposed
                   and self.fields[k].get() == self.initial_text[k]]
        if enclosed and offered and len(offered) == len(relevant):
            text = "Tilpass eksempelverdiene til tavlefeltet og velg Lagre."
        elif offered:
            text = "Eksempelverdier for " + ", ".join(self.CAPTIONS[k] for k in offered) + ". Lagre for å bruke dem."
        elif self.reader and not any(self.cfg.get(k) for k in self.EXAMPLE):
            text = "Ingen konstruksjonsdata registrert."
        else:
            text = ""
        self.example_note.configure(text=text)
        self.layout_geometry()

    def update_manual(self, *_):
        manual = self.fields["time_mode"].get() == self.enums["time_mode"]["manual"]
        if manual:
            self.manual_frame.grid()
        else:
            self.manual_frame.grid_remove()
            self.confirm.set(False)
        if self.extra_enabled.get():
            self.extra_input.grid()
        else:
            self.extra_input.grid_remove()
        show_extra_time = manual and self.extra_enabled.get() and self.fields["extra_bolted_ka"].get().strip()
        for widget in self.extra_times:
            if show_extra_time:
                widget.grid()
            else:
                widget.grid_remove()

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
        manual = self.fields["time_mode"].get() == self.enums["time_mode"]["manual"]
        extra = self.extra_enabled.get() and self.fields["extra_bolted_ka"].get().strip()
        try:
            for key, var in self.fields.items():
                if key in self.ENCLOSURE and not self.is_enclosed():
                    continue  # Retain previously saved dimensions when studying an open-air arc.
                if key in ("extra_bolted_ka", "extra_full_s", "extra_reduced_s") and not extra:
                    flat.pop(key, None)
                    continue
                if not manual and (key == "time_ref" or key.endswith("_s")):
                    continue
                raw = var.get()
                if key in self.enums:
                    value = next((k for k, label in self.enums[key].items() if label == raw), "")
                elif key in self.numbers:
                    value = positive(raw, self.numbers[key])
                    if key in self.cfg and raw == self.initial_text[key]:
                        value = self.cfg[key]  # Preserve the originally confirmed representation.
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
