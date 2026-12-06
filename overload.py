"""Cable overload criteria and the cited conventional operating current of a device."""
from dataclasses import dataclass
from functools import lru_cache
from math import isclose, isfinite, sqrt

from cable_catalog import rating_issue
from engine import fmt, number, protection_current, ref
from mcb_characteristic import test_points

IEC_OVERLOAD_SECTION = "IEC 60364-4-43:2023, 431.4.2"
IEC_OVERLOAD_RULE = IEC_OVERLOAD_SECTION + " (3)"


@dataclass(frozen=True)
class ConventionalTrip:
    current_a: float | None = None
    reference: str = ""
    conventional_time_s: float | None = None
    basis: str | None = None
    reason: str = ""


def _identity(data):
    return (ref(data, "manufacturer").casefold(), ref(data, "order_code").casefold(),
            number(data, "rating"), number(data, "poles"), ref(data, "characteristic").upper())


@lru_cache(maxsize=1)
def _catalogue_identities():
    """Fixed nominal data stay associated with their published article or profile ID."""
    from equipment_library import supplied_profiles
    by_id, by_article = {}, {}
    for profile in supplied_profiles():
        data = profile["data"]
        ident = _identity(data)
        if not all(ident) or data.get("adjustable_ir") or data.get("protection_model"):
            continue
        by_id[profile["id"]] = ident
        by_article.setdefault(ident[:2], set()).add(ident)
    return by_id, by_article


def _known_mismatch(data, system, voltage, hz):
    profile_id = ref(data, "equipment_profile_id")
    if profile_id or ref(data, "order_code"):
        by_id, by_article = _catalogue_identities()
        identity = _identity(data)
        expected = by_id.get(profile_id)
        candidates = by_article.get(identity[:2], set())
        if expected and identity != expected or candidates and identity not in candidates:
            return "Fabrikat, bestillingsnummer, merkestrøm, poltall eller karakteristikk avviker fra den valgte katalogartikkelen."
    family = ref(data, "operating_system").upper()
    if system not in ("AC1", "AC3", "DC") or family and family not in (system, "AC" if system.startswith("AC") else "DC"):
        return "Vernets oppgitte strømart eller faseantall passer ikke til kretsen."
    if system in ("AC1", "AC3"):
        from fault_trip_evidence import operating_voltage_conflict
        if conflict := operating_voltage_conflict(data, voltage):
            return conflict
    # A device's AC declaration must not be transferred to an incompatible bus.
    # A user can explicitly document product I2 for another application using its own profile.
    if family and (data.get("icn_voltage") or data.get("icu_voltage") or data.get("icu_ratings")):
        from protection_picker import capacity_applies, characteristic_data
        if system == "AC1" and voltage and isclose(voltage, 400 / sqrt(3), rel_tol=1e-7):
            voltage = 230
        # Multipole MCBs may document the lower phase voltage separately
        # in the per-pole application. Keep its exact frequency/voltage scope.
        if (system == "AC1" and ref(data, "icn1_ref") and number(data, "icn1_ka")
                and capacity_applies(ref(data, "icn1_voltage"), voltage, system, hz, data.get("poles"))):
            return ""
        scoped = characteristic_data(data, dict(system=system, voltage_v=voltage, frequency_hz=hz))
        return scoped.get("_curve_warning", "")
    return ""


def conventional_trip(data, *, system, voltage_v=None, frequency_hz=None):
    """An explicit product I2 applies to the installed setting. Never use magnetic pickup as I2."""
    context = {"volts": voltage_v, "hz": frequency_hz}
    voltage_v, frequency_hz = number(context, "volts"), number(context, "hz")
    if not data:
        return ConventionalTrip(reason="Angi et aktivt oppstrøms overbelastningsvern.")
    if reason := _known_mismatch(data, system, voltage_v, frequency_hz):
        return ConventionalTrip(reason=reason)
    rating = protection_current(data)
    if data.get("i2_a") not in ("", None) or ref(data, "i2_ref"):
        amps, doc = number(data, "i2_a"), ref(data, "i2_ref")
        bound = number(data, "i2_setting_a")
        duration = number(data, "i2_time_s")
        if not amps or not doc:
            return ConventionalTrip(reason="Oppgi konvensjonell utløsestrøm I₂ og dokumentreferanse for vernet.")
        adjusted = data.get("adjustable_ir") is True or data.get("ir_a") not in (None, "")
        if (adjusted or data.get("i2_setting_a") not in ("", None)) and (not rating or bound != rating):
            return ConventionalTrip(reason="Dokumenter I₂ ved vernets faktiske strøminnstilling.")
        if data.get("i2_time_s") not in (None, "") and not duration:
            return ConventionalTrip(reason="Oppgitt konvensjonell prøvetid må være et positivt antall sekunder.")
        if rating and amps <= rating:
            return ConventionalTrip(reason="Kontroller konvensjonell utløsestrøm og vernets kontinuerlige merkestrøm/innstilling.")
        return ConventionalTrip(amps, doc, duration, "product", "Produktets dokumenterte konvensjonelle utløsestrøm.")
    if not rating:
        return ConventionalTrip(reason="Angi gyldig merkestrøm In eller aktiv innstilling Ir.")
    if (system not in ("AC1", "AC3") or frequency_hz not in (50, 60) or not voltage_v
            or ref(data, "operating_system").upper() not in ("AC", system) or data.get("curve_invalidated_by")):
        return ConventionalTrip(reason="Ingen dokumentert konvensjonell utløsestrøm for vernet ved denne strømart, spenning og frekvens.")
    # Even a B/C/D marking is insufficient without a product declaration of IEC/EN 60898-1.
    scoped = dict(data, frequency_hz=frequency_hz, voltage_v=voltage_v)
    point = next((p for p in test_points(scoped, system) if p.label == "I2"), None)
    if point:
        return ConventionalTrip(point.current_a, point.reference, point.upper_s, "standard",
                                "IEC/EN 60898-1, tabell 7. I₂ = 1,45 × In. " + point.condition)
    return ConventionalTrip(reason="Vernets dokumenterte konvensjonelle utløsestrøm I₂ mangler.")


def _exceeds(value, limit):
    return value > limit and not isclose(value, limit, rel_tol=1e-12)


def assess_overload(cable, device, *, load_a, system, voltage_v=None, frequency_hz=None):
    """Evaluate IB <= In/Ir <= Iz and I2 <= adopted factor * Iz separately."""
    device = device or {}
    context = {"volts": voltage_v, "hz": frequency_hz}
    voltage_v, frequency_hz = number(context, "volts"), number(context, "hz")
    current = number({"amps": load_a}, "amps", zero=True)
    rating = protection_current(device)
    symbol = "Ir" if device.get("adjustable_ir") or device.get("ir_a") not in (None, "") else "In"
    issue, thermal_note = rating_issue(cable)
    iz = None if issue else number(cable, "iz")
    area = number(cable, "area")
    fields = dict(ib_a=current, device_rating_a=rating, rating_symbol=symbol, iz_a=iz,
                  actual=current, limit=iz, unit="A")
    available = ", ".join(f"{label} = {fmt(value, 4)} A" for label, value in
                          (("IB", current), (symbol, rating), ("Iz", iz)) if value is not None)
    violated = []
    if current is not None and rating and _exceeds(current, rating):
        violated.append(f"IB overstiger {symbol}")
        fields.update(actual=current, limit=rating)
    if iz and rating and _exceeds(rating, iz):
        if not violated:
            fields.update(actual=rating, limit=iz)
        violated.append(f"{symbol} overstiger korrigert Iz")
    applicability = _known_mismatch(device, system, voltage_v, frequency_hz) if device else ""
    if applicability:
        status, why = "pending", applicability
    elif violated:
        status, why = "fail", ". ".join(violated) + "."
    elif current is None or not rating or not iz or not area:
        status, why = "pending", thermal_note or f"Kontrollen trenger IB, {symbol}, tverrsnitt og korrigert Iz."
    else:
        status, why = "pass", f"IB ≤ {symbol} ≤ Iz."
    coordination = dict(title=f"Koordinering av leder og vern · IB ≤ {symbol} ≤ Iz", status=status,
                        detail=" ".join(t for t in (available and available + ".", why) if t), violations=violated, **fields)

    trip = conventional_trip(device, system=system, voltage_v=voltage_v, frequency_hz=frequency_hz)
    factor, criterion = number(cable, "i2_factor"), ref(cable, "i2_rule_ref")
    wrong_template = criterion == IEC_OVERLOAD_RULE and factor != 1.45
    first_criterion = ref(cable, "protection_rule_ref") or ref(cable, "protection_ref")
    if not first_criterion and criterion == IEC_OVERLOAD_RULE and not wrong_template:
        first_criterion = IEC_OVERLOAD_SECTION + " (2)"
    coordination["criterion_reference"] = first_criterion
    maximum = factor * iz if factor and iz and criterion and not wrong_template else None
    if maximum is not None and not isfinite(maximum):
        maximum = None
    status = "pending"
    if trip.current_a and maximum and area and criterion:
        status = "fail" if _exceeds(trip.current_a, maximum) else "pass"
    notes = [trip.reason]
    if trip.current_a:
        notes.append(f"I₂ = {fmt(trip.current_a, 4)} A.")
    if trip.conventional_time_s:
        notes.append(f"Konvensjonell prøvetid {fmt(trip.conventional_time_s, 4)} s.")
    if wrong_template:
        notes.append("Det valgte standardpunktet angir 1,45 × Iz. En annen faktor trenger et eget prosjektkrav.")
    if cable.get("criterion_conflict"):
        notes.append(cable["criterion_conflict"])
    if not factor or not criterion:
        notes.append("Velg grensefaktor for I₂/Iz og angi kravreferansen som gjelder denne kabelen.")
    if maximum:
        notes.append(f"{fmt(factor, 4)} × Iz ({fmt(iz, 4)} A) = {fmt(maximum, 4)} A.")
    if not area or not iz:
        notes.append(thermal_note or "Oppgi tverrsnitt og korrigert strømføringsevne Iz.")
    if criterion:
        notes.append("Kravgrunnlag: " + criterion + ".")
    if trip.reference:
        notes.append("Verngrunnlag: " + trip.reference)
    second = dict(title="Konvensjonell utløsestrøm · I₂ ≤ faktor × Iz", status=status, detail=" ".join(notes),
                  actual=trip.current_a, limit=maximum, unit="A", i2_a=trip.current_a, i2_factor=factor,
                  iz_a=iz, i2_basis=trip.basis, i2_reference=trip.reference,
                  criterion_reference=criterion, conventional_time_s=trip.conventional_time_s)
    context = dict(system=system, voltage_v=voltage_v, frequency_hz=frequency_hz)
    coordination["overload_context"] = context
    second["overload_context"] = context
    return {"protection": coordination, "i2": second}
