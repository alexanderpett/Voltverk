"""Explicit spreadsheet and CSV/TSV column mapping to a detached Voltverk drawing."""

import csv
from collections import Counter, defaultdict
from io import StringIO
from math import isfinite
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from project import new_project, validate_project
from spreadsheet import Workbook


FIELDS = {
    "board": "Tavle-ID / navn (påkrevd)",
    "breaker": "Vern-ID",
    "load": "Last-ID",
    "system": "Strømart og faseantall (AC1, AC3, DC)",
    "voltage": "Nominell spenning (V)",
    "capacity": "Tavlekapasitet (A)",
    "existing_a": "Eksisterende, uten tegnede laster (A)",
    "rating": "Vernets merkestrøm (A)",
    "kw": "Elektrisk aktiv effekt (kW)",
    "pf": "Effektfaktor cos φ",
}
SEPARATORS = {"Semikolon": ";", "Komma": ",", "Tabulator": "\t"}


def read_text(path):
    raw = Path(path).read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def parse_table(text, delimiter=None):
    if "\0" in text:
        raise ValueError("Velg en tekstfil i UTF-8 eller Windows-1252.")
    if delimiter is None:
        try:
            delimiter = csv.Sniffer().sniff(text[:12000], delimiters=";,\t").delimiter
        except csv.Error:
            counts = {c: text.partition("\n")[0].count(c) for c in SEPARATORS.values()}
            delimiter = max(counts, key=counts.get)
    if delimiter not in SEPARATORS.values():
        raise ValueError("Velg komma, semikolon eller tabulator.")
    rows = []
    reader = csv.reader(StringIO(text, newline=""), delimiter=delimiter, strict=True)
    try:
        for row in reader:
            if any(value.strip() for value in row):
                rows.append((reader.line_num, [value.strip() for value in row]))
    except csv.Error as exc:
        raise ValueError(f"Tekstfeltene har ugyldig sitering rundt linje {reader.line_num}.") from exc
    if len(rows) < 2:
        raise ValueError("Filen må inneholde en overskriftsrad og minst én datarad.")
    headers = rows[0][1]
    if any(not h for h in headers) or len(set(headers)) != len(headers):
        raise ValueError("Alle kolonner må ha forskjellige, utfylte overskrifter.")
    for line, values in rows[1:]:
        if len(values) != len(headers):
            raise ValueError(f"Linje {line} har {len(values)} felt. Overskriften har {len(headers)}.")
    return delimiter, headers, [(line, dict(zip(headers, values))) for line, values in rows[1:]]


def _value(key, raw, line):
    if key == "system":
        system = raw.upper()
        if system not in ("AC1", "AC3", "DC"):
            raise ValueError(f"Linje {line}: Ukjent spenningssystem «{raw}». Bruk AC1, AC3 eller DC.")
        return system
    try:
        number = float(raw.replace(",", "."))
    except ValueError:
        number = float("nan")
    nonnegative = key in ("existing_a", "kw")
    if (
        not isfinite(number)
        or number < 0
        or (number == 0 and not nonnegative)
        or (key == "pf" and number > 1)
    ):
        raise ValueError(
            f"Linje {line}: «{raw}» er ugyldig for {FIELDS[key]}. Bruk et tall i oppgitt enhet."
        )
    return number


def mapped_project(headers, rows, mapping, filename):
    if not mapping.get("board"):
        raise ValueError("Velg kolonnen som identifiserer tavlen.")
    for key, heading in mapping.items():
        if key not in FIELDS or heading not in headers:
            raise ValueError(f"Ukjent kolonnevalg: {heading}.")
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("En kildekolonne er tilordnet flere egenskaper. Kontroller koblingene.")
    project = new_project(Path(filename).stem)
    boards, breakers, loads = {}, {}, {}
    children = defaultdict(list)

    def add_node(kind, name, parent=None):
        uid = f"tab-{len(project['nodes']) + 1}"
        node = {"id": uid, "kind": kind, "name": name, "x": 0, "y": 0, "data": {}}
        project["nodes"].append(node)
        if parent:
            children[parent["id"]].append(node)
            project["edges"].append(
                {
                    "id": f"tab-link-{len(project['edges']) + 1}",
                    "source": parent["id"],
                    "target": uid,
                    "data": {"kind": "wire" if kind == "breaker" else "cable"},
                }
            )
        return node

    def apply(node, keys, row, line):
        for key in keys:
            cell = row.get(key)
            if not cell:
                continue
            if node is None:
                raise ValueError(f"Linje {line}: {FIELDS[key]} har en verdi uten tilhørende objekt-ID.")
            value = _value(key, cell, line)
            if key in node["data"] and node["data"][key] != value:
                raise ValueError(
                    f"Linje {line}: {node['name']} har motstridende verdier for {FIELDS[key]} "
                    f"({node['data'][key]} og {cell})."
                )
            node["data"][key] = value

    for line, record in rows:
        row = {key: record[heading] for key, heading in mapping.items()}
        b, q, l = row["board"], row.get("breaker"), row.get("load")
        if not b:
            raise ValueError(f"Linje {line}: Tavle-ID mangler.")
        if b not in boards:
            boards[b] = add_node("board", b)
        board = boards[b]
        apply(board, ("system", "voltage", "capacity", "existing_a"), row, line)
        breaker = None
        if q:
            if (b, q) not in breakers:
                breakers[b, q] = add_node("breaker", q, board)
            breaker = breakers[b, q]
        apply(breaker, ("rating",), row, line)
        load = None
        if l:
            if (b, l) in loads:
                raise ValueError(
                    f"Linje {line}: Last-ID «{l}» gjentas i tavle {b}. Bruk én rad per last."
                )
            loads[b, l] = load = add_node("load", l, breaker or board)
        apply(load, ("kw", "pf"), row, line)

    # Only three levels, sized by the number of leaf symbols in each subtree.
    cursor = 120

    def place(node, y):
        nonlocal cursor
        child_x = [place(child, y + 145) for child in children[node["id"]]]
        node["x"] = (child_x[0] + child_x[-1]) / 2 if child_x else cursor
        node["y"] = y
        if not child_x:
            cursor += 225
        return node["x"]

    for board in boards.values():
        place(board, 90)
        cursor += 100
    project["settings"]["import_notes"] = [
        f"Importert fra {Path(filename).name}. {len(rows)} datarader. Manuell kolonne- og enhetstilknytning.",
        " · ".join(f"{FIELDS[key]} ← {column}" for key, column in mapping.items()),
    ]
    return validate_project(project)


def import_table(master):
    path = filedialog.askopenfilename(
        parent=master,
        title="Importer avgangsliste",
        filetypes=[("Kurslister", ("*.xlsx", "*.csv", "*.tsv", "*.txt")), ("Excel", "*.xlsx"), ("Alle filer", "*")],
    )
    if not path:
        return None
    try:
        workbook = Workbook(path) if Path(path).suffix.lower() == ".xlsx" else None
        text = "" if workbook else read_text(path)
    except (OSError, ValueError, UnicodeError) as exc:
        messagebox.showerror("Tabellimport", str(exc), parent=master)
        return None

    window = tk.Toplevel(master)
    window.title("Importer avgangsliste")
    window.transient(master)
    window.resizable(True, True)
    content = ttk.Frame(window, padding=14)
    content.pack(fill="both", expand=True)
    content.columnconfigure(1, weight=1)
    ttk.Label(content, text=Path(path).name, font=("TkDefaultFont", 12, "bold")).grid(
        row=0, columnspan=2, sticky="w"
    )
    ttk.Label(content, text="Koble kolonner til feltene under. Verdiene leses i oppgitt enhet.").grid(
        row=1, columnspan=2, sticky="w", pady=(2, 8)
    )
    ttk.Label(content, text="Regneark" if workbook else "Kolonneskilletegn").grid(row=2, column=0, sticky="w")
    separator = tk.StringVar(content)
    combo = ttk.Combobox(content, textvariable=separator, values=tuple(workbook.sheets if workbook else SEPARATORS), state="readonly")
    combo.grid(row=2, column=1, sticky="ew")
    if workbook:
        separator.set(next(iter(workbook.sheets)))
    variables, boxes = {}, {}
    for index, (key, label) in enumerate(FIELDS.items(), start=3):
        ttk.Label(content, text=label).grid(row=index, column=0, sticky="w", pady=2, padx=(0, 10))
        variables[key] = tk.StringVar(content)
        boxes[key] = ttk.Combobox(content, textvariable=variables[key], state="readonly", width=33)
        boxes[key].grid(row=index, column=1, sticky="ew", pady=2)
    preview_text = tk.StringVar(content)
    ttk.Label(content, textvariable=preview_text, wraplength=610, justify="left").grid(
        row=14, columnspan=2, sticky="ew", pady=8
    )
    buttons = ttk.Frame(content)
    buttons.grid(row=15, columnspan=2, sticky="e")
    ttk.Button(buttons, text="Avbryt", command=window.destroy).pack(side="left", padx=4)
    result = None
    parsed = None
    candidate = None

    def finish():
        nonlocal result
        if candidate is not None:
            result = candidate
            window.destroy()

    accept = ttk.Button(buttons, text="Sett inn i tegningen", command=finish)
    accept.pack(side="left")

    def preview(event=None):
        nonlocal candidate
        candidate = None
        accept.state(["disabled"])
        if parsed is None:
            return
        _, headers, rows = parsed
        mapping = {key: var.get() for key, var in variables.items() if var.get()}
        example = "Første rad: " + " · ".join(f"{h} = {v}" for h, v in rows[0][1].items() if v)[:230]
        try:
            candidate = mapped_project(headers, rows, mapping, path)
        except ValueError as exc:
            preview_text.set(f"{example}\n{exc}")
            return
        counts = Counter(n["kind"] for n in candidate["nodes"])
        preview_text.set(
            f"{example}\n{len(rows)} rader gir {counts['board']} tavler, "
            f"{counts['breaker']} vern og {counts['load']} laster."
        )
        accept.state(["!disabled"])

    def reload(event=None):
        nonlocal parsed, candidate
        candidate = parsed = None
        accept.state(["disabled"])
        try:
            parsed = workbook.table(separator.get()) if workbook else parse_table(text, SEPARATORS.get(separator.get()))
        except ValueError as exc:
            for key, box in boxes.items():
                variables[key].set("")
                box.configure(values=("",))
            preview_text.set(str(exc))
            return
        delim, headers, _ = parsed
        if not workbook:
            separator.set(next(k for k, v in SEPARATORS.items() if v == delim))
        aliases = {"board": ("tavle", "tavle-id", "fordeling"), "breaker": ("vern", "vern-id"),
                   "load": ("last", "last-id"), "system": ("strømart",), "voltage": ("un (v)",),
                   "capacity": ("tavlekapasitet (a)",), "rating": ("in (a)",), "kw": ("p (kw)",), "pf": ("cos φ",)}
        headings = {h.casefold(): h for h in headers}
        for key, box in boxes.items():
            box.configure(values=("", *headers))
            if variables[key].get() not in headers:
                expected = (key, FIELDS[key].casefold(), *aliases.get(key, ()))
                variables[key].set(next((headings[h] for h in expected if h in headings), ""))
        preview()

    combo.bind("<<ComboboxSelected>>", reload)
    for box in boxes.values():
        box.bind("<<ComboboxSelected>>", preview)
    window.bind("<Escape>", lambda event: window.destroy())
    reload()
    window.grab_set()
    window.wait_window()
    return result
