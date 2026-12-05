"""Candidate screening in the active, electrically continuous installation section."""

from copy import deepcopy
from collections import defaultdict
from dataclasses import dataclass

from engine import protection_current
from equipment_types import object_data_sets
from engineering import active_edges, evaluate
from time_current import (
    band_at,
    circuit_context,
    compatible_data,
    no,
    positive,
    sources_for_plot,
)

PENDING_TIME = "Beregner…"
PROTECTIVE = {"breaker", "motor_protection"}
CONVERSION = {"vfd", "ups", "inverter", "transformer"}
IDENTITY = (
    "manufacturer",
    "model",
    "order_code",
    "equipment_profile_id",
    "rating",
    "poles",
    "operating_system",
    "adjustable_ir",
    "ir_a",
    "trip_unit",
    "characteristic",
    "isd_a",
    "ii_a",
    "short_delay_s",
    "instantaneous_a",
    "magnetic_setting_a",
    "curve_ref",
    "curve_points",
    "curve_conditions",
    "curve_setting_a",
    "trip_a",
    "trip_s",
    "trip_ref",
    "rcd_ma",
    "residual_ma",
    "rcd_type",
)


def changed_protection(before, after):
    return any(before.get(k) != after.get(k) for k in IDENTITY)


def invalidate_replaced_time_bindings(project, node, new_data):
    """Detach project-specific time evidence from an altered device; preserve the actual report."""
    if (
        not node
        or node.get("kind") not in PROTECTIVE
        or not changed_protection(node["data"], new_data)
    ):
        return
    for edge in project.get("edges", []):
        data = edge["data"]
        if data.get("time_device_id") == node["id"]:
            data.pop("time_device_id")
    for load in project.get("nodes", []):
        for data in object_data_sets(load):
            if data.get("ext_fault_protection_id") == node["id"]:
                data.pop("ext_fault_protection_id")


@dataclass(frozen=True)
class Result:
    label: str
    reason: str


class Screening:
    def __init__(self, project, installed, rows=None):
        self.project = project
        self.installed = installed
        self.rows = evaluate(project) if rows is None else rows
        self.context = circuit_context(project, ("node", installed["id"]), self.rows)
        by_id = {n["id"]: n for n in project["nodes"]}
        children = defaultdict(list)
        edges = active_edges(project)
        for edge in edges:
            children[edge["source"]].append(edge)
        self.active = any(
            e["target"] == installed["id"] or e["source"] == installed["id"]
            for e in edges
        )
        self.coupled = bool(self.context.get("coupled"))
        self.cables = []
        self.motors = []
        # The protected cable zone ends at the next protective device. All
        # loads on the same voltage level still draw current through this one.
        stack = [(installed["id"], True)]
        visited = set()
        while stack:
            ident, protected = stack.pop()
            if ident in visited:
                self.coupled = True
                self.cables.clear()
                self.motors.clear()
                break
            visited.add(ident)
            for e in children.get(ident, []):
                n = by_id[e["target"]]
                if protected and e["data"].get("kind", "cable") != "wire":
                    self.cables.append(e["id"])
                if n["kind"] in CONVERSION:
                    continue
                if n["kind"] == "motor" or any(
                    k in n["data"] for k in ("start_trace", "start_current_a")
                ):
                    self.motors.append(n["id"])
                stack.append((n["id"], protected and n["kind"] not in PROTECTIVE))
        self.time_results = self._time_rows(self.rows)
        self.cache = {}
        self.installed_curve = None

    def set_catalogue(self, profiles):
        from time_current import resolve_device

        self.installed_curve = resolve_device(self.installed, profiles)[0]
        self.cache.clear()

    def _time_rows(self, rows):
        return [
            r
            for r in rows
            if r.get("scope") == "edge"
            and r.get("id") in self.cables
            and r.get("key") == "time"
        ]

    def candidate(self, row):
        from equipment_library import apply_equipment

        if row.get("installed"):
            return self.installed["data"]
        return apply_equipment(self.installed, row)

    def assess(self, row, full=True):
        cached = self.cache.get(row["id"])
        if cached is None or (full and cached[0].label == PENDING_TIME):
            self.cache[row["id"]] = self._assess(row, full)
        return self.cache[row["id"]]

    def calculate_candidate(self, row):
        """Pure calculation used by the worker. Only the UI thread commits results to cache."""
        return self._assess(row, full=True)

    def _assess(self, row, full):
        data = self.candidate(row)
        system = self.context.get("system")
        candidate_system = str(data.get("operating_system") or "").upper()
        conflict = (candidate_system == "DC" and system in ("AC1", "AC3")) or (
            candidate_system.startswith("AC") and system == "DC"
        )
        if conflict:
            entry = Result(
                "Feil system",
                f"Krets {system}. Apparatets oppgitte system er {candidate_system}.",
            )
            return (entry, entry, entry)
        if self.coupled:
            entry = Result(
                "Koblet nett",
                "Vernets matevei har parallelle kilder eller maske. Utkoblingstid, motorstart og driftsbelastning trenger en dokumentert feil- og belastningsfordeling.",
            )
            return (entry, entry, entry)
        if not self.active:
            entry = Result(
                "Inaktiv",
                "Ingen aktiv radiell matevei til dette vernet i valgt driftsbilde.",
            )
            return (entry, entry, entry)
        former = self.installed["data"]
        if (
            not row.get("installed")
            and former.get("poles")
            and data.get("poles")
            and str(former["poles"]) != str(data["poles"])
        ):
            entry = Result(
                "Polavvik",
                f"Montert vern har {former['poles']} poler, kandidaten har {data['poles']}. Avklar kobling og hvilke ledere som skal brytes.",
            )
            return (entry, entry, entry)
        application = ""
        if not system or not candidate_system:
            application = "Bekreft i databladet at vernet kan brukes med kretsens strømart."
        if not row.get("installed") and former.get("poles") and not data.get("poles"):
            application += " Kandidatens poltall er uavklart."
        if not row.get("installed"):
            former_ma = former.get("rcd_ma") or former.get("residual_ma")
            new_ma = data.get("rcd_ma") or data.get("residual_ma")
            if former_ma and (
                positive(former_ma) != positive(new_ma)
                or former.get("rcd_type") != data.get("rcd_type")
            ):
                new_residual = (
                    f"{new_ma} mA {data.get('rcd_type', '')}"
                    if new_ma
                    else "udokumentert"
                )
                application += f" Montert jordfeilutløser {former_ma} mA {former.get('rcd_type', '')}, kandidat {new_residual}. Avklar krav til jordfeilbeskyttelse."
        time = self._time(row, data, full)
        curve = (
            self.installed_curve
            if row.get("installed") and self.installed_curve
            else data
        )
        motor = self._motor(compatible_data(curve, system))
        drift = self._load(data)
        if application:
            # Existing time evidence may itself attest the mounted apparatus.
            def qualify(result):
                return Result(result.label, result.reason + " " + application.strip())

            if not row.get("installed") and time.label == "Innen krav":
                time = Result("Sjekk bruk", time.reason)
            time, motor, drift = (qualify(r) for r in (time, motor, drift))
        return time, motor, drift

    def _load(self, data):
        amps = self.context.get("load_a")
        limit = protection_current(data)
        setting = "Ir" if data.get("adjustable_ir") or data.get("ir_a") else "In"
        if amps is None:
            return Result("Uavklart", "Dimensjonerende strøm IB gjennom vernet mangler.")
        if limit is None:
            return Result(
                "Mangler " + setting,
                f"IB {no(amps)} A. Oppgi gyldig {setting} for kandidaten.",
            )
        return Result(
            "Innen grense" if amps <= limit else "For liten",
            f"IB {no(amps)} A · {setting} {no(limit)} A · margin {no(limit - amps)} A. Gjelder kontinuerlig belastning.",
        )

    def _motor(self, data):
        if not self.motors:
            return Result(
                "Ingen motor",
                "Ingen modellert motor på samme spenningsnivå nedstrøms i valgt driftsbilde.",
            )
        known = self.context["motors"]
        if not known:
            return Result(
                "Mangler start",
                "Mangler dokumentert startstrøm, varighet og gyldig driftsbilde for "
                + ", ".join(self.motors)
                + ".",
            )
        points, zone, _, _ = sources_for_plot(data)
        details, labels = [], set()
        for motor in known:
            samples = motor["points"]
            for t, a in samples:
                band = band_at(data, a) if points else None
                if zone and a >= zone[0]:
                    label = (
                        "Ved magn. terskel" if a <= zone[1] else "Over magn. terskel"
                    )
                    detail = f"{label} {no(zone[0])}–{no(zone[1])} A. Magnetisk brytetid må dokumenteres."
                elif band:
                    lo, hi = band
                    label = (
                        "Under bånd" if t < lo else "Over bånd" if t > hi else "I bånd"
                    )
                    detail = f"{label} {no(lo)}–{no(hi)} s."
                else:
                    label, detail = (
                        "Uavklart",
                        "Ingen termisk kurvedekning for dette punktet og valgt innstilling.",
                    )
                labels.add(label)
                details.append(f"{motor['name']}: {no(a)} A / {no(t)} s. {detail}")
        unknown = set(self.motors) - {m["id"] for m in known}
        if unknown:
            labels.add("Uavklart")
            details.append("Startdata mangler for " + ", ".join(sorted(unknown)) + ".")
        priority = (
            "Over magn. terskel",
            "Ved magn. terskel",
            "Over bånd",
            "I bånd",
            "Uavklart",
            "Under bånd",
        )
        label = next((v for v in priority if v in labels), "Uavklart")
        details.append(
            "Grafisk sammenligning av motorens egne startpunkter. Kontroller samtidig last, forvarming og oppgitt startforløp."
        )
        if data.get("curve_ref"):
            details.append(str(data["curve_ref"]))
        return Result(label, "\n".join(details))

    def _time(self, row, data, full):
        if not self.cables:
            return Result(
                "Ingen kabel",
                "Ingen aktiv utgående kabelforbindelse før neste vern eller spenningsomforming.",
            )
        same = row.get("installed") or not changed_protection(
            self.installed["data"], data
        )
        provisional_ac = False
        if same and not row.get("installed"):
            keys = {
                k
                for k in self.installed["data"].keys() | data.keys()
                if k.startswith("bound_")
            }
            same = all(self.installed["data"].get(k) == data.get(k) for k in keys)
        if same:
            rows = self.time_results
        else:
            ac = self.context.get("system") in ("AC1", "AC3")
            dc_data = self.context.get("system") == "DC" and all(
                data.get(k) for k in ("trip_a", "trip_s", "trip_ref")
            )
            envelope = ac and all(
                data.get(k)
                for k in (
                    "bound_i_min",
                    "bound_i_max",
                    "bound_t_s",
                    "bound_ref",
                    "bound_conditions",
                    "bound_setting_a",
                    "bound_fault_kind",
                    "bound_system",
                    "bound_voltage",
                    "bound_hz",
                )
            )
            if not dc_data and not envelope:
                return Result(
                    "Uavklart",
                    "Kandidaten trenger dokumentert øvre total brytetid for kablenes feilstrømmer, valgt innstilling og driftsbilde. En utløsekarakteristikk alene angir ikke total brytetid.",
                )
            if not full:
                return Result(
                    PENDING_TIME,
                    "Beregner kandidatens dokumenterte tidsgrunnlag i det aktive driftsbildet.",
                )
            # External measurements belong to the installed apparatus. AC catalog
            # envelopes are hypothetical until the engineer binds them on site.
            draft = deepcopy(self.project)
            obj = next(n for n in draft["nodes"] if n["id"] == self.installed["id"])
            invalidate_replaced_time_bindings(draft, obj, data)
            obj["data"] = deepcopy(data)
            if envelope:
                provisional_ac = True
                obj["data"]["bound_device_id"] = obj["id"]
                for edge in draft["edges"]:
                    if (
                        edge["id"] in self.cables
                        and edge["data"].get("time_method") == "certified_range"
                    ):
                        edge["data"]["time_device_id"] = obj["id"]
            rows = self._time_rows(evaluate(draft))
        if not rows:
            return Result(
                "Uavklart",
                "Ingen tidskontroll med dokumentert grunnlag for de aktive kablene.",
            )
        statuses = {r["status"] for r in rows}
        if statuses == {"skipped"}:
            label = "Utelatt"
        elif "fail" in statuses:
            label = "Overskrider"
        elif statuses == {"pass"} and {r["id"] for r in rows} == set(self.cables):
            label = "Innen krav"
        else:
            label = "Uavklart"
        details = [f"{r['id']} · {r['title']} · {r['detail']}" for r in rows]
        if provisional_ac:
            if label == "Innen krav":
                label = "Betinget"
            details.insert(
                0,
                "Kandidatsjekk med midlertidig kobling av dokumentert produsentområde. Bekreft modell, innstilling og vilkår og tilordne tidsgrunnlaget til det monterte vernet.",
            )
        return Result(label, "\n".join(details))
