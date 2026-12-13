"""Local project-scoped GitHub Copilot setup. Never run commands from an existing configuration."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

from native_layout import place_dialog, wrap_at_width
from ribbon import FONT, NAVY, TEAL

BASE = Path(__file__).resolve().parent
CLIENTS = ("GitHub Copilot · VS Code og CLI", "VS Code · eldre Local-oppsett")


def configuration(project, *, proposals=True, legacy=False):
    """Use the installed interpreter and absolute paths, including in the portable Windows build."""
    project = Path(project).resolve()
    runtime = BASE.parent / "runtime" / "python.exe"
    if BASE.name != "program" or not runtime.is_file():
        runtime = Path(sys.executable)
        if runtime.name.lower() == "pythonw.exe":
            runtime = runtime.with_name("python.exe")
    args = ["-I", "-B", str(BASE / "mcp_server.py"), "--project", str(project)]
    if proposals:
        args.extend(("--proposal", str(project.with_suffix(".voltforslag")), "--number-proposals"))
    if any("${" in value for value in [str(runtime), *args]):
        raise ValueError("Flytt filene til en mappe uten variabeluttrykk i navnet.")
    entry = {"type": "stdio", "command": str(runtime), "args": args}
    if not legacy:
        entry["tools"] = ["*"]
    return {"servers" if legacy else "mcpServers": {"voltverk": entry}}


def config_path(folder, legacy):
    folder = Path(folder).resolve()
    return folder / ".vscode" / "mcp.json" if legacy else folder / ".mcp.json"


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Oppsettet inneholder duplikater.")
    return dict(pairs)


def install_config(project, folder, *, proposals=True, legacy=False, confirm=None):
    """Merge into a plain JSON config only. Keep unrelated entries and refuse ambiguous rewrites."""
    folder = Path(folder).resolve(strict=True)
    dest = config_path(folder, legacy)
    if (not folder.is_dir() or dest.is_symlink() or dest.parent.is_symlink()
            or dest.resolve() != dest or dest == Path(project).resolve()):
        raise ValueError("Velg en vanlig arbeidsmappe uten omdirigert oppsettsfil.")
    if dest.exists() and (not dest.is_file() or dest.stat().st_size > 2_000_000):
        raise ValueError("Eksisterende oppsett kan ikke oppdateres automatisk. Bruk Kopier JSON.")
    config = configuration(project, proposals=proposals, legacy=legacy)
    key = next(iter(config))
    new = config[key]["voltverk"]
    original = dest.read_bytes() if dest.exists() else None
    try:
        data = json.loads(original.decode("utf-8-sig"), object_pairs_hook=_unique) if original is not None else {}
        if (not isinstance(data, dict) or data and key not in data
                or not isinstance(data.get(key, {}), dict)):
            raise ValueError
    except (ValueError, RecursionError) as exc:
        raise ValueError("Oppsettet har kommentarer, ugyldig JSON eller et annet format. "
                         "Ingen endringer. Bruk Kopier JSON og legg inn voltverk manuelt.") from exc
    group = data.setdefault(key, {})
    if group.get("voltverk") == new:
        return dest
    if "voltverk" in group and (not confirm or not confirm(dest)):
        return None
    group["voltverk"] = new
    payload = (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
    dest.parent.mkdir(exist_ok=True)
    if original is None:
        # Exclusive creation also covers an editor saving this file concurrently.
        with dest.open("xb") as out:
            out.write(payload)
    else:
        temp = tempfile.NamedTemporaryFile(dir=dest.parent, delete=False)
        try:
            with temp:
                temp.write(payload)
            if dest.is_symlink() or dest.read_bytes() != original:
                raise ValueError("Oppsettet ble endret underveis. Prøv igjen.")
            os.replace(temp.name, dest)
        finally:
            Path(temp.name).unlink(missing_ok=True)
    return dest


def check_server(project, *, proposals=True):
    """Perform a local, read-only MCP handshake with exactly the command we generated."""
    entry = configuration(project, proposals=proposals)["mcpServers"]["voltverk"]
    requests = (
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25",
         "capabilities": {}, "clientInfo": {"name": "voltverk-check", "version": "1"}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
    )
    payload = "".join(json.dumps({"jsonrpc": "2.0", **r}) + "\n" for r in requests)
    proc = subprocess.run([entry["command"], *entry["args"]], input=payload.encode(), capture_output=True,
                          timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        start, tools = [json.loads(line) for line in proc.stdout.splitlines()]
        names = {t["name"] for t in tools["result"]["tools"]}
        if (proc.returncode or start["id"] != 1 or tools["id"] != 2
                or start["result"]["serverInfo"]["name"] != "voltverk-local"
                or not {"project_read", "evaluate_model"}.issubset(names)
                or ("stage_proposal" in names) != proposals):
            raise ValueError
        return len(names)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Lokal MCP-test mislyktes. Kontroller at prosjektfilen kan åpnes "
                         "og at hele Voltverk-mappen er pakket ut.") from exc


def _dialog(window, title, detail, size):
    window.title(title + " · Voltverk")
    window.transient(window.master)
    place_dialog(window, window.master, size, minimum=(635, min(size[1], 495)))
    window.bind("<Escape>", lambda _: window.destroy())
    banner = tk.Frame(window, bg=NAVY, padx=16, pady=10)
    banner.pack(fill="x")
    tk.Label(banner, text=title, font=(FONT, 13, "bold"), bg=NAVY, fg="white").pack(side="left")
    tk.Label(banner, text=detail, font=(FONT, 9), bg=NAVY, fg="#afdce2").pack(side="right")
    body = ttk.Frame(window, padding=(16, 10, 16, 12))
    body.pack(fill="both", expand=True)
    body.columnconfigure(1, weight=1)
    window.grab_set()
    return body


class CopilotSetup(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        body = _dialog(self, "Koble til GitHub Copilot", "Lokal MCP-server  ·  stdio", (795, 590))
        self.folder = None
        self.project_text = tk.StringVar(self)
        self.destination = tk.StringVar(self)
        self.proposals = tk.BooleanVar(self, not app.is_reader())
        self.client = ttk.Combobox(body, state="readonly", values=CLIENTS, width=28)
        self.client.current(0)
        self.client.bind("<<ComboboxSelected>>", self.refresh)
        self.client.grid(row=1, column=1, sticky="ew", pady=4)
        for i, text in enumerate(("1   Prosjekt", "2   Klient", "3   Oppsettsfil")):
            ttk.Label(body, text=text, font=(FONT, 10, "bold")).grid(row=i, column=0, sticky="w", padx=(0, 14))
        for i, var in ((0, self.project_text), (2, self.destination)):
            view = ttk.Entry(body, textvariable=var, state="readonly", width=18)
            view.grid(row=i, column=1, sticky="ew", pady=4)
            view.bind("<Configure>", lambda e: e.widget.xview_moveto(1))
        self.save_btn = ttk.Button(body, text="Lagre prosjekt…", command=self.save_project)
        self.save_btn.grid(row=0, column=2, sticky="ew", padx=(8, 0))
        ttk.Button(body, text="Velg mappe…", command=self.choose_folder).grid(
            row=2, column=2, sticky="ew", padx=(8, 0))
        proposal = ttk.Checkbutton(body, text="Tillat separate .voltforslag-filer for manuell gjennomgang",
                                   variable=self.proposals, command=self.refresh)
        if app.is_reader():
            proposal.state(["disabled"])
        proposal.grid(row=3, column=0, columnspan=3, sticky="w", pady=5)
        info = ttk.Label(body, text="Velg en privat arbeidsmappe. Copilot kan lese lagret prosjekt og revisjoner. "
                         "Svar fra verktøy kan sendes til KI-tjenesten. Ikke del oppsettsfilen i Git.",
                         justify="left", foreground="#445f70", wraplength=590)
        info.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        wrap_at_width(info, body, allowance=35)
        body.rowconfigure(5, weight=1)
        panel = ttk.Frame(body)
        panel.grid(row=5, column=0, columnspan=3, sticky="nsew")
        self.preview = tk.Text(panel, height=4, width=48, wrap="char", font="TkFixedFont",
                               relief="flat", bg="#eef4f7", fg=NAVY, padx=9, pady=8)
        sb = ttk.Scrollbar(panel, command=self.preview.yview)
        sb.pack(side="right", fill="y")
        self.preview.configure(yscrollcommand=sb.set)
        self.preview.pack(fill="both", expand=True)
        self.status = ttk.Label(body, justify="left", wraplength=585)
        self.status.grid(row=6, column=0, columnspan=3, sticky="ew", pady=9)
        wrap_at_width(self.status, body, allowance=35)
        bar = ttk.Frame(body)
        bar.grid(row=7, column=0, columnspan=3, sticky="ew")
        self.actions = []
        for label, callback in (("Test lokalt", self.verify), ("Kopier JSON", self.copy_config),
                                ("Lagre oppsett", self.install), ("Åpne i VS Code", self.open_folder)):
            btn = ttk.Button(bar, text=label, command=callback)
            btn.pack(side="left", padx=(0, 6))
            self.actions.append(btn)
        ttk.Button(bar, text="Lukk", command=self.destroy).pack(side="right")
        self.refresh()

    @property
    def legacy(self):
        return self.client.current() == 1

    def message(self, text, *, error=False):
        self.status.configure(text=text, foreground="#a43c1e" if error else TEAL)

    def refresh(self, _event=None):
        path = self.app.path
        if path and not self.folder:
            self.folder = Path(path).resolve().parent
        dest = config_path(self.folder, self.legacy) if self.folder else None
        self.destination.set(str(dest) if dest else "Prosjektmappen velges ved lagring")
        ready = bool(path and Path(path).is_file() and self.app.project == self.app.clean)
        self.project_text.set(str(path or self.app.project["name"]))
        self.save_btn.configure(text="Lagre prosjekt…" if not path else "Lagre prosjekt",
                                state="disabled" if ready or self.app.is_reader() else "normal")
        self.json_text = ""
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        if ready:
            try:
                config = configuration(path, proposals=self.proposals.get(), legacy=self.legacy)
                self.json_text = json.dumps(config, indent=2, ensure_ascii=False)
                self.preview.insert("1.0", self.json_text)
                self.message("Lagre oppsettet og åpne arbeidsmappen i VS Code. Kontroller kommandoen før du "
                             "godkjenner serveren. Start MCP-serveren på nytt når prosjektet lagres på nytt.")
            except (OSError, ValueError) as exc:
                self.message(str(exc), error=True)
        else:
            self.preview.insert("1.0", "Lagre prosjektet først. Voltverk fyller inn filstier og startkommando automatisk.")
            self.message("MCP-serveren bruker siste lagrede versjon av prosjektet.")
        self.preview.configure(state="disabled")
        for btn in self.actions:
            btn.state(["!disabled"] if self.json_text else ["disabled"])
        self.actions[-1].state(["disabled"])

    def save_project(self):
        if self.app.save():
            self.refresh()

    def choose_folder(self):
        value = filedialog.askdirectory(parent=self, title="Velg arbeidsmappe for Copilot",
                                        initialdir=self.folder or Path.home(), mustexist=True)
        if value:
            self.folder = Path(value).resolve()
            self.refresh()

    def verify(self):
        try:
            count = check_server(self.app.path, proposals=self.proposals.get())
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            self.message(str(exc), error=True)
            return False
        self.message(f"Lokal server svarte med {count} verktøy. Testen bruker ikke Copilot eller nettverk.")
        return True

    def install(self):
        if not self.verify():
            return
        try:
            dest = install_config(self.app.path, self.folder, proposals=self.proposals.get(), legacy=self.legacy,
                                  confirm=lambda path: messagebox.askyesno(
                                      "Oppdater Voltverk-tilkobling?",
                                      f"Erstatt bare «voltverk» i {path}? Andre servere beholdes.",
                                      parent=self, default="no"))
        except (OSError, ValueError) as exc:
            self.message(str(exc), error=True)
            return
        if dest:
            self.actions[-1].state(["!disabled"])
            self.message(f"Lokalt testet og lagret i {dest.name}. Åpne mappen i VS Code og start en ny "
                         "Copilot-chat. Be om «Bruk project_read fra voltverk for å vise prosjektnavnet».")
        else:
            self.message("Oppsettet ble ikke endret.")

    def copy_config(self):
        self.clipboard_clear()
        self.clipboard_append(self.json_text)
        self.message("Kopiert. Behold andre servere hvis du legger til voltverk manuelt.")

    def open_folder(self):
        uri = "vscode://file" + self.folder.as_uri().removeprefix("file://")
        try:
            if sys.platform == "win32":
                os.startfile(uri)
            elif not webbrowser.open(uri):
                raise OSError
            self.message("Åpne en ny Copilot-chat i arbeidsmappen. Godkjenn bare servere du kjenner.")
        except OSError:
            self.message(f"Åpne mappen manuelt fra VS Code med Fil → Åpne mappe…  {self.folder}", error=True)


class ProposalPicker(tk.Toplevel):
    """List only project-named proposals. Revision and model checks also apply to manually chosen files."""
    def __init__(self, app, preview):
        super().__init__(app.root)
        self.app, self.preview_changes = app, preview
        body = _dialog(self, "Gjennomgå forslag", "Arbeidskopi", (710, 390))
        body.rowconfigure(1, weight=1)
        self.hint = ttk.Label(body, justify="left", wraplength=570, foreground=TEAL)
        self.hint.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 10))
        wrap_at_width(self.hint, body, allowance=35)
        self.list = tk.Listbox(body, height=5, bg="#eef4f7", fg=NAVY, relief="flat",
                               selectbackground=TEAL, selectforeground="white", exportselection=False)
        self.list.grid(row=1, column=0, columnspan=3, sticky="nsew")
        sb = ttk.Scrollbar(body, command=self.list.yview)
        sb.grid(row=1, column=3, sticky="ns")
        self.list.configure(yscrollcommand=sb.set)
        self.list.bind("<Double-Button-1>", self.open_selected)
        self.list.bind("<Return>", self.open_selected)
        bar = ttk.Frame(body)
        bar.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        self.show_button = ttk.Button(bar, text="Vis endringer", command=self.open_selected)
        self.show_button.pack(side="left")
        ttk.Button(bar, text="Velg fil…", command=self.browse).pack(side="left", padx=6)
        ttk.Button(bar, text="Oppdater liste", command=self.refresh).pack(side="left")
        ttk.Button(bar, text="Koble til Copilot", command=self.setup).pack(side="left", padx=6)
        ttk.Button(bar, text="Lukk", command=self.destroy).pack(side="right")
        self.refresh()

    def refresh(self):
        self.list.delete(0, "end")
        self.files = []
        problem = ""
        if self.app.path:
            path = Path(self.app.path)
            try:
                for p in path.parent.iterdir():
                    if p.suffix.lower() != ".voltforslag" or not p.is_file() or p.is_symlink():
                        continue
                    prefix, _, number = p.stem.rpartition(".")
                    if p.stem == path.stem or (prefix == path.stem and number.isdigit()):
                        self.files.append(p)
                self.files.sort(key=lambda p: p.stat().st_mtime_ns, reverse=True)
            except OSError as exc:
                problem = str(exc)
        for p in self.files:
            self.list.insert("end", p.name)
        if self.files:
            self.list.selection_set(0)
            self.list.focus_set()
        self.show_button.state(["!disabled"] if self.files else ["disabled"])
        self.hint.configure(text=problem or (
            "Velg forslag for å se endringene før du eventuelt tar dem inn i tegningen."
            if self.files else "Ingen forslag funnet. Koble til Copilot og be om et forslag med stage_proposal. "
            "Velg Oppdater liste når filen er klar, eller åpne en .voltforslag-fil fra en annen mappe."))

    def setup(self):
        self.destroy()
        self.app.agent_config()

    def open_selected(self, _event=None):
        if self.list.curselection():
            self.open_proposal(self.files[self.list.curselection()[0]])

    def browse(self):
        value = filedialog.askopenfilename(parent=self, initialdir=Path(self.app.path).parent if self.app.path else None,
                                           filetypes=[("Agentforslag", "*.voltforslag")])
        if value:
            self.open_proposal(Path(value))

    def open_proposal(self, path):
        from mcp_server import read_proposal

        try:
            obj = read_proposal(path, self.app.project)
        except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
            messagebox.showerror("Kan ikke åpne forslaget", str(exc), parent=self)
            return
        self.destroy()
        self.preview_changes(self.app, obj)
