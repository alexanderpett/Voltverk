"""Source-bound time/current data for the active electrical section and a native log chart."""

from math import ceil, exp, floor, isfinite, log, log10


def positive(v):
    try:
        n = float(str(v).strip().replace(",", "."))
    except (ValueError, TypeError, OverflowError):
        return None
    return n if isfinite(n) and n > 0 else None


def thermal_points(rows):
    """Return ordered amperes/lower seconds/upper seconds without extrapolating."""
    if not isinstance(rows, (list, tuple)):
        raise ValueError("Kurvepunktene mangler.")
    ret = []
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            raise ValueError("Ugyldig toleransepunkt.")
        a, lo, hi = map(positive, row)
        if None in (a, lo, hi) or hi < lo or (ret and a <= ret[-1][0]):
            raise ValueError("Ugyldig toleransebånd.")
        ret.append((a, lo, hi))
    return ret


def fields_for_curve(data):
    keys = (
        "reference_family",
        "dc_trip_points",
        "dc_limit_factor",
        "dc_channels",
        "residual_tests",
        "residual_ref",
        "residual_conditions",
        "dc_settings_a",
        "dc_voltage_range_v",
        "curve_ref",
        "curve_conditions",
        "curve_time_kind",
        "curve_graphics",
        "curve_invalidated_by",
        "bound_invalidated_by",
        "bound_device_id",
        "bound_system",
        "bound_fault_kind",
        "bound_setting_a",
        "bound_voltage",
        "bound_hz",
        "curve_points",
        "instantaneous_a",
        "trip_a",
        "trip_s",
        "trip_ref",
        "bound_i_min",
        "bound_i_max",
        "bound_t_s",
        "bound_ref",
        "bound_conditions",
        "manufacturer",
        "model",
        "order_code",
        "rating",
        "poles",
        "trip_class",
        "magnetic_setting_a",
        "device_class",
        "adjustable_ir",
        "ir_a",
        "thermal_setting_range_a",
        "curve_setting_a",
        "curve_ir_independent",
        "instantaneous_ir_independent",
        "operating_system",
        "characteristic",
        "product_standard",
        "icn_ref",
        "i5_ref",
        "equipment_ref",
        "i2_a",
        "i2_ref",
        "i5_a",
        "isd_a",
        "ii_a",
        "trip_unit",
        "frame_iu_a",
        "iu_a",
        "ics_ka",
        "ics_ref",
        "rcd_ma",
        "residual_ma",
        "rcd_type",
        "source_page",
        "protection_model",
        "rating_plug",
        "tr_s",
        "short_delay_s",
        "short_i2t",
        "icu_ka",
        "icu_voltage",
        "icu_ratings",
        "icu_frequencies_hz",
        "icn_voltage",
        "icn_standard",
        "icn_ka",
        "icn1_ka",
        "icn1_standard",
        "icn1_voltage",
        "icn1_ref",
        "icu_standard",
        "icu_ref",
    )
    return {k: data[k] for k in keys if k in data}


def resolve_device(node, profiles):
    """Archived samples take priority; recover missing data only on a unique consistent identity."""
    data = fields_for_curve(node.get("data", {}))
    archived = bool(
        data.get("curve_ref")
        and (data.get("curve_points") or data.get("instantaneous_a") or data.get("dc_trip_points"))
    )
    source = node.get("data", {})

    def norm(v):
        return str(v or "").strip().casefold()

    def sku(value):
        code = norm(value)
        # Siemens prints both hyphenated and compact forms of these MLFB codes.
        return (
            code.replace("-", "").replace(" ", "")
            if norm(source.get("manufacturer")) == "siemens"
            else code
        )

    def eq(key, val):
        if key == "order_code":
            return sku(source.get(key)) == sku(val)
        if key == "rating":
            return positive(source.get(key)) == positive(val)
        return norm(source.get(key)) == norm(val)

    found = []
    order_conflicts = []
    for p in profiles:
        other = p.get("data", {})
        if p.get("kind") != node.get("kind"):
            continue
        link = source.get("equipment_profile_id") or source.get("profile_id")
        if link:
            match = norm(link) == norm(p.get("id"))
        elif source.get("order_code"):
            match = eq("order_code", other.get("order_code"))
        else:
            match = bool(
                source.get("manufacturer")
                and source.get("model")
                and eq("manufacturer", other.get("manufacturer"))
                and eq("model", other.get("model"))
            )
        if not match:
            continue
        identity_keys = ["manufacturer", "model", "order_code", "rating", "poles", "characteristic"]
        if source.get("order_code") and eq("order_code", other.get("order_code")):
            # A report may label the model with the vendor family (3VL3).
            # An unrelated model is still a conflict even if other fields agree.
            reported_model = sku(source.get("model"))
            if reported_model and sku(other.get("order_code")).startswith(
                reported_model
            ):
                identity_keys.remove("model")
        conflict_keys = [
            k
            for k in identity_keys
            if source.get(k) not in (None, "")
            and other.get(k) not in (None, "")
            and not eq(k, other[k])
        ]
        if conflict_keys:
            if source.get("order_code") and eq("order_code", other.get("order_code")):
                labels = {
                    "poles": "Poltall",
                    "characteristic": "Karakteristikk",
                    "rating": "Merkestrøm",
                    "manufacturer": "Fabrikat",
                    "model": "Modell",
                    "order_code": "Artikkelnummer",
                }
                order_conflicts.extend(
                    f"{labels[k]} i prosjektet {source[k]}, i biblioteket {other[k]}"
                    for k in conflict_keys
                )
            continue
        found.append(other)
    if len(found) == 1:
        library = fields_for_curve(found[0])
        # A different local standard or citation invalidates the other half of
        # that catalogue declaration. Never silently join two different sources.
        for standard, source_ref in (("product_standard", "equipment_ref"), ("icn_standard", "icn_ref")):
            if any(data.get(k) and data[k] != library.get(k) for k in (standard, source_ref)):
                library.pop(standard, None)
                library.pop(source_ref, None)
        # Device choice never supplies an unrecorded installed setting.
        for field in ("ir_a", "isd_a", "ii_a", "magnetic_setting_a", "tr_s", "short_delay_s", "short_i2t"):
            if field not in data:
                library.pop(field, None)
        if archived:
            # Annotate old snapshots with compatible applicability information only.
            # Never mix curves taken from different publications.
            if found[0].get("curve_ref") == data["curve_ref"]:
                for k in (
                    "operating_system",
                    "curve_setting_a",
                    "icu_voltage",
                    "icu_ratings",
                    "icu_frequencies_hz",
                    "icn_voltage",
                    "icn_standard",
                    "icn_ref",
                    "characteristic",
                    "product_standard",
                    "equipment_ref",
                    "curve_ir_independent",
                    "instantaneous_ir_independent",
                    "adjustable_ir",
                ):
                    if k not in data and k in library:
                        data[k] = library[k]
            return data, "Prosjektets lagrede kurvedata"
        library.update({k: v for k, v in data.items() if v not in (None, "", [])})
        return library, "Entydig bibliotektreff · " + str(
            found[0].get("model") or found[0].get("order_code") or ""
        )
    if not found and order_conflicts:
        prefix = "Prosjektets lagrede kurvedata. " if archived else ""
        return data, prefix + "Kontroller artikkelnummer " + str(
            source["order_code"]
        ) + ". " + ". ".join(dict.fromkeys(order_conflicts))
    if archived:
        return data, "Prosjektets lagrede kurvedata"
    return (
        data,
        "Ingen entydig dokumentert karakteristikk"
        if not found
        else "Flere mulige bibliotekprofiler",
    )


def sources_for_plot(data):
    """Only use identifiable graphical evidence. Generic model/rating labels cannot define curves."""
    errors = []
    points = []

    def cited(key):
        return isinstance(data.get(key), str) and bool(data[key].strip())

    if data.get("curve_points"):
        if cited("curve_ref"):
            try:
                points = thermal_points(data["curve_points"])
            except ValueError as exc:
                errors.append(str(exc))
        else:
            errors.append("Termiske punkter mangler kurvereferanse.")
    zone = []
    if data.get("instantaneous_a"):
        try:
            zone = [positive(v) for v in data["instantaneous_a"]]
        except TypeError:
            zone = []
        if (
            len(zone) != 2
            or None in zone
            or zone[0] > zone[1]
            or not cited("curve_ref")
        ):
            errors.append("Magnetisk terskel mangler gyldig område eller kilde.")
            zone = []
    guarantees = []
    if (
        not data.get("bound_invalidated_by")
        and all(positive(data.get(k)) for k in ("bound_i_min", "bound_i_max", "bound_t_s"))
        and cited("bound_ref")
        and cited("bound_conditions")
        and positive(data["bound_i_min"]) <= positive(data["bound_i_max"])
    ):
        guarantees.append(
            (
                positive(data["bound_i_min"]),
                positive(data["bound_i_max"]),
                positive(data["bound_t_s"]),
                "Produktreferanse · ikke verifisert for kretsen"
                if data.get("_bound_reference_only") else "Dokumentert AC-grense",
            )
        )
    if all(positive(data.get(k)) for k in ("trip_a", "trip_s")) and cited("trip_ref"):
        guarantees.append(
            (
                positive(data["trip_a"]),
                positive(data["trip_a"]),
                positive(data["trip_s"]),
                "Dokumentert DC-punkt",
            )
        )
    return points, zone, guarantees, errors


def band_at(data, current):
    """Piecewise straight on log/log axes, inside the sampled interval only."""
    points = sources_for_plot(data)[0]
    if (
        not points
        or not positive(current)
        or current < points[0][0]
        or current > points[-1][0]
    ):
        return None
    for a, lo, hi in points:
        if current == a:
            return lo, hi
    for (a, lo, hi), (b, lo2, hi2) in zip(points, points[1:]):
        if a < current < b:
            f = (log(current) - log(a)) / (log(b) - log(a))
            return (
                exp(log(lo) + (log(lo2) - log(lo)) * f),
                exp(log(hi) + (log(hi2) - log(hi)) * f),
            )
    return None


def motor_series(data):
    """Accept direct documented starting current or measured (elapsed seconds, rms amperes) trace."""
    trace = data.get("start_trace", [])
    if isinstance(trace, str):
        trace = [line.split(";") for line in trace.splitlines() if line.strip()]
    values = []
    if trace:
        if not isinstance(trace, (list, tuple)):
            raise ValueError("Startkurven må angi tid og strøm.")
        for pair in trace:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise ValueError("Bruk én rad per tidsverdi og strøm.")
            t, a = map(positive, pair)
            if t is None or a is None or values and t <= values[-1][0]:
                raise ValueError(
                    "Startkurven krever stigende, positive tider og positive strømmer."
                )
            values.append((t, a))
        return values
    a, t = positive(data.get("start_current_a")), positive(data.get("start_duration_s"))
    return [(t, a)] if a and t else []


def coupled_selection(rows, ident):
    return any(
        r.get("scope") == "node"
        and r.get("id") == ident
        and (
            str(r.get("key", "")).startswith("mesh_")
            or "samkjørt nett" in r.get("title", "").casefold()
            or "aktive kilder eller maske" in r.get("detail", "").casefold()
        )
        for r in rows
    )


def circuit_context(project, selection, rows=None):
    """Return the same per-scenario basis used by the coordination study."""
    from protection_study import study_context

    return study_context(project, selection, rows)


def assessment(data, context, motor=None):
    msg = []
    total = context.get("load_a")
    from engine import protection_current

    rating = protection_current(data)
    adjustable = bool(data.get("adjustable_ir") or data.get("ir_a"))
    basis = "innstilt Ir" if adjustable else "merkestrøm In"
    if total is not None and rating:
        msg.append(
            f"Drift gjennom vern {no(total)} A · {basis} {no(rating)} A · "
            + ("overskridelse" if total > rating else "ledig strøm")
            + f" {no(abs(total - rating))} A."
        )
    elif total is not None:
        msg.append(f"Drift gjennom vern {no(total)} A · {basis} er uavklart.")
    elif total is None:
        msg.append("Strøm gjennom vernet er uavklart i valgt driftsbilde.")
    if motor:
        for t, a in motor["points"]:
            band = band_at(data, a)
            if band:
                rel = "under", "innenfor", "over"
                relation = (
                    rel[0] if t < band[0] else (rel[2] if t > band[1] else rel[1])
                )
                msg.append(
                    f"{motor['name']} {no(a)} A / {no(t)} s · {relation} tidsbåndet ({no(band[0])}–{no(band[1])} s)."
                )
            else:
                msg.append(
                    f"{motor['name']} {no(a)} A / {no(t)} s: utenfor dokumentert termisk kurveområde."
                )
        msg.append(
            "Startpunkter gjelder motorstrøm. Øvrige laster og oppvarming inngår i egen vurdering."
        )
    return msg


def no(v):
    if v is None:
        return "–"
    if v != 0 and (abs(v) >= 100000 or abs(v) < 0.001):
        return f"{v:.2e}"
    return f"{v:.3g}".replace(".", ",")


def compatible_data(data, system):
    """Omit AC-only or DC-only data on the opposite bus, retaining identity."""
    result = dict(data)
    specified = str(result.get("operating_system", "")).upper()
    mismatch = system and (
        (system == "DC" and specified.startswith("AC"))
        or (system.startswith("AC") and specified == "DC")
        or {specified, system} == {"AC1", "AC3"}
    )
    setting_mismatch = bool(
        data.get("adjustable_ir")
        and (
            not positive(data.get("ir_a"))
            or positive(data.get("ir_a")) != positive(data.get("curve_setting_a"))
        )
    )
    for key, independent in (
        ("curve_points", "curve_ir_independent"),
        ("curve_graphics", "curve_ir_independent"),
        ("instantaneous_a", "instantaneous_ir_independent"),
    ):
        if key in result and (
            mismatch or (setting_mismatch and not data.get(independent))
        ):
            result.pop(key)
            result["_curve_warning"] = (
                "Kurvedokumentasjonen gjelder et annet spenningssystem."
                if mismatch
                else "Et kurveområde mangler dokumentert gyldighet ved valgt Ir."
            )
    if data.get("curve_invalidated_by"):
        result.pop("curve_points", None)
        result.pop("instantaneous_a", None)
        result.pop("curve_graphics", None)
        result["_curve_warning"] = "Den tidligere karakteristikken gjelder en annen innstilling."
    if system == "DC" or mismatch or data.get("bound_invalidated_by"):
        result.pop("bound_ref", None)
    if (system and system.startswith("AC")) or mismatch:
        result.pop("trip_ref", None)
    return result


def reference_currents(data):
    """Reported currents and actual settings; none of these specifies a trip duration."""
    refs = []
    for key, label in (
        ("rating", "In"),
        ("ir_a", "Ir"),
        ("i2_a", "I₂"),
        ("i5_a", "I₅"),
        ("isd_a", "Isd"),
        ("ii_a", "Ii"),
        ("magnetic_setting_a", "Ii"),
    ):
        value = positive(data.get(key))
        if value is not None and (label, value) not in refs:
            refs.append((label, value))
    return refs


def scale_limits(values, fallback):
    numbers = [n for v in values if (n := positive(v)) is not None]
    if not numbers:
        return fallback
    lo = floor(log10(min(numbers)) - 0.06)
    hi = ceil(log10(max(numbers)) + 0.06)
    return (max(-300, lo), min(300, max(lo + 2, hi)))


def ticks(bounds):
    for exponent in range(bounds[0], bounds[1] + 1):
        for mantissa in range(1, 10):
            if exponent == bounds[1] and mantissa > 1:
                break
            yield mantissa * 10.0**exponent, mantissa


def tick_label(value):
    if value >= 1e5 or value < 1e-3:
        return (
            f"10^{round(log10(value))}"
            if abs(log10(value) - round(log10(value))) < 1e-6
            else f"{value:.0e}"
        )
    return f"{value:g}".replace(".", ",")


def is_dc_profile(data):
    """Identify a DC device also when a local or older record lacks a system code."""
    return (str(data.get("operating_system") or "").strip().upper() == "DC"
            or bool(data.get("dc_trip_points"))
            or str(data.get("device_class") or "").strip().upper().endswith(" DC"))


def draw_chart(canvas, data, context=None, compare=None, motor=None, readout=None):
    """Use the same plotted evidence in both the detached catalogue and project studies."""
    from coordination_plot import device_letter, plot
    from protection_curves import curve_evidence
    from protection_picker import characteristic_data

    context = context or {}
    bus = context.get("system")
    series = []
    profiles = [data]
    if compare and bus != "DC" and not is_dc_profile(data) and not is_dc_profile(compare):
        profiles.append(compare)
    for idx, profile in enumerate(profiles):
        # A catalogue sheet has no site voltage or frequency; show the product's
        # characteristic under its own published conditions. A site view must match.
        local = characteristic_data(profile, context) if bus else profile
        curve = curve_evidence(local, bus or profile.get("operating_system"))
        series.append((device_letter(idx), curve, local))
    plot(canvas, series, context, motor=motor, readout=readout)


def open_circuit_chart(master, project, selection, profiles, rows=None):
    """Open a read-only, nonblocking comparison from an inspector or external caller."""
    from coordination_ui import CoordinationWindow

    return CoordinationWindow(master, project, selection, profiles, rows, read_only=True)


def edit_coordination(master, project, selection, profiles, rows=None, *, read_only=False):
    """Return one changed project draft on confirmation. Restore the parent modal grab."""
    from coordination_ui import CoordinationWindow

    previous = master.grab_current()
    window = CoordinationWindow(master, project, selection, profiles, rows, read_only=read_only)
    try:
        window.grab_set()
        window.wait_window()
    finally:
        if previous is not None and previous.winfo_exists():
            previous.grab_set()
    return window.answer
