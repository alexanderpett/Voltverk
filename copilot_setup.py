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

from localization import tr
from native_layout import place_dialog, wrap_at_width
from project import load_project
from ribbon import FONT, NAVY, TEAL

BASE = Path(__file__).resolve().parent
CLIENTS = {
    "code": "GitHub Copilot · VS Code",
    "legacy": "VS Code · eldre Local-oppsett",
    "cli": "GitHub Copilot · CLI",
    "vs": "GitHub Copilot · Visual Studio",
}
INSTRUCTIONS = {
    "code": "Åpne arbeidsmappen i VS Code. Kontroller kommandoen før du godkjenner serveren i Copilot.",
    "legacy": "Åpne arbeidsmappen i VS Code. Bruk «MCP: List Servers» i kommandopaletten og start voltverk.",
    "cli": "Start copilot i arbeidsmappen. Godkjenn bare en mappe du stoler på. Sjekk at voltverk vises med /mcp list.",
    "vs": "Velg mappen med Visual Studio-løsningen. Åpne løsningen og aktiver voltverk i verktøylisten i Copilot Chat.",
}
TEST_PROMPT = "Bruk project_read fra voltverk og vis bare prosjektnavnet."


def _client(client, legacy):
    if client not in CLIENTS:
        raise ValueError("Velg en støttet Copilot-klient.")
    return "legacy" if legacy else client


def configuration(project, *, proposals=True, legacy=False, client="code"):
    """Use the installed interpreter and absolute paths, including in the portable Windows build."""
    client = _client(client, legacy)
    project = Path(project).resolve()
    runtime = BASE.parent / "runtime" / "python.exe"
    if BASE.name != "program" or not runtime.parent.is_dir():
        runtime = Path(sys.executable)
        if runtime.name.lower() == "pythonw.exe":
            runtime = runtime.with_name("python.exe")
    args = ["-I", "-B", str(BASE / "mcp_server.py"), "--project", str(project)]
    if proposals:
        args.extend(("--proposal", str(project.with_suffix(".voltforslag")), "--number-proposals"))
    if any("${" in value for value in [str(runtime), *args]):
        raise ValueError("Flytt filene til en mappe uten variabeluttrykk i navnet.")
    entry = {"type": "stdio", "command": str(runtime), "args": args}
    if client in ("code", "cli"):
        entry["tools"] = ["*"]
        return {"mcpServers": {"voltverk": entry}}
    return {"servers": {"voltverk": entry}}


def config_path(folder, legacy=False, *, client="code"):
    folder = Path(folder).resolve()
    client = _client(client, legacy)
    if client in ("code", "cli"):
        return folder / ".mcp.json"
    return folder / (".vs" if client == "vs" else ".vscode") / "mcp.json"


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Oppsettet inneholder duplikater.")
    return dict(pairs)


def install_config(project, folder, *, proposals=True, legacy=False, client="code", confirm=None):
    """Merge into a plain JSON config only. Keep unrelated entries and refuse ambiguous rewrites."""
    folder = Path(folder).resolve(strict=True)
    client = _client(client, legacy)
    dest = config_path(folder, client=client)
    if folder == Path.home().resolve():
        # Visual Studio treats %USERPROFILE%/.mcp.json as a global configuration.
        raise ValueError("Velg en egen prosjektmappe. Hjemmemappen kan gi global tilgang til prosjektet.")
    if (not folder.is_dir() or dest.is_symlink() or dest.parent.is_symlink()
            or dest.resolve() != dest or dest == Path(project).resolve()):
        raise ValueError("Velg en vanlig arbeidsmappe uten omdirigert oppsettsfil.")
    if dest.exists() and (not dest.is_file() or dest.stat().st_size > 2_000_000):
        raise ValueError("Eksisterende oppsett kan ikke oppdateres automatisk. Bruk Kopier JSON.")
    config = configuration(project, proposals=proposals, client=client)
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


def check_server(project, *, proposals=True, client="code", expected_model=None):
    """Exercise a generated command, never the contents of a workspace configuration."""
    config = configuration(project, proposals=proposals, client=client)
    entry = next(iter(config.values()))["voltverk"]
    if not Path(entry["command"]).is_file() or not (BASE / "mcp_server.py").is_file():
        raise ValueError("Fant ikke Python eller mcp_server.py. Pakk ut hele Voltverk-pakken og prøv igjen.")
    try:
        model = load_project(project)
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError("Får ikke lest prosjektfilen. Åpne den i Voltverk og lagre en gyldig kopi.") from exc
    if expected_model is not None and model != expected_model:
        raise ValueError("Prosjektfilen er endret. Åpne den på nytt før du kobler til Copilot.")
    requests = (
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25",
         "capabilities": {}, "clientInfo": {"name": "voltverk-check", "version": "1"}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
        {"id": 3, "method": "tools/call", "params": {"name": "project_read", "arguments": {}}},
    )
    payload = "".join(json.dumps({"jsonrpc": "2.0", **r}) + "\n" for r in requests)
    try:
        proc = subprocess.run([entry["command"], *entry["args"]], input=payload.encode(), capture_output=True,
                              timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Serveren svarte ikke innen 15 sekunder. Prøv en lokal kopi av prosjektet.") from exc
    except OSError as exc:
        raise ValueError("Kan ikke starte Python. Kontroller pakken og tillatelser for å kjøre programmer.") from exc
    if proc.returncode:
        raise ValueError("MCP-serveren stoppet. Kontroller at hele pakken er pakket ut og åpne prosjektet på nytt.")
    try:
        start, tools, read = [json.loads(line) for line in proc.stdout.splitlines()]
        names = {t["name"] for t in tools["result"]["tools"]}
        if (start["id"] != 1 or tools["id"] != 2 or read["id"] != 3
                or start["result"]["serverInfo"]["name"] != "voltverk-local"
                or "tools" not in start["result"]["capabilities"]
                or not {"project_read", "evaluate_model"}.issubset(names)
                or ("stage_proposal" in names) != proposals
                or read["result"].get("isError")
                or json.loads(read["result"]["content"][0]["text"])["project"] != model):
            raise ValueError
        return len(names)
    except (KeyError, IndexError, AttributeError, TypeError, ValueError, RecursionError) as exc:
        raise ValueError("Kunne ikke bekrefte verktøy og prosjekt med project_read. Åpne prosjektet på nytt "
                         "og kontroller at serveren kommer fra samme Voltverk-versjon.") from exc


def _dialog(window, title, detail, size):
    title, detail = tr(title), tr(detail)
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
        self.client = ttk.Combobox(body, state="readonly", values=[tr(v) for v in CLIENTS.values()], width=28)
        self.client.current(0)
        self.client.bind("<<ComboboxSelected>>", self.refresh)
        self.client.grid(row=1, column=1, sticky="ew", pady=4)
        for i, text in enumerate(("1   Prosjekt", "2   Klient", "3   Oppsettsfil")):
            ttk.Label(body, text=tr(text), font=(FONT, 10, "bold")).grid(row=i, column=0, sticky="w", padx=(0, 14))
        for i, var in ((0, self.project_text), (2, self.destination)):
            view = ttk.Entry(body, textvariable=var, state="readonly", width=18)
            view.grid(row=i, column=1, sticky="ew", pady=4)
            view.bind("<Configure>", lambda e: e.widget.xview_moveto(1))
        self.save_btn = ttk.Button(body, text=tr("Lagre prosjekt…"), command=self.save_project)
        self.save_btn.grid(row=0, column=2, sticky="ew", padx=(8, 0))
        ttk.Button(body, text=tr("Velg mappe…"), command=self.choose_folder).grid(
            row=2, column=2, sticky="ew", padx=(8, 0))
        proposal = ttk.Checkbutton(body, text=tr("Tillat separate .voltforslag-filer for manuell gjennomgang"),
                                   variable=self.proposals, command=self.refresh)
        if app.is_reader():
            proposal.state(["disabled"])
        proposal.grid(row=3, column=0, columnspan=3, sticky="w", pady=5)
        info = ttk.Label(body, text=tr("Gjelder GitHub Copilot. Windows-appen Microsoft Copilot støttes ikke her. "
                                      "Bruk en privat mappe og hold filene utenfor Git. Prosjektdata og revisjoner "
                                      "kan sendes til KI-tjenesten."),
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
            btn = ttk.Button(bar, text=tr(label), command=callback)
            btn.pack(side="left", padx=(0, 6))
            self.actions.append(btn)
        ttk.Button(bar, text=tr("Lukk"), command=self.destroy).pack(side="right")
        self.refresh()

    @property
    def client_id(self):
        return tuple(CLIENTS)[self.client.current()]

    def message(self, text, *, error=False):
        self.status.configure(text=tr(text), foreground="#a43c1e" if error else TEAL)

    def refresh(self, _event=None):
        path = self.app.path
        if path and not self.folder:
            self.folder = Path(path).resolve().parent
        dest = config_path(self.folder, client=self.client_id) if self.folder else None
        self.destination.set(str(dest) if dest else tr("Prosjektmappen velges ved lagring"))
        action = self.actions[-1]
        if self.client_id in ("code", "legacy"):
            action.configure(text=tr("Åpne i VS Code"), command=self.open_folder)
        else:
            action.configure(text=tr("Kopier testspørsmål"), command=self.copy_prompt)
        ready = bool(path and Path(path).is_file() and self.app.project == self.app.clean)
        self.project_text.set(str(path or self.app.project["name"]))
        self.save_btn.configure(text=tr("Lagre prosjekt…" if not path else "Lagre prosjekt"),
                                state="disabled" if ready or self.app.is_reader() else "normal")
        self.json_text = ""
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        if ready:
            try:
                config = configuration(path, proposals=self.proposals.get(), client=self.client_id)
                self.json_text = json.dumps(config, indent=2, ensure_ascii=False)
                self.preview.insert("1.0", self.json_text)
                self.message(tr("«Lagre oppsett» tester serveren lokalt. {guide}", guide=tr(INSTRUCTIONS[self.client_id])))
            except (OSError, ValueError) as exc:
                self.message(str(exc), error=True)
        else:
            self.preview.insert("1.0", tr("Lagre prosjektet først. Voltverk fyller inn filstier og startkommando automatisk."))
            self.message("MCP-serveren bruker siste lagrede versjon av prosjektet.")
        self.preview.configure(state="disabled")
        for btn in self.actions:
            btn.state(["!disabled"] if self.json_text else ["disabled"])
        self.actions[-1].state(["disabled"])

    def save_project(self):
        if self.app.save():
            self.refresh()

    def choose_folder(self):
        value = filedialog.askdirectory(parent=self, title=tr("Velg arbeidsmappe for Copilot"),
                                        initialdir=self.folder or Path.home(), mustexist=True)
        if value:
            self.folder = Path(value).resolve()
            self.refresh()

    def verify(self):
        try:
            count = check_server(self.app.path, proposals=self.proposals.get(), client=self.client_id,
                                 expected_model=self.app.project)
        except (OSError, ValueError) as exc:
            self.actions[-1].state(["disabled"])
            self.message(str(exc), error=True)
            return False
        self.message(tr("project_read bekreftet riktig prosjekt og {count} verktøy lokalt. "
                        "Test pålogging og tilgang i Copilot.", count=count))
        return True

    def install(self):
        self.actions[-1].state(["disabled"])
        if not self.verify():
            return
        try:
            dest = install_config(self.app.path, self.folder, proposals=self.proposals.get(), client=self.client_id,
                                  confirm=lambda path: messagebox.askyesno(
                                      tr("Oppdater Voltverk-tilkobling?"),
                                      tr("Erstatt bare «voltverk» i {path}? Andre servere beholdes.", path=path),
                                      parent=self, default="no"))
        except (OSError, ValueError) as exc:
            self.message(str(exc), error=True)
            return
        if dest:
            self.actions[-1].state(["!disabled"])
            self.message(tr("Testet og lagret i {file}. {guide} Prøv «{prompt}»", file=dest.name,
                            guide=tr(INSTRUCTIONS[self.client_id]), prompt=tr(TEST_PROMPT)))
        else:
            self.message("Oppsettet ble ikke endret.")

    def copy_config(self):
        self.clipboard_clear()
        self.clipboard_append(self.json_text)
        self.message("Kopiert. Behold andre servere hvis du legger til voltverk manuelt.")

    def copy_prompt(self):
        self.clipboard_clear()
        self.clipboard_append(tr(TEST_PROMPT))
        self.message("Lim inn spørsmålet i en ny chat. Sjekk at Copilot bruker verktøyet project_read.")

    def open_folder(self):
        uri = "vscode://file" + self.folder.as_uri().removeprefix("file://")
        try:
            if sys.platform == "win32":
                os.startfile(uri)
            elif not webbrowser.open(uri):
                raise OSError
            self.message(tr("Godkjenn bare kjente servere. Be Copilot om «{prompt}»", prompt=tr(TEST_PROMPT)))
        except OSError:
            self.message(tr("Åpne {folder} i VS Code med Fil → Åpne mappe…", folder=self.folder), error=True)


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
        self.show_button = ttk.Button(bar, text=tr("Vis endringer"), command=self.open_selected)
        self.show_button.pack(side="left")
        ttk.Button(bar, text=tr("Velg fil…"), command=self.browse).pack(side="left", padx=6)
        ttk.Button(bar, text=tr("Oppdater liste"), command=self.refresh).pack(side="left")
        ttk.Button(bar, text=tr("Koble til Copilot"), command=self.setup).pack(side="left", padx=6)
        ttk.Button(bar, text=tr("Lukk"), command=self.destroy).pack(side="right")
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
        self.hint.configure(text=problem or tr(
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
                                           filetypes=[(tr("Agentforslag"), "*.voltforslag")])
        if value:
            self.open_proposal(Path(value))

    def open_proposal(self, path):
        from mcp_server import read_proposal

        try:
            obj = read_proposal(path, self.app.project)
        except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
            messagebox.showerror(tr("Kan ikke åpne forslaget"), str(exc), parent=self)
            return
        self.destroy()
        self.preview_changes(self.app, obj)
