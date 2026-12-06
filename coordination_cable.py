"""Cable checks as reported by the electrical engine for the active study."""

from collections import Counter
from tkinter import ttk

from coordination_plot import engineering_value
from native_layout import wrap_at_width
from report import STATUS


GROUPS = (
    ("Overlast", ("protection", "ampacity")),
    ("Utløsestrøm I₂", ("i2",)),
    ("Kortslutning · fase", ("adiabatic",)),
    ("Kortslutning · PE", ("pe_adiabatic",)),
)
CHECK_KEYS = {key for _, keys in GROUPS for key in keys}
BASIS_KEYS = ("scenario", "connection", "topology")
RANK = {"fail": 0, "pending": 1, "skipped": 2, "calculated": 3, "pass": 4}
COLORS = {"fail": "#9b3426", "pending": "#815712", "pass": "#126047", "skipped": "#58636b"}


def index_rows(rows):
    result = {}
    for row in rows:
        if row["scope"] == "edge" and (row["key"] in CHECK_KEYS or row["key"] in BASIS_KEYS):
            result.setdefault(row["id"], {}).setdefault(row["key"], []).append(row)
    return result


def critical(rows):
    return min(rows, key=lambda r: RANK.get(r["status"], 1), default={})


def field(row, *keys):
    return next((row[k] for k in keys if row.get(k) is not None), None)


def current_record(row, structured, legacy):
    # A failed bound may populate actual/limit with In/Ir. An explicitly
    # unknown IB or Iz must never be substituted with the tripping setting.
    return row.get(structured, row.get(legacy))


def reading(value):
    if not isinstance(value, (int, float)):
        return "–"
    value = round(value, 2) if abs(value) >= 0.01 else float(f"{value:.3g}")
    return engineering_value(value)


def describe(key, records, capacity):
    row = critical(records)
    if not row or row["status"] == "skipped":
        return "Uten beregnet resultat" if not row else "Utelatt i kontrollvalget"
    if key == "protection":
        ib = current_record(row, "ib_a", "actual")
        iz = current_record(row, "iz_a", "limit")
        ib = ib if ib is not None else field(capacity, "ib_a", "actual")
        iz = iz if iz is not None else field(capacity, "iz_a", "limit")
        symbol = row.get("rating_symbol") or ("Ir" if " Ir " in row["title"] else "In")
        return f"IB {reading(ib)} · {symbol} {reading(row.get('device_rating_a'))} · Iz {reading(iz)} A"
    if key == "i2":
        limit = row.get("limit")
        factor = reading(row.get("i2_factor"))
        basis = "grense" if factor == "–" else factor + " × Iz"
        return f"I₂ {reading(field(row, 'i2_a', 'actual'))} A / {basis} {reading(limit)} A"
    return f"I²t {reading(row.get('actual'))} / k²S² {reading(row.get('limit'))} A²s"


class CableReadout(ttk.Frame):
    def __init__(self, master, on_select, on_details):
        super().__init__(master, padding=(10, 3, 10, 2))
        self.on_select = on_select
        self.cable_ids = []
        self.selected = None
        self.all_checks = {}
        self.details = []
        self.remember = {}
        self.zone = None
        self.edges = {}
        self.header = ttk.Frame(self)
        self.header.pack(fill="x")
        ttk.Label(self.header, text="Kabelvern", font=("TkDefaultFont", 10, "bold")).pack(side="left")
        self.choice = ttk.Combobox(self.header, width=18, state="readonly")
        self.choice.pack(side="left", padx=(8, 4))
        self.choice.bind("<<ComboboxSelected>>", self._chosen)
        self.scope = ttk.Label(self.header, foreground="#345260", anchor="w")
        self.scope.pack(side="left", fill="x", expand=True)
        self.more = ttk.Button(self.header, text="Kontrollgrunnlag…", command=on_details)
        self.more.pack(side="right")
        self.values = ttk.Frame(self)
        self.cells = {}
        for col, (title, keys) in enumerate(GROUPS):
            self.values.columnconfigure(col, weight=1, uniform="cable")
            cell = ttk.Frame(self.values, padding=(0 if col == 0 else 6, 1))
            cell.grid(row=0, column=col, sticky="nsew")
            head = ttk.Label(cell, font=("TkDefaultFont", 9, "bold"), justify="left")
            head.pack(fill="x")
            value = ttk.Label(cell, justify="left", anchor="nw", width=1)
            value.pack(fill="x")
            wrap_at_width(head, cell, 1, 8)
            wrap_at_width(value, cell, 1, 8)
            self.cells[keys[0]] = (head, value)

    def set_zone(self, cables, focus, device_name, rows, preferred=None):
        self.zone = focus
        self.all_checks = rows
        self.edges = {edge["id"]: edge for edge in cables}
        self.cable_ids = list(self.edges)
        self.focus_name = device_name
        labels = [str(e.get("data", {}).get("tag") or e.get("name") or e["id"]) for e in cables]
        counts = Counter(labels)
        labels = [f"{tag} ({edge['id']})" if counts[tag] > 1 else tag
                  for tag, edge in zip(labels, cables)]
        self.choice.configure(values=labels)
        if self.cable_ids:
            self.values.pack(fill="x")
            # Preserve the user's cable when switching between upstream devices.
            # When entering from a breaker, start with its most consequential result.
            default = self.remember.get(focus, preferred)
            if default not in self.edges:
                def priority(ident):
                    checks = rows.get(ident, {})
                    return min((RANK.get(critical(checks.get(k, [])).get("status", "pending"), 1)
                                for k in CHECK_KEYS), default=1)
                default = min(self.cable_ids, key=priority)
            self.choice.configure(state="readonly" if len(cables) > 1 else "disabled")
            self.choice.current(self.cable_ids.index(default))
        else:
            self.values.pack_forget()
            self.choice.set("")
            self.choice.configure(state="disabled")
        self._chosen()

    def _chosen(self, event=None):
        index = self.choice.current()
        self.selected = self.cable_ids[index] if 0 <= index < len(self.cable_ids) else None
        if event and self.selected:
            self.remember[self.zone] = self.selected
        if self.selected is None:
            text = f"Ingen kabel i vernesonen til {self.focus_name}." if self.focus_name else "Ingen kabel valgt."
            self.scope.configure(text=text)
            self.more.state(["disabled"])
            self.details = []
            self.on_select()
            return
        self.more.state(["!disabled"])
        scope = f"Vern {self.focus_name}" if self.focus_name else "Matevei uavklart"
        if len(self.cable_ids) > 1:
            scope += f"  ·  {len(self.cable_ids)} kabler"
            others = sum(
                any(r["status"] == "fail" for key in CHECK_KEYS for r in self.all_checks.get(uid, {}).get(key, []))
                for uid in self.cable_ids if uid != self.selected
            )
            if others:
                scope += f"  ·  øvrige kabler med avvik: {others}"
        self.scope.configure(text=scope)
        self.details = [f"Kabelvern · {self.choice.get()} · {scope}",
                        "Iz er lederens korrigerte strømføringsevne ved kontinuerlig belastning. "
                        "Kortslutningsholdfastheten kontrolleres mot gjennomsluppet energi for hver leder."]
        checks = self.all_checks.get(self.selected, {})
        service = critical([r for key in BASIS_KEYS for r in checks.get(key, [])
                            if r["status"] in ("pending", "skipped")])
        if service:
            self.details.append(service["detail"])
        for title, keys in GROUPS:
            rows = [r for key in keys for r in checks.get(key, [])]
            main = keys[0]
            status = (critical(rows) or service).get("status", "pending")
            # If a check is absent it cannot qualify another successful check.
            if status == "pass" and any(key not in checks for key in keys):
                status = "pending"
            label = "Uavklart" if status == "pending" else STATUS.get(status, status)
            head, value = self.cells[main]
            head.configure(text=f"{title} · {label}", foreground=COLORS.get(status, "#345260"))
            reading_text = describe(main, checks.get(main, []), critical(checks.get("ampacity", [])))
            if not rows and service:
                reading_text = service["title"]
            value.configure(text=reading_text)
            self.details.append("")
            self.details.append(f"{title} · {label}")
            for r in rows:
                self.details.append(f"{r['title']} · {STATUS.get(r['status'], r['status'])}")
                self.details.append(r["detail"])
                if r.get("actual") is None and r.get("reported_i2t_a2s") is not None:
                    self.details.append(f"Oppgitt I²t {reading(r['reported_i2t_a2s'])} A²s · grunnlag uavklart.")
                for tag, key in (
                    ("Produktgrunnlag", "i2_reference"), ("Kravgrunnlag", "criterion_reference"),
                    ("Material- og temperaturgrunnlag", "material_ref"), ("Energigrunnlag", "energy_ref"),
                    ("Produsentens I²t-kurve", "product_energy_curve"), ("Normgrunnlag", "standard"),
                ):
                    v = r.get(key)
                    if v and v != "Ikke angitt" and str(v) not in r["detail"]:
                        self.details.append(f"{tag} · {v}")
            if not rows:
                self.details.append("Ingen beregningsrad i valgt driftsscenario.")
        self.on_select()
