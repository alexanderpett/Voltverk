"""Desktop command ribbon and persistent personal toolbar layout."""
import tkinter as tk
from tkinter import ttk
import sys

from equipment_types import DRAW_TOOLS, GEAR_GROUPS
from localization import get_language, tr
from ribbon_icons import icon_size


FONT = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
NAVY, INK, MUTED = "#172f3d", "#203c4c", "#516976"
WHITE, LINE, ACTIVE, HOVER = "#ffffff", "#d5dfe4", "#d4e9f1", "#eaf3f7"
ACCENT, TEAL = "#e99b40", "#09687a"
# Tab/group names double as persisted layout keys. Translate only when displaying.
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
    "arc_limit": "Prosjektgrense", "arc_site": "Studiegrunnlag", "arc_all": "Alle driftsbilder",
    "arc_export": "Tidsgrunnlag (CSV)", "show_diagram": "Enlinjeskjema",
    "open_arc_study": "Lysbuestudie", "scenarios": "Driftsscenario", "upstream": "Nettdata",
    "project_checks": "Kontrollvalg", "basis": "Dimensjonsgrunnlag", "settings": "Innstillinger",
    "report": "Rapport og utskrift", "export_svg": "Tegning (SVG)", "export_excel": "Excel",
    "export_csv": "Resultater (CSV)", "review_proposal": "Gjennomgå forslag",
    "agent_config": "Koble til Copilot", "import_csv": "Importer kursliste",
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
    "Hendelsesenergi": {
        "Visning": ("show_diagram", "open_arc_study", "fit"),
        "Studie": ("arc_limit", "arc_site"),
        "Kontroll": ("arc_all", "arc_export"),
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
        self.header = tk.Frame(self, bg=NAVY)
        self.header.pack(fill="x")
        self.header.bind("<Configure>", lambda event: self._fit_header(event.width))
        self._header()
        tabs = tk.Frame(self, bg=WHITE, padx=6)
        tabs.pack(fill="x")
        self._second_row = tk.Frame(tabs, bg=WHITE)
        self._tab_layout = None
        for tab in TABS:
            control = tk.Frame(tabs, bg=WHITE)
            control.pack(side="left")
            button = tk.Button(control, relief="flat", bd=0, bg=WHITE, activebackground=HOVER,
                               highlightbackground=WHITE, highlightcolor=TEAL,
                               fg=INK, font=(FONT, 10), cursor="hand2", padx=7, pady=5,
                               command=lambda t=tab: self.show(t))
            button.pack(fill="x")
            button.bind("<Double-Button-1>", lambda _event: (self.toggle(), "break")[1])
            line = tk.Frame(control, bg=WHITE, height=3)
            line.pack(fill="x")
            self.tabs[tab] = (button, line)
        self.toggle_button = tk.Button(tabs, relief="flat", bd=0, bg=WHITE, fg=MUTED, padx=7,
                                       highlightbackground=WHITE, highlightcolor=TEAL,
                                       activebackground=HOVER, cursor="hand2", font=(FONT, 9),
                                       command=self.toggle)
        self.toggle_button.pack(side="right", padx=4)
        self.custom_button = tk.Button(tabs, relief="flat", bd=0, bg=WHITE, fg=INK, padx=7,
                                       highlightbackground=WHITE, highlightcolor=TEAL,
                                       activebackground=HOVER, font=(FONT, 9), cursor="hand2",
                                       command=self.customize)
        self.custom_button.pack(side="right", padx=4)
        tabs.bind("<Configure>", lambda event: self._fit_tabs(event.width))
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
        self._translate()

    def _translate(self):
        self.language = get_language()
        for tab, (button, _) in self.tabs.items():
            button.configure(text=tr(tab))
        self.custom_button.configure(text=tr("Tilpass ▾"))
        self.config_button.configure(text=tr("Konfigurer…"))
        self.caption.configure(text=tr("Driftsscenario"))
        self.brand.configure(text="Voltverk")
        self.project.configure(text=tr("Nytt prosjekt"))
        self.scenario.configure(width=18)
        # Reserve a title even when an open project's full name is very long.
        def requested_width():
            margins = 17 + 30 + 20 + 19
            return margins + sum(child.winfo_reqwidth() for child in self.header.winfo_children())

        self.preferred = requested_width()
        self.caption.configure(text="")
        self.scenario.configure(width=13)
        self.compact_width = requested_width()
        self._fit_header(self.header.winfo_width())
        self._display()

    def _fit_tabs(self, width):
        """Tighten spacing, then wrap whole tabs without shrinking the user's font."""
        if width < 2:
            return  # Not mapped yet.
        tabs = self._second_row.master
        buttons = [button for button, _ in self.tabs.values()]
        actions = [self.toggle_button, self.custom_button]

        def content(button):
            return button.winfo_reqwidth() - 2 * int(button.cget("padx"))

        widths = [content(button) for button in buttons]
        # Two 6 px frame margins and two 4 px pack margins per action.
        room = width - 12
        tools = sum(map(content, actions)) + 16
        padding = min(7, (room - sum(widths) - tools) // (2 * (len(buttons) + len(actions))))
        split = len(buttons)
        if padding < 3:
            padding = 7
            sizes = [w + 2 * padding for w in widths]
            total = sum(sizes) + tools + 4 * padding
            split = min(range(1, len(sizes)), key=lambda n: abs(2 * sum(sizes[:n]) - total))
        if self._tab_layout == (padding, split):
            return
        self._tab_layout = padding, split
        for button in buttons + actions:
            button.configure(padx=padding)
        for button in buttons:
            button.master.pack_forget()
        for button in actions:
            button.pack_forget()
        self._second_row.pack_forget()
        bottom = tabs
        if split < len(buttons):
            bottom = self._second_row
            bottom.pack(side="bottom", fill="x")
        for index, button in enumerate(buttons):
            button.master.pack(in_=tabs if index < split else bottom, side="left")
        for button in actions:
            button.pack(in_=bottom, side="right", padx=4)

    def _header(self):
        header = self.header
        tk.Label(header, image=self.app.logo, bg=NAVY).pack(side="left", padx=(12, 5), pady=3)
        self.brand = tk.Label(header, font=(FONT, 14, "bold"), fg=WHITE, bg=NAVY)
        self.brand.pack(side="left")
        tk.Frame(header, width=1, height=18, bg="#42606e").pack(side="left", padx=15)
        self.project = tk.Label(header, bg=NAVY, fg="#d6e6ed", anchor="w", font=(FONT, 10))
        self.config_button = tk.Button(header, bg="#2b4858", fg=WHITE,
                                       activebackground="#3b6378", activeforeground=WHITE, relief="flat", bd=0,
                                       highlightbackground=NAVY, highlightcolor=WHITE,
                                       cursor="hand2", font=(FONT, 9), padx=9, pady=4,
                                       command=self.app.scenarios)
        self.config_button.pack(side="right", padx=(8, 12))
        self.scenario = ttk.Combobox(header, state="readonly", width=18, exportselection=False)
        self.scenario.pack(side="right")
        self.scenario.bind("<<ComboboxSelected>>", self._choose_scenario)
        self.caption = tk.Label(header, bg=NAVY, fg="#d6e6ed", font=(FONT, 9))
        self.caption.pack(side="right", padx=(12, 7))
        self.project.pack(side="left", expand=True, fill="x")

    def _fit_header(self, width):
        compact = width < self.preferred
        self.scenario.configure(width=13 if compact else 18)
        self.caption.configure(text="" if compact else tr("Driftsscenario"))
        self.brand.configure(text="" if width < self.compact_width else "Voltverk")

    def refresh(self, name):
        if self.language != get_language():
            self._translate()
        self.project.configure(text=name)
        cfg = self.app.project["settings"]
        # User-created names can coincide with a translated default. Keep their spelling
        # intact and disambiguate the built-in choice, never the project data.
        self._scenario_keys = ("", *cfg.get("scenarios", {}))
        default = tr("Grunnstilling")
        while default in self._scenario_keys:
            default = "— " + default
        options = (default, *self._scenario_keys[1:])
        self.scenario.configure(values=options, state="disabled" if self.app.is_reader() else "readonly")
        self.scenario.set(cfg.get("scenario") or default)

    def _choose_scenario(self, event):
        index = self.scenario.current()
        if index >= 0:
            self.app.choose_scenario(self._scenario_keys[index])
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
        if self.app.arc_window and tab in (SYMBOLS, "Rediger"):
            self.app.arc_window.close(restore_tab=False)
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
        self.toggle_button.configure(text=tr("Vis bånd") if self.collapsed else tr("Skjul bånd"))
        self._fit_tabs(self.winfo_width())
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
                labels = [tr(key) for key in GEAR_GROUPS]
                self.palette = ttk.Combobox(choose, name="symbolgruppe", state="readonly",
                                            width=max(22, *map(len, labels)), values=labels)
                self.palette.current(tuple(GEAR_GROUPS).index(group))
                self.palette.pack(side="left", padx=6, pady=6)
                self.palette.bind("<<ComboboxSelected>>", self._symbols)
            if keys:
                section = self._group(group)
                for key in keys:
                    self._button(section, key, group)
        if not self.buttons:
            tk.Button(self.strip, text=tr("Legg til favoritter…"), command=self.customize,
                      bg=WHITE, fg=TEAL, relief="flat").pack(padx=10, pady=12)
        self.highlight()

    def _group(self, label):
        if self.strip.winfo_children():
            tk.Frame(self.strip, bg=LINE, width=1).pack(side="left", fill="y", padx=4, pady=5)
        frame = tk.Frame(self.strip, bg=WHITE)
        frame.pack(side="left", fill="y", padx=1)
        tk.Label(frame, text=tr(label), font=(FONT, 8), bg=WHITE, fg=MUTED).pack(side="bottom")
        row = tk.Frame(frame, bg=WHITE)
        row.pack(fill="y", expand=True)
        return row

    def _symbols(self, event):
        index = self.palette.current()
        if index >= 0:
            self.symbol_group = tuple(GEAR_GROUPS)[index]
            self._display()

    def _button(self, parent, key, group):
        bg = "#e3f2f2" if key == "run_checks" else WHITE
        button = tk.Frame(parent, bg=bg, cursor="hand2", takefocus=1, highlightthickness=1,
                          highlightcolor=TEAL, highlightbackground=bg, padx=5, pady=1)
        button.pack(side="left", padx=1)
        size = icon_size(button)
        canvas = tk.Canvas(button, bg=bg, width=size, height=size, highlightthickness=0)
        canvas.pack()
        self.icon(canvas, key, "#ae3434" if key == "delete" else TEAL)
        label = tk.Label(button, text=tr(LABELS[key]), font=(FONT, 9), fg=INK, bg=bg)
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
        if self.app.arc_window:
            if key == "fit":
                self.app.arc_window.drawing.fit()
                return "break"
            if key in TOOL_LABELS or key in {
                "reset_route", "straighten_route", "editor_cut", "editor_copy", "editor_paste",
                "editor_select_all", "duplicate", "delete", "rotate_selection", "find",
                "open_circuit", "equipment", "cable_table", "motor_starter", "connect_spare", "drawing_mode"
            }:
                self.app.show_diagram()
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
        menu.add_command(label=tr("Fjern fra Favoritter") if pinned else tr("Legg til i Favoritter"),
                         command=lambda: self._favorite(key))
        keys = list(self.buttons)
        if self.tab == SYMBOLS:
            keys = list(self.groups[self.tab][self.buttons[key][0]])
        index = keys.index(key)
        for direction, title in ((-1, "Flytt til venstre"), (1, "Flytt til høyre")):
            pos = index + direction
            if 0 <= pos < len(keys):
                menu.add_command(label=tr(title), command=lambda other=keys[pos]: self._move(key, other))
        self._popup(menu, event.x_root, event.y_root)
        return "break"

    def customize(self):
        menu = tk.Menu(self, tearoff=False)
        fav = {key for group in self.groups[FAVORITES].values() for key in group}
        # Tk stores Tcl variable names, so retain their Python owners while the menu is posted.
        self._pins = {key: tk.BooleanVar(self, key in fav) for key in LABELS}
        menu.add_command(label=tr("Vis i Favoritter"), state="disabled")
        menu.add_separator()
        for title, groups in (*TABS.items(), *[(k, {"": v}) for k, v in EXTRA.items()]):
            if title == FAVORITES:
                continue
            choices = tk.Menu(menu, tearoff=False)
            for group, keys in groups.items():
                target = choices
                if title == SYMBOLS:
                    target = tk.Menu(choices, tearoff=False)
                    choices.add_cascade(label=tr(group), menu=target)
                elif choices.index("end") is not None:
                    choices.add_separator()
                for key in keys:
                    target.add_checkbutton(label=tr(LABELS[key]), variable=self._pins[key],
                                           command=lambda k=key: self._favorite(k))
            menu.add_cascade(label=tr(title), menu=choices)
        menu.add_separator()
        menu.add_command(label=tr("Tilbakestill {tab}", tab=tr(self.tab)), command=self._restore)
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
