"""Compare time-current envelopes at the same RMS current on one series path.

Times for pickup, trip and total interruption are different physical quantities.
A gap between plotted bands is a graphical observation. Separate coordination
records qualify a manufacturer limit for the installed pair and operating case.
"""

from bisect import bisect_left
from dataclasses import dataclass
from operator import itemgetter
from math import exp, isclose, isfinite, log, nextafter


def _positive(value):
    if isinstance(value, bool):
        return None
    try:
        n = float(str(value).strip().replace(",", "."))
    except (ValueError, TypeError, OverflowError):
        return None
    return n if isfinite(n) and n > 0 else None


def _ac_dc(system):
    system = str(system or "").strip().upper()
    if system in ("AC", "AC1", "AC3"):
        return "AC"
    if system == "DC":
        return "DC"
    return ""


@dataclass(frozen=True)
class Band:
    name: str
    points: tuple
    kind: str
    reference: str
    conditions: str
    anchor_currents_a: tuple = ()

    def at(self, current):
        """Interpolate positive bounds on the log/log axes inside one known segment."""
        if not self.points or current < self.points[0][0] or current > self.points[-1][0]:
            return None
        i = bisect_left(self.points, current, key=itemgetter(0))
        b, lo2, hi2 = self.points[i]
        if current == b:
            return lo2, hi2
        a, lo, hi = self.points[i - 1]
        part = (log(current) - log(a)) / (log(b) - log(a))
        return (exp(log(lo) * (1 - part) + log(lo2) * part),
                exp(log(hi) * (1 - part) + log(hi2) * part))


@dataclass(frozen=True)
class Threshold:
    name: str
    lo_a: float
    hi_a: float
    reference: str


@dataclass(frozen=True)
class Limit:
    name: str
    low_a: float
    high_a: float
    max_s: float
    reference: str


@dataclass(frozen=True)
class Transition:
    """Display-only region: a transition guide or a digitised graphic."""
    name: str
    points: tuple
    reference: str
    conditions: str
    kind: str = "transition"


@dataclass(frozen=True)
class Curve:
    bands: tuple
    thresholds: tuple
    limits: tuple
    notes: tuple
    system: str
    transitions: tuple = ()
    mcb_tests: tuple = ()
    # Rectangles (A min, A max, s min, s max) are strictly display-only.
    reference_windows: tuple = ()

    def band_at(self, current_a):
        """Drawing bounds (s). Includes all applicable bands if their domains overlap."""
        a = _positive(current_a)
        if a is None:
            return None
        intervals = [times for b in self.bands if (times := b.at(a)) is not None]
        if intervals:
            return min(lo for lo, _ in intervals), max(hi for _, hi in intervals)
        return None


def curve_evidence(data, system=None):
    """Resolve documented, compatible bands without turning pickup values into trip times."""
    from time_current import compatible_data, sources_for_plot, thermal_points
    from protection_characteristics import setting_characteristic
    from vern_reference import display_points, display_windows, NOTICE

    bus = _ac_dc(system)
    family = _ac_dc(data.get("operating_system"))
    declared = str(data.get("operating_system") or "").strip().upper()
    if (bus and family and bus != family) or {declared, str(system or "").upper()} == {"AC1", "AC3"}:
        return Curve((), (), (), ("Vernet har kurvedata for en annen strømart eller et annet fasetall.",), family)

    effective = compatible_data(data, system)
    old_points, old_zone, old_bounds, errors = sources_for_plot(effective)
    limits = []
    for start, end, seconds, name in old_bounds:
        ref = effective.get("trip_ref" if "DC" in name else "bound_ref")
        limits.append(Limit(name, start, end, seconds, ref))
    bands, thresholds, transitions, notes = [], [], [], list(errors)
    ref = str(data.get("curve_ref") or "").strip()
    conditions = str(data.get("curve_conditions") or "")
    characteristic = setting_characteristic(data, system)
    if characteristic is not None:
        # Never merge a fixed-position legacy curve into a setting-specific characteristic.
        warnings = characteristic.get("warnings") or ()
        notes.extend([warnings] if isinstance(warnings, str) else warnings)
        for row in characteristic.get("bands", ()):
            reference = str(row.get("reference") or characteristic.get("reference") or "").strip()
            kind = row.get("kind")
            if not reference or kind not in ("trip", "clearing", "trip_to_clearing"):
                notes.append("Kurveseksjonen mangler tidsdefinisjon eller kilde.")
                continue
            try:
                points = tuple(thermal_points(row.get("points")))
            except ValueError as exc:
                notes.append(str(exc))
                continue
            if points:
                bands.append(Band(row["name"], points, kind, reference,
                                  row.get("conditions") or characteristic.get("conditions") or "",
                                  tuple(row.get("anchor_currents_a", ()))))
        for row in characteristic.get("thresholds", ()):
            low, high = _positive(row.get("lo_a")), _positive(row.get("hi_a"))
            reference = str(row.get("reference") or characteristic.get("reference") or "").strip()
            if low and high and low <= high and reference:
                thresholds.append(Threshold(row["name"], low, high, reference))
        for row in characteristic.get("limits", ()):
            low, high, max_s = (_positive(row.get(key)) for key in ("low_a", "high_a", "max_s"))
            reference = str(row.get("reference") or characteristic.get("reference") or "").strip()
            if low and high and low <= high and max_s and reference:
                limits.append(Limit(row["name"], low, high, max_s, reference))
        for row in characteristic.get("transitions", ()):
            reference = str(row.get("reference") or characteristic.get("reference") or "").strip()
            try:
                points = tuple(thermal_points(row.get("points")))
            except ValueError as exc:
                notes.append(str(exc))
                continue
            if reference and points:
                transitions.append(Transition(row["name"], points, reference,
                                              row.get("conditions") or characteristic.get("conditions") or "",
                                              "graphic" if row.get("kind") == "graphic" else "transition"))
    else:
        if data.get("curve_invalidated_by"):
            old_points, old_zone = (), ()
            notes.append("De lagrede kurvedataene gjelder tidligere utløserinnstillinger.")
        if effective.get("_curve_warning"):
            notes.append(effective["_curve_warning"])
        if old_zone:
            thresholds.append(Threshold("Magnetisk utløseområde", *old_zone, ref))
        if old_points:
            kind = "clearing" if data.get("curve_time_kind") == "clearing" else "trip"
            name = "Brytetidsbånd · termisk område" if kind == "clearing" else "Termisk utløsebånd"
            band = Band(name, tuple(old_points), kind, ref, conditions)
            # Thermal-only legacy data ceases to bound the first trip once the
            # magnetic release may pick up. Do not bridge the unknown transition.
            if old_zone and old_zone[0] <= old_points[-1][0]:
                last = nextafter(old_zone[0], 0)
                cropped = [row for row in old_points if row[0] < old_zone[0]]
                times = band.at(last)
                if times and cropped and last > cropped[-1][0]:
                    cropped.append((last, *times))
                band = Band(band.name, tuple(cropped), band.kind, ref, conditions)
            if band.points:
                bands.append(band)
        graphics = effective.get("curve_graphics")
        if isinstance(graphics, list) and ref and not effective.get("_curve_warning"):
            for graphic in graphics:
                if not isinstance(graphic, dict):
                    continue
                try:
                    points = tuple(thermal_points(graphic.get("points")))
                except ValueError as exc:
                    notes.append(str(exc))
                    continue
                if points:
                    transitions.append(Transition(str(graphic.get("name") or "Grafisk avlesning"),
                                                   points, ref, str(graphic.get("conditions") or conditions),
                                                   "graphic"))
    if not bus:
        notes.append("Strømart ved vernestedet er ikke angitt.")
    mcb_tests = display_points(effective, system)
    if mcb_tests and effective.get("dc_trip_points"):
        notes.append("Elektronisk utkobling per kanal. Total brytetid må dokumenteres separat.")
    elif not bands:
        notes.append("Ingen dokumentert tidskurve ved de valgte innstillingene.")
    windows = ()
    if (bus or family) != "DC" and not (bands or transitions or thresholds or limits):
        windows = display_windows(mcb_tests)
    if windows:
        notes.append(NOTICE)
    if mcb_tests and mcb_tests[0].condition.startswith("Antatt IEC"):
        notes.append("Prøvepunktene forutsetter IEC 60898-1. Samsvar for denne artikkelen er ikke dokumentert.")
    if mcb_tests and mcb_tests[-1].label == "I4":
        notes.append("I5 for D-karakteristikk avhenger av utførelsen. Oppgi produsentens øvre magnetiske prøvestrøm.")
    return Curve(tuple(bands), tuple(thresholds), tuple(limits), tuple(dict.fromkeys(notes)),
                 bus or family, tuple(transitions), mcb_tests, windows)


@dataclass(frozen=True)
class Margin:
    current_a: float | None
    upstream_min_s: float | None
    downstream_max_s: float | None
    delta_s: float | None
    ratio: float | None
    status: str
    reason: str


def margin_at(up_curve, down_curve, current_a):
    """Nearest graphical band edges at a single common current, in seconds and as a ratio."""
    a = _positive(current_a)
    up = up_curve.band_at(a)
    down = down_curve.band_at(a)
    lower = up[0] if up else None
    upper = down[1] if down else None
    if up_curve.system and down_curve.system and up_curve.system != down_curve.system:
        return Margin(a, None, None, None, None, "unavailable", "Vernene har forskjellig strømart.")
    if lower is None or upper is None:
        limiting = "oppstrømsvernet" if up is None else "nedstrømsvernet"
        if up is None and down is None:
            limiting = "begge vern"
        return Margin(a, lower, upper, None, None, "unavailable",
                      f"Tidsbånd mangler ved valgt strøm for {limiting}.")
    delta = lower - upper
    ratio = lower / upper
    if isclose(lower, upper, rel_tol=1e-12, abs_tol=0):
        delta, ratio = 0.0, 1.0
        status = "touch"
        detail = "Kurvegrensene berører hverandre."
    elif delta > 0:
        status = "gap"
        detail = "Grafisk tidsavstand mellom båndene."
    elif up[1] < down[0]:
        status = "reversed"
        detail = "Hele oppstrømsbåndet ligger på kortere tid enn nedstrømsbåndet ved denne strømmen."
    else:
        status = "overlap"
        detail = "Kurvebåndene overlapper. Tidsrekkefølgen er ikke sikret."
    active = [b for curve in (up_curve, down_curve) for b in curve.bands if b.at(a) is not None]
    if any(b.kind == "trip" for b in active):
        detail += " Minst ett bånd beskriver utløsertid. Total brytetid kan avvike."
    if any(b.anchor_currents_a and not any(isclose(a, k) for k in b.anchor_currents_a) for b in active):
        detail += " Mellom tabellpunktene vises grafisk interpolasjon."
    return Margin(a, lower, upper, delta, ratio, status, detail)


def comparison_currents(up_curve, down_curve, extra=()):
    """Currents useful for comparison, including overlap boundaries and curve crossings.

    Between consecutive band knots the ratio of the two edges is a power law,
    so a change of sign locates the crossing in log space without a sampling grid.
    Include requested currents even when the table must report a missing bound.
    """
    extra = {n for value in extra if (n := _positive(value)) is not None}
    joint = set()
    for up in up_curve.bands:
        for down in down_curve.bands:
            start = max(up.points[0][0], down.points[0][0])
            end = min(up.points[-1][0], down.points[-1][0])
            if start > end:
                continue
            knots = sorted({a for b in (up, down) for a, _, _ in b.points if start <= a <= end})
            joint.update(knots)
            for a, b in zip(knots, knots[1:]):
                r1 = log(up.at(a)[0]) - log(down.at(a)[1])
                r2 = log(up.at(b)[0]) - log(down.at(b)[1])
                if r1 * r2 < 0:
                    joint.add(exp(log(a) + (log(b) - log(a)) * (-r1 / (r2 - r1))))
    return tuple(sorted(joint | extra))


@dataclass(frozen=True)
class TableResult:
    status: str
    limit_a: float | None
    reference: str
    reason: str


def _value_matches(actual, expected):
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        try:
            return not isinstance(actual, bool) and isclose(float(actual), expected, rel_tol=1e-9, abs_tol=0)
        except (TypeError, ValueError, OverflowError):
            return False
    return str(actual or "").strip().casefold() == str(expected).strip().casefold()


def _identity_matches(data, identity):
    required = ("manufacturer", "order_code", "poles", "rating")
    return all(identity.get(k) not in ("", None) for k in required) and all(
        _value_matches(data.get(k), value) for k, value in identity.items()
    )


def table_assessment(up_data, down_data, context, records=None):
    """Assess a named manufacturer's short-circuit selectivity limit, independent of curve spacing.

    The caller supplies two devices on a confirmed series path, starting with the upstream
    one, and the prospective maximum fault current downstream, referred to that same voltage.
    Multiple contradictory applicable records require an explicit choice of evidence.
    """
    if records is None:
        from coordination_tables import known_pairs
        records = known_pairs()
    matches = []
    reasons = []
    for row in records:
        if not (_identity_matches(up_data, row.get("upstream", {})) and
                _identity_matches(down_data, row.get("downstream", {}))):
            continue
        reference = str(row.get("reference") or "").strip()
        limit = _positive(row.get("limit_a"))
        if not reference or not limit or not row.get("conditions"):
            continue
        missing = []
        for key, label in (("system", "strømart/fasetall"), ("voltage_v", "nominell spenning"),
                           ("frequency_hz", "frekvens")):
            valid = row.get("systems" if key == "system" else key, ())
            if not any(_value_matches(context.get(key), expected) for expected in valid):
                missing.append(label)
        for side, device, label in (("upstream", up_data, "oppstrøms"), ("downstream", down_data, "nedstrøms")):
            settings = row.get(side + "_settings")
            if not isinstance(settings, dict) or (device.get("adjustable_ir") and "ir_a" not in settings):
                missing.append("dokumenterte innstillinger " + label)
                continue
            names = {"ir_a": "Ir", "magnetic_setting_a": "Ii", "ii_a": "Ii", "isd_a": "Isd",
                     "tr_s": "tr", "short_i2t": "I²t", "short_delay_s": "tsd"}
            # Imported files may associate an otherwise exact article number with
            # contradictory local dial values. Do not qualify an untested variant.
            for key, symbol in names.items():
                if key in settings or device.get(key) in (None, ""):
                    continue
                if key == "ir_a" and not device.get("adjustable_ir"):
                    if _value_matches(device[key], device.get("rating")):
                        continue
                alias = {"ii_a": "magnetic_setting_a", "magnetic_setting_a": "ii_a"}.get(key)
                if alias in settings and _value_matches(device[key], settings[alias]):
                    continue
                missing.append(f"{label} {symbol} avviker fra tabellgrunnlaget")
            declared = str(device.get("operating_system") or "").strip().upper()
            actual = str(context.get("system") or "").strip().upper()
            if (_ac_dc(declared) and _ac_dc(declared) != _ac_dc(actual)) or {declared, actual} == {"AC1", "AC3"}:
                missing.append(label + " strømart/fasetall")
            for key, expected in settings.items():
                if not _value_matches(device.get(key), expected):
                    missing.append(f"{label} {names.get(key, key)} = {expected}")
        if missing:
            reasons.append((reference, "For tabellraden må følgende stemme: " + ", ".join(missing) + ". " + row["conditions"]))
        else:
            matches.append((limit, bool(row.get("inclusive", False)), reference, row["conditions"]))
    if not matches:
        if reasons:
            return TableResult("pending", None, reasons[0][0], reasons[0][1])
        return TableResult("pending", None, "", "Ingen dokumentert selektivitetstabell for dette vernparet.")
    if len({r[:2] for r in matches}) != 1:
        return TableResult("pending", None, "", "Anvendelige tabellrader gir forskjellige grenser. Kontroller utgaven.")
    limit, inclusive, ref, conditions = matches[0]
    # A terminal earth-fault alone is insufficient for this phase-fault limit.
    # A known Is remains useful to the user even if the study is incomplete.
    if context.get("ik_max_for_breaking") is not True:
        return TableResult("pending", limit, ref, "Tabellgrensen er kjent. Største relevante feilstrøm ved nedstrømsvernet er uavklart. " + conditions)
    fault = _positive(context.get("ik_max_a"))
    if fault is None:
        return TableResult("pending", limit, ref, "Tabellgrensen er kjent. Maksimal prospektiv feilstrøm mangler. " + conditions)
    if fault == limit and not inclusive:
        return TableResult("pending", limit, ref, "Ik maks ligger på den oppgitte grensen. Tabellen gjelder under Is. " + conditions)
    if fault > limit:
        return TableResult("exceeds", limit, ref, "Ik maks overstiger dokumentert selektivitetsgrense. " + conditions)
    return TableResult("within", limit, ref, "Tabellen dekker Ik maks for dette vernparet ved angitte innstillinger. " + conditions)
