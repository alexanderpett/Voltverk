"""Source-qualified response to sustained RMS current through one protective device.

Read fixed manufacturer time limits and discrete type tests. Drawing segments,
selectivity tables and settings alone provide no time guarantee. Each call
refers to one fault type and current; it does not certify the entire circuit.
"""
from dataclasses import dataclass, replace
from math import isclose, isfinite, sqrt

from manufacturer_clearing import clearing_domains, operating_temperature_conflict
from vern_abb_catalog import abb_operating_limit
from mcb_characteristic import test_points
from protection_characteristics import setting_characteristic


@dataclass(frozen=True)
class FaultTripEvidence:
    status: str = "pending"
    current_a: float | None = None
    fault_type: str = ""
    stage: str = ""
    pickup_a: float | None = None
    pickup_reference: str = ""
    lower_s: float | None = None
    upper_s: float | None = None
    time_kind: str = "unknown"
    reference: str = ""
    reason: str = ""
    required_s: float | None = None
    requirement: str = "unspecified"


def _positive(value):
    if isinstance(value, bool):
        return None
    try:
        value = float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError, OverflowError):
        return None
    return value if isfinite(value) and value > 0 else None


def _text(data, key):
    value = data.get(key)
    return value.strip() if isinstance(value, str) else ""


def ac_operating_limit(data):
    """Read the documented operating voltage separately from fault ratings."""
    limit = _positive(data.get("max_operating_ac_v"))
    reference = _text(data, "max_operating_ac_ref")
    catalogue_limit, catalogue_ref = abb_operating_limit(data)
    if catalogue_limit and (not limit or not reference or catalogue_limit < limit):
        return catalogue_limit, catalogue_ref
    if limit and reference:
        return limit, reference
    return None, ""


def operating_voltage_conflict(data, voltage):
    limit, reference = ac_operating_limit(data)
    voltage = _positive(voltage)
    if voltage and limit and voltage > limit:
        return f"Driftsspenningen {voltage:g} V AC overstiger vernets dokumenterte maksimum {limit:g} V AC. {reference}"
    return ""


def breaking_test_scope(data, system, voltage, fault_type, fault_voltage=None):
    """Select the tested pole arrangement and its voltage. AC3 voltage is line-to-line."""
    if system not in ("AC1", "AC3") or fault_type not in ("LN", "LPE"):
        return system, voltage, ("icn", "icu")
    if system == "AC3":
        voltage = _positive(fault_voltage)
    if voltage:
        for line, phase in ((400, 230), (690, 400)):
            if isclose(voltage, line / sqrt(3), rel_tol=1e-7):
                voltage = phase
                break
    # A line-neutral or line-PE fault can be interrupted by one protected pole.
    # A multipole Icn/Icu at the same numerical voltage does not establish that duty.
    if _positive(data.get("poles")) != 1:
        return "AC1", voltage, ("icn1",)
    if data.get("icn1_ka") is not None:
        return "AC1", voltage, ("icn1", "icu")
    return "AC1", voltage, ("icn", "icu")


def _capacity(data, voltage, system, hz, mcb, fault_type, fault_voltage=None):
    """Scoped catalogue duty. A rating at another voltage cannot cap the timing domain."""
    from protection_picker import capacity_applies

    system, voltage, keys = breaking_test_scope(data, system, voltage, fault_type, fault_voltage)
    key = keys[0] if mcb else "icu"
    standard = _text(data, key + "_standard") or (key == "icn1" and _text(data, "icn_standard"))
    if not voltage or key not in keys or not _text(data, key + "_ref") or not standard:
        return None
    if key == "icu" and "icu_ratings" in data:
        if system != "AC3" or _positive(data.get("poles")) != 3 or hz not in (data.get("icu_frequencies_hz") or ()):
            return None
        ranges = data["icu_ratings"]
        if not isinstance(ranges, (tuple, list)):
            return None
        matches = set()
        for row in ranges:
            if not isinstance(row, dict):
                continue
            lo, hi, ka = (_positive(row.get(k)) for k in ("min_v", "max_v", "ka"))
            if lo and hi and ka and lo <= voltage <= hi:
                matches.add(ka)
        return 1000 * matches.pop() if len(matches) == 1 else None
    rating = _positive(data.get(key + "_ka"))
    if rating and capacity_applies(_text(data, key + "_voltage"), voltage, system, hz, data.get("poles")):
        return 1000 * rating
    return None


def documented_ac_breaking_capacity(data, context, fault_type):
    """Return the largest applicable documented AC breaking rating, in amperes."""
    system = context.get("system")
    voltage, hz = _positive(context.get("voltage_v")), _positive(context.get("frequency_hz"))
    poles = _positive(data.get("poles"))
    if (system not in ("AC1", "AC3") or not voltage or hz not in (50, 60)
            or _text(data, "operating_system") not in (system, "AC") or poles not in (1, 2, 3, 4)
            or fault_type not in ("3P", "LL", "LN", "LPE")
            or fault_type == "3P" and (system != "AC3" or poles not in (3, 4))):
        return None
    limits = (_capacity(data, voltage, system, hz, mcb, fault_type, context.get("fault_voltage_v"))
              for mcb in (False, True))
    return max((limit for limit in limits if limit is not None), default=None)


def _finish(result, *, status, kind, low=None, high=None, reference, reason, required_kind):
    outcome = result.requirement
    if result.required_s is not None:
        if high is not None and high <= result.required_s and (required_kind == kind or
                required_kind == "trip" and kind == "total_clearing"):
            outcome = "met"
        # A larger published maximum alone never proves that operation is too slow.
        # "holds" means explicitly no trip up to and including the test deadline.
        elif low is not None and (low > result.required_s or status == "holds" and low == result.required_s):
            outcome = "not_met"
    return replace(result, status=status, time_kind=kind, lower_s=low, upper_s=high,
                   reference=reference, reason=reason, requirement=outcome)


def _electronic(model, current, duty, cold, result, required_kind):
    if model.get("status") != "available":
        return replace(result, reason=" ".join(model.get("warnings") or ["Faktiske utløserinnstillinger mangler."]))
    thresholds = {x["name"]: x for x in model["thresholds"] if x["name"] in ("Isd", "Ii")}
    first = min(thresholds.values(), key=lambda x: x["hi_a"], default=None)
    if first:
        result = replace(result, pickup_a=first["hi_a"], stage=first["name"], pickup_reference=first["reference"])
    if current is None:
        return replace(result, reason="Feilstrøm gjennom vernet mangler. Oppgitt terskel gjelder første kortslutningstrinn.")
    if current > duty:
        return replace(result, reason="Strømmen overstiger dokumentert bryteevne ved angitt spenning.")
    for row in model["bands"]:
        points = row["points"]
        if not points or not points[0][0] <= current <= points[-1][0]:
            continue
        if row["kind"] == "trip_to_clearing":
            # These models publish only definite-time plateaus for verification.
            bounds = {(lo, hi) for _, lo, hi in points}
            if len(bounds) != 1:
                continue
            lo, hi = bounds.pop()
            stage = row["name"].split(" · ")[0]
            threshold = thresholds.get({"S": "Isd", "I": "Ii"}.get(stage))
            if not threshold:
                continue
            result = replace(result, stage=stage, pickup_a=threshold["hi_a"], pickup_reference=threshold["reference"])
            return _finish(result, status="documented", kind="total_clearing",
                           low=lo if cold else None, high=hi, reference=row["reference"],
                           reason=f"{stage}-trinnet aktiveres ved vedvarende feilstrøm. Produsenten angir maksimal brytetid."
                                  + (" Nedre grense gjelder kald, tilbakestilt utløser." if cold else ""),
                           required_kind=required_kind)
        if row["kind"] == "trip" and cold and current in row.get("anchor_currents_a", ()):
            for amps, lo, hi in points:
                if amps == current:
                    return _finish(replace(result, stage="L", pickup_a=None, pickup_reference=""),
                                   status="documented", kind="trip", low=lo, high=hi,
                                   reference=row["reference"], reason="Produsentens tabellpunkt for kald langtidsutløser.",
                                   required_kind=required_kind)
    for row in model.get("limits", ()):
        if row["low_a"] <= current <= row["high_a"] and "Ii" in thresholds:
            pickup = thresholds["Ii"]
            return _finish(replace(result, stage="I", pickup_a=pickup["hi_a"], pickup_reference=pickup["reference"]),
                           status="documented", kind="total_clearing", high=row["max_s"],
                           reference=row["reference"], reason="Fast momentanutløser. Produsenten angir maksimal brytetid.",
                           required_kind=required_kind)
    return replace(result, reason="Ingen dokumentert tidsgrense ved denne strømmen og innstillingen. "
                                  "Langtidsutløser eller et trinn i terskelområdet kan fortsatt løse ut.")


def _miniature(data, points, current, duty, cold, result, required_kind):
    i5 = next((p for p in points if p.label == "I5"), None)
    if not i5:
        return replace(result, reason="Dokumentert øvre magnetisk prøvestrøm (I5) mangler.")
    result = replace(result, stage="I5", pickup_a=i5.current_a, pickup_reference=i5.reference)
    if current is None:
        return replace(result, reason="Feilstrøm gjennom vernet mangler. I5 angir øvre magnetisk prøvestrøm.")
    if current > duty:
        return replace(result, reason="Feilstrømmen overstiger Icn for denne polkoblingen og spenningen.")
    zone = data.get("instantaneous_a")
    upper = _positive(zone[1]) if isinstance(zone, (tuple, list)) and len(zone) == 2 and _text(data, "curve_ref") else None
    if upper and upper > i5.current_a:
        return replace(result, reason="Produktets magnetiske terskel og I5-prøven gir motstridende data.")
    if current == i5.current_a or (current > i5.current_a and upper is not None):
        ref = i5.reference
        if upper is not None:
            ref += "\n" + _text(data, "curve_ref")
        return _finish(result, status="documented", kind="trip", high=i5.upper_s, reference=ref,
                       reason="Vernet når I5 ved referansebetingelsene. Utløsertid < 0,1 s. "
                              "Fullført bryting har ingen egen tidsgrense i dette grunnlaget.",
                       required_kind=required_kind)
    # Thermal tests I1/I3 pass current through all protected poles. Magnetic
    # I4 is an individual-pole test. I2 is preheated by a prescribed sequence.
    all_poles = _positive(data.get("poles")) == 1 or result.fault_type == "3P" and _positive(data.get("poles")) == 3
    for p in points:
        if p.label not in ("I1", "I3", "I4") or current != p.current_a or not cold:
            continue
        if p.label != "I4" and not all_poles:
            continue
        return _finish(replace(result, stage=p.label), status="holds" if p.upper_s is None else "documented",
                       kind="no_trip" if p.upper_s is None else "trip", low=p.lower_s, high=p.upper_s,
                       reference=p.reference, reason=f"{p.label} ved nøyaktig prøvestrøm. {p.condition} {p.outcome}.",
                       required_kind=required_kind)
    return replace(result, reason="I5-prøven dokumenterer ingen tid ved denne strømmen. Termisk utløsning kan forekomme.")


def assess_fault(data, context, current_a, fault_type, required_s=None):
    """Assess one sustained device phase current (A), using a terminal's actual AC scope.

    context: system (AC1/AC3), voltage_v, frequency_hz; optional thermal_state='cold'
    means cold and reset with no recent fault. Without it no thermal or resettable
    lower time is used. Time requirements default to total clearing, or set
    time_requirement_kind='trip'. A missing current can still expose pickup_a.
    """
    current = _positive(current_a)
    result = FaultTripEvidence(current_a=current, fault_type=fault_type, required_s=_positive(required_s),
                               requirement="pending" if required_s is not None else "unspecified")
    system = context.get("system")
    voltage, hz = _positive(context.get("voltage_v")), _positive(context.get("frequency_hz"))
    poles = _positive(data.get("poles"))
    required_kind = context.get("time_requirement_kind", "total_clearing")
    if required_kind not in ("total_clearing", "trip") or (required_s is not None and result.required_s is None):
        return replace(result, reason="Kravet trenger en positiv tid og angitt tidsdefinisjon.")
    if context.get("active") is False or context.get("coupled") or context.get("current_is_device_current") is False:
        return replace(result, reason="Driftstilstanden gir ingen entydig strøm gjennom dette vernet.")
    if current_a is not None and current is None:
        return replace(result, reason="Feilstrømmen må være en positiv, endelig effektivverdi.")
    if system in ("AC1", "AC3") and (reason := operating_voltage_conflict(data, context.get("operating_voltage_v", voltage))):
        return replace(result, reason=reason)
    if system not in ("AC1", "AC3") or not voltage or hz not in (50, 60):
        return replace(result, reason="Verndataene krever dokumentert AC-system, nominell spenning og 50/60 Hz.")
    if fault_type not in ("3P", "LL", "LN", "LPE") or (fault_type == "3P" and (system != "AC3" or poles not in (3, 4))):
        return replace(result, reason="Feiltypen må gjelde vernets beskyttede fase og polkobling.")
    if (_text(data, "operating_system") not in (system, "AC") or poles not in (1, 2, 3, 4)
            or not all(_text(data, k) for k in ("manufacturer", "model", "order_code"))):
        return replace(result, reason="Entydig verntype, artikkelnummer, poltall og kompatibel strømart må være dokumentert.")
    if data.get("_curve_warning") or data.get("curve_invalidated_by") or context.get("sustained") is False:
        return replace(result, reason="Lagre dokumentasjon for de faktiske verndataene og vedvarende feilstrøm.")
    if reason := operating_temperature_conflict(data, context):
        return replace(result, reason=reason)
    if current is not None:
        for band in clearing_domains(data, context, fault_type):
            if band.low_a <= current <= band.high_a:
                return _finish(replace(result, stage=band.stage, pickup_a=band.pickup_a,
                                       pickup_reference=band.reference), status="documented", kind="total_clearing",
                               high=band.upper_s, reference=band.reference,
                               reason="Produsentens øvre grense for fullført bryting ved vedvarende feilstrøm.",
                               required_kind=required_kind)
    local = dict(data, frequency=hz, voltage_v=voltage)
    model = setting_characteristic(local, system)
    points = () if model is not None else test_points(local, system)
    if model is None and not points:
        return replace(result, reason="Dokumenterte tidsgrenser for denne vernutgaven og innstillingen mangler.")
    duty = _capacity(local, voltage, system, hz, mcb=bool(points), fault_type=fault_type,
                     fault_voltage=context.get("fault_voltage_v"))
    if duty is None:
        return replace(result, reason="Mangler dokumentert bryteevne ved den aktuelle polkoblingen, spenningen eller frekvensen.")
    # A lower far-end current cannot qualify a fallback trip or electronic
    # clearing time if the fault duty at the installed breaker is too high.
    prospective = _positive(context.get("prospective_max_a"))
    if prospective is not None and prospective > duty:
        return replace(result, reason="Ik,maks ved vernet overstiger dokumentert bryteevne for denne feiltypen.")
    cold = context.get("thermal_state") == "cold"
    if model is not None:
        response = _electronic(model, current, duty, cold, result, required_kind)
        # Installed studies provide this key even for a skipped or missing
        # terminal maximum. The stage can still pick up at the far end.
        if "prospective_max_a" in context and prospective is None and response.time_kind == "total_clearing":
            return replace(result, status=response.status, stage=response.stage,
                           pickup_a=response.pickup_a, pickup_reference=response.pickup_reference,
                           reason="Ik,maks ved vernet mangler. Total brytetid kan ikke bekreftes.")
        return response
    return _miniature(local, points, current, duty, cold, result, required_kind)
