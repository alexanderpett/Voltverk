"""Compose a withdrawable motor starter or contactor feeder from native diagram objects."""
from copy import deepcopy
from math import isfinite
from uuid import uuid4
import tkinter as tk
from tkinter import ttk

from editor_actions import adjacent_paste_offset
from equipment_types import draw_component, DRAW_TOOLS
from native_layout import ScrollableForm, place_dialog
from project import validate_project

ABB = "ABB UMC100.3"
SIEMENS = "Siemens SIMOCODE pro V"
SIEMENS_MCC = "Siemens SIMOCODE M-CP"
SCHNEIDER = "Schneider TeSys T LTMR08MBD"
DIRECT = "Direktestarter"
FEEDER = "Kontaktoravgang"
UNKNOWN = "Ikke angitt"
PROFILES = {
    ABB: ("UMC100.3", "Direkte måling 0,24–63 A", (0.24, 63)),
    SIEMENS: ("SIMOCODE pro V", "Angi strømområdet for valgt målemodul.", None),
    SIEMENS_MCC: ("SIMOCODE M-CP", "Kontroller valgt målemodul i skuffen.", None),
    SCHNEIDER: ("LTMR08MBD", "Direkte måling 0,4–8 A · 24 V DC · Modbus", (0.4, 8)),
}
PROTECTION = {DRAW_TOOLS[tool]: tool for tool in ("fuse", "mccb", "mcb", "breaker")}
# Parameters are documentation for the controller. These are not breaker settings.
NUMERIC = {
    "current_a": "Merkestrøm", "power_kw": "Tilført effekt", "pf": "Effektfaktor",
    "feedback_s": "Tilbakemeldingstid", "cooling_s": "Kjøletid",
    "external_ma": "Jordfeilstrøm", "external_s": "Jordfeilforsinkelse",
    "locked_pct": "Blokkert rotor", "locked_s": "Forsinkelse ved blokkert rotor",
    "high_pct": "Høy strøm", "high_s": "Forsinkelse ved høy strøm",
    "low_pct": "Lav strøm", "low_s": "Forsinkelse ved lav strøm",
}


def controller_for(project, item):
    """Use local IDs, so copies, disconnected parts and repeated designations stay independent."""
    if not item:
        return None
    uid = item["data"].get("starter_contactor_id")
    return next((n for n in project["nodes"] if n["id"] == uid and n["kind"] == "contactor"
                 and isinstance(n["data"].get("motor_controller"), dict)), None)


def _settings(values):
    settings = {}
    for key, raw in values.items():
        if raw in (None, "", UNKNOWN):
            continue
        if key in NUMERIC:
            try:
                raw = float(str(raw).replace(",", "."))
            except ValueError:
                raise ValueError(f"{NUMERIC[key]} må være et tall.") from None
            if not isfinite(raw) or raw < 0 or (raw == 0 and not key.endswith("_s")):
                raise ValueError(f"Kontroller verdien for {NUMERIC[key].lower()}.")
            if key == "pf" and raw > 1:
                raise ValueError("Effektfaktoren må være mellom 0 og 1.")
        settings[key] = raw
    if not settings.get("course"):
        raise ValueError("Oppgi kursnummer.")
    profile = settings.get("profile")
    if profile not in PROFILES or settings.get("mode") not in (DIRECT, FEEDER):
        raise ValueError("Velg skufftype og motorstyring.")
    if profile == ABB and settings.get("trip_class") not in (None, "5", "10", "20", "30", "40"):
        raise ValueError("Velg en dokumentert utløserklasse for UMC100.3.")
    limits = PROFILES[profile][2]
    if limits and "current_a" in settings and settings.get("sensing") == "Direkte":
        if not limits[0] <= settings["current_a"] <= limits[1]:
            raise ValueError("Merkestrømmen ligger utenfor området for direkte måling. Kontroller målemetoden.")
    return settings


def _new_node(kind, name, x, y, values):
    return dict(id=kind + "-" + uuid4().hex[:12], kind=kind, x=x, y=y, name=name, data=values)


def _caption(settings):
    return settings["course"] + " · " + PROFILES[settings["profile"]][0]


def create_drawer(project, values, board_id=None):
    """Return a validated, independent drawing and its new contactor ID."""
    settings = _settings(values)
    result = deepcopy(project)
    board = next((n for n in result["nodes"] if n["kind"] == "board" and n["id"] == board_id), None)
    if board_id and not board:
        raise ValueError("Velg en eksisterende fordeling.")
    if board:
        from engineering import resolve_settings
        system = resolve_settings(project, "node", board_id).get("system")
        if system == "DC":
            raise ValueError("Velg en vekselstrømsfordeling for denne skuffen.")
    course = settings["course"]
    protection = settings.pop("protection", "")
    if protection not in PROTECTION:
        raise ValueError("Velg kortslutningsvern for avgangen.")
    kind, preset = draw_component(PROTECTION[protection])
    x, y = (board["x"], board["y"] + 130) if board else (180, 95)
    breaker = _new_node(kind, course + " · " + protection, x, y, preset)
    contactor = _new_node("contactor", _caption(settings), x, y + 120, {})
    load_kind = "motor" if settings["mode"] == DIRECT else "load"
    load_data = {}
    for key, native in (("power_kw", "kw"), ("pf", "pf"), ("load_tag", "tag")):
        if key in settings:
            load_data[native] = settings.pop(key)
    load = _new_node(load_kind, load_data.get("tag") or course + " · " + DRAW_TOOLS[load_kind],
                     x, y + 280, load_data)
    contactor["data"]["motor_controller"] = settings
    group = {"course_no": course, "starter_contactor_id": contactor["id"]}
    nodes = [breaker, contactor, load]
    dx, dy = adjacent_paste_offset(result["nodes"], nodes)
    for node in nodes:
        node["x"] += dx
        node["y"] += dy
        node["data"].update(group)
    sequence = ([board] if board else []) + nodes
    for source, target in zip(sequence, sequence[1:]):
        cable = target is load
        result["edges"].append(dict(
            id="e-" + uuid4().hex[:12], source=source["id"], target=target["id"],
            name=course + (" · Kabel" if cable else " · Intern forbindelse"),
            data=dict(group, kind="cable" if cable else "wire"),
        ))
    result["nodes"].extend(nodes)
    return validate_project(result), contactor["id"]


def edit_controller(project, uid, values):
    result = deepcopy(project)
    contact = next((n for n in result["nodes"] if n["id"] == uid and n["kind"] == "contactor"), None)
    if not contact or "motor_controller" not in contact["data"]:
        raise ValueError("Velg kontaktoren i skuffen.")
    old = contact["data"]["motor_controller"]
    settings = _settings(dict(values, course=values.get("course", old["course"]), mode=old["mode"]))
    if contact["name"] == _caption(old):
        contact["name"] = _caption(settings)
    if old["course"] != settings["course"]:
        for obj in result["nodes"] + result["edges"]:
            data = obj["data"]
            if data.get("starter_contactor_id") != uid or data.get("course_no") != old["course"]:
                continue
            data["course_no"] = settings["course"]
            if not data.get("tag") and obj.get("name", "").startswith(old["course"] + " · "):
                obj["name"] = settings["course"] + obj["name"][len(old["course"]):]
    contact["data"]["motor_controller"] = settings
    return validate_project(result)


class DrawerDialog(tk.Toplevel):
    def __init__(self, app, board, contact):
        super().__init__(app.root)
        self.board = board
        self.project = app.project
        self.contact = contact
        self.result = None
        self.title("Motorstyring i skuff" if contact else "Motorstarter og feeder")
        self.transient(app.root)
        place_dialog(self, app.root, (895, 600), (590, 400))
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.strip = tk.Canvas(self, height=90, bg="#163341", highlightthickness=0)
        self.strip.grid(sticky="ew")
        self.strip.bind("<Configure>", self.preview)
        self.book = ttk.Notebook(self)
        self.book.grid(row=1, column=0, sticky="nsew", padx=10, pady=10)
        self.fields = {}
        self.controls = {}
        self.panels = []
        self.defaults = self.initial_values()
        self.assembly = self.tab("Skuff")
        self.control = self.tab("Styring og vern")
        main = self.group(self.assembly, "Oppbygging", 0)
        device = self.group(self.assembly, "Motorstyring", 1)
        self.add(main, "course", "Kursnummer")
        self.add(main, "mode", "Skufftype", (DIRECT, FEEDER), locked=bool(contact))
        self.add(main, "drawer", "Skuffnummer")
        if not contact:
            self.add(main, "protection", "Kortslutningsvern", tuple(PROTECTION))
            self.add(main, "load_tag", "Identifikasjon av last")
            self.add(main, "power_kw", "Tilført effekt (kW)")
            self.add(main, "pf", "Effektfaktor, cos φ")
        self.add(main, "reference", "Innstillingsreferanse")
        self.add(device, "profile", "Styreenhet", tuple(PROFILES))
        self.add(device, "sensing", "Strømmåling", (UNKNOWN, "Direkte", "Målemodul", "Ekstern strømtrafo"))
        self.add(device, "current_a", "Merkestrøm (A)")
        self.add(device, "measuring_unit", "Modul / omsetning")
        self.add(device, "bus", "Kommunikasjon", (UNKNOWN, "PROFINET", "PROFIBUS", "Modbus", "EtherNet/IP", "Annen"))
        self.add(device, "address", "Adresse")
        self.hint = ttk.Label(device, foreground="#27576c", wraplength=335)
        self.hint.grid(columnspan=2, sticky="w", pady=8)
        drive = self.group(self.control, "Styre- og verndata", 0)
        self.add(drive, "trip_class", "Utløserklasse", (UNKNOWN, "5", "10", "20", "30", "40"))
        self.add(drive, "ptc", "Termistor (PTC)", (UNKNOWN, "Av", "Varsel", "Utkobling"))
        self.add(drive, "feedback", "Tilbakemelding", (UNKNOWN, "Hjelpekontakt", "Strømmåling", "Av"))
        self.add(drive, "feedback_s", "Tilbakemelding (s)")
        self.add(drive, "cooling_s", "Kjøletid (s)")
        self.add(drive, "bus_failure", "Ved kommunikasjonsfeil", (UNKNOWN, "Stopp", "Behold tilstand"))
        self.add(drive, "external", "Eksternt jordfeilrelé", (UNKNOWN, "Ja", "Nei"))
        self.add(drive, "external_ma", "Jordfeilstrøm (mA)")
        self.add(drive, "external_s", "Forsinkelse (s)")
        limits = self.group(self.control, "Utkoblingsgrenser", 1)
        for key, name in (("locked", "Blokkert rotor"), ("high", "Høy strøm"), ("low", "Lav strøm")):
            self.add(limits, key, name, (UNKNOWN, "Aktiv", "Av"))
            self.add(limits, key + "_pct", "Grense (% av merkestrøm)")
            self.add(limits, key + "_s", "Forsinkelse (s)")
        footer = ttk.Frame(self, padding=(12, 0, 12, 10))
        footer.grid(row=2, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        self.message = ttk.Label(footer, wraplength=440, foreground="#516673")
        self.message.grid(row=0, column=0, sticky="w")
        ttk.Button(footer, text="Avbryt", command=self.destroy).grid(row=0, column=1, padx=6)
        self.confirm = ttk.Button(footer, text="Lagre innstillinger" if contact else "Sett inn skuff", command=self.accept)
        self.confirm.grid(row=0, column=2)
        for key in ("mode", "profile", "course", "sensing", "external", "locked", "high", "low", "feedback",
                    "measuring_unit", "protection", *NUMERIC):
            if key in self.fields:
                self.fields[key].trace_add("write", self.update_fields)
        for pane in self.panels:
            pane.bind_fields()
        self.bind("<Escape>", lambda event: self.destroy())
        self.previous_profile = self.fields["profile"].get()
        self.profile_drafts = {}
        self.update_fields()

    def initial_values(self):
        if self.contact:
            return dict(self.contact["data"]["motor_controller"])
        from editor_actions import next_course_number
        course = next_course_number(self.project, self.board["id"]) if self.board else ""
        if not course:
            used = {obj["data"].get("course_no") for obj in self.project["nodes"]}
            number = 1
            while f"-F{number:02d}" in used:
                number += 1
            course = f"-F{number:02d}"
        return dict(course=course, mode=DIRECT, profile=ABB, sensing="Direkte", protection="Smeltesikring")

    def tab(self, title):
        pane = ScrollableForm(self.book)
        self.book.add(pane, text=title)
        self.panels.append(pane)
        for col in range(2):
            pane.content.columnconfigure(col, weight=1, uniform="drawer")
        return pane.content

    @staticmethod
    def group(parent, title, col):
        group = ttk.LabelFrame(parent, text=title, padding=10)
        group.grid(row=0, column=col, sticky="new", padx=6, pady=9)
        group.columnconfigure(1, weight=1)
        return group

    def add(self, group, key, label, options=(), *, locked=False):
        default = self.defaults.get(key, UNKNOWN if options else "")
        value = str(default).replace(".", ",") if isinstance(default, float) else str(default)
        var = self.fields[key] = tk.StringVar(self, value)
        row = group.grid_size()[1]
        title = ttk.Label(group, text=label)
        title.grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
        if options:
            control = ttk.Combobox(group, textvariable=var, state="readonly", values=options,
                                   width=25 if key == "profile" else 12)
        else:
            control = ttk.Entry(group, textvariable=var, width=12)
        if locked:
            control.state(["disabled"])
        control.grid(row=row, column=1, sticky="ew", pady=4)
        self.controls[key] = (title, control)

    def update_fields(self, *_):
        profile = self.fields["profile"].get()
        if profile != self.previous_profile:
            keys = ["sensing", "bus", "address", "measuring_unit"]
            keys.extend(k for k, (_, widget) in self.controls.items() if widget.master.master is self.control)
            self.profile_drafts[self.previous_profile] = {k: self.fields[k].get() for k in keys}
            self.previous_profile = profile
            defaults = self.profile_drafts.get(profile, {
                "sensing": "Direkte" if PROFILES[profile][2] else "Målemodul",
                "bus": "Modbus" if profile == SCHNEIDER else UNKNOWN,
            })
            for key in keys:
                empty = UNKNOWN if isinstance(self.controls[key][1], ttk.Combobox) else ""
                if key == "trip_class" and profile != ABB:
                    empty = ""
                self.fields[key].set(defaults.get(key, empty))
        self.controls["bus"][1].configure(state="disabled" if profile == SCHNEIDER else "readonly")
        self.controls["sensing"][1].configure(values=(UNKNOWN, "Direkte" if PROFILES[profile][2] else "Målemodul",
                                                     "Ekstern strømtrafo"))
        self.controls["trip_class"][1].configure(
            state="readonly" if profile == ABB else "normal",
            values=(UNKNOWN, "5", "10", "20", "30", "40") if profile == ABB else (UNKNOWN,))
        self.hint.configure(text=PROFILES[profile][1])
        motor = self.fields["mode"].get() == DIRECT
        visible = {"measuring_unit": self.fields["sensing"].get() in ("Målemodul", "Ekstern strømtrafo"),
                   "locked": motor, "ptc": motor, "cooling_s": motor,
                   "feedback_s": self.fields["feedback"].get() in ("Hjelpekontakt", "Strømmåling")}
        for key in ("high", "low", "locked", "external"):
            enabled = self.fields[key].get() in ("Ja", "Aktiv") and (motor or key != "locked")
            visible[key + "_s"] = enabled
            visible[key + ("_ma" if key == "external" else "_pct")] = enabled
        for key, show in visible.items():
            for widget in self.controls[key]:
                if show:
                    widget.grid()
                else:
                    widget.grid_remove()
        for key in ("current_a", "course", "power_kw", "pf", "measuring_unit", "high_pct", "low_pct", "locked_pct",
                    "high_s", "low_s", "locked_s", "external_s", "external_ma", "feedback_s"):
            if key in self.controls:
                self.controls[key][0].configure(foreground="#aa361d" if not self.fields[key].get().strip() else "#203a47")
        self.message.configure(text="Styredata dokumenterer skuffen. Velg vern og kabel i de enkelte kursvinduene.",
                               foreground="#516673")
        self.preview()

    def preview(self, *_):
        from circuit_editor import NAVY, _symbol
        canvas = self.strip
        canvas.delete("all")
        w = canvas.winfo_width()
        if w < 50:
            return
        load = "motor" if self.fields["mode"].get() == DIRECT else "load"
        if self.contact:
            # Show the actual adjacent apparatus, also after a partial copy or rewiring.
            from engineering import state_of, SWITCHES
            from equipment_types import component_caption
            nodes = {n["id"]: n for n in self.project["nodes"]}
            def neighbour(before):
                key, other = ("target", "source") if before else ("source", "target")
                adjacent = [e[other] for e in self.project["edges"] if e[key] == self.contact["id"]]
                return nodes[adjacent[0]] if len(adjacent) == 1 else None
            stages = [neighbour(True), self.contact, neighbour(False)]
            for i, obj in enumerate(stages):
                if not obj:
                    continue
                x = w * (1 + 2 * i) / 6
                if i == 0:
                    canvas.create_line(x + 29, 35, w/2 - 29, 35, fill="#b6d5e4", width=2)
                elif i == 2:
                    canvas.create_line(w/2 + 29, 35, x - 29, 35, fill="#b6d5e4", width=2)
                status = state_of(self.project, obj) if obj["kind"] in SWITCHES else "closed"
                _symbol(canvas, x, 35, obj, "#ffc070" if i == 1 else "white", (), status)
                title = component_caption(obj["kind"], obj["data"])
                if i == 1:
                    title = self.fields["profile"].get()
                tag = (obj["data"].get("tag") or obj["data"].get("course_no")) if i != 1 else None
                if tag:
                    title = str(tag) + " · " + title
                canvas.create_text(x, 70, fill="white", text=title, width=w * .30, justify="center")
            return
        protect = self.fields["protection"].get()
        positions = [w * t for t in (0.1, 0.34, 0.62, 0.89)]
        for a, b in zip(positions, positions[1:]):
            canvas.create_line(a + 29, 35, b - 29, 35, fill="#b6d5e4", width=2)
        station = self.board["name"] if self.board else "Fri tilkobling"
        stages = (("board", station), ("breaker", protect), ("contactor", PROFILES[self.fields["profile"].get()][0]),
                  (load, DRAW_TOOLS[load]))
        for x, (kind, title) in zip(positions, stages):
            if kind == "board" and not self.board:
                canvas.create_oval(x + 22, 32, x + 28, 38, fill=NAVY, outline="white")
            else:
                data = {"device_class": protect} if kind == "breaker" else {}
                _symbol(canvas, x, 35, {"kind": kind, "data": data}, "#ffc070" if kind == "contactor" else "white",
                        (), "closed")
            canvas.create_text(x, 72, fill="white", text=title[:22], width=w * 0.2)

    def accept(self):
        values = {k: var.get().strip() for k, var in self.fields.items() if self.controls[k][1].winfo_manager()}
        try:
            if self.contact:
                uid = self.contact["id"]
                self.result = (edit_controller(self.project, uid, values), uid)
            else:
                self.result = create_drawer(self.project, values, self.board["id"] if self.board else None)
        except ValueError as exc:
            self.message.configure(text=str(exc), foreground="#aa361d")
            return
        self.destroy()


def open_starter(app):
    if app.is_reader():
        app.note("Reserver prosjektet for å redigere en skuff.")
        return
    if not app.inspector.flush():
        return
    item = app.item()
    board = item if item and item.get("kind") == "board" else None
    contact = controller_for(app.project, item)
    dialog = DrawerDialog(app, board, contact)
    dialog.grab_set()
    app.root.wait_window(dialog)
    if dialog.result is None:
        return
    candidate, uid = dialog.result
    if candidate == app.project or app.record() is False:
        return
    app.project = candidate
    app.selection = ("node", uid)
    app.tool = "select"
    app.drawing.set_tool("select")
    app.update_all()
    app.drawing.reveal(app.selection, focus=True)
    app.note("Skuff oppdatert." if contact else "Skuff lagt inn. Velg et av symbolene og åpne skuffen for å endre styringen.")
