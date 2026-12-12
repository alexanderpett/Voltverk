"""User-initiated updates. No project identifiers, drawings or user data are transmitted."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import webbrowser

from equipment_library import Library
from native_layout import place_dialog
from vern_exchange import BUNDLED_VERSION, MAX_BYTES
from vern_store import SOURCE, current, download, prepare, install, restore


def _load(library, path):
    if path:
        with Path(path).open("rb") as source:
            raw = source.read(MAX_BYTES + 1)
    else:
        raw = download()
    return prepare(library, raw)


class CatalogueWindow(tk.Toplevel):
    def __init__(self, root, library):
        super().__init__(root)
        self.lib = library
        self.job = self.poller = self.update_plan = None
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.title("Verndata")
        self.transient(root)
        place_dialog(self, root, (900, 605), (730, 485))
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        bar = tk.Frame(self, bg="#163341", padx=18, pady=15)
        bar.grid(row=0, column=0, sticky="ew")
        tk.Label(bar, text="Vernbibliotek", font=("Segoe UI", 15, "bold"),
                 bg="#163341", fg="white").pack(side="left")
        self.active = tk.Label(bar, bg="#163341", fg="#beefef")
        self.active.pack(side="right")
        tools = ttk.Frame(self)
        tools.grid(row=1, column=0, sticky="ew", padx=15, pady=(13, 7))
        self.fetch = ttk.Button(tools, text="Hent fra GitHub", command=self.start)
        self.fetch.pack(side="left")
        self.local = ttk.Button(tools, text="Åpne ZIP…", command=self.choose)
        self.local.pack(side="left", padx=7)
        ttk.Button(tools, text="Vis kilden ↗", command=lambda: webbrowser.open(SOURCE)).pack(side="left")
        self.revert = ttk.Button(tools, text="Gjenopprett medfølgende…", command=self.reset)
        self.revert.pack(side="right")
        box = ttk.Frame(self, padding=(15, 3))
        box.grid(row=2, column=0, sticky="nsew")
        box.rowconfigure(1, weight=1)
        box.columnconfigure(0, weight=1)
        self.summary = ttk.Label(box, foreground="#075968", padding=(0, 6))
        self.summary.grid(row=0, column=0, sticky="w")
        self.table = ttk.Treeview(box, show="headings", columns=("state","brand","code","name"), height=6)
        for field, label, width in zip(self.table["columns"], ("Status","Fabrikat","Artikkelnummer","Profil"),
                                       (100, 180, 180, 330)):
            self.table.heading(field, text=label, anchor="w")
            self.table.column(field, width=width, minwidth=75, stretch=True)
        self.table.grid(row=1, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(box, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.grid(row=1, column=1, sticky="ns")
        self.table.tag_configure("Utgår", foreground="#a33516", background="#fff3ec")
        self.table.tag_configure("Ny", foreground="#056149", background="#ecf7f2")
        self.find = tk.StringVar(self)
        self.find.trace_add("write", lambda *_: self.filter_list())
        search = ttk.Frame(box)
        search.grid(row=0, column=0, sticky="e", pady=3)
        ttk.Label(search, text="Søk", padding=(0, 0, 6, 0)).pack(side="left")
        entry = ttk.Entry(search, textvariable=self.find, width=24)
        entry.pack(side="right")
        def focus_search(event):
            entry.focus_set()
            entry.select_range(0, "end")
            return "break"
        self.bind("<Control-f>", focus_search)
        self.message = ttk.Label(self, padding=(16, 8), wraplength=690, foreground="#364f5e")
        self.message.grid(row=3, column=0, sticky="ew")
        buttons = ttk.Frame(self)
        buttons.grid(row=4, column=0, sticky="ew", padx=15, pady=(0, 15))
        ttk.Label(buttons, text="Ctrl+F   Søk etter fabrikat, artikkel eller profil", foreground="#516976").pack(side="left")
        ttk.Button(buttons, text="Lukk", command=self.destroy).pack(side="right")
        self.apply = ttk.Button(buttons, text="Installer oppdatering", command=self.accept)
        self.apply.pack(side="right", padx=7)
        self.bind("<Escape>", lambda e: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.populate()

    def populate(self, message=None):
        self.update_plan = None
        self.apply.state(["disabled"])
        self.revert.state(["!disabled"])
        try:
            version, records = current(self.lib.path)
        except (ValueError, sqlite3.Error) as error:
            self.rows = []
            self.message.configure(text=str(error), foreground="#a33516")
            self.filter_list()
            return
        if version == BUNDLED_VERSION:
            self.revert.state(["disabled"])
        total = len({(r["data"]["manufacturer"], r["data"]["order_code"]) for r in records})
        self.active.configure(text=f"Utgave {version}    ·    {total:,} artikler    ·    {len(records):,} profiler".replace(",", " "))
        ordered = sorted(records, key=lambda r: (r["data"]["manufacturer"], r["data"]["order_code"],
                                                 r["data"]["rating"], r["name"]))
        self.rows = [("Installert", r["data"]["manufacturer"], r["data"]["order_code"], r["name"])
                     for r in ordered]
        self.find.set("")
        self.message.configure(text=message or
            "GitHub · alexanderpett/Voltverk · verndata. Du får se endringene før installasjon. "
            "Lokale profiler, IEC-referanser og vern i lagrede prosjekter beholdes.", foreground="#364f5e")

    def filter_list(self):
        query = self.find.get().casefold().strip()
        self.table.delete(*self.table.get_children())
        visible = 0
        for row in self.rows:
            if query and query not in " ".join(row).casefold():
                continue
            self.table.insert("", "end", values=row, tags=(row[0],))
            visible += 1
        title = f"Endringer i {self.update_plan.version}" if self.update_plan else "Installerte profiler"
        self.summary.configure(text=f"{title}    ·    {visible} av {len(self.rows)}")

    def choose(self):
        path = filedialog.askopenfilename(parent=self, title="Velg vernbibliotek",
                                          filetypes=[("Vernbibliotek", "*.zip")])
        if path:
            self.start(path)

    def start(self, path=None):
        if self.job:
            return
        for button in (self.fetch, self.local, self.apply, self.revert):
            button.state(["disabled"])
        self.update_plan = None
        self.message.configure(text="Kontrollerer filer og SHA-256…" if path else "Henter biblioteket fra GitHub…",
                               foreground="#075968")
        self.job = self.pool.submit(_load, self.lib, path)
        self.poller = self.after(80, self.poll, bool(path))

    def poll(self, local):
        self.poller = None
        if not self.job.done():
            self.poller = self.after(80, self.poll, local)
            return
        job, self.job = self.job, None
        self.fetch.state(["!disabled"])
        self.local.state(["!disabled"])
        try:
            plan = job.result()
        except Exception as exc:
            self.populate()
            self.message.configure(text=f"Kunne ikke lese katalogen. Ingen endringer. {str(exc)[:240]}",
                                   foreground="#a33516")
            return
        if plan.old_version == plan.version:
            self.populate(f"Du har allerede utgave {plan.version}. Ingen filer er endret.")
            return
        self.update_plan = plan
        self.rows = list(plan.changes)
        counts = Counter(row[0] for row in plan.changes)
        self.find.set("")
        origin = "Lokal ZIP. Bruk bare filer fra en kjent kilde." if local else "GitHub · verndata."
        self.message.configure(text=f"{origin} {counts['Ny']} nye, {counts['Endret']} endret, "
                               f"{counts['Utgår']} utgår. Etter oppdatering har du {plan.count} produsentprofiler. "
                               "Vern i prosjekter må byttes manuelt.", foreground="#075968")
        self.apply.state(["!disabled"])

    def accept(self):
        if not self.update_plan:
            return
        try:
            install(self.lib, self.update_plan)
            self.populate("Biblioteket er oppdatert. Åpne vernvelgeren for å bruke de nye profilene.")
        except (ValueError, sqlite3.Error) as e:
            self.populate()
            self.message.configure(text=str(e), foreground="#a33516")

    def reset(self):
        if messagebox.askyesno("Gjenopprett vernbibliotek", f"Bytt tilbake til {BUNDLED_VERSION}? "
                               "Egne profiler og lagrede prosjekter beholdes.", parent=self):
            try:
                restore(self.lib)
                self.populate("Det medfølgende biblioteket er gjenopprettet.")
            except (ValueError, sqlite3.Error) as e:
                self.message.configure(text=str(e), foreground="#a33516")

    def destroy(self):
        if self.poller:
            self.after_cancel(self.poller)
        self.pool.shutdown(wait=False, cancel_futures=True)
        super().destroy()


def open_catalogue(parent):
    try:
        dialog = CatalogueWindow(parent, Library())
    except (OSError, sqlite3.Error, ValueError) as e:
        messagebox.showerror("Verndata", str(e), parent=parent)
        return
    dialog.grab_set()
    parent.wait_window(dialog)
