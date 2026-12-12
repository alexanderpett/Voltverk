"""Candidate screening in the active, electrically continuous installation section."""

from copy import deepcopy
import re
from dataclasses import dataclass

from engine import protection_current
from equipment_types import object_data_sets
from engineering import _active, _basis, _prepared, evaluate
from endpoint_protection import terminal_operating_voltages
from fault_trip_evidence import breaking_test_scope, operating_voltage_conflict
from protection_study import study_context
from report import rule_lines
from time_current import (
    compatible_data,
    no,
    positive,
    sources_for_plot,
)

PENDING_TIME = "Beregner…"
PROTECTIVE = {"breaker", "motor_protection"}
IDENTITY = (
    "device_class",
    "manufacturer",
    "model",
    "order_code",
    "equipment_profile_id",
    "rating",
    "poles",
    "operating_system",
    "max_operating_ac_v",
    "max_operating_ac_ref",
    "adjustable_ir",
    "ir_a",
    "trip_unit",
    "characteristic",
    "protection_model",
    "rating_plug",
    "tr_s",
    "short_i2t",
    "isd_a",
    "ii_a",
    "short_delay_s",
    "instantaneous_a",
    "magnetic_setting_a",
    "curve_ref",
    "curve_points",
    "curve_graphics",
    "curve_time_kind",
    "curve_conditions",
    "curve_invalidated_by",
    "curve_setting_a",
    "trip_a",
    "trip_s",
    "trip_ref",
    "dc_trip_max_a",
    "dc_trip_voltage",
    "dc_connection_ref",
    "dc_trip_points",
    "dc_voltage_range_v",
    "rcd_ma",
    "residual_ma",
    "rcd_type",
)


def changed_protection(before, after):
    return any(before.get(k) != after.get(k) for k in IDENTITY)


def invalidate_replaced_time_bindings(project, node, new_data):
    """Detach project-specific time evidence from an altered device; preserve the actual report."""
    if not node or node.get("kind") not in (PROTECTIVE | {"rcd"}):
        return
    old = node["data"]
    bound_fields = ("bound_i_min", "bound_i_max", "bound_t_s", "bound_ref", "bound_conditions",
                    "bound_setting_a", "bound_system", "bound_fault_kind", "bound_voltage", "bound_hz")
    new_bound = any(old.get(k) != new_data.get(k) for k in bound_fields)
    rebound = new_data.get("bound_device_id") == node["id"] and not old.get("bound_device_id")
    if new_bound or rebound:
        new_data.pop("bound_invalidated_by", None)
    if not changed_protection(old, new_data):
        return
    i2_fields = ("i2_a", "i2_ref", "i2_setting_a", "i2_time_s")
    i2_identity = ("equipment_profile_id", "manufacturer", "order_code", "model", "rating", "ir_a",
                   "adjustable_ir", "trip_unit", "characteristic", "protection_model", "rating_plug")
    new_profile_evidence = (new_data.get("equipment_profile_id") != old.get("equipment_profile_id")
                            and {"i2_a", "i2_ref"}.issubset(new_data.get("equipment_profile_fields") or ()))
    if (old.get("i2_a") is not None and not new_profile_evidence
            and any(old.get(k) != new_data.get(k) for k in i2_identity)
            and all(old.get(k) == new_data.get(k) for k in i2_fields)):
        # Retain the record for review, outside the active device characteristics.
        new_data["previous_i2_evidence"] = {k: new_data.pop(k) for k in i2_fields if k in new_data}
    setpoint_changed = any(old.get(k) != new_data.get(k) for k in
                           ("ir_a", "isd_a", "tr_s", "short_delay_s", "ii_a", "short_i2t", "magnetic_setting_a"))
    if setpoint_changed:
        # Only detach inherited evidence. Newly supplied evidence remains available
        # for a deliberate rebind to the new setting and operating case.
        if not new_bound:
            new_data.pop("bound_device_id", None)
            if new_data.get("bound_ref"):
                new_data["bound_invalidated_by"] = "Utløserinnstilling endret"
        altered = [k for k in ("tr_s", "isd_a", "short_delay_s", "ii_a", "short_i2t", "magnetic_setting_a")
                   if old.get(k) != new_data.get(k)]
        if (altered and not new_data.get("protection_model") and
            any(new_data.get(k) for k in ("curve_points", "curve_graphics", "instantaneous_a")) and
            all(old.get(k) == new_data.get(k) for k in ("curve_points", "curve_graphics", "instantaneous_a", "curve_ref"))):
            new_data["curve_invalidated_by"] = altered
        point = ("trip_a", "trip_s", "trip_ref")
        if all(new_data.get(k) for k in point) and all(old.get(k) == new_data.get(k) for k in point):
            new_data["previous_trip_evidence"] = {k: new_data.pop(k) for k in point}
    for collection, references in (("edges", ("time_device_id",)),
                                   ("nodes", ("ext_fault_protection_id", "ex_protection_id"))):
        for obj in project.get(collection, []):
            for data in object_data_sets(obj):
                for key in (*references, "shock_ads_device_id"):
                    if data.get(key) == node["id"]:
                        data.pop(key)


@dataclass(frozen=True)
class Result:
    label: str
    reason: str


def capacity_applies(condition, voltage, system, frequency, poles):
    """Match the catalogue voltage/frequency notation, retaining wiring caveats."""
    match = re.fullmatch(
        r"\s*(\d+(?:[.,]\d+)?)(?:\s*([–−/\-])\s*(\d+(?:[.,]\d+)?))?\s*V\s*(AC|DC)"
        r"(?:,\s*(\d+)(?:/(\d+))?\s*Hz)?\s*", condition, flags=re.IGNORECASE)
    if not match or match[4].upper() != ("DC" if system == "DC" else "AC"):
        return False
    a, b = positive(match[1]), positive(match[3])
    if not a or not voltage:
        return False
    if b is None:
        compatible = voltage == a
    elif match[2] == "/":
        compatible = voltage in (a, b)
        # 230/400 V is a phase-to-neutral/line-to-line application, not two
        # independent 1-pole breaking ratings at those voltages.
        if b / a > 1.5:
            compatible = voltage == a and system == "AC1" or voltage == b and system == "AC3" and str(poles) in ("3", "4")
    else:
        compatible = a <= voltage <= b
    if not match[5] and system in ("AC1", "AC3") and frequency not in (50, 60):
        return False
    if match[5] and frequency not in {positive(match[5]), positive(match[6])} - {None}:
        return False
    return compatible


def characteristic_data(data, context):
    """Check recorded apparatus application conditions before plotting at this bus."""
    result = dict(data)
    bus = context.get("system")
    apparatus = str(data.get("operating_system") or "").upper()
    voltage, hz = context.get("voltage_v"), context.get("frequency_hz")
    if hz is not None:
        result["frequency"] = hz
    if voltage is not None:
        result["voltage_v"] = voltage
    reason = ""
    if bus not in ("AC1", "AC3", "DC") or apparatus not in ("AC1", "AC3", "AC", "DC"):
        reason = "Strømart må være dokumentert for både kurs og vern."
    elif apparatus not in (bus, "AC" if bus.startswith("AC") else "DC"):
        reason = "Vernets oppgitte strømart eller fasetall avviker fra kursen."
    elif bus == "DC" and data.get("dc_voltage_range_v"):
        from vern_electronic import voltage_conflict
        reason = (voltage_conflict(data, positive(voltage))
                  or voltage_conflict(data, positive(context.get("source_voltage_v"))))
    elif bus in ("AC1", "AC3") and (conflict := operating_voltage_conflict(
        data, context.get("operating_voltage_v", voltage if bus == "AC1" or positive(data.get("poles")) in (3, 4) else None)
    )):
        reason = conflict
    elif bus in ("AC1", "AC3"):
        ranges = data.get("icu_ratings")
        single_pole_fault = bus == "AC1" and context.get("fault_type") in ("LN", "LPE")
        if single_pole_fault:
            _, voltage, _ = breaking_test_scope(data, bus, voltage, context["fault_type"])
        limits = ("icn1_voltage", "icn_voltage", "icu_voltage") if single_pole_fault else ("icn_voltage", "icu_voltage")
        conditions = [str(data[k]) for k in limits if data.get(k)]
        if ranges and isinstance(ranges, list):
            supported = voltage is not None and any(
                isinstance(r, dict) and positive(r.get("min_v")) and positive(r.get("max_v"))
                and positive(r["min_v"]) <= voltage <= positive(r["max_v"]) for r in ranges)
            if not supported or hz not in (data.get("icu_frequencies_hz") or ()):
                reason = "Spenningsområde eller frekvens for vernets dokumenterte anvendelse avviker."
        elif conditions and not any(capacity_applies(v, voltage, bus, hz, data.get("poles")) for v in conditions):
            reason = "Vernets dokumenterte spenningsområde og frekvens må samsvare med kursen."
        elif hz not in (50, 60) and (
            data.get("protection_model") or any("60898" in str(data.get(k) or "")
                                                for k in ("icn_standard", "product_standard"))):
            reason = "Denne utløsekarakteristikken krever dokumentert 50/60 Hz AC."
    if reason:
        for k in ("protection_model", "curve_points", "curve_graphics", "instantaneous_a", "trip_ref", "bound_ref"):
            result.pop(k, None)
        result["_curve_warning"] = reason
    for k in ("curve_ref", "trip_ref", "bound_ref", "bound_conditions"):
        if k in result:
            result[k] = str(result[k] or "").strip()
    return result


class Screening:
    def __init__(self, project, installed, rows=None):
        self.project = project
        self.installed = installed
        self.rows = evaluate(project) if rows is None else rows
        # A standalone RCD is not an overcurrent device. Using its selection
        # directly would display the upstream breaker's figures as its own.
        selection = None if installed["kind"] == "rcd" else ("node", installed["id"])
        self.context = study_context(project, selection, self.rows)
        self.active = self.context["active"]
        self.coupled = self.context["coupled"]
        self.cables = self.context["protected_cables"]
        self.motors = self.context["motor_ids"]
        self.time_results = self._time_rows(self.rows)
        self.endpoint_rows = self._endpoint_rows(self.rows)
        self._use_confirmed_pair()
        self.pair_voltage = self.context.get("voltage_v") if self.context.get("system") == "AC1" else None
        if self.active and self.context.get("system") == "AC3":
            nodes, edges, _ = _active(project)
            model, _, _ = _prepared(project, nodes, edges, _basis(project, nodes, edges))
            _, pairs = terminal_operating_voltages(model)
            self.pair_voltage = pairs.get(installed["id"])
        self.cache = {}
        self.installed_curve = None

    def _use_confirmed_pair(self):
        """A low-pole branch on a 3-phase board can have a different terminal voltage."""
        points = self.endpoint_rows
        if positive(self.installed["data"].get("poles")) not in (1, 2) or not points:
            return
        kinds = {r.get("fault_type") for r in points}
        if not (kinds in ({"LN"}, {"LL"}) and all(r.get("connection_confirmed") for r in points)):
            return
        kind = next(iter(kinds))
        terminals = {(r.get("evidence_context") or {}).get("voltage_v") for r in points}
        if len(terminals) != 1 or None in terminals:
            return
        same_pair_max = [p["max_a"] for p in self.context.get("fault_points", ())
                         if p["scope"] == "node" and p["id"] == self.installed["id"] and
                         p["kind"] == kind and p["max_a"] is not None]
        actual = dict(system="AC1", voltage_v=next(iter(terminals)), fault_type=kind,
                      ik_max_a=max(same_pair_max, default=None), ik_max_kind=kind,
                      ik_max_for_breaking=bool(same_pair_max))
        self.context.update(actual)
        self.context["terminal_by_device"][self.installed["id"]].update(actual)

    def criteria_summary(self):
        if self.installed["kind"] == "rcd":
            return "Jordfeilbryter · Kontroller overstrømsvern separat. Ved apparatbytte må vernesonen vurderes på nytt."
        ctx = self.context
        def show(key, unit, divisor=1):
            value = ctx.get(key)
            return f"{no(value / divisor)} {unit}" if value is not None else "Uavklart"
        return "      ".join((
            "IB  " + show("load_a", "A"),
            "Laveste Iz  " + show("iz_a", "A"),
            "Ik min, vernesone  " + show("ik_min_a", "kA", 1000),
            "Ik maks ved vern  " + show("ik_max_a", "kA", 1000),
        ))

    def _confirm_pair(self, data):
        return {positive(self.installed["data"].get("poles")), positive(data.get("poles"))} == {1, 2}

    def _voltage_conflict(self, data):
        system = self.context.get("system")
        if system == "DC" and data.get("dc_voltage_range_v"):
            from vern_electronic import voltage_conflict
            conflict = (voltage_conflict(data, positive(self.context.get("voltage_v")))
                        or voltage_conflict(data, positive(self.context.get("source_voltage_v"))))
            return Result("Avvik", conflict) if conflict else None
        if system not in ("AC1", "AC3"):
            return None
        voltage = self.pair_voltage if positive(data.get("poles")) in (1, 2) else self.context.get("voltage_v")
        conflict = operating_voltage_conflict(data, voltage)
        return Result("For høy spenning", conflict) if conflict else None

    def breaking(self, row):
        if self.installed["kind"] == "rcd" or row.get("kind") == "rcd":
            return Result("Uavklart", "Kontroller kortslutningsvernet separat fra jordfeilbryteren.")
        data = self.candidate(row)
        ctx = self.context
        if not self.active or self.coupled:
            return Result("Uavklart", "Krever en entydig, aktiv matevei og prospektiv feilstrøm ved vernet.")
        system = ctx.get("system")
        device_system = data.get("operating_system")
        if system not in ("AC1", "AC3", "DC") or device_system not in ("AC", "DC", "AC1", "AC3"):
            return Result("Uavklart", "Strømart må være dokumentert for både vern og kurs.")
        if device_system not in (system, "AC" if system.startswith("AC") else "DC"):
            return Result("Feil system", "Den oppgitte bryteevnen gjelder en annen strømart.")
        former = self.installed["data"].get("poles")
        if former is not None and str(former) != str(data.get("poles")) and not self._confirm_pair(data):
            return Result("Sjekk poltall", "Poltallet avviker fra eller mangler i forhold til montert vern.")
        if conflict := self._voltage_conflict(data):
            return conflict
        fault = ctx.get("ik_max_a")
        if not ctx.get("ik_max_for_breaking") or not fault:
            return Result("Mangler Ik", "Maksimal prospektiv kortslutningsstrøm med relevant feiltype ved vernets monteringssted mangler.")
        voltage = ctx.get("voltage_v")
        if not voltage:
            return Result("Mangler Un", "Nominell spenning ved vernet mangler.")
        # The largest current need not be the limiting duty. A smaller LN or
        # LPE fault can exceed the rating of a single protected pole.
        pair = ctx.get("fault_type")
        primary = pair or ctx.get("ik_max_kind")
        checks = {primary: self._breaking_at(data, primary, fault, ctx.get("fault_voltage_v"))}
        for point in ctx["fault_points"]:
            kind = point["kind"]
            if (point["scope"] != "node" or point["id"] != self.installed["id"]
                    or kind in checks or point["max_a"] is None):
                continue
            # A confirmed single-phase branch cannot use other phase pairs
            # calculated for its board. An earth fault remains relevant.
            if pair and kind != "LPE":
                continue
            checks[kind] = self._breaking_at(data, kind, point["max_a"], point.get("fault_voltage_v"))
        if len(checks) == 1:
            return checks[primary]
        labels = [result.label for result in checks.values()]
        label = next((v for v in labels if "for lav" in v), None)
        if not label:
            label = next((v for v in labels if not v.endswith("· OK")), "Alle · OK")
        return Result(label, "\n".join(f"{kind} · {result.reason}" for kind, result in checks.items()))

    def _breaking_at(self, data, kind, fault, fault_voltage):
        ctx = self.context
        details = []
        voltage = fault_voltage if kind == "LPE" and fault_voltage else ctx["voltage_v"]
        system, voltage, keys = breaking_test_scope(data, ctx["system"], voltage, kind, fault_voltage)
        if not voltage:
            return Result("Mangler Un", "Spenningen i den aktuelle feilsløyfen mangler.")
        for key in keys:
            name = {"icn": "Icn", "icn1": "Icn1", "icu": "Icu"}[key]
            rating = positive(data.get(key + "_ka"))
            condition = str(data.get(key + "_voltage") or "")
            source = str(data.get(key + "_ref") or "").strip()
            standard = str(data.get(key + "_standard") or (data.get("icn_standard") if key == "icn1" else "") or "").strip()
            if key == "icu" and data.get("icu_ratings"):
                compiled = data["icu_ratings"]
                valid_hz = ctx.get("frequency_hz") in (data.get("icu_frequencies_hz") or ())
                matches = [r for r in compiled if isinstance(r, dict)
                           and positive(r.get("min_v")) and positive(r.get("max_v")) and positive(r.get("ka"))
                           and positive(r["min_v"]) <= voltage <= positive(r["max_v"])] if isinstance(compiled, list) else []
                if len(matches) != 1 or not valid_hz or system != "AC3" or str(data.get("poles")) != "3":
                    details.append(f"Icu-tabellens polkobling, spenningsområde og nettfrekvens må samsvare. {source or ''}".strip())
                    continue
                match = matches[0]
                rating = positive(match["ka"])
                condition = f"{positive(match['min_v']):g}–{positive(match['max_v']):g} V AC"
            if rating is None or not source or not standard or not condition:
                continue
            text = f"{name} {no(rating)} kA ved {condition} ({standard}). Ik maks {no(fault / 1000)} kA ved {no(voltage)} V. {source}"
            # Free-form entries can include a series connection or other caveat. A
            # positive result requires an explicitly recognized application envelope.
            if not capacity_applies(condition, voltage, system, ctx.get("frequency_hz"), data.get("poles")):
                details.append(text)
                continue
            if rating * 1000 < fault:
                return Result(f"{no(rating)} kA · for lav", text)
            if self._confirm_pair(data):
                return Result(f"{no(rating)} kA · avklar", text + " Bekreft lederpar og hvilke poler som er vernet.")
            return Result(f"{no(rating)} kA · OK", text)
        if details:
            return Result("Sjekk vilkår", "\n".join(details))
        if keys == ("icn1",):
            return Result("Uavklart", "En feil gjennom én beskyttet pol krever dokumentert Icn1 ved sløyfespenningen.")
        return Result("Uavklart", "Dokumentert Icn eller Icu med driftsspenning, standard og kilde mangler.")

    def set_catalogue(self, profiles):
        from time_current import resolve_device

        self.installed_curve = {} if self.installed["kind"] == "rcd" else resolve_device(self.installed, profiles)[0]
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
        return apply_equipment({**self.installed, "kind": row["kind"]}, row)

    def assess(self, row, full=True):
        """Return the original time, motor and load checks for existing callers."""
        return self.assess_with_overload(row, full)[:3]

    def assess_with_overload(self, row, full=True):
        cached = self.cache.get(row["id"])
        if cached is None or (full and cached[0].label == PENDING_TIME):
            self.cache[row["id"]] = self._assess(row, full)
        return self.cache[row["id"]]

    def calculate_candidate(self, row):
        """Pure calculation used by the worker. Only the UI thread commits results to cache."""
        return self._assess(row, full=True)

    def _assess(self, row, full):
        if self.installed["kind"] == "rcd" or row.get("kind") == "rcd":
            info = ("Jordfeilbryteren krever separat overstrømsvern." if row.get("kind", self.installed["kind"]) == "rcd"
                    else "Etter bytte må vernsonen og behovet for jordfeilbeskyttelse kontrolleres på nytt.")
            return (Result("Uavklart", info),) * 4
        data = self.candidate(row)
        system = self.context.get("system")
        candidate_system = str(data.get("operating_system") or "").upper()
        if self.coupled:
            entry = Result(
                "Koblet nett",
                "Vernets matevei har parallelle kilder eller maske. Utkoblingstid, motorstart og driftsbelastning trenger en dokumentert feil- og belastningsfordeling.",
            )
            return (entry, entry, entry, entry)
        if not self.active:
            entry = Result(
                "Inaktiv",
                "Ingen aktiv radiell matevei til dette vernet i valgt driftsbilde.",
            )
            return (entry, entry, entry, entry)
        if system not in ("AC1", "AC3", "DC") or candidate_system not in ("AC", "AC1", "AC3", "DC"):
            entry = Result("Uavklart", "Strømart må være dokumentert for både vern og kurs.")
            return (entry, entry, entry, entry)
        conflict = candidate_system not in (system, "AC" if system.startswith("AC") else "DC")
        if conflict:
            entry = Result(
                "Feil system",
                f"Krets {system}. Apparatets oppgitte system er {candidate_system}.",
            )
            return (entry, entry, entry, entry)
        former = self.installed["data"]
        if (
            not row.get("installed")
            and former.get("poles")
            and data.get("poles")
            and str(former["poles"]) != str(data["poles"])
            and not self._confirm_pair(data)
        ):
            entry = Result(
                "Polavvik",
                f"Montert vern har {former['poles']} poler, kandidaten har {data['poles']}. Avklar kobling og hvilke ledere som skal brytes.",
            )
            return (entry, entry, entry, entry)
        if conflict := self._voltage_conflict(data):
            return (conflict,) * 4
        application = ("Bekreft hvilke ledere som skal brytes og apparatets polkobling ved bytte mellom 1P og 2P."
                       if self._confirm_pair(data) else "")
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
        if not self.cables:
            time = overload = Result("Ingen kabel", "Ingen aktiv utgående kabel før neste vern eller spenningsomforming.")
        elif full or row.get("installed"):
            # Evaluate voltage, phase allocation and upstream device against the same candidate.
            rows = self.rows if row.get("installed") else self._replacement_rows(data, row["kind"])
            time = self._endpoint_summary(self._endpoint_rows(rows))
            overload = self._overload_summary(rows)
        else:
            time = overload = Result(PENDING_TIME, "Beregner kandidatens vernrespons og kabelbeskyttelse.")
        curve = (
            self.installed_curve
            if row.get("installed") and self.installed_curve
            else data
        )
        evidence = characteristic_data({**data, **curve}, self.context)
        if evidence.get("_curve_warning"):
            result = Result("Sjekk vilkår", evidence["_curve_warning"])
            return time, result, result, overload
        motor = self._motor(compatible_data(evidence, system))
        drift = self._load(data)
        if application:
            # Existing time evidence may itself attest the mounted apparatus.
            def qualify(result):
                return Result(result.label, result.reason + " " + application.strip())

            if not row.get("installed") and time.label == "Innen krav":
                time = Result("Sjekk bruk", time.reason)
            time, motor, drift, overload = (qualify(r) for r in (time, motor, drift, overload))
        return time, motor, drift, overload

    def suitability(self, row, checks, breaking):
        """Screen the displayed circuit criteria without making a blanket approval."""
        if self.installed["kind"] == "rcd" or row.get("kind") == "rcd":
            return checks[0]
        timing, motor, load = checks[:3]
        overload = checks[3] if len(checks) > 3 else self.assess_with_overload(row, full=False)[3]
        data = self.candidate(row)
        reasons = [f"Driftsstrøm · {load.label}", f"Overlastbeskyttelse · {overload.label}",
                   f"Motorstart · {motor.label}", f"Kortslutning ved kursende · {timing.label}",
                   f"Bryteevne · {breaking.label}"]
        if self._confirm_pair(data):
            reasons.append("Bekreft lederparet og hvilke ledere som skal ha vern. Det valgte apparatet har et annet poltall.")
        labels = {timing.label, motor.label, load.label, breaking.label, overload.label}
        if (labels.intersection({"Avvik", "Feil system", "Polavvik", "For høy innstilling", "For høy spenning", "For liten"})
                or "for lav" in breaking.label):
            status = "Avvik"
        elif self._confirm_pair(data):
            status = "Bekreft kobling"
        elif (timing.label == "Innen krav" and load.label == "Innen grense"
              and motor.label in ("Ingen motor", "Under bånd") and overload.label == "Innen krav"
              and breaking.label.endswith("· OK")):
            status = "Innen viste krav"
        elif timing.label == "Indikasjon" or motor.label in ("I bånd", "Over bånd", "Ved magn. terskel", "Over magn. terskel"):
            status = "Indikasjon"
        elif timing.label == PENDING_TIME:
            status = PENDING_TIME
        else:
            status = "Uavklart"
        return Result(status, "\n".join(reasons))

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
        from protection_curves import curve_evidence
        curve = curve_evidence(data, self.context.get("system"))
        _, zone, _, _ = sources_for_plot(data)
        if data.get("curve_invalidated_by"):
            zone = None
        details, labels = [], set()
        for motor in known:
            samples = motor["points"]
            for t, a in samples:
                band = curve.band_at(a)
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
                        "Ingen kurvedekning for dette punktet og valgt innstilling.",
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

    def _endpoint_rows(self, rows):
        return [r for r in rows if r.get("scope") == "edge" and r.get("id") in self.cables
                and r.get("key") == "endpoint_protection"]

    def _endpoint_summary(self, rows):
        expected = {(r["id"], kind) for r in self.endpoint_rows
                    for kind in r.get("required_fault_types", ("DC",) if r.get("fault_type") == "DC" else ())}
        present = {(r["id"], r.get("fault_type")) for r in rows if r.get("device_id") == self.installed["id"]}
        details = ["\n".join([f"{r['id']} · {r.get('fault_type') or 'uavklart feiltype'} · {r['detail']}",
                              *rule_lines(r)]) for r in rows]
        for uid in sorted(set(self.cables) - {r["id"] for r in rows}):
            details.append(f"{uid} · Mangler kursendevurdering for kabelen.")
        statuses = {r["status"] for r in rows}
        if "fail" in statuses:
            label = "Avvik"
        elif "warning" in statuses or any(r.get("relation") in ("below", "inside") for r in rows):
            label = "Indikasjon"
        elif (statuses == {"pass"} and expected and expected == present
              and {uid for uid, _ in present} == set(self.cables)
              and all(mode in ("3P", "LL", "LN", "DC") for _, mode in present)
              and all(r.get("connection_confirmed") is True and r.get("time_status") == "pass" for r in rows)):
            label = "Innen krav"
        elif statuses == {"skipped"}:
            label = "Utelatt"
        else:
            label = "Uavklart"
        for uid, mode in sorted(expected - present):
            details.append(f"{uid} · {mode} · Mangler vurdering for denne feiltypen med valgt vern.")
        if not details:
            details.append("Mangler beregning av minimum kortslutningsstrøm ved kabelenden for aktuelle feil mellom strømførende ledere.")
        return Result(label, "\n".join(details))

    def _overload_summary(self, rows):
        by_edge = {(r["id"], r["key"]): r for r in rows if r.get("scope") == "edge"
                   and r["key"] in ("protection", "i2")}
        names = {e["id"]: e.get("data", {}).get("tag") or e.get("name") or e["id"] for e in self.project["edges"]}
        statuses, sections = set(), []
        for uid in self.cables:
            evidence = {key: by_edge.get((uid, key), {}) for key in ("protection", "i2")}
            applicable = {key: r for key, r in evidence.items() if r.get("device_id") == self.installed["id"]}
            coordination, i2 = applicable.get("protection", {}), applicable.get("i2", {})
            values = (("IB", coordination.get("ib_a")), (coordination.get("rating_symbol") or "In/Ir", coordination.get("device_rating_a")),
                      ("Iz", coordination.get("iz_a")), ("I₂", i2.get("i2_a")), ("tillatt I₂", i2.get("limit")))
            lines = [names[uid] + " · " + " · ".join(f"{term} {no(value)} A" for term, value in values)]
            states = []
            for key, label in (("protection", "IB ≤ In/Ir ≤ Iz"), ("i2", "I₂ mot tillatt grense")):
                entry = applicable.get(key)
                states.append(entry["status"] if entry else "pending")
                detail = entry["detail"] if entry else "Mangler beregningsgrunnlag for denne kabelen og dette vernet."
                lines.append(f"{label} · {detail}")
                if entry:
                    lines.extend(rule_lines(entry))
            statuses.update(states)
            priority = 0 if "fail" in states else 2 if states == ["pass", "pass"] else 1
            sections.append((priority, "\n".join(lines)))
        if "fail" in statuses:
            result = "Avvik"
        elif statuses == {"pass"}:
            result = "Innen krav"
        elif statuses == {"skipped"}:
            result = "Utelatt"
        else:
            result = "Uavklart"
        return Result(result, "\n\n".join(text for _, text in sorted(sections)))

    def _replacement_rows(self, data, kind):
        draft = deepcopy(self.project)
        obj = next(n for n in draft["nodes"] if n["id"] == self.installed["id"])
        values = deepcopy(data)
        invalidate_replaced_time_bindings(draft, obj, values)
        obj["kind"] = kind
        obj["data"] = values
        return evaluate(draft)

    def documented_time(self, row, data, full=True):
        """Independent documented timing (e.g. L–PE), and the existing DC path."""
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
