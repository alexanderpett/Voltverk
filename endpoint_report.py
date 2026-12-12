"""Read circuit-end protection checks from the same scenario snapshot as the drawing."""

import tkinter as tk
from collections import defaultdict
from dataclasses import dataclass
from math import isfinite
from tkinter import ttk

from native_layout import place_dialog
from report import STATUS

KEY = "endpoint_protection"
HEADING = "Kortslutning ved kursenden"
FAULTS = {"3P": "3-fase", "LL": "L–L", "LN": "L–N", "LPE": "L–PE", "DC": "DC", "ukjent": "Uavklart"}
COLUMNS = (
    ("circuit", "Kabel", 115),
    ("end", "Endepunkt", 120),
    ("fault", "Feil", 63),
    ("device", "Vern", 105),
    ("ik", "Ik min [A]", 85),
    ("cable_only", "Bare kabel [A]", 116),
    ("ia", "Ia [A]", 78),
    ("pickup", "Utløsestrøm", 116),
    ("time", "Øvre tid [s]", 135),
    ("limit", "Krav [s]", 72),
    ("timing", "Utkoblingstid", 119),
    ("result", "Resultat", 111),
)


def number_text(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        return "—"
    return f"{value:.6g}".replace(".", ",")


def object_name(obj):
    names = (obj.get("data", {}).get("tag"), obj.get("name") or obj.get("id"))
    return " · ".join(dict.fromkeys(str(n) for n in names if n))


@dataclass
class EndCase:
    edge_id: str
    cable: str
    end: str
    device: str
    row: dict
    device_model: str = ""

    @property
    def fault(self):
        kind = self.row.get("fault_type")
        description = FAULTS.get(kind, kind or "Uavklart")
        if kind in ("LN", "LL", "3P", "DC") and self.row.get("connection_confirmed") is False:
            description += " (ubekreftet)"
        return description

    def status(self, key):
        if self.row["status"] == "skipped":
            return "skipped"
        return self.row.get(key) or "pending"

    @property
    def cable_only(self):
        value = self.row.get("cable_reference_a")
        if value is None or self.status("status") == "skipped":
            return "—"
        text = number_text(float(f"{value:.4g}"))
        low = self.row.get("magnetic_low_a")
        ia = self.row.get("pickup_a")
        if self.row.get("relation") == "below" and low is not None:
            return f"{text} < I4 ({number_text(low)} A)"
        if ia is not None and value < ia:
            return f"{text} < Ia"
        return text

    @property
    def upper_time(self):
        value = self.row.get("upper_s")
        if value is None or self.status("status") == "skipped":
            return "—"
        kind = {"trip": "utløsertid", "total_clearing": "brytetid"}.get(self.row.get("time_kind"), "tid")
        return f"{number_text(value)} ({kind})"

    @property
    def values(self):
        row = self.row if self.status("status") != "skipped" else {}
        return (
            self.cable,
            self.end,
            self.fault,
            self.device,
            number_text(row.get("ik_min_a")),
            self.cable_only,
            number_text(row.get("pickup_a")),
            STATUS[self.status("pickup_status")],
            self.upper_time,
            number_text(row.get("required_s")),
            STATUS[self.status("time_status")],
            STATUS[self.status("status")],
        )

    @property
    def notes(self):
        row = self.row
        if self.status("status") == "skipped":
            return [row.get("detail") or "Utelatt i valgt driftsscenario eller kontrollvalg."]
        notes = [f"Vernmodell · {self.device_model}"] if self.device_model else []
        if row.get("detail"):
            notes.append(row["detail"])
        if row.get("ik_min_a") is None:
            notes.append("Minste prospektive kortslutningsstrøm ved kabelenden er uavklart.")
        if row.get("cable_reference_a") is not None:
            notes.append(f"Ideell kilde, bare kabel · {number_text(row['cable_reference_a'])} A.")
            low, high = row.get("magnetic_low_a"), row.get("magnetic_high_a")
            if low is not None and high is not None:
                notes.append(
                    f"Magnetiske prøvestrømmer · I4 = {number_text(low)} A, I5 = {number_text(high)} A."
                )
        if row.get("ik_ceiling_a") is not None:
            notes.append(f"Øvre skranke for Ik min · {number_text(row['ik_ceiling_a'])} A.")
        if row.get("time_kind") == "no_trip":
            notes.append("Tidspunktet gjelder prøven for ikke-utløsning.")
        if row.get("lower_s") is not None:
            notes.append(f"Nedre tidsgrense · {number_text(row['lower_s'])} s.")
        return list(dict.fromkeys(notes))

    @property
    def references(self):
        row = self.row
        fields = (
            ("Nettgrunnlag", "source_reference"),
            ("Kabelgrunnlag", "source_ref"),
            ("Vern", "protection_reference"),
            ("Utløsestrøm", "pickup_reference"),
            ("Krav til utkoblingstid", "criterion_reference"),
            ("Krav fastsatt på", "criterion_source"),
            ("Standardgrunnlag", "standard"),
            ("Grunnlag valgt på", "standard_source"),
            ("Konflikt i standardgrunnlag", "standard_conflict"),
        )
        return [
            (label, str(row[key]).strip())
            for label, key in fields
            if row.get(key) and str(row[key]).strip() not in ("", "Ikke angitt")
        ]


def end_cases(project, edges, rows):
    """Keep every fault type, including disabled checks and cables without a solved feed."""
    by_edge = defaultdict(list)
    exclusions = {}
    for row in rows:
        if row["scope"] != "edge":
            continue
        if row["key"] == KEY:
            by_edge[row["id"]].append(row)
        elif row["key"] in ("scenario", "topology", "connection"):
            exclusions.setdefault(row["id"], row)
    nodes = {n["id"]: n for n in project["nodes"]}
    names = {uid: object_name(n) for uid, n in nodes.items()}
    for edge in edges:
        uid = edge["id"]
        data = edge["data"]
        known = by_edge.get(uid, ())
        if not known:
            if data.get("kind", "cable") != "cable" or (data.get("cable_basis") or {}).get("usage") in (
                "data",
                "instrument",
            ):
                continue
            excluded = exclusions.get(uid, {})
            known = [
                {
                    "status": "skipped" if excluded.get("status") == "skipped" else "pending",
                    "detail": excluded.get("detail")
                    or "Mangler kursendekontroll for kabelen i dette driftsscenarioet.",
                }
            ]
        for row in known:
            end_id = row.get("end_node_id")
            dev_id = row.get("device_id")
            end = names.get(end_id) or end_id or "Uavklart"
            dev = names.get(dev_id) or row.get("device_name") or dev_id or "Uavklart"
            device_data = nodes.get(dev_id, {}).get("data", {})
            model = " · ".join(
                str(device_data[k]) for k in ("manufacturer", "model") if device_data.get(k)
            )
            yield EndCase(uid, object_name(edge), end, dev, row, model)


def open_end_results(app):
    if not app.run_checks():
        return
    cases = list(end_cases(app.project, app.project["edges"], app.results))
    win = tk.Toplevel(app.root)
    win.title(HEADING + " · Voltverk")
    win.transient(app.root)
    place_dialog(win, app.root, (1240, 620), (680, 390))
    tools = ttk.Frame(win, padding=(12, 10, 12, 6))
    tools.pack(fill="x")
    ttk.Label(tools, text=HEADING, font=("TkDefaultFont", 13, "bold")).pack(side="left")
    scenario = app.project.get("settings", {}).get("scenario") or "Normalstilling"
    ttk.Label(tools, text=f"Driftsscenario · {scenario}").pack(side="right")
    filters = ttk.Frame(win, padding=(12, 0, 12, 6))
    filters.pack(fill="x")
    ttk.Label(filters, text="Resultat").pack(side="left")
    status = ttk.Combobox(
        filters, state="readonly", width=18, values=("Alle resultater", *STATUS.values())
    )
    status.current(0)
    status.pack(side="left", padx=5)
    count = ttk.Label(filters)
    count.pack(side="right")
    actions = ttk.Frame(win, padding=(12, 6))
    actions.pack(side="bottom", fill="x")
    ttk.Button(actions, text="Lukk", command=win.destroy).pack(side="right")
    panes = ttk.Panedwindow(win, orient="vertical")
    panes.pack(fill="both", expand=True, padx=12)
    table = ttk.Frame(panes)
    panes.add(table, weight=3)
    tree = ttk.Treeview(
        table, columns=[c[0] for c in COLUMNS], show="headings", height=8, selectmode="browse"
    )
    tree.configure(
        displaycolumns=(
            "circuit",
            "end",
            "fault",
            "result",
            "ik",
            "cable_only",
            "device",
            "ia",
            "pickup",
            "time",
            "limit",
            "timing",
        )
    )
    for key, label, width in COLUMNS:
        tree.heading(key, text=label, anchor="w")
        tree.column(key, minwidth=width, width=width, anchor="w")
    tree.tag_configure("fail", foreground="#992e23")
    tree.tag_configure("pending", foreground="#825315")
    tree.tag_configure("skipped", foreground="#53636e")
    table.columnconfigure(0, weight=1)
    table.rowconfigure(0, weight=1)
    xs = ttk.Scrollbar(table, orient="horizontal", command=tree.xview)
    ys = ttk.Scrollbar(table, orient="vertical", command=tree.yview)
    tree.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
    tree.grid(row=0, column=0, sticky="nsew")
    ys.grid(row=0, column=1, sticky="ns")
    xs.grid(row=1, column=0, sticky="ew")
    detail_box = ttk.Labelframe(panes, text="Beregningsgrunnlag", padding=4)
    panes.add(detail_box, weight=1)
    detail = tk.Text(
        detail_box, wrap="word", height=5, relief="flat", padx=6, pady=4, font="TkDefaultFont"
    )
    scrollbar = ttk.Scrollbar(detail_box, command=detail.yview)
    detail.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    detail.pack(fill="both", expand=True)

    def choose(_event=None):
        sel = tree.selection()
        open_course.configure(state="normal" if sel else "disabled")
        if sel:
            case = cases[int(sel[0])]
            content = [
                f"{case.cable} → {case.end}   ·   {case.fault}   ·   Vern {case.device}",
                *case.notes,
                *(f"{label} · {text}" for label, text in case.references),
            ]
        else:
            content = [
                "Ingen kabelstrekninger i utvalget."
                if not cases
                else "Ingen feiltilfeller med valgt resultat."
            ]
        detail.configure(state="normal")
        detail.delete("1.0", "end")
        detail.insert("1.0", "\n".join(content))
        detail.configure(state="disabled")

    def refresh(_event=None):
        tree.delete(*tree.get_children())
        for i, case in enumerate(cases):
            outcome = case.status("status")
            if status.current() == 0 or status.get() == STATUS[outcome]:
                tree.insert("", "end", iid=str(i), values=case.values, tags=(outcome,))
        ids = tree.get_children()
        if ids:
            wanted = next((i for i in ids if ("edge", cases[int(i)].edge_id) == app.selection), ids[0])
            tree.selection_set(wanted)
            tree.see(wanted)
        count.configure(text=f"{len(ids)} av {len(cases)} feiltilfeller")
        choose()

    def open_selected(_event=None):
        sel = tree.selection()
        if sel:
            key = ("edge", cases[int(sel[0])].edge_id)
            win.destroy()
            if app.select(key):
                app.drawing.reveal(key, focus=True)
                from circuit_fields import ENDPOINT_TAB

                app.open_circuit(tab=ENDPOINT_TAB)

    open_course = ttk.Button(actions, text="Åpne kurs…", command=open_selected)
    open_course.pack(side="right", padx=5)
    tree.bind("<<TreeviewSelect>>", choose)
    tree.bind("<Double-1>", open_selected)
    tree.bind("<Return>", open_selected)
    win.bind("<Escape>", lambda _e: win.destroy())
    status.bind("<<ComboboxSelected>>", refresh)
    refresh()
    win.grab_set()
    tree.focus_set()
    return win
