"""Desktop command ribbon and persistent personal toolbar layout."""
import tkinter as tk
from tkinter import ttk
import sys

from equipment_types import DRAW_TOOLS, GEAR_GROUPS


FONT = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
NAVY, INK, MUTED = "#172f3d", "#203c4c", "#516976"
WHITE, LINE, ACTIVE, HOVER = "#ffffff", "#d5dfe4", "#d4e9f1", "#eaf3f7"
ACCENT, TEAL = "#e99b40", "#09687a"
FAVORITES = "Favoritter"
SYMBOLS = "Symbolbibliotek"
TOOL_LABELS = {"select": "Velg", "connect": "Forbindelse", "pan": "Panorer", **DRAW_TOOLS}
LABELS = {
    **TOOL_LABELS, "new": "Nytt prosjekt", "open": "Åpne", "save": "Lagre",
    "undo": "Angre", "redo": "Gjør om", "editor_cut": "Klipp ut", "editor_copy": "Kopier",
    "editor_paste": "Lim inn", "editor_select_all": "Merk alle", "duplicate": "Dupliser",
    "delete": "Slett", "rotate_selection": "Roter", "fit": "Tilpass", "find": "Finn",
    "reset_route": "Automatisk", "straighten_route": "Rett linje",
    "equipment": "Velg vern", "cable_table": "Velg kabel", "library": "Produkter",
    "vern_updates": "Verndata", "cable_library": "Kabler", "open_circuit": "Åpne kurs", "connect_spare": "Ledig avgang",
    "motor_starter": "Motorstarter / feeder", "run_checks": "Beregn", "drawing_mode": "Tegning",
    "end_results": "Kursender", "fix": "Vurder tiltak", "current_chart": "Selektivitet",
    "open_arc_study": "Lysbuestudie", "scenarios": "Driftsscenario", "upstream": "Nettdata",
    "project_checks": "Kontrollvalg", "basis": "Dimensjonsgrunnlag", "settings": "Innstillinger",
    "report": "Rapport og utskrift", "export_svg": "Tegning (SVG)", "export_excel": "Excel",
    "export_csv": "Resultater (CSV)", "review_proposal": "Gjennomgå forslag",
    "agent_config": "Oppsett for lokal MCP-server", "import_csv": "Importer kursliste",
    "febdok_new": "Nytt fra Febdok", "febdok_merge": "Sett inn fra Febdok",
    "insert_network": "Sett inn nett", "revision_new": "Ny revisjon", "revision_view": "Endringslogg",
}
TABS = {
    FAVORITES: {
        "Prosjekt": ("save", "undo", "redo"),
        "Tegning": ("select", "connect", "pan", "fit"),
        "Symboler": ("board", "breaker", "load"),
        "Kurs og kontroll": ("open_circuit", "run_checks"),
        "Mine valg": (),
    },
    "Rediger": {
        "Historikk": ("undo", "redo"),
        "Utklippstavle": ("editor_cut", "editor_copy", "editor_paste"),
        "Objekter": ("select", "editor_select_all", "duplicate", "rotate_selection", "delete"),
        "Forbindelser": ("connect", "straighten_route", "reset_route"),
        "Visning": ("pan", "fit", "find"),
    },
    SYMBOLS: {"Tegning": ("select", "connect", "rotate_selection"), **GEAR_GROUPS},
    "Utstyr": {
        "Kurser": ("open_circuit", "connect_spare", "motor_starter"),
        "Utstyrsvalg": ("equipment", "cable_table"),
        "Bibliotek": ("library", "cable_library", "vern_updates"),
    },
    "Kontroll": {
        "Beregning": ("run_checks", "drawing_mode", "end_results", "fix"),
        "Studier": ("current_chart", "open_arc_study"),
        "Grunnlag": ("upstream", "basis", "project_checks"),
    },
    "Rapport": {
        "Utskrift": ("report",),
        "Eksport": ("export_svg", "export_excel", "export_csv"),
        "Revisjoner": ("revision_new", "revision_view"),
    },
    "AI": {"Lokal integrasjon": ("agent_config",), "Prosjektendringer": ("review_proposal",)},
}
EXTRA = {
    "Fil": ("new", "open", "save", "insert_network", "febdok_new", "febdok_merge", "import_csv"),
    "Innstillinger": ("settings", "scenarios"),
}


def _layout(saved):
    """Restore a permutation of known actions only. Newly added tools remain discoverable."""
    result = {}
    for tab, groups in TABS.items():
        original = saved.get(tab)
        available = set(LABELS) if tab == FAVORITES else {k for keys in groups.values() for k in keys}
        configured = isinstance(original, dict) and all(isinstance(original.get(g), list) for g in groups)
        result[tab] = {}
        for group, keys in groups.items():
            accepted = []
            for key in original[group] if configured else keys:
                if isinstance(key, str) and key in available and (tab != SYMBOLS or key in keys):
                    accepted.append(key)
                    available.remove(key)
            result[tab][group] = accepted
        if tab != FAVORITES:
            for group, keys in groups.items():
                result[tab][group].extend(key for key in keys if key in available)
    return result


def _action_icon(canvas, key, pen):
    """Draw small, scalable toolbar marks without a platform-specific icon font."""
    def stroke(*points, **kw):
        canvas.create_line(*points, width=1.7, fill=pen, **kw)

    def box(*points):
        canvas.create_rectangle(*points, width=1.5, outline=pen)

    def circle(x, y, radius):
        canvas.create_oval(x-radius, y-radius, x+radius, y+radius, outline=pen, width=1.6)

    if key == "find":
        circle(9, 9, 6)
        stroke(13, 13, 21, 21)
    elif key in ("editor_copy", "duplicate"):
        stroke(5, 16, 2, 16, 2, 2, 14, 2, 14, 5)
        box(6, 6, 19, 21)
        if key == "duplicate":
            stroke(9, 13, 16, 13)
            stroke(12.5, 9, 12.5, 17)
    elif key == "editor_cut":
        circle(5, 17, 3)
        circle(17, 17, 3)
        stroke(7, 15, 19, 2)
        stroke(15, 15, 3, 2)
    elif key == "editor_paste":
        box(4, 4, 18, 21)
        box(8, 2, 14, 6)
        for y in (10, 14, 18):
            stroke(7, y, 15, y)
    elif key == "editor_select_all":
        canvas.create_rectangle(2, 2, 20, 20, outline=pen, width=1.5, dash=(3, 2))
        box(6, 6, 16, 16)
    elif key == "rotate_selection":
        canvas.create_arc(3, 3, 20, 20, outline=pen, style="arc", start=5, extent=285, width=1.8)
        stroke(14, 9, 20, 11, 21, 5)
    elif key == "delete":
        stroke(2, 5, 20, 5)
        stroke(8, 4, 8, 2, 14, 2, 14, 4)
        stroke(5, 6, 6, 20, 16, 20, 17, 6)
        for x in (9, 13):
            stroke(x, 9, x, 17)
    elif key in ("straighten_route", "reset_route"):
        stroke(*((4, 5, 18, 17) if key == "straighten_route" else (4, 5, 4, 11, 18, 11, 18, 17)))
        box(2, 3, 6, 7)
        box(16, 15, 20, 19)
    elif key in ("library", "cable_library"):
        box(2, 3, 7, 20)
        box(8, 3, 12, 20)
        stroke(13, 4, 17, 3, 21, 19, 17, 20, 13, 4)
        stroke(3, 8, 12, 8)
    elif key in ("cable_table", "connect_spare", "insert_network"):
        stroke(2, 4, 8, 4, 8, 18, 20, 18)
        stroke(8, 10, 20, 10)
        circle(8, 10, 2)
        if key == "cable_table":
            stroke(12, 15, 14, 21)
            stroke(15, 15, 17, 21)
    elif key == "vern_updates":
        stroke(2, 7, 6, 3, 16, 3, 20, 7, 20, 10)
        stroke(15, 6, 20, 10, 23, 5)
        stroke(21, 16, 17, 20, 7, 20, 3, 16, 3, 13)
        stroke(0, 17, 3, 13, 8, 17)
    elif key == "open_arc_study":
        stroke(13, 1, 4, 13, 10, 13, 8, 22, 19, 9, 13, 9, 13, 1)
    elif key == "current_chart":
        stroke(3, 2, 3, 20, 21, 20)
        stroke(6, 2, 8, 8, 12, 8, 12, 16, 20, 16)
        stroke(11, 2, 13, 5, 17, 5, 17, 12, 21, 12)
    elif key == "report":
        stroke(5, 8, 5, 2, 17, 2, 17, 8)
        stroke(5, 16, 2, 16, 2, 8, 20, 8, 20, 16, 17, 16)
        box(5, 13, 17, 21)
    elif key in ("agent_config", "scenarios", "project_checks", "settings"):
        for y, x in ((5, 8), (11, 15), (17, 10)):
            stroke(2, y, x-2, y)
            circle(x, y, 2)
            stroke(x+2, y, 20, y)
    elif key in ("export_excel", "export_csv", "end_results"):
        box(2, 3, 20, 20)
        for y in (8, 14):
            stroke(2, y, 20, y)
        stroke(9, 3, 9, 20)
    elif key in ("open", "open_circuit"):
        stroke(2, 18, 2, 4, 8, 4, 10, 7, 18, 7, 18, 10)
        stroke(2, 18, 6, 10, 21, 10, 17, 18, 2, 18)
    elif key in ("fix", "review_proposal"):
        box(3, 2, 19, 21)
        stroke(6, 12, 10, 16, 16, 7)
    elif key in ("drawing_mode", "export_svg"):
        stroke(2, 20, 4, 14, 16, 2, 20, 6, 8, 18, 2, 20)
        stroke(13, 5, 17, 9)
    else:
        stroke(4, 21, 4, 2, 13, 2, 18, 7, 18, 21, 4, 21)
        stroke(13, 2, 13, 7, 18, 7)
        for y in (11, 15):
            stroke(7, y, 15, y)


class Ribbon(tk.Frame):
    def __init__(self, app, saved, icon):
        super().__init__(app.root, bg=WHITE)
        self.pack(fill="x")
        self.app = app
        self.icon = icon
        saved = saved if isinstance(saved, dict) else {}
        self.groups = _layout(saved)
        self.tab = FAVORITES
        self.collapsed = saved.get("collapsed") is True
        self.symbol_group = next(iter(GEAR_GROUPS))
        self.buttons = {}
        self.tabs = {}
        self.press = None
        self._popup_menu = None
        app.root.bind("<Control-F1>", lambda e: self.toggle())
        self._header()
        tabs = tk.Frame(self, bg=WHITE, padx=6)
        tabs.pack(fill="x")
        for tab in TABS:
            control = tk.Frame(tabs, bg=WHITE)
            control.pack(side="left")
            button = tk.Button(control, text=tab, relief="flat", bd=0, bg=WHITE, activebackground=HOVER,
                               highlightbackground=WHITE, highlightcolor=TEAL,
                               fg=INK, font=(FONT, 10), cursor="hand2", padx=10, pady=5,
                               command=lambda t=tab: self.show(t))
            button.pack(fill="x")
            button.bind("<Double-Button-1>", lambda _event: (self.toggle(), "break")[1])
            line = tk.Frame(control, bg=WHITE, height=3)
            line.pack(fill="x")
            self.tabs[tab] = (button, line)
        self.toggle_button = tk.Button(tabs, relief="flat", bd=0, bg=WHITE, fg=MUTED,
                                       highlightbackground=WHITE, highlightcolor=TEAL,
                                       activebackground=HOVER, cursor="hand2", font=(FONT, 9),
                                       command=self.toggle)
        self.toggle_button.pack(side="right", padx=4)
        self.custom_button = tk.Button(tabs, text="Tilpass ▾", relief="flat", bd=0, bg=WHITE, fg=INK,
                                       highlightbackground=WHITE, highlightcolor=TEAL,
                                       activebackground=HOVER, font=(FONT, 9), cursor="hand2",
                                       command=self.customize)
        self.custom_button.pack(side="right", padx=4)
        tk.Frame(self, height=1, bg=LINE).pack(fill="x")
        self.body = tk.Frame(self, bg=WHITE)
        self.scroller = tk.Canvas(self.body, bg=WHITE, highlightthickness=0, height=1)
        self.strip = tk.Frame(self.scroller, bg=WHITE, padx=4, pady=3)
        self.scroller.create_window(0, 0, anchor="nw", window=self.strip)
        self.strip.bind("<Configure>", self._size_strip)
        self.scroller.bind("<Configure>", self._size_strip)
        self.previous = self._arrow("‹", -1)
        self.next = self._arrow("›", 1)
        self.scroller.configure(xscrollcommand=self._arrows)
        self.scroller.pack(side="left", fill="both", expand=True)
        tk.Frame(self, height=1, bg=LINE).pack(side="bottom", fill="x")
        self._display()

    def _header(self):
        header = tk.Frame(self, bg=NAVY)
        header.pack(fill="x")
        tk.Label(header, image=self.app.logo, bg=NAVY).pack(side="left", padx=(12, 5), pady=3)
        tk.Label(header, text="Voltverk", font=(FONT, 14, "bold"), fg=WHITE, bg=NAVY).pack(side="left")
        tk.Frame(header, width=1, height=18, bg="#42606e").pack(side="left", padx=15)
        self.project = tk.Label(header, bg=NAVY, fg="#d6e6ed", anchor="w", font=(FONT, 10))
        tk.Button(header, text="Konfigurer…", bg="#2b4858", fg=WHITE,
                  activebackground="#3b6378", activeforeground=WHITE, relief="flat", bd=0,
                  highlightbackground=NAVY, highlightcolor=WHITE,
                  cursor="hand2", font=(FONT, 9), padx=9, pady=4,
                  command=self.app.scenarios).pack(side="right", padx=(8, 12))
        self.scenario = ttk.Combobox(header, state="readonly", width=18, exportselection=False)
        self.scenario.pack(side="right")
        self.scenario.bind("<<ComboboxSelected>>", self._choose_scenario)
        tk.Label(header, text="Driftsscenario", bg=NAVY, fg="#d6e6ed",
                 font=(FONT, 9)).pack(side="right", padx=(12, 7))
        self.project.pack(side="left", expand=True, fill="x")

    def refresh(self, name):
        self.project.configure(text=name)
        cfg = self.app.project["settings"]
        options = ["Grunnstilling", *cfg.get("scenarios", {})]
        self.scenario.configure(values=options, state="disabled" if self.app.is_reader() else "readonly")
        self.scenario.set(cfg.get("scenario") or options[0])

    def _choose_scenario(self, event):
        index = self.scenario.current()
        if index >= 0:
            self.app.choose_scenario(self.scenario.get() if index else "")
            self.refresh(self.project.cget("text"))

    def _arrow(self, text, direction):
        return tk.Button(self.body, text=text, relief="flat", bd=0, cursor="hand2",
                         font=(FONT, 14), fg=TEAL, bg=HOVER, highlightbackground=HOVER,
                         command=lambda: self.scroller.xview_scroll(direction * 2, "units"))

    def _arrows(self, start, end):
        self.previous.configure(state="normal" if float(start) > 0 else "disabled")
        self.next.configure(state="normal" if float(end) < 1 else "disabled")

    def _size_strip(self, event):
        width, height = self.strip.winfo_reqwidth(), self.strip.winfo_reqheight()
        self.scroller.configure(scrollregion=(0, 0, width, height), height=height)
        if width > self.body.winfo_width():
            self.previous.pack(side="left", fill="y", before=self.scroller)
            self.next.pack(side="right", fill="y", before=self.scroller)
        else:
            self.previous.pack_forget()
            self.next.pack_forget()

    def preferences(self):
        return {**self.groups, "collapsed": self.collapsed}

    def show(self, tab):
        save = self.collapsed
        self.tab = tab
        self.collapsed = False
        self._display()
        if save:
            self.app.save_view_preferences()

    def toggle(self):
        self.collapsed = not self.collapsed
        self._display()
        self.app.save_view_preferences()

    def _display(self):
        self.press = None
        self.buttons.clear()
        self.app.tool_buttons.clear()
        for child in self.strip.winfo_children():
            child.destroy()
        for tab, (button, line) in self.tabs.items():
            active = tab == self.tab and not self.collapsed
            button.configure(fg=TEAL if active else INK)
            line.configure(bg=ACCENT if active else WHITE)
        self.toggle_button.configure(text="Vis bånd" if self.collapsed else "Skjul bånd")
        if self.collapsed:
            self.body.pack_forget()
            return
        self.body.pack(fill="x")
        self.scroller.xview_moveto(0)
        for group, keys in self.groups[self.tab].items():
            if self.tab == SYMBOLS and group in GEAR_GROUPS:
                if group != self.symbol_group:
                    continue
                choose = self._group("Symbolgruppe")
                self.palette = ttk.Combobox(choose, name="symbolgruppe", state="readonly",
                                             width=22, values=list(GEAR_GROUPS))
                self.palette.set(group)
                self.palette.pack(side="left", padx=6, pady=6)
                self.palette.bind("<<ComboboxSelected>>", self._symbols)
            if keys:
                section = self._group(group)
                for key in keys:
                    self._button(section, key, group)
        if not self.buttons:
            tk.Button(self.strip, text="Legg til favoritter…", command=self.customize,
                      bg=WHITE, fg=TEAL, relief="flat").pack(padx=10, pady=12)
        self.highlight()

    def _group(self, label):
        if self.strip.winfo_children():
            tk.Frame(self.strip, bg=LINE, width=1).pack(side="left", fill="y", padx=4, pady=5)
        frame = tk.Frame(self.strip, bg=WHITE)
        frame.pack(side="left", fill="y", padx=1)
        tk.Label(frame, text=label, font=(FONT, 8), bg=WHITE, fg=MUTED).pack(side="bottom")
        row = tk.Frame(frame, bg=WHITE)
        row.pack(fill="y", expand=True)
        return row

    def _symbols(self, event):
        self.symbol_group = self.palette.get()
        self._display()

    def _button(self, parent, key, group):
        bg = "#e3f2f2" if key == "run_checks" else WHITE
        button = tk.Frame(parent, bg=bg, cursor="hand2", takefocus=1, highlightthickness=1,
                          highlightcolor=TEAL, highlightbackground=bg, padx=5, pady=1)
        button.pack(side="left", padx=1)
        canvas = tk.Canvas(button, bg=bg, width=24, height=24, highlightthickness=0)
        canvas.pack()
        alias = {"run_checks": "check", "upstream": "source", "equipment": "breaker",
                 "motor_starter": "motor"}.get(key, key)
        if alias in TOOL_LABELS or alias in ("check", "save", "undo", "redo", "fit"):
            self.icon(canvas, alias, TEAL)
        else:
            _action_icon(canvas, key, "#ae3434" if key == "delete" else TEAL)
        label = tk.Label(button, text=LABELS[key], font=(FONT, 9), fg=INK, bg=bg)
        label.pack()
        widgets = (button, canvas, label)
        self.buttons[key] = (group, widgets)
        if key in TOOL_LABELS:
            self.app.tool_buttons[key] = widgets
        for part in widgets:
            part.bind("<Enter>", lambda e: self._color(key, HOVER))
            part.bind("<Leave>", lambda e: self.highlight())
            part.bind("<Button-3>", lambda e: self.context(e, key))
            part.bind("<ButtonPress-1>", lambda e: self._press(e, key))
            part.bind("<B1-Motion>", lambda e: self._drag(e, key))
            part.bind("<ButtonRelease-1>", lambda e: self._release(e, key))
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                part.bind(seq, self._wheel)
        button.bind("<Return>", lambda e: self.invoke(key))
        button.bind("<space>", lambda e: self.invoke(key))
        button.bind("<Shift-F10>", lambda e: self.context(e, key))
        button.bind("<FocusIn>", lambda e: self._reveal(button))

    def _wheel(self, event):
        previous = event.num == 4 or (event.num != 5 and event.delta > 0)
        self.scroller.xview_scroll(-1 if previous else 1, "units")
        return "break"

    def _reveal(self, button):
        x = button.winfo_rootx() - self.scroller.winfo_rootx()
        if x < 0 or x + button.winfo_width() > self.scroller.winfo_width():
            self.scroller.xview_moveto((button.winfo_rootx() - self.strip.winfo_rootx())
                                       / max(1, self.strip.winfo_width()))

    def _color(self, key, color):
        frame, icon, label = self.buttons[key][1]
        frame.configure(bg=color, highlightbackground=color)
        icon.configure(bg=color)
        label.configure(bg=color)

    def highlight(self):
        for key in self.buttons:
            color = ACTIVE if key == self.app.tool else "#e3f2f2" if key == "run_checks" else WHITE
            self._color(key, color)

    def _press(self, event, key):
        self.press = (event.x_root, event.y_root, key)
        self._color(key, ACTIVE)

    def _drag(self, event, key):
        if self.press and self.press[2] == key:
            self.buttons[key][1][0].configure(cursor="fleur")

    def _release(self, event, key):
        press = self.press
        self.press = None
        if not press or press[2] != key:
            return
        self.buttons[key][1][0].configure(cursor="hand2")
        target = self.winfo_containing(event.x_root, event.y_root)
        if max(abs(press[0]-event.x_root), abs(press[1]-event.y_root)) > 6:
            for other, (group, widgets) in self.buttons.items():
                if target in widgets and key != other:
                    self._move(key, other)
                    return
            if key in DRAW_TOOLS and target == self.app.drawing:
                self.app.palette_start(key)
                self.app.palette_end(event, key)
            self.highlight()
            return
        self.invoke(key)

    def invoke(self, key):
        if key in TOOL_LABELS:
            self.app.set_tool(key)
        elif key in ("reset_route", "straighten_route", "fit"):
            getattr(self.app.drawing, key)()
        elif key in ("febdok_new", "febdok_merge"):
            self.app.import_febdok("new" if key == "febdok_new" else "merge")
        elif key in LABELS:
            getattr(self.app, key)()
        self.highlight()
        return "break"

    def _changed(self):
        self.app.save_view_preferences()
        self._display()

    def _move(self, key, destination):
        group = self.buttons[key][0]
        target = self.buttons[destination][0]
        if self.tab == SYMBOLS and target != group:
            return
        groups = self.groups[self.tab]
        index = groups[target].index(destination)
        if group != target and list(groups).index(group) < list(groups).index(target):
            index += 1
        groups[group].remove(key)
        groups[target].insert(index, key)
        self._changed()
        self.update_idletasks()
        self._reveal(self.buttons[key][1][0])

    def _favorite(self, key):
        for group in self.groups[FAVORITES].values():
            if key in group:
                group.remove(key)
                break
        else:
            self.groups[FAVORITES]["Mine valg"].append(key)
        self._changed()

    def context(self, event, key):
        menu = tk.Menu(self, tearoff=False)
        pinned = any(key in keys for keys in self.groups[FAVORITES].values())
        menu.add_command(label="Fjern fra Favoritter" if pinned else "Legg til i Favoritter",
                         command=lambda: self._favorite(key))
        keys = list(self.buttons)
        if self.tab == SYMBOLS:
            keys = list(self.groups[self.tab][self.buttons[key][0]])
        index = keys.index(key)
        for direction, title in ((-1, "Flytt til venstre"), (1, "Flytt til høyre")):
            pos = index + direction
            if 0 <= pos < len(keys):
                menu.add_command(label=title, command=lambda other=keys[pos]: self._move(key, other))
        self._popup(menu, event.x_root, event.y_root)
        return "break"

    def customize(self):
        menu = tk.Menu(self, tearoff=False)
        fav = {key for group in self.groups[FAVORITES].values() for key in group}
        # Tk stores Tcl variable names, so retain their Python owners while the menu is posted.
        self._pins = {key: tk.BooleanVar(self, key in fav) for key in LABELS}
        menu.add_command(label="Vis i Favoritter", state="disabled")
        menu.add_separator()
        for title, groups in (*TABS.items(), *[(k, {"": v}) for k, v in EXTRA.items()]):
            if title == FAVORITES:
                continue
            choices = tk.Menu(menu, tearoff=False)
            for group, keys in groups.items():
                target = choices
                if title == SYMBOLS:
                    target = tk.Menu(choices, tearoff=False)
                    choices.add_cascade(label=group, menu=target)
                elif choices.index("end") is not None:
                    choices.add_separator()
                for key in keys:
                    target.add_checkbutton(label=LABELS[key], variable=self._pins[key],
                                           command=lambda k=key: self._favorite(k))
            menu.add_cascade(label=title, menu=choices)
        menu.add_separator()
        menu.add_command(label="Tilbakestill " + self.tab, command=self._restore)
        menu.update_idletasks()
        self._popup(menu, self.custom_button.winfo_rootx() - menu.winfo_reqwidth(),
                    self.custom_button.winfo_rooty() + self.custom_button.winfo_height())

    def _restore(self):
        self.groups[self.tab] = _layout({})[self.tab]
        self._changed()

    def _popup(self, menu, x, y):
        # On X11 tk_popup returns while the menu is still in use.
        if self._popup_menu:
            self._popup_menu.destroy()
        self._popup_menu = menu
        menu.tk_popup(x, y)
