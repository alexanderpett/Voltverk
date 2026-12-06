"""Compare cable candidates at one circuit end without changing the drawing."""
from dataclasses import dataclass
import re

from endpoint_cable import cable_reference_estimates
from engine import fmt, number
from engineering import evaluate, resolve_settings
from overload import assess_overload


@dataclass(frozen=True)
class Indication:
    label: str
    detail: str
    area: float | None
    qualifies: bool
    group: tuple
    overload_label: str
    sufficient_cable_reference: bool


def _replace(project, edge_id, data):
    return dict(project, edges=[dict(e, data=data) if e["id"] == edge_id else e
                                for e in project["edges"]])


def _group(raw):
    return tuple(raw.get(k) for k in ("family", "material", "method", "voltage", "cores",
                                      "equal_working_cores", "neutral_model", "reference"))


def _underrated_voltage(raw, cases, electrical):
    """Flag a clear U0/U mismatch for a known AC connection."""
    match = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)\s*(k?V)",
                         str(raw.get("voltage") or "").strip(), re.IGNORECASE)
    if not match or electrical.get("system") not in ("AC1", "AC3"):
        return ""
    scale = 1000 if match[3].lower() == "kv" else 1
    u0, u = (float(s.replace(",", ".")) * scale for s in match.group(1, 2))
    for case in cases:
        v = number(case, "loop_nominal_v")
        if not v or not case.get("connection_confirmed"):
            continue
        if case["fault_type"] == "LL" and v > u:
            return f"Valgt L–L-spenning {fmt(v)} V overstiger kabelens U = {fmt(u)} V."
        earthing = str(electrical.get("earthing") or "").upper()
        if case["fault_type"] == "LN" and earthing in ("TN", "TN-S", "TN-C", "TN-C-S", "TT") and v > u0:
            return f"Valgt L–N-spenning {fmt(v)} V overstiger kabelens U₀ = {fmt(u0)} V."
    return ""


class CableScreening:
    def __init__(self, project, edge, electrical):
        self.project = project
        self.edge_id = edge["id"]
        self.electrical = electrical
        # A drawn connection can be assigned its first cable from this window.
        trial_data = dict(edge["data"], kind="cable")
        if (trial_data.get("cable_basis") or {}).get("usage") in ("data", "instrument"):
            trial_data.pop("cable_basis", None)
            trial_data.pop("cable_product", None)
        trial = _replace(project, self.edge_id, trial_data)
        self.effective = resolve_settings(trial, "edge", self.edge_id)
        rows = [r for r in evaluate(trial) if r["id"] == self.edge_id and r["scope"] == "edge"]
        self.cases = [r for r in rows if r["key"] == "endpoint_protection" and r["status"] != "skipped"]
        coordination = next((r for r in rows if r["key"] == "protection"), {})
        self.load = number(coordination, "ib_a", zero=True)
        self.overload_context = coordination.get("overload_context") or {"system": None}
        self.disabled = {r["key"] for r in rows if r["status"] == "skipped"}
        self.overload_available = {r["key"] for r in rows} >= {"protection", "i2"}
        device_id = coordination.get("device_id")
        self.protector = next((n for n in project["nodes"] if n["id"] == device_id), None)
        if not self.protector:
            # A documented fault response can still support the separate cable reference.
            ids = {r.get("device_id") for r in self.cases}
            if len(ids) == 1:
                self.protector = next((n for n in project["nodes"] if n["id"] in ids), None)

    def indication(self, raw, after):
        """Cheap table screening. A positive indication never certifies a cable."""
        group, area = _group(raw), number(raw, "area")

        overload_label, overload_failure = "Uavklart", ""

        def result(label, detail, qualifies=False):
            if overload_failure:
                detail = f"{detail} {overload_failure}"
            return Indication(label, detail, area, qualifies and not overload_failure, group, overload_label, qualifies)

        basis = after.get("cable_basis") or {}
        if basis.get("usage") in ("instrument", "data"):
            return result("Signal/data", "Kabelraden mangler grunnlag for dimensjonering av en kraftkurs.")
        mismatch = _underrated_voltage(raw, self.cases, self.electrical)
        if mismatch:
            return result("Spenning", mismatch)
        if basis.get("rating_status") == "no_margin":
            return result("Ingen margin", basis.get("rating_reason") or "Ingen termisk margin ved valgt temperatur.")
        device = self.protector["data"] if self.protector else {}
        iz = number(after, "iz")
        from standard_basis import apply_effective

        installed = apply_effective(after, self.effective)
        checks = assess_overload(installed, device, load_a=self.load, **self.overload_context)
        states = {("skipped" if key in self.disabled else check["status"]) for key, check in checks.items()}
        if self.overload_available and states == {"pass"}:
            overload_label = "Innen krav"
        elif states == {"skipped"}:
            overload_label = "Utelatt"
        elif "fail" in states:
            overload_label = "Avvik"
            violation = next(check for key, check in checks.items() if key not in self.disabled and check["status"] == "fail")
            overload_failure = violation["detail"]
        if (not self.cases or not self.protector or not number(after, "length")):
            return result("Uavklart", "Lengde og et aktivt oppstrøms vern på samme spenningsnivå trengs for kabelindikasjonen.")
        pairs = [r for r in self.cases if r.get("fault_type") in ("LN", "LL")]
        if not pairs:
            return result("Uavklart", "Denne mateveien har ikke grunnlag for en indikasjon fra en L–N- eller L–L-sløyfe.")
        if any(r.get("phase_assignment") == "ABC" for r in pairs):
            cores = number(raw, "equal_working_cores")
            if cores == 2:
                return result("Lederføring", "To strømførende ledere dekker ikke den valgte trefaseføringen.")
        comparisons = []
        for case in pairs:
            mode = case["fault_type"]
            pickup = number(case, "pickup_a")
            voltage = number(case, "loop_nominal_v")
            if not pickup or not voltage:
                continue
            estimates = cable_reference_estimates(
                dict(data=after), line_v=voltage, ln_v=voltage,
                cmin=case.get("cable_reference_factor") or case.get("minimum_voltage_factor"),
                modes=[mode], device_data=device, frequency_hz=self.electrical.get("frequency"))
            if estimates:
                e = estimates[0]
                threshold = "I₅" if e.get("magnetic_high_a") == pickup else "innslagsterskelen"
                comparisons.append((e["cable_reference_a"] / pickup, threshold, pickup, e))
        if not comparisons:
            return result("Uavklart", "Kontroller lederpar, nominell spenning, cmin, vernets innslagsterskel og kabelens varme ledermotstand.")
        ratio, threshold, pickup, e = min(comparisons, key=lambda item: item[0])
        desc = (f"{e['note']} Sammenligningsverdi for {threshold} er {fmt(pickup)} A. "
                + (f"Korrigert Iz = {fmt(iz)} A." if iz else "Korrigert Iz er uavklart."))
        if ratio < 1:
            return result("Under I₅" if threshold == "I₅" else "Under terskel", desc)
        if len(comparisons) != len(pairs):
            return result("Uavklart", desc + " Én eller flere aktuelle feilsløyfer mangler grunnlag.")
        return result("Mulig", desc, True)

    def selection_checks(self, after):
        """Run the normal calculation on the proposed installation, including upstream impedance."""
        from report import STATUS, rule_lines
        checks = []
        keys = {"ampacity", "protection", "i2", "drop", "adiabatic", "endpoint_protection"}
        for row in evaluate(_replace(self.project, self.edge_id, after)):
            if row["scope"] != "edge" or row["id"] != self.edge_id or row["key"] not in keys:
                continue
            detail = "\n".join([f"{STATUS[row['status']]} · {row['detail']}", *rule_lines(row)])
            checks.append((row["title"], detail))
        return checks
