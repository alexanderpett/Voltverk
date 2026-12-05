"""Desktop commands for project reservations, named revisions and saved change history."""

import json
import queue
import threading
import tkinter as tk
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from project_sessions import comparison, sync_folder


def display_date(stamp):
    try:
        return datetime.fromisoformat(stamp).astimezone().strftime("%d.%m.%Y %H:%M:%S")
    except (ValueError, OverflowError):
        return stamp


def disable_inputs(widget):
    """Keep tabs, scrolling and tree navigation available in a read-only view."""
    for child in widget.winfo_children():
        if isinstance(child, (ttk.Entry, ttk.Checkbutton, ttk.Radiobutton, ttk.Button, ttk.Scale)):
            child.state(["disabled"])
        elif isinstance(child, (tk.Entry, tk.Text, tk.Listbox, tk.Checkbutton)):
            child.configure(state="disabled")
        else:
            disable_inputs(child)


def select_range(box):
    box.bind("<Control-a>", lambda e: (box.tag_add("sel", "1.0", "end"), "break")[1])


def change_text(rows):
    import inspector
    from inspector import Field

    terms = {
        "name": "Navn",
        "kind": "Type",
        "source": "Fra",
        "target": "Til",
        "settings": "Prosjektinnstillinger",
        "defaults": "Standardverdier",
    }
    for group in vars(inspector).values():
        for field in group if isinstance(group, tuple) else (group,):
            if isinstance(field, Field):
                terms.setdefault(field.key, field.label)

    def value(row, key):
        if key not in row:
            return "Ikke angitt"
        raw = row[key]
        if isinstance(raw, bool):
            return "Ja" if raw else "Nei"
        if isinstance(raw, (dict, list)):
            return json.dumps(raw, ensure_ascii=False)
        return str(raw)

    sections = []
    last = None
    for row in rows:
        who = row["scope"] + (" · " + row["title"] if row["title"] else "")
        if row.get("id") and row["id"] != row["title"]:
            who += f" ({row['id']})"
        if who != last:
            sections.append(who)
            last = who
        field = " › ".join(terms.get(key, key) for key in row["field"] if key != "data")
        if not row["field"]:
            sections.append("    " + ("Lagt til" if "after" in row else "Fjernet"))
        else:
            sections.append(f"    {field}    {value(row, 'before')}  →  {value(row, 'after')}")
    return "\n".join(sections) or "Ingen endringer i prosjektdata."


class HistoryMixin:
    def start_sessions(self, preferences):
        self.session = None
        self.catalogue_folder = preferences.get("prosjektmappe", "")
        self._watch_job = None
        self._watch_queue = None

    def stop_watching(self):
        if self._watch_job is not None:
            self.root.after_cancel(self._watch_job)
            self._watch_job = None
        self._watch_queue = None

    def end_session(self):
        self.stop_watching()
        if self.session:
            self.session.close()
            self.session = None

    def attach_session(self, session):
        if self.session is not session:
            self.end_session()
            self.session = session
        if self.is_reader():
            if self._watch_job is None:
                self._watch_job = self.root.after(1000, self.poll_project)
        else:
            self.stop_watching()

    def is_reader(self):
        return bool(self.session and not self.session.writable)

    def poll_project(self):
        """A slow share must not make moving/resizing the drawing wait on network I/O."""
        self._watch_job = None
        session = self.session
        if not self.is_reader():
            return
        if self._watch_queue is None:
            self._watch_queue = box = queue.SimpleQueue()

            def read():
                try:
                    box.put((session.read_updates(), None))
                except (OSError, ValueError) as exc:
                    box.put((None, str(exc)))

            threading.Thread(target=read, daemon=True).start()
        else:
            try:
                state, error = self._watch_queue.get_nowait()
            except queue.Empty:
                pass
            else:
                self._watch_queue = None
                if error:
                    self.note("Siste lagrede visning beholdes. Kunne ikke lese prosjektet: " + error)
                elif state:
                    session.adopt(state)
                    self.refresh_reader()
                    self.note("Lesetilgang · Oppdatert etter siste lagring.")
        self._watch_job = self.root.after(700, self.poll_project)

    def refresh_reader(self):
        self.project = deepcopy(self.session.model)
        self.clean = deepcopy(self.project)
        self.history.clear()
        self.future.clear()
        self.selected_items = [item for item in self.selected_items if self.item(item)]
        self.selection = self._primary_at_refresh = (
            self.selected_items[-1] if self.selected_items else None
        )
        self.update_all()

    def reserve_current(self):
        if not self.session:
            self.note("Lagre eller åpne en prosjektfil først.")
            return
        if self.session.writable:
            self.note("Du har allerede reservert dette prosjektet.")
            return
        try:
            if not self.session.reserve():
                self.note("Anlegget er opptatt eller skrivebeskyttet: " + self.session.owner)
                return
            try:
                self.session.reload()
            except (ValueError, OSError):
                self.session.close()
                raise
            self.stop_watching()
            self.refresh_reader()
            self.note("Anlegget er reservert. Du arbeider på siste lagrede utgave.")
        except (ValueError, OSError) as exc:
            self.error(exc)

    def release_current(self):
        if not self.session or not self.session.writable:
            self.note("Ingen aktiv reservasjon å frigi.")
            return
        if not self.can_leave():
            return
        try:
            self.session.reload()
        except (ValueError, OSError) as exc:
            self.error(exc)
            return
        self.session.close()
        self.attach_session(self.session)
        self.refresh_reader()
        self.note("Reservasjonen er frigitt. Tegningen følger andres lagrede endringer.")

    def revision_new(self):
        if self.is_reader():
            self.note("Reserver prosjektet for å opprette en revisjon.")
            return
        current = self.session.history["revisions"] if self.session else []
        labels = {r["label"].casefold() for r in current}
        number = len(current) + 1
        while f"{number:02}" in labels:
            number += 1
        label = simpledialog.askstring(
            "Ny revisjon", "Revisjonsbetegnelse", initialvalue=f"{number:02}", parent=self.root
        )
        if label is not None:
            self.save(revision=label)

    def revision_view(self):
        archive = self.session.history if self.session else {"revisions": [], "saves": []}
        if not archive["saves"] and not archive["revisions"]:
            messagebox.showinfo(
                "Revisjoner",
                "Historikken starter når du lagrer. Bruk Fil → Ny revisjon "
                "for å ta vare på et navngitt sammenligningsgrunnlag.",
                parent=self.root,
            )
            return
        w = tk.Toplevel(self.root)
        w.title("Revisjoner og endringslogg")
        w.geometry(
            f"{min(880, self.root.winfo_screenwidth() - 36)}x{min(580, self.root.winfo_screenheight() - 96)}"
        )
        w.transient(self.root)
        book = ttk.Notebook(w)
        book.pack(fill="both", expand=True, padx=10, pady=10)
        compare, log = ttk.Frame(book, padding=8), ttk.Frame(book, padding=8)
        book.add(compare, text="Sammenlign revisjoner")
        book.add(log, text="Hvem gjorde hva")

        def output(parent):
            body = ttk.Frame(parent)
            body.pack(fill="both", expand=True, pady=(7, 0))
            box = tk.Text(body, height=8, wrap="word", padx=9, pady=8)
            bar = ttk.Scrollbar(body, command=box.yview)
            bar.pack(side="right", fill="y")
            box.configure(yscrollcommand=bar.set)
            box.pack(fill="both", expand=True)
            select_range(box)
            return box

        def render(box, text):
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.insert("1.0", text)
            box.configure(state="disabled")

        models = {"Arbeidstegning": self.project}
        for r in reversed(archive["revisions"]):
            models["Rev. " + r["label"]] = r["model"]
        choices = list(models)
        line = ttk.Frame(compare)
        line.pack(fill="x")
        line.columnconfigure(1, weight=1)
        line.columnconfigure(3, weight=1)
        variables = []
        for index, (label, default) in enumerate(
            (("Fra", choices[min(1, len(choices) - 1)]), ("Til", choices[0]))
        ):
            ttk.Label(line, text=label).grid(row=0, column=index * 2, padx=5)
            var = tk.StringVar(w, value=default)
            picker = ttk.Combobox(line, values=choices, textvariable=var, state="readonly", width=17)
            picker.grid(row=0, column=index * 2 + 1, sticky="ew")
            variables.append(var)
        diff_box = output(compare)

        def refresh(*_):
            a, b = (models[v.get()] for v in variables)
            render(
                diff_box,
                change_text(comparison(a, b))
                if len(choices) > 1
                else "Opprett en navngitt revisjon fra Fil-menyen for å sammenligne mot arbeidstegningen.",
            )

        for var in variables:
            var.trace_add("write", refresh)
        refresh()
        entries = list(reversed(archive["saves"]))
        tree = ttk.Treeview(
            log,
            columns=("at", "by", "revision", "count"),
            height=6,
            show="headings",
            selectmode="browse",
        )
        for key, label, width in (
            ("at", "Lagret", 145),
            ("by", "Bruker", 130),
            ("revision", "Revisjon", 75),
            ("count", "Endringer", 70),
        ):
            tree.heading(key, text=label)
            tree.column(key, width=width)
        tree.pack(fill="x")
        for i, event in enumerate(entries):
            tree.insert(
                "",
                "end",
                iid=str(i),
                values=(
                    display_date(event["at"]),
                    event["by"],
                    event.get("revision", ""),
                    len(event["changes"]),
                ),
            )
        history_box = output(log)

        def selected(*_):
            row = tree.selection()
            if row:
                event = entries[int(row[0])]
                origin = (
                    "Lagret som kopi av " + event["copied_from"] + "\n\n"
                    if event.get("copied_from")
                    else ""
                )
                render(history_box, origin + change_text(event["changes"]))

        tree.bind("<<TreeviewSelect>>", selected)
        if entries:
            tree.selection_set("0")
            selected()
        if len(choices) < 2:
            book.select(log)
        ttk.Button(w, text="Lukk", command=w.destroy).pack(anchor="e", padx=10, pady=(0, 8))
        w.bind("<Escape>", lambda e: w.destroy())
        w.grab_set()

    def shared_catalogue(self):
        w = tk.Toplevel(self.root)
        w.title("Felles prosjektmappe")
        w.transient(self.root)
        w.geometry(f"{min(760, self.root.winfo_screenwidth() - 30)}x420")
        area = ttk.Frame(w, padding=12)
        area.pack(fill="both", expand=True)
        location = tk.StringVar(w)
        ttk.Label(area, textvariable=location, wraplength=680).pack(fill="x")
        ttk.Label(
            area,
            text="Bruk en felles SMB-mappe for reservasjon på tvers av PC-er. "
            "SharePoint- og OneDrive-synkronisering gir hver PC sin egen kopi.",
            wraplength=680,
        ).pack(fill="x", pady=(3, 0))
        tree = ttk.Treeview(area, columns=("file", "modified"), show="headings", selectmode="browse")
        tree.heading("file", text="Prosjektfil")
        tree.heading("modified", text="Sist lagret")
        tree.column("modified", width=155, stretch=False)
        tree.pack(fill="both", expand=True, pady=8)

        def refresh():
            tree.delete(*tree.get_children())
            if not self.catalogue_folder:
                location.set("Velg en felles filmappe på bedriftsnettet (SMB).")
                return
            location.set(str(self.catalogue_folder))
            try:
                for path in sorted(
                    Path(self.catalogue_folder).glob("*.voltverk"), key=lambda p: p.name.casefold()
                ):
                    tree.insert(
                        "",
                        "end",
                        iid=path.name,
                        values=(
                            path.name,
                            datetime.fromtimestamp(path.stat().st_mtime).strftime("%d.%m.%Y %H:%M"),
                        ),
                    )
            except OSError as exc:
                self.error(exc)

        def choose():
            folder = filedialog.askdirectory(
                parent=w,
                title="Velg felles prosjektmappe på filserveren",
                mustexist=True,
                initialdir=self.catalogue_folder or None,
            )
            if folder:
                if sync_folder(folder):
                    messagebox.showerror(
                        "Felles prosjektmappe",
                        "Dette er en lokal synkroniseringsmappe. "
                        "Velg samme nettverksmappe (SMB) for alle brukere, slik at "
                        "reservasjonen gjelder på tvers av PC-er.",
                        parent=w,
                    )
                    return
                self.catalogue_folder = folder
                self.save_view_preferences()
                refresh()

        def open_file(reader):
            item = tree.selection()
            if item:
                path = Path(self.catalogue_folder) / item[0]
                w.destroy()
                self.open(path, reading=reader)

        def save_here():
            if self.catalogue_folder:
                w.destroy()
                self.save(True, initialdir=self.catalogue_folder)

        bar = ttk.Frame(area)
        bar.pack(fill="x")
        for label, fn in (
            ("Velg mappe…", choose),
            ("Oppdater", refresh),
            ("Lagre prosjekt her…", save_here),
            ("Åpne for lesing", lambda: open_file(True)),
            ("Åpne og reserver", lambda: open_file(False)),
        ):
            ttk.Button(bar, text=label, command=fn).pack(side="left", padx=(0, 4))
        tree.bind("<Double-1>", lambda e: open_file(False))
        w.bind("<Escape>", lambda e: w.destroy())
        refresh()
        w.grab_set()
        if not self.catalogue_folder:
            choose()
