"""Voltverk – lokal tegning og kontroll av elektriske fordelingsnett."""

import copy
import csv
import json
import os
import tempfile
import sys
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from uuid import uuid4

from localization import set_language, tr
from native_layout import show_tree_labels, ui_font
from drawing import Drawing
from ribbon_icons import icon
from result_values import requirement, quantity
from engineering import evaluate, active_edges
from equipment_types import DRAW_TOOLS, NAMES, PREFIX, draw_component, remap_node_references
from editor_actions import EditorMixin, find_object, next_course_number, shift_route
from inspector import Inspector, CRITERIA
from project import example_project, load_project, new_project
from project_sessions import ProjectSession, ReservationError
from project_history_ui import HistoryMixin, disable_inputs

BASE = Path(__file__).resolve().parent
PAPER, WHITE, INK, MUTED, LINE = "#f1f4f5", "#ffffff", "#1b303b", "#526975", "#d4dfe3"
DARK, LIGHT = "#182b36", "#e6eef1"
FONT = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
STATUS = {
    "pass": "Innenfor",
    "fail": "Avvik",
    "pending": "Mangler grunnlag",
    "skipped": "Utelatt",
    "calculated": "Beregnet",
}
FILES = [("Voltverk-prosjekt", "*.voltverk"), ("JSON-prosjekt", "*.json"), ("Alle filer", "*")]


def identity(prefix):
    return prefix + "-" + uuid4().hex[:12]


def light_label(parent, text, **kwargs):
    return tk.Label(parent, text=tr(text), bg=WHITE, fg=INK, font=(FONT, 10), **kwargs)


class App(HistoryMixin, EditorMixin):
    def __init__(self, root, *, first_start=False):
        self.root = root
        assets = Path(__file__).resolve().parent / "assets"
        self.logo = tk.PhotoImage(master=root, file=str(assets / "voltverk-32.png"))
        small_logo = tk.PhotoImage(master=root, file=str(assets / "voltverk-16.png"))
        root.iconphoto(True, self.logo, small_logo)
        root.title("Voltverk")
        root.geometry(
            f"{min(1420, root.winfo_screenwidth() - 26)}x{min(875, root.winfo_screenheight() - 80)}"
        )
        root.minsize(920, 600)
        root.option_add("*Font", (FONT, 10))
        root.option_add("*tearOff", False)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(
            ".",
            font=(FONT, 10),
            background=WHITE,
            foreground=INK,
            bordercolor=LINE,
            lightcolor=WHITE,
            darkcolor=LINE,
            troughcolor=PAPER,
        )
        style.configure("TEntry", fieldbackground=WHITE, padding=4)
        style.configure("TButton", background=PAPER, padding=(8, 4))
        style.map("TButton", background=[("pressed", "#d5e8ed"), ("active", LIGHT)])
        style.configure("TNotebook", background=PAPER, borderwidth=0, tabmargins=(2, 2, 2, 0))
        style.configure("TNotebook.Tab", padding=(9, 5), background=PAPER, foreground=MUTED)
        style.map("TNotebook.Tab", background=[("selected", WHITE), ("active", LIGHT)],
                  foreground=[("selected", "#075968")])
        style.configure("TLabelframe", bordercolor=LINE, relief="solid", borderwidth=1)
        style.configure("TLabelframe.Label", foreground="#175264", font=(FONT, 9, "bold"))
        style.configure("TCheckbutton", padding=(2, 2))
        style.configure("TRadiobutton", padding=(2, 2))
        style.configure("TCombobox", fieldbackground=WHITE)
        style.configure("Vertical.TScrollbar", background="#d0dbe0", arrowsize=11, borderwidth=0)
        style.configure(
            "Treeview",
            background=WHITE,
            fieldbackground=WHITE,
            foreground=INK,
            rowheight=max(26, ui_font(root).metrics("linespace") + 6),
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading", background=PAPER, foreground=MUTED, font=(FONT, 9, "bold"), relief="flat"
        )
        style.map("Treeview", background=[("selected", "#d9eaf0")], foreground=[("selected", INK)])
        self.path = None
        self.selection = None
        self.history, self.future = [], []
        self.results = []
        self.checking = False
        self.tool = "select"
        self.tool_buttons = {}
        self.report_rows = {}
        self.palette_drag = None
        config = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        self.preference_file = config / "Voltverk" / "visning.json"
        try:
            saved = json.loads(self.preference_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            saved = {}
        if not isinstance(saved, dict):
            saved = {}
        from app_settings import configure_preferences, initial_project, preferences
        from ribbon import Ribbon

        raw = saved.get("program", {})
        program = preferences(raw)
        welcome = first_start and not program["setup_complete"]
        if welcome:
            from first_run import setup
            program = setup(root, raw)
        set_language(program["language"])
        self.state_text = tk.StringVar(root, tr("Velg et symbol, eller dra en forbindelse mellom to tilkoblingspunkter."))
        self.status_filter = tk.StringVar(root, tr("Alle resultater"))
        self.project = initial_project(program)
        self.clean = copy.deepcopy(self.project)
        self.start_sessions(saved)
        self.show_properties = tk.BooleanVar(root, value=saved.get("egenskapspanel") is True)
        self.help_bubbles = tk.BooleanVar(root, value=saved.get("felthjelp") is not False)
        root.option_add("*fieldHelp", "true" if self.help_bubbles.get() else "false")
        self.arc_window = None
        self._menus()
        self.ribbon = Ribbon(self, saved.get("ribbon", {}), icon)
        self._workspace()
        configure_preferences(self, program)
        if welcome and program["setup_complete"]:
            self.save_view_preferences()
        self._bindings()
        self.init_editor()
        self.update_all()
        self._initial_fit = root.after_idle(self.drawing.fit)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Destroy>", lambda event: self.end_session() if event.widget is root else None, add="+")

    def _menus(self):
        menubar = tk.Menu(self.root)

        def menu(label, commands):
            m = tk.Menu(menubar, tearoff=False)
            for item in commands:
                if item is None:
                    m.add_separator()
                else:
                    name, fn, *shortcut = item
                    m.add_command(label=tr(name), command=fn, accelerator=shortcut[0] if shortcut else "")
            menubar.add_cascade(label=tr(label), menu=m)

        menu(
            "Fil",
            [
                ("Nytt prosjekt…", self.new, "Ctrl+N"),
                ("Åpne prosjekt…", self.open, "Ctrl+O"),
                ("Felles prosjektmappe…", self.shared_catalogue),
                ("Sett inn nett fra fil…", self.insert_network),
                ("Importer Febdok som nytt anlegg…", lambda: self.import_febdok("new")),
                ("Importer Febdok til dette anlegget…", lambda: self.import_febdok("merge")),
                ("Importer kursliste fra Excel eller CSV…", self.import_csv),
                None,
                ("Lagre", self.save, "Ctrl+S"),
                ("Lagre som…", lambda: self.save(True)),
                ("Reserver for redigering", self.reserve_current),
                ("Frigi reservasjon", self.release_current),
                ("Prosjektnavn…", self.rename_project),
                None,
                ("Rapport og utskrift…", self.report, "Ctrl+P"),
                None,
                ("Åpne tegneeksempel", self.example),
                ("Åpne beregningseksempel…", self.open_example),
                ("Innstillinger…", self.settings),
                ("Avslutt", self.close),
            ],
        )
        menu(
            "Vis",
            [
                ("Finn objekt eller kurs…", self.find, "Ctrl+F"),
                ("Tilpass tegning", lambda: self.visible_drawing.fit(), "F"),
                ("Zoom inn", lambda: self.visible_drawing.zoom_by(1.2)),
                ("Zoom ut", lambda: self.visible_drawing.zoom_by(1 / 1.2)),
            ],
        )
        menu(
            "Hjelp",
            [
                ("Brukerveiledning", self.guide),
                ("Faggrunnlag", lambda: webbrowser.open((BASE / "Faggrunnlag.html").as_uri())),
                ("Importmerknader", self.import_notes),
                ("Om Voltverk…", lambda: messagebox.showinfo(tr("Om Voltverk"), "Voltverk 2026.12.7 · " + tr("Tidlig utgave") + "\n" + tr("Prosjektformat 2"), parent=self.root)),
            ],
        )
        view = menubar.nametowidget(menubar.entrycget(tr("Vis"), "menu"))
        view.add_checkbutton(label=tr("Vis egenskapspanelet"), variable=self.show_properties, command=self.toggle_properties)
        view.add_checkbutton(
            label=tr("Vis hjelpetekst ved musepekeren"),
            variable=self.help_bubbles,
            command=self.toggle_help,
        )
        self.root.config(menu=menubar)

    def _workspace(self):
        bottom = tk.Frame(self.root, bg=DARK, padx=12, pady=4)
        bottom.pack(side="bottom", fill="x")
        tk.Label(
            bottom, textvariable=self.state_text, bg=DARK, fg="#e4eef2", anchor="w", font=(FONT, 9)
        ).pack(side="left", fill="x", expand=True)
        self.count = tk.Label(bottom, bg=DARK, fg="#c9d6dc", font=(FONT, 9))
        self.count.pack(side="right")
        shell = tk.PanedWindow(
            self.root, orient="horizontal", opaqueresize=False, sashwidth=5, bg=LINE, borderwidth=0
        )
        shell.pack(fill="both", expand=True)
        self.shell = shell
        left = tk.Frame(shell, bg=WHITE)
        shell.add(left, width=270 if self.root.winfo_screenwidth() >= 1280 else 220,
                  minsize=145, stretch="never")
        tree_header = tk.Frame(left, bg=WHITE)
        tree_header.pack(fill="x", padx=9, pady=(6, 5))
        light_label(tree_header, "Prosjekttre", anchor="w").pack(side="left")
        ttk.Button(tree_header, text=tr("Finn…"), command=self.find).pack(side="right")
        ttk.Style(left).configure("Project.Treeview", indent=11, font=(FONT, 9))
        self.objects = ttk.Treeview(left, show="tree", selectmode="browse", height=5, style="Project.Treeview")
        self.objects.tag_configure("connection", foreground=MUTED)
        self.objects.column("#0", width=140, stretch=True)
        show_tree_labels(self.objects, self.help_bubbles.get)
        object_x = ttk.Scrollbar(left, orient="horizontal", command=self.objects.xview)
        object_x.pack(side="bottom", fill="x")
        self.objects.configure(xscrollcommand=object_x.set)
        scrollbar = ttk.Scrollbar(left, orient="vertical", command=self.objects.yview)
        scrollbar.pack(side="right", fill="y")
        self.objects.configure(yscrollcommand=scrollbar.set)
        self.objects.pack(fill="both", expand=True, padx=3, pady=(0, 6))
        self.objects.bind("<<TreeviewSelect>>", self.object_selected)

        center = tk.PanedWindow(
            shell, orient="vertical", opaqueresize=False, sashwidth=5, bg=LINE, borderwidth=0
        )
        shell.add(center, minsize=365, stretch="always")
        work = tk.Frame(center, bg=WHITE)
        center.add(work, minsize=180, stretch="always")
        tab = self.view_bar(work)
        self.arc_button = tab.switch
        zoom = tk.Frame(tab, bg="#e7edf0")
        zoom.pack(side="right", padx=5)
        self.zoom_text = tk.Label(zoom, text="100 %", bg="#e7edf0", fg=MUTED, font=(FONT, 9))
        self.zoom_text.pack(side="left", padx=4)
        for title, factor in [("−", 1 / 1.2), ("+", 1.2)]:
            tk.Button(
                zoom,
                text=title,
                bg="#e7edf0",
                fg=INK,
                relief="flat",
                width=2,
                command=lambda f=factor: self.drawing.zoom_by(f),
            ).pack(side="left")
        self.drawing = Drawing(work, self.select, self.move, self.add, self.connect, self.note)
        self.drawing.on_route = self.change_route
        self.drawing.on_rotate = self.rotate_selection
        self.drawing.pack(fill="both", expand=True)
        self.drawing.bind(
            "<<DrawingZoom>>", lambda e: self.zoom_text.configure(text=f"{self.drawing.zoom:.0%}")
        )
        dock = tk.Frame(center, bg=WHITE)
        self.center, self.results_dock = center, dock
        self._results_height = 158
        bar = tk.Frame(dock, bg=WHITE)
        bar.pack(fill="x", padx=9, pady=5)
        light_label(bar, "Kontrollresultater").pack(side="left")
        ttk.Button(bar, text=tr("Kursender…"), command=self.end_results).pack(side="left", padx=6)
        filt = ttk.Combobox(
            bar,
            state="readonly",
            textvariable=self.status_filter,
            values=[tr(v) for v in ("Alle resultater", "Avvik", "Mangler grunnlag", "Innenfor", "Beregnet", "Utelatt")],
            width=16,
        )
        ttk.Button(bar, text=tr("Lukk"), command=self.drawing_mode).pack(side="right", padx=(5, 0))
        ttk.Button(bar, text=tr("Vurder tiltak…"), command=self.fix).pack(side="right", padx=(4, 0))
        filt.pack(side="right")
        filt.bind("<<ComboboxSelected>>", lambda e: self.fill_results())
        self.result_list = ttk.Treeview(
            dock,
            columns=("status", "obj", "check", "basis", "actual", "limit"),
            show="headings",
            selectmode="browse",
            height=3,
        )
        for key, title, width in [
            ("status", "Status", 122),
            ("obj", "Objekt", 105),
            ("check", "Kontroll", 165),
            ("basis", "Kravgrunnlag", 150),
            ("actual", "Verdi", 104),
            ("limit", "Grense", 90),
        ]:
            self.result_list.heading(key, text=tr(title), anchor="w")
            self.result_list.column(key, width=width, minwidth=55, stretch=True)
        self.result_list.tag_configure("fail", foreground="#aa3225")
        self.result_list.tag_configure("pending", foreground="#9d351d", background="#fff6f2")
        self.result_list.tag_configure("pass", foreground="#276252")
        hbar = ttk.Scrollbar(dock, orient="horizontal", command=self.result_list.xview)
        hbar.pack(side="bottom", fill="x")
        self.result_list.configure(xscrollcommand=hbar.set)
        sb = ttk.Scrollbar(dock, orient="vertical", command=self.result_list.yview)
        sb.pack(side="right", fill="y")
        self.result_list.configure(yscrollcommand=sb.set)
        self.result_list.pack(fill="both", expand=True)
        self.result_list.bind("<<TreeviewSelect>>", self.result_selected)
        self.result_list.bind("<Double-Button-1>", lambda e: self.fix())
        self.inspector = Inspector(shell, self.apply, self.note)
        self.inspector.set_tooltips(self.help_bubbles.get())
        self.inspector.on_cable_table = self.cable_table
        self.inspector.on_circuit_editor = self.open_circuit
        self.inspector.on_coordination = self.current_chart
        self.inspector.on_equipment = self.equipment
        self.inspector.on_upstream = self.upstream
        self.inspector.on_norm_basis = lambda: self.open_circuit("Normgrunnlag")
        self.property_width = 305
        if self.show_properties.get():
            shell.add(self.inspector, width=self.property_width, minsize=255, stretch="never")

    def toggle_properties(self):
        if self.show_properties.get():
            self.shell.add(self.inspector, width=self.property_width, minsize=255, stretch="never")
            self.refresh_inspector()
        else:
            if not self.inspector.flush():
                self.show_properties.set(True)
                return
            self.property_width = max(255, self.inspector.winfo_width())
            self.shell.forget(self.inspector)
            self.inspector.show(self.project, None, [])
        self.save_view_preferences()

    def toggle_help(self):
        enabled = self.help_bubbles.get()
        self.root.option_add("*fieldHelp", "true" if enabled else "false")
        self.inspector.set_tooltips(enabled)
        self.save_view_preferences()

    def save_view_preferences(self):
        temporary = None
        try:
            self.preference_file.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", dir=self.preference_file.parent, delete=False, encoding="utf-8") as stream:
                temporary = Path(stream.name)
                json.dump({"egenskapspanel": self.show_properties.get(), "felthjelp": self.help_bubbles.get(),
                           "prosjektmappe": self.catalogue_folder,
                           "program": self.preferences, "ribbon": self.ribbon.preferences()}, stream)
            temporary.replace(self.preference_file)
        except OSError:
            self.note("Visningen er endret for denne økten. Innstillingen kunne ikke lagres.")
        finally:
            if temporary is not None and temporary.exists():
                try:
                    temporary.unlink()
                except OSError:
                    pass

    def refresh_inspector(self):
        if self.show_properties.get():
            self.inspector.show(self.project, self.selection, self.results)
            if self.is_reader():
                disable_inputs(self.inspector.body)

    def _bindings(self):
        for seq, fn in [
            ("<Control-s>", self.save),
            ("<Control-o>", self.open),
            ("<Control-n>", self.new),
            ("<Control-f>", self.find),
            ("<F5>", lambda: self.arc_window.refresh() if self.arc_window else self.run_checks()),
            ("<Control-p>", self.report),
        ]:
            self.root.bind(seq, lambda e, f=fn: (f(), "break")[1])
        shortcuts = {
            "<Control-z>": self.undo,
            "<Control-y>": self.redo,
            "<Control-d>": self.duplicate,
            "<Delete>": self.delete,
            "<Escape>": lambda: self.set_tool("select"),
            "r": self.rotate_selection,
            "v": lambda: self.set_tool("select"),
            "c": lambda: self.set_tool("connect"),
            "f": lambda: self.visible_drawing.fit(),
        }
        for seq, fn in shortcuts.items():

            def run(e, f=fn):
                if e.widget.winfo_class() not in (
                    "Entry",
                    "TEntry",
                    "Text",
                    "TCombobox",
                    "Spinbox",
                    "TSpinbox",
                ):
                    if self.arc_window and f not in (self.undo, self.redo):
                        if e.keysym == "Escape":
                            self.show_diagram()
                        elif e.keysym == "f":
                            self.arc_window.drawing.fit()
                    else:
                        f()
                    return "break"

            self.root.bind(seq, run)

    def note(self, text):
        self.state_text.set(tr(text))

    def record(self):
        if self.is_reader():
            self.note("Lesetilgang. Velg Fil → Reserver for redigering for å endre prosjektet.")
            return False
        self.history.append((copy.deepcopy(self.project), tuple(self.selected_items)))
        del self.history[:-70]
        self.future.clear()

    def item(self, selection=None):
        selected = selection or self.selection
        if not selected or selected[0] not in ("node", "edge"):
            return None
        collection = self.project["nodes" if selected[0] == "node" else "edges"]
        return next((obj for obj in collection if obj["id"] == selected[1]), None)

    def view_bar(self, parent, study=False):
        bar = tk.Frame(parent, bg="#e7edf0", height=37)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        for name, active, action in (("Enlinjeskjema", not study, self.show_diagram),
                                     ("Hendelsesenergi", study, self.open_arc_study)):
            if active:
                widget = tk.Label(bar, text=tr(name), bg=WHITE, fg=INK, font=(FONT, 10, "bold"), padx=10)
            else:
                widget = bar.switch = tk.Button(bar, text=tr(name), command=action, bg="#e7edf0",
                    fg="#006579", font=(FONT, 10), activebackground="#d2e7ed", cursor="hand2",
                    bd=0, relief="flat", padx=9, highlightbackground="#e7edf0")
            widget.pack(side="left", fill="y", pady=(4, 0), padx=(4, 0))
        return bar

    @property
    def visible_drawing(self):
        return self.arc_window.drawing if self.arc_window else self.drawing

    def show_diagram(self):
        if self.arc_window is not None:
            self.arc_window.close()
        self.drawing.focus_set()

    def arc_limit(self):
        from arc_flash_ui import configure_project, enabled
        return configure_project(self, activate=not enabled(self.project))

    def arc_site(self):
        self.open_arc_study()
        if self.arc_window is not None:
            self.arc_window.book.select(0)
            if self.arc_window.edit_site() is None:
                messagebox.showinfo(tr("Studiegrunnlag"), tr("Velg en tavle eller et vern i enlinjeskjemaet."), parent=self.root)

    def arc_all(self):
        self.open_arc_study()
        if self.arc_window is not None:
            self.arc_window.book.select(self.arc_window.overview)
            self.arc_window.run_all()

    def arc_export(self):
        self.open_arc_study()
        if self.arc_window is not None:
            if self.arc_window.uid not in self.arc_window.sites:
                messagebox.showinfo(tr("Tidsgrunnlag"), tr("Velg et arbeidssted i studien først."), parent=self.root)
                return
            self.arc_window.export_catalogue_times()

    def open_arc_study(self):
        from arc_flash_ui import open_study
        return open_study(self)

    def update_all(self):
        self.refresh_editor()
        self.results = self.calculate() if self.checking else []
        self.drawing.set_checks(self.results)
        self.fill_results()
        self.refresh_inspector()
        self.set_tool_style()
        self.update_title()
        from arc_flash_ui import refresh_module
        refresh_module(self)

    def update_title(self):
        dirty = self.project != self.clean
        name = self.project["name"]
        if not self.path and name == "Nytt prosjekt":
            name = tr("Nytt prosjekt")
        name += " *" if dirty else ""
        if self.is_reader():
            name += " · " + tr("Lesetilgang")
        if self.session and self.session.history["revisions"]:
            name += " · Rev. " + self.session.history["revisions"][-1]["label"]
        self.root.title(name + " — Voltverk")
        self.ribbon.refresh(name)
        self.count.configure(
            text=tr("{nodes} symboler   ·   {edges} forbindelser",
                    nodes=len(self.project["nodes"]), edges=len(self.project["edges"]))
        )

    def sync_selection(self):
        return self.editor_sync_tree()

    def object_selected(self, event):
        return self.editor_tree_selected(event)

    def fill_results(self):
        self.result_list.delete(*self.result_list.get_children())
        self.report_rows = {}
        visible = str(self.results_dock) in map(str, self.center.panes())
        if not self.checking:
            if visible:
                self._results_height = max(100, self.results_dock.winfo_height())
                self.center.forget(self.results_dock)
            return
        if not visible:
            self.center.add(self.results_dock, height=self._results_height, minsize=68, stretch="never")
        lookup = {
            (scope, obj["id"]): obj
            for scope, collection in (("node", "nodes"), ("edge", "edges"))
            for obj in self.project[collection]
        }
        for r in self.results:
            status = tr(STATUS[r["status"]])
            if self.status_filter.get() not in (tr("Alle resultater"), status):
                continue
            item = lookup.get((r["scope"], r["id"]))
            name = (item.get("data", {}).get("tag") or item.get("name") or item["id"]) if item else tr("Prosjekt")
            row = self.result_list.insert(
                "",
                "end",
                values=(
                    status,
                    name,
                    tr(r["title"]),
                    tr(requirement(r)),
                    quantity(r, "actual"),
                    quantity(r, "limit"),
                ),
                tags=(r["status"],),
            )
            self.report_rows[row] = r

    def result_selected(self, event):
        ids = self.result_list.selection()
        if ids and ids[0] in self.report_rows:
            r = self.report_rows[ids[0]]
            if r["scope"] in ("node", "edge"):
                selection = (r["scope"], r["id"])
                if not self.select(selection):
                    return
                self.drawing.reveal(selection, focus=True)
            self.note(r["detail"])

    def select(self, selection):
        return self.editor_select(selection)

    def find(self):
        if self.arc_window:
            self.show_diagram()
        if not self.inspector.flush():
            return
        selection = find_object(self.root, self.project)
        if selection and self.select(selection):
            self.drawing.reveal(selection, focus=True)

    def apply(self, selection, name, data):
        obj = self.item(selection)
        if obj is None:
            return False
        if data == obj["data"] and name == obj.get("name", ""):
            return True
        from protection_picker import invalidate_replaced_time_bindings

        if self.record() is False:
            return False
        invalidate_replaced_time_bindings(self.project, obj, data)
        obj["data"] = data
        if name or "name" in obj:
            obj["name"] = name
        self.update_all()
        return True

    def set_tool_style(self):
        self.ribbon.highlight()

    def choose_scenario(self, name):
        from project_options import activate_scenario

        activate_scenario(self, name)
        self.update_title()

    def settings(self):
        from app_settings import edit_preferences

        edit_preferences(self)

    def motor_starter(self):
        from motor_starter import open_starter

        open_starter(self)

    def set_tool(self, tool):
        if self.arc_window:
            self.show_diagram()
        if not self.inspector.flush():
            return
        if self.is_reader() and tool not in ("select", "pan"):
            self.note("Reserver anlegget fra Fil-menyen for å tegne.")
            return
        self.tool = tool
        self.drawing.set_tool(tool)
        self.set_tool_style()
        tips = {
            "select": "Dobbeltklikk for å åpne kursen. Dra et symbol for å flytte det.",
            "connect": "Velg to tilkoblingspunkter. Klikk underveis for knekkpunkt. Alt bytter linjeføring. Esc avbryter.",
            "pan": "Dra på tegneflaten for å panorere.",
        }
        self.note(tips.get(tool, "Klikk i tegningen for å plassere symbolet."))

    def palette_start(self, kind):
        if self.is_reader():
            self.note("Anlegget er åpnet med lesetilgang.")
            return
        self.palette_drag = kind
        self.set_tool(kind)

    def palette_end(self, e, kind):
        if self.palette_drag == kind:
            w = self.root.winfo_containing(e.x_root, e.y_root)
            if w == self.drawing:
                self.drawing.add_at_screen(kind, e.x_root, e.y_root)
        self.palette_drag = None

    def add(self, kind, x, y):
        if kind not in DRAW_TOOLS or not self.inspector.flush():
            return
        identifiers = {n["name"].partition(" · ")[0] for n in self.project["nodes"]}
        stored_kind, data = draw_component(kind)
        title = tr(DRAW_TOOLS[kind])
        prefix = PREFIX[stored_kind]
        i = 1
        while f"{prefix}{i}" in identifiers:
            i += 1
        node = dict(
            id=identity(stored_kind), kind=stored_kind, name=f"{prefix}{i} · {title}", x=x, y=y, data=data
        )
        if self.record() is False:
            return False
        self.project["nodes"].append(node)
        self.selection = ("node", node["id"])
        self.tool = "select"
        self.drawing.set_tool("select")
        self.update_all()
        self.note("Symbol plassert. Trekk en forbindelse, eller legg inn egenskaper når du er klar.")

    def connect_spare(self):
        from spare_feeder import choose_spare

        choose_spare(self)

    def rotate_selection(self, degrees=90):
        if not self.inspector.flush():
            return
        selected = {uid for kind, uid in self.selected_items if kind == "node"}
        if not selected:
            self.note("Velg ett eller flere symboler for å rotere dem.")
            return
        if self.record() is False:
            return
        for node in self.project["nodes"]:
            if node["id"] in selected:
                node["rotation"] = (node.get("rotation", 0) + degrees) % 360
        self.update_all()
        self.note("Symbolene er rotert. R roterer videre.")

    def change_route(self, edge_id, waypoints, routing):
        if not self.inspector.flush():
            return
        edge = self.item(("edge", edge_id))
        if not edge or (edge.get("waypoints", []) == waypoints and edge.get("routing", "orthogonal") == routing):
            return
        if self.record() is False:
            return False
        edge.update(waypoints=[list(point) for point in waypoints], routing=routing)
        self.update_all()

    def _new_connection(self, source, target, kind, points=(), routing="orthogonal"):
        used = {item.get("name") for item in self.project["edges"]}
        prefix = "W" if kind == "cable" else "F"
        i = 1
        while prefix + str(i) in used:
            i += 1
        edge = dict(id=identity("e"), name=prefix + str(i), source=source, target=target, data={"kind": kind})
        if points or routing == "direct":
            edge.update(waypoints=[list(p) for p in points], routing="direct")
        self.project["edges"].append(edge)
        return edge

    def _common_terminal(self, uid, side):
        """Resolve a previous terminal join so later feeds also reach every branch."""
        endpoint, opposite = ("target", "source") if side == "in" else ("source", "target")
        groups = {n["id"] for n in self.project["nodes"] if n.get("terminal_group") == side}
        if groups:
            links = {e[endpoint]: e[opposite] for e in self.project["edges"]
                     if e[opposite] in groups and e["data"].get("kind") == "wire"}
            visited = set()
            while uid in links and uid not in visited:
                visited.add(uid)
                uid = links[uid]
        return uid

    def _join_terminals(self, first, second, side, points, routing):
        # A node models a complete apparatus. A connection to a second input
        # therefore branches before both devices, never through either device.
        from report import terminal_position
        a, b = (self.item(("node", uid)) for uid in (first, second))
        endpoint = "target" if side == "in" else "source"
        if a.get("terminal_group") == side or b.get("terminal_group") == side:
            # Extending a common feed reuses its existing junction.
            joint, peer = first, second
            if a.get("terminal_group") != side:
                joint, peer = second, first
                points = points[::-1]
            for edge in self.project["edges"]:
                if edge[endpoint] == peer:
                    edge[endpoint] = joint
            if side == "in":
                return self._new_connection(joint, peer, "wire", points, routing)
            return self._new_connection(peer, joint, "wire", points[::-1], routing)
        first_pin, last_pin = terminal_position(a, side), terminal_position(b, side)
        if points:
            mid = len(points) // 2
            x, y = points[mid]
            part_a, part_b = points[:mid], points[mid + 1:]
        else:
            part_a, part_b = [], []
            # Extend both port directions so the contact remains visible.
            x = (first_pin[0] + last_pin[0]) / 2
            y = (first_pin[1] + last_pin[1]) / 2
            if routing != "direct":
                x += first_pin[0] - a["x"] + last_pin[0] - b["x"]
                y += first_pin[1] - a["y"] + last_pin[1] - b["y"]
                # Align the dot with a single existing feeder to avoid drawing
                # the last section of the feeder over one of the branches.
                feeds = [e for e in self.project["edges"] if e[endpoint] in (first, second)]
                if side == "in" and len(feeds) == 1 and not feeds[0].get("waypoints"):
                    feed = self.item(("node", feeds[0]["source"]))
                    fx, fy = terminal_position(feed, "out")
                    if first_pin[1] == last_pin[1] and min(first_pin[0], last_pin[0]) < fx < max(first_pin[0], last_pin[0]):
                        x = fx
                        y = (fy + first_pin[1]) / 2
                    elif first_pin[0] == last_pin[0] and min(first_pin[1], last_pin[1]) < fy < max(first_pin[1], last_pin[1]):
                        x = (fx + first_pin[0]) / 2
                        y = fy
        joint = identity("junction")
        self.project["nodes"].append(dict(id=joint, kind="junction", name="Felles tilkobling",
                                          x=x, y=y, terminal_group=side, data={}))
        for edge in self.project["edges"]:
            if edge[endpoint] in (first, second):
                edge[endpoint] = joint
        if side == "in":
            self._new_connection(joint, first, "wire", part_a[::-1], routing)
            return self._new_connection(joint, second, "wire", part_b, routing)
        self._new_connection(first, joint, "wire", part_a, routing)
        return self._new_connection(second, joint, "wire", part_b[::-1], routing)

    def connect(self, source, target, *, length_m=None, source_port="out", target_port="in",
                waypoints=None, routing="orthogonal"):
        if not self.inspector.flush():
            return
        if source == target:
            self.note("Velg to forskjellige symboler.")
            return
        if not all(self.item(("node", k)) for k in (source, target)):
            return
        source = self._common_terminal(source, source_port)
        target = self._common_terminal(target, target_port)
        if source == target:
            self.note("Tilkoblingspunktene er allerede forbundet.")
            return
        a, b = (self.item(("node", uid)) for uid in (source, target))
        if source_port == target_port == "in" and "ups" in (a["kind"], b["kind"]):
            self.note("Velg separat mating for hver UPS-inngang.")
            return
        if source_port == target_port:
            end, peer = ("target", "source") if source_port == "in" else ("source", "target")
            feeds = {edge[peer] for edge in self.project["edges"]
                     if edge[end] == source and edge["data"].get("kind") == "wire"}
            if any(edge[peer] in feeds and edge[end] == target and edge["data"].get("kind") == "wire"
                   for edge in self.project["edges"]):
                self.note("Disse punktene har allerede en felles intern forbindelse.")
                return
        if self.record() is False:
            return False
        points = waypoints or []
        if source_port == target_port:
            edge = self._join_terminals(source, target, source_port, points, routing)
            self.note("Felles tilkoblingspunkt opprettet. Grenene kan nå kobles videre hver for seg.")
        else:
            switchgear = ("breaker", "motor_protection", "rcd", "switch", "contactor")
            internal = (length_m is None and a["kind"] == "board"
                        and (b["kind"] in switchgear or b.get("terminal_group") == "in"))
            if a["kind"] == "board" and not b["data"].get("course_no") and not b.get("terminal_group"):
                b["data"]["course_no"] = next_course_number(self.project, source)
            edge = self._new_connection(source, target, "wire" if internal else "cable", points, routing)
            if not internal and length_m is not None:
                edge["data"]["length"] = length_m
            self.note("Intern forbindelse opprettet." if internal else "Kabel opprettet. Dobbeltklikk for kabeldata.")
        if source_port == target_port == "in" or b.get("terminal_group") == "in":
            group = edge["source"] if source_port == target_port else target
            self._number_branches(group)
        self.selection = ("edge", edge["id"])
        self.update_all()
        return edge

    def _number_branches(self, group):
        by_id = {n["id"]: n for n in self.project["nodes"]}
        incoming = [e["source"] for e in self.project["edges"] if e["target"] == group]
        if len(incoming) == 1 and by_id[incoming[0]]["kind"] == "board":
            groups = [group]
            visited = set()
            while groups:
                uid = groups.pop()
                if uid in visited:
                    continue
                visited.add(uid)
                for edge in self.project["edges"]:
                    if edge["source"] != uid:
                        continue
                    branch = by_id[edge["target"]]
                    if branch.get("terminal_group") == "in":
                        groups.append(branch["id"])
                    elif not branch["data"].get("course_no") and not edge["data"].get("course_no"):
                        branch["data"]["course_no"] = next_course_number(self.project, incoming[0])

    def move(self, node_id, x, y):
        if not self.inspector.flush():
            return
        n = self.item(("node", node_id))
        if n is None or (n["x"], n["y"]) == (x, y):
            return
        if self.record() is False:
            return False
        n.update(x=x, y=y)
        self.update_all()

    def duplicate(self):
        return self.editor_duplicate()

    def delete(self):
        return self.editor_delete()

    def undo(self):
        self.restore(self.history, self.future)

    def redo(self):
        self.restore(self.future, self.history)

    def restore(self, source, dest):
        if self.is_reader() or not self.inspector.flush() or not source:
            return
        dest.append((self.project, tuple(self.selected_items)))
        self.project, group = source.pop()
        self.selected_items = list(group)
        self.selection = self._primary_at_refresh = group[-1] if group else None
        self.update_all()

    def can_leave(self):
        if not self.inspector.flush():
            return False
        if self.project == self.clean:
            return True
        answer = messagebox.askyesnocancel(
            tr("Lagre endringer?"), tr("Lagre endringene i «{name}»?", name=self.project["name"]), parent=self.root
        )
        return self.save() if answer else answer is False

    def switch(self, p, path=None, session=None, *, unsaved=False):
        self.attach_session(session)
        self.project = p
        self.selection = None
        self.path = path
        self.clean = new_project() if unsaved else copy.deepcopy(p)
        self.history.clear()
        self.future.clear()
        self.checking = False
        self.tool = "select"
        self.drawing.set_tool("select")
        self.update_all()
        self.drawing.fit()
        if self.is_reader():
            owner = " · " + self.session.owner if self.session.owner else ""
            self.note("Lesetilgang" + owner + ". Tegningen følger siste lagrede endringer.")
        else:
            self.note("Prosjektet er åpnet. Plasser eller koble symbolene på tegningen.")

    def open_example(self):
        path = filedialog.askopenfilename(parent=self.root, initialdir=BASE / "examples", filetypes=[(tr(label), pattern) for label, pattern in FILES])
        if path and self.can_leave():
            try:
                self.switch(load_project(path))
            except (ValueError, OSError) as exc:
                self.error(exc)

    def example(self):
        if self.can_leave():
            self.switch(example_project())

    def new(self):
        if not self.can_leave():
            return
        from project_options import create_project
        create_project(self)

    def rename_project(self):
        if not self.inspector.flush():
            return
        name = simpledialog.askstring(
            tr("Prosjektnavn"), tr("Navn"), initialvalue=self.project["name"], parent=self.root
        )
        if name and name.strip() and name.strip() != self.project["name"]:
            if self.record() is False:
                return False
            self.project["name"] = name.strip()
            self.update_all()

    def open(self, path=None, *, reading=False):
        if not self.can_leave():
            return
        f = path or filedialog.askopenfilename(filetypes=[(tr(label), pattern) for label, pattern in FILES], parent=self.root)
        if not f:
            return
        candidate = None
        try:
            selected_path = Path(f).resolve()
            if self.session and self.session.path == selected_path:
                candidate = self.session
                candidate.reload()
                if reading:
                    candidate.close()
                elif not candidate.writable:
                    candidate.reserve()
                    candidate.reload()
            else:
                candidate = ProjectSession.open(selected_path, reading=reading)
            p = copy.deepcopy(candidate.model)
            legacy = "legacy_original" in p and json.loads(selected_path.read_text(encoding="utf-8-sig")).get("version") == 1
            if legacy:
                candidate.close()
                self.switch(p)
                self.import_notes()
            else:
                self.switch(p, selected_path, candidate)
        except (ValueError, OSError, KeyError, TypeError) as err:
            if candidate and candidate is not self.session:
                candidate.close()
            self.error(err)

    def insert_network(self):
        if not self.inspector.flush():
            return
        f = filedialog.askopenfilename(
            title=tr("Sett inn nett fra prosjekt"), filetypes=[(tr(label), pattern) for label, pattern in FILES], parent=self.root
        )
        if not f:
            return
        try:
            other = load_project(Path(f))
            self.append_network(other, Path(f).name)
        except (ValueError, OSError, KeyError, TypeError) as err:
            self.error(err)

    def import_csv(self):
        if not self.inspector.flush():
            return
        from table_import import import_table

        other = import_table(self.root)
        if other:
            self.append_network(other, other["name"])

    def import_febdok(self, mode):
        from febdok_equipment import inspect_equipment
        from febdok_import_ui import choose_febdok_import
        from febdok_network import already_imported, build_project
        from febdok_reader import read_fdwb

        merge = mode == "merge"
        if merge and self.is_reader():
            self.note("Reserver prosjektet for redigering før du importerer til dette anlegget.")
            return
        if not self.inspector.flush():
            return
        filename = filedialog.askopenfilename(
            parent=self.root, title=tr("Velg Febdok-eksport"),
            filetypes=[("Febdok-eksport", "*.fdwb"), ("Alle filer", "*")],
        )
        if not filename:
            return
        existing = self.project if merge else None
        try:
            study = read_fdwb(filename)
            if merge and already_imported(existing, study):
                raise ValueError("Dette Febdok-anlegget er allerede importert i prosjektet.")
            review = inspect_equipment(study, existing)
            options = choose_febdok_import(
                self.root, study, mode=mode, existing_project=existing, review=review,
            )
            if options is None:
                return
            imported = build_project(study, existing=existing, review=review, **options)
        except (OSError, ValueError) as err:
            self.error(err)
            return

        if merge:
            if self.record() is False:
                return
            self.project = imported
            self.checking = False
            self.update_all()
        else:
            if not self.can_leave():
                return
            self.switch(imported, unsaved=True)
        start = next(n for n in imported["nodes"] if n.get("febdok_guid") == study["root"]["guid"]
                     and n.get("febdok_type") == "StartDistributionBoard")
        self.select(("node", start["id"]))
        self.drawing.reveal(self.selection, focus=True)
        self.note(f"Importerte {len(study['circuits'])} kurser. Se Hjelp → Importmerknader for detaljer.")

    def append_network(self, other, source_name):
        from febdok_network import import_guids, import_records, remap_imports, update_import_links

        if not other["nodes"]:
            self.note("Prosjektet inneholder ingen symboler.")
            return
        if import_guids(other["nodes"]) & import_guids(self.project["nodes"]):
            raise ValueError("Dette Febdok-anlegget er allerede importert i prosjektet.")
        notes = other.get("settings", {}).get("import_notes", [])
        if other.get("settings", {}).get("disabled_checks") != self.project.get("settings", {}).get(
            "disabled_checks"
        ):
            notes = [*notes, "Kontrollene følger målprosjektets globale valg etter innsetting."]
        left = max((n["x"] for n in self.project["nodes"]), default=0) + 270
        dx = left - min(n["x"] for n in other["nodes"]) if self.project["nodes"] else 0
        ids = {n["id"]: identity(n["kind"]) for n in other["nodes"]}
        imports = remap_imports(other, ids)
        if imports:
            import_records(self.project)  # Validate before recording the insertion.
        nodes = [{**copy.deepcopy(n), "id": ids[n["id"]], "x": n["x"] + dx} for n in other["nodes"]]
        edges = [
            {**copy.deepcopy(e), "id": identity("e"), "source": ids[e["source"]], "target": ids[e["target"]]}
            for e in other["edges"]
        ]
        from engineering import state_of, SWITCHES

        ocfg = other["settings"]
        source_nodes = {n["id"]: n for n in other["nodes"]}
        old_ids = {new: old for old, new in ids.items()}
        for edge in edges:
            shift_route(edge, dx, 0)
        for obj in nodes + edges:
            remap_node_references(obj, ids, keep_external=True)
        for n in nodes:
            if n["kind"] in SWITCHES:
                n["data"]["state"] = state_of(other, source_nodes[old_ids[n["id"]]])
        if self.record() is False:
            return False
        target_cfg = self.project["settings"]
        from standard_basis import boundary_settings

        incoming = {e["target"] for e in other["edges"]}
        for uid in ids:
            b = ocfg.get("branches", {}).get(uid, {})
            if uid not in incoming or source_nodes[uid]["kind"] == "source":
                b = boundary_settings(ocfg.get("defaults", {}), b)
            if b:
                target_cfg.setdefault("branches", {})[ids[uid]] = copy.deepcopy(b)
        for case, states in ocfg.get("scenarios", {}).items():
            target_cfg.setdefault("scenarios", {}).setdefault(case, {}).update(
                {ids[uid]: state for uid, state in states.items() if uid in ids}
            )
        self.project["nodes"].extend(nodes)
        self.project["edges"].extend(edges)
        if imports:
            update_import_links(self.project, imports)
        library = self.project["settings"].setdefault("cable_table", [])
        for row in other.get("settings", {}).get("cable_table", []):
            if row not in library:
                library.append(row)
        if notes:
            self.project["settings"].setdefault("import_notes", []).extend(notes)
        if "legacy_original" in other:
            self.project.setdefault("inserted_legacy_originals", []).append(other["legacy_original"])
        self.selection = ("node", nodes[0]["id"])
        self.update_all()
        self.drawing.fit()
        self.note(f"{len(nodes)} symboler satt inn fra {source_name}.")
        if notes:
            self.import_notes()

    def save(self, as_new=False, *, revision=None, initialdir=None):
        if not self.inspector.flush():
            return False
        path = self.path
        if as_new or not path:
            path = filedialog.asksaveasfilename(
                defaultextension=".voltverk",
                initialfile=self.project["name"] + ".voltverk",
                initialdir=initialdir,
                filetypes=[(tr(label), pattern) for label, pattern in FILES],
                parent=self.root,
            )
        if not path:
            return False
        candidate = None
        try:
            path = Path(path).resolve()
            if self.session and self.session.path == path:
                candidate = self.session
                fork = None
            else:
                candidate = ProjectSession.open(path, create=True)
                fork = self.session
            if not candidate.writable:
                raise ReservationError("Filen er reservert eller skrivebeskyttet. "
                                       "Velg Fil → Lagre som og oppgi et nytt filnavn.")
            candidate.save(self.project, revision=revision, fork=fork)
            self.attach_session(candidate)
            self.path = path
            self.clean = copy.deepcopy(self.project)
            self.update_title()
            self.note(tr("Lagret i {path}", path=path) if revision is None else tr("Lagret som revisjon {revision}", revision=revision))
            return True
        except (ValueError, OSError) as err:
            if candidate and candidate is not self.session:
                candidate.close()
            self.error(err)
            return False

    def run_checks(self):
        if not self.inspector.flush():
            return False
        self.checking = True
        self.update_all()
        fail = sum(r["status"] == "fail" for r in self.results)
        pending = sum(r["status"] == "pending" for r in self.results)
        self.note(
            tr("{total} kontroller · {fail} avvik · {pending} mangler grunnlag. Velg en rad for detaljer.",
               total=len(self.results), fail=fail, pending=pending)
        )
        return True

    def end_results(self):
        from endpoint_report import open_end_results
        return open_end_results(self)

    def calculate(self):
        return evaluate(self.project)

    def project_checks(self):
        if not self.inspector.flush():
            return
        dialog = tk.Toplevel(self.root)
        dialog.title(tr("Kontrollvalg for prosjektet"))
        dialog.transient(self.root)
        frame = ttk.Frame(dialog, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=tr("Aktive kontroller"), font=(FONT, 13, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=tr("Valgene gjelder hele prosjektet. Åpne en kurs for å se krav og referanser for objektet."),
            wraplength=360,
        ).pack(anchor="w", pady=(3, 10))
        disabled = self.project["settings"].get("disabled_checks", [])
        choices = {}
        for key, label in CRITERIA.items():
            choices[key] = tk.BooleanVar(value=key not in disabled)
            ttk.Checkbutton(frame, text=tr(label), variable=choices[key]).pack(anchor="w")

        def confirm():
            selected = [k for k, v in choices.items() if not v.get()]
            if selected != disabled:
                if self.record() is False:
                    return False
                self.project["settings"]["disabled_checks"] = selected
                self.update_all()
            dialog.destroy()

        bar = ttk.Frame(frame)
        bar.pack(anchor="e", pady=(12, 0))
        ttk.Button(bar, text=tr("Avbryt"), command=dialog.destroy).pack(side="left")
        ttk.Button(bar, text=tr("Bruk"), command=confirm).pack(side="left", padx=5)
        dialog.grab_set()
        dialog.bind("<Escape>", lambda e: dialog.destroy())

    def drawing_mode(self):
        if not self.inspector.flush():
            return
        self.checking = False
        self.update_all()
        self.note("Tegnemodus. Kjør beregning med F5 når du ønsker det.")

    def cable_table(self):
        if not self.inspector.flush():
            return
        if not self.selection or self.selection[0] != "edge" or self.item()["data"].get("kind") == "wire":
            self.note("Velg en kabelforbindelse på arket først.")
            return
        from cable_table import choose_cable

        chosen = choose_cable(self.root, self.project, self.item())
        if chosen:
            rows, data = chosen
            if self.record() is False:
                return False
            self.project["settings"]["cable_table"] = rows
            self.item()["data"] = data
            self.update_all()
            self.note("Kabeldata og tabellgrunnlag er lagret på forbindelsen.")

    def export_svg(self):
        if not self.inspector.flush():
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".svg", filetypes=[("Vektortegning", "*.svg")], parent=self.root
        )
        if path:
            from report import schematic

            try:
                Path(path).write_text(schematic(self.project), encoding="utf-8")
                self.note("Vektortegning lagret i " + str(path))
            except OSError as err:
                self.error(err)

    def export_excel(self):
        if not self.run_checks():
            return
        project = self.project
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".xlsx",
                                            filetypes=[("Excel-arbeidsbok", "*.xlsx")])
        if path:
            from spreadsheet import project_workbook
            try:
                if self.project is not project and not self.run_checks():
                    return
                label = project_workbook(path, self.project, self.results, STATUS)
                self.note(f"{label} · Excel-arbeidsbok lagret i {path}")
            except (OSError, ValueError) as err:
                self.error(err)

    def export_csv(self):
        from report import RULE_COLUMNS, rule_values
        from report_basis import assess

        if not self.run_checks():
            return
        project = self.project
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV", "*.csv")], parent=self.root
        )
        if path:
            try:
                if self.project is not project and not self.run_checks():
                    return
                assessment = assess(self.project, self.results)
                with open(path, "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.writer(f, delimiter=";")
                    w.writerow(
                        [
                            "Rapportstatus",
                            "Objekt-ID",
                            "Navn",
                            "Kontroll",
                            "Status",
                            "Detaljer",
                            "Grunnlag",
                            "Verdi",
                            "Grense",
                            *RULE_COLUMNS,
                        ]
                    )
                    for r in assessment.exports():
                        obj = self.item((r["scope"], r["id"])) if r["id"] else None
                        vals = [
                            assessment.label,
                            r["id"],
                            (obj or {}).get("name", ""),
                            r["title"],
                            STATUS[r["status"]],
                            r["detail"],
                            requirement(r),
                            quantity(r, "actual"),
                            quantity(r, "limit"),
                            *rule_values(r),
                        ]
                        w.writerow(
                            [
                                "'" + str(s) if str(s).lstrip().startswith(("=", "+", "-", "@")) else s
                                for s in vals
                            ]
                        )
                self.note(f"{assessment.label} · CSV lagret i {path}")
            except (OSError, ValueError) as err:
                self.error(err)

    def report(self):
        from report_print import report_dialog

        report_dialog(self)

    def vern_updates(self):
        from vern_updates import open_catalogue
        open_catalogue(self.root)

    def library(self):
        from equipment_library import manage_equipment

        manage_equipment(self.root)

    def cable_library(self):
        from cable_table import manage_cables

        manage_cables(self.root)

    def open_circuit(self, tab=""):
        if len(self.selected_items) != 1:
            self.note("Velg ett symbol eller én forbindelse for å åpne kursen.")
            return
        if not self.inspector.flush():
            return
        from circuit_editor import edit_circuit

        options = {"read_only": True} if self.is_reader() else {}
        if tab:
            options["tab"] = tab
        updated = edit_circuit(self.root, self.project, self.selection, **options)
        self.adopt_course_changes(updated)

    def adopt_course_changes(self, updated):
        from project import validate_project
        if updated is None or updated == self.project or self.is_reader():
            return
        try:
            validate_project(updated)
        except ValueError as error:
            self.error(error)
            return
        if self.record() is False:
            return False
        self.project = updated
        self.update_all()
        self.note("Kursdata oppdatert. Angre gjenoppretter hele endringen.")

    def current_chart(self):
        if len(self.selected_items) != 1:
            self.note("Velg ett vern eller én tilkoblet kurs for å åpne strøm–tid-diagrammet.")
            return
        if not self.inspector.flush():
            return
        from equipment_library import available_profiles
        from time_current import edit_coordination

        self.adopt_course_changes(edit_coordination(
            self.root, self.project, self.selection, available_profiles(), self.results or None,
            read_only=self.is_reader(),
        ))

    def equipment(self):
        if not self.inspector.flush():
            return
        obj = self.item()
        if not obj or self.selection[0] != "node":
            self.library()
            return
        from equipment_library import choose_equipment, apply_equipment, choose_protection

        if obj["kind"] in ("breaker", "motor_protection", "rcd"):
            if self.is_reader():
                return self.open_circuit() if obj["kind"] == "rcd" else self.current_chart()
            self.adopt_course_changes(choose_protection(self.root, self.project, obj))
            return

        current = next(
            (
                r.get("current_a")
                for r in self.results
                if r["scope"] == "node" and r["id"] == obj["id"] and r.get("current_a") is not None
            ),
            None,
        )
        chosen = choose_equipment(self.root, kind=obj["kind"], initial=obj, load_a=current,
                                  project=self.project)
        if chosen:
            data = apply_equipment(obj, chosen)
            self.apply(self.selection, obj["name"], data)

    def upstream(self):
        if not self.inspector.flush():
            return
        from circuit_editor import edit_circuit

        if not self.project["nodes"]:
            if self.is_reader():
                self.note("Tegningen har ingen mating. Reserver prosjektet for å legge til en.")
                return
            draft = copy.deepcopy(self.project)
            obj = dict(id=identity("source"), kind="source", name="Foranliggende nett",
                       x=0, y=0, data={})
            draft["nodes"].append(obj)
            updated = edit_circuit(self.root, draft, ("node", obj["id"]))
            if updated is not None:
                if self.record() is False:
                    return False
                self.project = updated
                self.selection = ("node", obj["id"])
                self.selected_items = [self.selection]
                self.update_all()
                self.drawing.fit()
            return
        incoming = {e["target"] for e in active_edges(self.project)}
        roots = [n for n in self.project["nodes"]
                 if n["kind"] == "source" or (n["kind"] == "board" and n["id"] not in incoming)]
        if not roots:
            self.note("Legg til en mating eller en rottavle for å angi foranliggende nett.")
            return
        obj = self.item()
        if obj not in roots:
            if len(roots) == 1:
                obj = roots[0]
            else:
                choice = find_object(self.root, self.project, roots=roots)
                if not choice:
                    return
                obj = self.item(choice)
        key = ("node", obj["id"])
        self.select(key)
        self.open_circuit()
        self.drawing.reveal(key, focus=True)

    def basis(self):
        from project_options import edit_basis

        edit_basis(self)

    def scenarios(self):
        from project_options import edit_scenarios

        edit_scenarios(self)

    def fix(self):
        from remedies import review_result

        review_result(self)

    def agent_config(self):
        from copilot_setup import CopilotSetup

        if self.inspector.flush():
            return CopilotSetup(self)

    def review_proposal(self):
        from copilot_setup import ProposalPicker

        if self.inspector.flush():
            return ProposalPicker(self, preview_changes)

    def guide(self):
        self.text_window("Brukerveiledning", (BASE / "Brukerveiledning.md").read_text(encoding="utf-8"))

    def import_notes(self):
        self.text_window(
            "Importmerknader",
            "\n\n".join(self.project.get("settings", {}).get("import_notes", []))
            or tr("Prosjektet har ingen registrerte importmerknader."),
            plain_text=True,
        )

    def text_window(self, title, text, *, directory=None, plain_text=False):
        win = tk.Toplevel(self.root)
        win.title(tr(title))
        win.geometry("760x590")
        box = tk.Text(win, wrap="word", padx=22, pady=18, font=(FONT, 11), spacing3=4, relief="flat")
        sb = ttk.Scrollbar(win, command=box.yview)
        sb.pack(side="right", fill="y")
        box.configure(yscrollcommand=sb.set)
        box.pack(fill="both", expand=True)
        if plain_text:
            box.insert("1.0", text)
            box.configure(state="disabled")
            return
        import re

        box.tag_configure("h1", font=(FONT, 17, "bold"), spacing1=8, spacing3=6)
        box.tag_configure("h2", font=(FONT, 13, "bold"), spacing1=8, spacing3=4)
        box.tag_configure("bold", font=(FONT, 11, "bold"))
        for line in text.splitlines():
            if line.startswith("#"):
                tag = "h1" if line.startswith("# ") else "h2"
                box.insert("end", line.lstrip("# ") + "\n", tag)
            else:
                for part in re.split(r"(\*\*.*?\*\*|\[[^\]]+\]\([^)]+\))", line):
                    if part.startswith("**") and part.endswith("**"):
                        box.insert("end", part[2:-2], "bold")
                    elif part.startswith("[") and "](" in part and part.endswith(")"):
                        caption, url = part[1:-1].split("](", 1)
                        tag = "link" + str(box.index("end"))
                        box.tag_configure(tag, foreground="#216780", underline=True)
                        if url.startswith("https://"):
                            box.tag_bind(tag, "<Button-1>", lambda e, u=url: webbrowser.open(u))
                        elif not url.startswith(("#", "//")) and ":" not in url:
                            path = ((directory or BASE) / url.split("#", 1)[0]).resolve()
                            if path.parent == BASE / "docs" and path.suffix == ".md" and path.is_file():
                                box.tag_bind(tag, "<Button-1>", lambda e, p=path, name=caption:
                                             self.text_window(name, p.read_text(encoding="utf-8"), directory=p.parent))
                            elif path == BASE / "Faggrunnlag.html" or (
                                    path.parent == BASE / "docs" and path.suffix in {".png", ".csv"} and path.is_file()):
                                box.tag_bind(tag, "<Button-1>", lambda e, p=path: webbrowser.open(p.as_uri()))
                        box.insert("end", caption, tag)
                    else:
                        box.insert("end", part)
                box.insert("end", "\n")
        box.configure(state="disabled")

    def error(self, err):
        messagebox.showerror("Voltverk", str(err), parent=self.root)

    def close(self):
        if self.can_leave():
            self.root.after_cancel(self._initial_fit)
            self.root.destroy()


def preview_changes(app, proposal):
    win = tk.Toplevel(app.root)
    win.title(tr("Gjennomgå agentforslag"))
    win.transient(app.root)
    model = proposal["project"]
    lines = [proposal["summary"], ""]
    for col in ("nodes", "edges"):
        old = {x["id"]: x for x in app.project[col]}
        new = {x["id"]: x for x in model[col]}
        for uid in sorted(set(old) | set(new)):
            if uid not in old:
                lines.append("Tilføyd " + uid + "  " + str(new[uid]))
            elif uid not in new:
                lines.append("Fjernet " + uid + "  " + str(old[uid].get("name", "")))
            elif old[uid] != new[uid]:
                lines.append("Endret " + uid + "\nFra: " + str(old[uid]) + "\nTil: " + str(new[uid]))
    for key in (set(app.project) | set(model)) - {"nodes", "edges"}:
        if app.project.get(key) != model.get(key):
            lines.append(f"{key}: {app.project.get(key)} → {model.get(key)}")
    box = tk.Text(win, width=85, height=21, wrap="word", padx=12, pady=12)
    box.pack(fill="both", expand=True)
    box.insert("end", "\n".join(lines))
    box.configure(state="disabled")
    bar = ttk.Frame(win, padding=8)
    bar.pack(fill="x")
    ttk.Button(bar, text=tr("Avvis"), command=win.destroy).pack(side="right")

    def apply():
        from mcp_server import fingerprint
        if fingerprint(app.project) != proposal["base_sha256"]:
            messagebox.showerror(tr("Prosjektet er endret"), tr("Oppdater forslaget før du bruker det."), parent=win)
            return False
        if app.record() is False:
            return False
        app.project = model
        app.selection = None
        app.selected_items = []
        app.checking = True
        app.update_all()
        app.drawing.fit()
        win.destroy()
        app.note("Forslag tatt inn i arbeidskopien. Velg Lagre for å skrive prosjektfilen.")

    if app.is_reader():
        ttk.Label(bar, text=tr("Lesetilgang. Reserver prosjektet for å ta i bruk forslag.")).pack(side="left")
    else:
        ttk.Button(bar, text=tr("Bruk i tegningen"), command=apply).pack(side="right", padx=5)
    win.grab_set()


if __name__ == "__main__":
    if sys.platform == "win32":
        from ctypes import windll

        windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    app = App(root, first_start=True)
    if len(sys.argv) > 1:
        root.after(180, lambda: app.open(sys.argv[1]))
    root.mainloop()
