"""Source-bound time/current data for the active electrical section and a native log chart."""

from collections import defaultdict
from math import exp, floor, ceil, isfinite, log, log10
import tkinter as tk
from tkinter import ttk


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
        "curve_ref",
        "curve_conditions",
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
        "icu_ka",
        "icu_voltage",
        "icu_standard",
        "icu_ref",
    )
    return {k: data[k] for k in keys if k in data}


def resolve_device(node, profiles):
    """Archived samples take priority; recover missing data only on a unique consistent identity."""
    data = fields_for_curve(node.get("data", {}))
    archived = bool(
        data.get("curve_ref")
        and (data.get("curve_points") or data.get("instantaneous_a"))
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
        identity_keys = ["manufacturer", "model", "order_code", "rating", "poles"]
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
        # Device choice never supplies an unrecorded installed setting.
        if "ir_a" not in data:
            library.pop("ir_a", None)
        if archived:
            # Annotate old snapshots with compatible applicability information only.
            # Never mix curves taken from different publications.
            if found[0].get("curve_ref") == data["curve_ref"]:
                for k in (
                    "operating_system",
                    "curve_setting_a",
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
    if data.get("curve_points"):
        if data.get("curve_ref"):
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
            or not data.get("curve_ref")
        ):
            errors.append("Magnetisk terskel mangler gyldig område eller kilde.")
            zone = []
    guarantees = []
    if (
        all(positive(data.get(k)) for k in ("bound_i_min", "bound_i_max", "bound_t_s"))
        and data.get("bound_ref")
        and data.get("bound_conditions")
        and positive(data["bound_i_min"]) <= positive(data["bound_i_max"])
    ):
        guarantees.append(
            (
                positive(data["bound_i_min"]),
                positive(data["bound_i_max"]),
                positive(data["bound_t_s"]),
                "Dokumentert AC-grense",
            )
        )
    if all(positive(data.get(k)) for k in ("trip_a", "trip_s")) and data.get(
        "trip_ref"
    ):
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
    """Choose the nearest active protective device. Never transfer load amps across a converter."""
    from engineering import active_edges, evaluate, resolve_settings

    rows = evaluate(project) if rows is None else rows
    nodes = {n["id"]: n for n in project.get("nodes", [])}
    edges = {e["id"]: e for e in active_edges(project)}
    incoming = defaultdict(list)
    for e in edges.values():
        incoming[e["target"]].append(e["source"])
    outgoing = defaultdict(list)
    for e in edges.values():
        outgoing[e["source"]].append(e["target"])
    scope, selected = selection
    device = nodes.get(
        selected if scope == "node" else edges.get(selected, {}).get("source")
    )
    ancestors = set()
    ambiguous = coupled_selection(rows, selected)
    while device and device["kind"] not in ("breaker", "motor_protection"):
        ident = device["id"]
        parents = incoming[ident]
        if ident in ancestors or len(parents) > 1:
            ambiguous = True
            device = None
            break
        ancestors.add(ident)
        device = nodes.get(parents[0]) if parents else None
        if device and device["kind"] in ("vfd", "ups", "inverter", "transformer"):
            device = None
    scenario = project.get("settings", {}).get("scenario") or "Normal"
    context = {
        "device": device,
        "scenario": scenario,
        "load_a": None,
        "loads": [],
        "motors": [],
        "notes": [],
    }
    if ambiguous:
        context["coupled"] = True
        context["notes"].append(
            "Koblet matevei: selektiv vernsonetilhørighet og belastning krever egen vurdering."
        )
        return context
    if not device:
        context["notes"].append(
            "Velg et vern eller en last i en aktiv, radiell matevei."
        )
        return context

    def valid(r):
        return (
            r.get("scope") == "node"
            and r.get("status") != "skipped"
            and r.get("current_a") is not None
        )

    line = [
        r
        for r in rows
        if valid(r) and r.get("id") == device["id"] and r.get("key") == "rating"
    ]
    from engine import number

    currents = [number(r, "current_a", zero=True) for r in line]
    context["load_a"] = max((a for a in currents if a is not None), default=None)
    if len(set(currents)) > 1 or any(r.get("phase_currents_a") for r in line):
        context["notes"].append("IB er største beregnede belastningsstrøm i en fase gjennom vernet.")
    # An open isolated device or an unanalysable branched circuit cannot have a known current overlay.
    if not outgoing.get(device["id"]) and not line:
        context["notes"].append(
            "Vernet er uten beregnet aktiv matevei i dette driftsbildet."
        )
        return context
    stack = list(reversed(outgoing[device["id"]]))
    seen = {device["id"]}
    while stack:
        ident = stack.pop()
        if ident in seen or len(incoming[ident]) > 1:
            context.update(coupled=True, load_a=None, loads=[], motors=[])
            context["notes"].append(
                "Flere mateveier berører vernet. Ingen entydig vernsonetilhørighet i dette driftsbildet."
            )
            return context
        seen.add(ident)
        node = nodes[ident]
        d = node["data"]
        if node["kind"] in ("vfd", "ups", "inverter", "transformer"):
            context["notes"].append(
                f"{node['name']}: strømmer på sekundærsiden vises ved vernet på utgangen."
            )
            continue
        if node["kind"] in ("load", "motor", "lamp", "socket"):
            matches = [
                r
                for r in rows
                if valid(r) and r.get("id") == ident and r.get("key") == "load"
            ]
            currents = [
                number(
                    r,
                    "local_current_a" if "local_current_a" in r else "current_a",
                    zero=True,
                )
                for r in matches
            ]
            amps = max((v for v in currents if v is not None), default=None)
            context["loads"].append((ident, node.get("name") or ident, amps))
        if node["kind"] == "motor" or any(
            k in d for k in ("start_trace", "start_current_a", "start_duration_s")
        ):
            case = d.get("start_case")
            doc = d.get("start_ref")
            try:
                vals = motor_series(d)
            except ValueError as exc:
                vals = []
                context["notes"].append(str(exc))
            if not doc or not case or case not in ("*", scenario):
                if vals or doc:
                    context["notes"].append(
                        f"{node['name']}: angi startreferanse og gjeldende driftsbilde."
                    )
                vals = []
            if vals:
                context["motors"].append(
                    {
                        "id": ident,
                        "name": node.get("name") or ident,
                        "points": vals,
                        "ref": doc,
                    }
                )
            elif node["kind"] == "motor" and not any("start" in k for k in d):
                context["notes"].append(f"{node['name']}: startstrøm/-tid er uavklart.")
        stack.extend(reversed(outgoing[ident]))
    context["system"] = resolve_settings(project, "node", device["id"]).get("system")
    context["notes"] = list(dict.fromkeys(context["notes"]))
    return context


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
    if system == "DC":
        result.pop("bound_ref", None)
    elif system and system.startswith("AC"):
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


def draw_chart(canvas, data, context=None, compare=None, motor=None, readout=None):
    """Plot only the sampled thermal interval, magnetic pickup window, and actual operating data."""
    context = context or {}
    data = compatible_data(data, context.get("system"))
    compare = compatible_data(compare, context.get("system")) if compare else None
    canvas.delete("all")
    w, h = canvas.winfo_width(), canvas.winfo_height()
    if w < 170 or h < 105:
        return
    left, right, top, bottom = 63, w - 20, 28, h - 44
    profiles = [(data, "#177361", "#e2f1eb", "#ad721c", False)]
    if compare:
        profiles.append((compare, "#774d99", "#f3edf8", "#774d99", True))
    curves = []
    amps, seconds = [], []
    for profile, color, fill, zone_color, other in profiles:
        points, zone, limits, warnings = sources_for_plot(profile)
        curves.append((points, zone, limits, color, fill, zone_color, other))
        amps.extend(v[0] for v in points)
        amps.extend(zone)
        for _, low, high in points:
            seconds.extend((low, high))
        for low, high, bound, label in limits:
            amps.extend((low, high))
            seconds.append(bound)
    total = positive(context.get("load_a"))
    loads = [
        (name, value) for _, name, value in context.get("loads", []) if positive(value)
    ]
    references = reference_currents(data)
    amps.extend([total, *(v for _, v in loads), *(v for _, v in references)])
    measured = motor.get("points", []) if motor else []
    for elapsed, amps_value in measured:
        amps.append(amps_value)
        seconds.append(elapsed)
    xb = scale_limits(amps, (0, 3))
    yb = scale_limits(seconds, (-2, 3))
    xp = (right - left) / (xb[1] - xb[0])
    yp = (bottom - top) / (yb[1] - yb[0])

    def x(v):
        return left + (log10(v) - xb[0]) * xp

    def y(v):
        return bottom - (log10(v) - yb[0]) * yp

    font = ("TkDefaultFont", 8)
    canvas.create_rectangle(left, top, right, bottom, fill="#fff", outline="")
    for value, m in ticks(xb):
        point = x(value)
        if m == 1 or xp >= 42:
            canvas.create_line(
                point,
                top,
                point,
                bottom,
                fill="#97a8b2" if m == 1 else "#e0e6eb",
                tags=("x-major" if m == 1 else "x-minor",),
            )
        if m == 1 or (m in (2, 5) and xp >= 135):
            canvas.create_text(
                point,
                bottom + 11,
                text=tick_label(value),
                font=font,
                fill="#273f4d",
                tags="x-label",
            )
    for value, m in ticks(yb):
        point = y(value)
        if m == 1 or yp >= 30:
            canvas.create_line(
                left,
                point,
                right,
                point,
                fill="#97a8b2" if m == 1 else "#e0e6eb",
                tags=("y-major" if m == 1 else "y-minor",),
            )
        if m == 1 or (m in (2, 5) and yp >= 78):
            canvas.create_text(
                left - 7,
                point,
                anchor="e",
                text=tick_label(value),
                font=font,
                fill="#273f4d",
                tags="y-label",
            )
    canvas.create_text(
        left,
        top - 13,
        text="Tid  [s]",
        anchor="w",
        font=("TkDefaultFont", 9, "bold"),
        fill="#253e4b",
    )
    axis = (
        "Strøm  [A DC]"
        if context.get("system") == "DC"
        else "Strøm  [A RMS]"
        if context.get("system") in ("AC1", "AC3")
        else "Strøm  [A]"
    )
    canvas.create_text(
        (left + right) / 2,
        bottom + 31,
        text=axis,
        font=("TkDefaultFont", 9, "bold"),
        fill="#253e4b",
    )
    for points, zone, limits, color, fill, zone_color, other in curves:
        if zone:
            a, b = map(x, zone)
            canvas.create_rectangle(
                a,
                top,
                b,
                bottom,
                fill=zone_color,
                stipple="gray12",
                outline="",
                tags="pickup",
            )
            for pos in (a, b):
                canvas.create_line(
                    pos, top, pos, bottom, fill=zone_color, dash=(3, 3), tags="pickup"
                )
        if points:
            low = [(x(a), y(lo)) for a, lo, hi in points]
            high = [(x(a), y(hi)) for a, lo, hi in points]
            if len(points) > 1:
                canvas.create_polygon(
                    low + list(reversed(high)),
                    fill=color,
                    stipple="gray12",
                    outline="",
                    tags="thermal",
                )
                for boundary in (low, high):
                    canvas.create_line(
                        boundary,
                        fill=color,
                        width=2,
                        dash=(5, 3) if other else (),
                        tags="thermal",
                    )
            for i in range(len(points)):
                if len(points) == 1:
                    canvas.create_line(
                        *low[i], *high[i], fill=color, width=2, tags="thermal"
                    )
                for px, py in (low[i], high[i]):
                    canvas.create_oval(
                        px - 2,
                        py - 2,
                        px + 2,
                        py + 2,
                        fill=color,
                        outline=color,
                        tags="thermal",
                    )
        for a, b, sec, label in limits:
            canvas.create_line(
                x(a),
                y(sec),
                x(b),
                y(sec),
                fill=color,
                width=2,
                dash=(7, 2),
                tags="certified",
            )
            for pos in (x(a), x(b)):
                canvas.create_rectangle(
                    pos - 3,
                    y(sec) - 3,
                    pos + 3,
                    y(sec) + 3,
                    outline=color,
                    fill="white",
                    tags="certified",
                )
    labeled_positions = []
    for label, value in references:
        px = x(value)
        level = sum(abs(px - old) < 35 for old in labeled_positions)
        labeled_positions.append(px)
        canvas.create_line(
            px, top, px, bottom, fill="#647784", dash=(2, 5), tags="reference-current"
        )
        canvas.create_text(
            px + 3,
            bottom - 8 - (level % 4) * 13,
            anchor="w",
            text=label,
            fill="#364c5b",
            font=font,
            tags="reference-current",
        )
    for name, value in loads:
        canvas.create_line(
            x(value), top, x(value), bottom, fill="#477ea4", dash=(1, 4), tags="load"
        )
    if total:
        canvas.create_line(
            x(total),
            top,
            x(total),
            bottom,
            fill="#195086",
            width=2,
            dash=(7, 3),
            tags="ib",
        )
    if measured:
        points = [(x(a), y(t)) for t, a in measured]
        if len(points) > 1:
            canvas.create_line(points, fill="#c14536", width=2, tags="start")
        for px, py in points:
            canvas.create_polygon(
                px,
                py - 5,
                px + 5,
                py,
                px,
                py + 5,
                px - 5,
                py,
                fill="#c14536",
                outline="#7d291e",
                tags="start",
            )
    if not any(c[0] or c[1] or c[2] for c in curves):
        canvas.create_text(
            right - 6,
            top + 7,
            anchor="ne",
            text="Uten dokumentert vernbånd",
            fill="#5c6e78",
            font=font,
            tags="sparse",
        )
    if readout is not None:

        def move(event):
            if left <= event.x <= right and top <= event.y <= bottom:
                a = 10 ** (xb[0] + (event.x - left) / xp)
                t = 10 ** (yb[0] + (bottom - event.y) / yp)
                readout.set(f"{no(a)} A    ·    {no(t)} s")
            else:
                readout.set("")

        canvas.bind("<Motion>", move)
        canvas.bind("<Leave>", lambda _: readout.set(""))


def open_circuit_chart(master, project, selection, profiles, rows=None):
    context = circuit_context(project, selection, rows)
    device = context.get("device")
    data, origin = (
        resolve_device(device, profiles)
        if device
        else ({}, "Velg et vern i den aktive mateveien.")
    )
    window = tk.Toplevel(master)
    window.title("Strøm–tid-diagram · " + (device["name"] if device else "Aktiv krets"))
    window.transient(master.winfo_toplevel())
    window.geometry("950x690")
    window.minsize(600, 410)
    outer = ttk.Frame(window, padding=12)
    outer.pack(fill="both", expand=True)
    top = ttk.Frame(outer)
    top.pack(fill="x")
    name = device.get("name") if device else "Ingen aktiv verntilkobling"
    ttk.Label(
        top,
        text=f"{name}    {data.get('model', '')}",
        font=("TkDefaultFont", 14, "bold"),
    ).pack(side="left")
    ttk.Label(top, text="Driftsbilde  ·  " + context["scenario"]).pack(side="right")
    book = ttk.Notebook(outer)
    book.pack(fill="both", expand=True, pady=(8, 5))
    graph = ttk.Frame(book, padding=5)
    source = ttk.Frame(book, padding=8)
    book.add(graph, text="Strøm–tid")
    book.add(source, text="Punkter, kilder og vilkår")
    controls = ttk.Frame(graph)
    controls.pack(fill="x")
    ttk.Label(controls, text="Motorstart").pack(side="left")
    motors = context["motors"]
    options = ["Skjul", *[f"{v['name']}  ·  {v['id']}" for v in motors]]
    selected = next(
        (i + 1 for i, m in enumerate(motors) if m["id"] == selection[1]),
        1 if motors else 0,
    )
    choice = ttk.Combobox(
        controls,
        values=options,
        state="readonly" if motors else "disabled",
        width=29,
    )
    choice.current(selected)
    choice.pack(side="left", padx=6)
    pos = tk.StringVar(window)
    ttk.Label(controls, textvariable=pos, width=26, anchor="e").pack(side="right")
    canvas = tk.Canvas(
        graph, bg="white", highlightthickness=1, highlightbackground="#acbcc3"
    )
    canvas.pack(fill="both", expand=True, pady=(6, 3))
    legend = ttk.Label(
        graph,
        text="Grønt · termisk bånd    Oker · magnetisk terskel    Grå · innstillinger    Blå · drift    Rød · motorstart",
        wraplength=740,
    )
    legend.pack(anchor="w")
    status = tk.StringVar(window)
    ttk.Label(graph, textvariable=status, wraplength=790).pack(anchor="w", pady=(3, 0))
    detail = tk.Text(
        source, wrap="word", font="TkDefaultFont", padx=9, pady=6, relief="flat"
    )
    sb = ttk.Scrollbar(source, command=detail.yview)
    detail.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    detail.pack(fill="both", expand=True)
    compatible = compatible_data(data, context.get("system"))

    def update(_=None):
        ix = choice.current()
        motor = motors[ix - 1] if ix > 0 else None
        draw_chart(canvas, data, context, motor=motor, readout=pos)
        lines = assessment(compatible, context, motor)
        status.set("\n".join(lines[:2]))
        points, zone, cert, errors = sources_for_plot(compatible)
        contents = [
            origin,
            str(data.get("curve_ref") or data.get("equipment_ref") or ""),
            str(data.get("curve_conditions") or ""),
            str(compatible.get("_curve_warning") or ""),
        ]
        if positive(data.get("rating")):
            contents.append("Merkestrøm In  ·  " + no(positive(data["rating"])) + " A")
        if data.get("adjustable_ir"):
            contents.append(
                "Innstilt strøm Ir  ·  "
                + no(positive(data.get("ir_a")))
                + " A"
            )
        if points:
            contents.extend(
                ["", "Termisk bånd   ·   strøm [A]   ·   nedre / øvre tid [s]"]
            )
            contents.extend(
                f"{no(a)} A     {no(lo)} – {no(hi)} s" for a, lo, hi in points
            )
        if zone:
            contents.extend(
                ["", f"Magnetisk terskel   {no(zone[0])} – {no(zone[1])} A"]
            )
        for a, b, t, what in cert:
            contents.extend(
                [
                    what + f"   {no(a)} – {no(b)} A / {no(t)} s",
                    str(
                        data.get("bound_ref")
                        if what.startswith("Dokumentert AC")
                        else data.get("trip_ref")
                    ),
                ]
            )
        if not points:
            contents.append(
                "Termisk toleransebånd krever dokumenterte tidsverdier for denne modellen og innstillingen."
            )
        refs = reference_currents(data)
        if refs:
            contents.extend(["", "Referansestrømmer og innstillinger (A)"])
            contents.extend(f"{label}   {no(v)} A" for label, v in refs)
            contents.append(
                "Grå markører viser absolutte strømmer. Utløsetid krever et dokumentert punkt eller tidsbånd."
            )
        for key, label in (
            ("trip_unit", "Utløser"),
            ("ics_ka", "Ics (kA)"),
            ("ics_ref", "Ics-kilde"),
            ("icu_ka", "Icu (kA)"),
            ("icu_voltage", "Icu ved"),
            ("icu_standard", "Icu ifølge"),
            ("icu_ref", "Icu-kilde"),
            ("rcd_type", "Jordfeiltype"),
            ("rcd_ma", "Merkedifferansestrøm (mA)"),
            ("source_page", "Rapportside"),
            ("equipment_ref", "Apparatdokumentasjon"),
        ):
            if data.get(key) not in (None, ""):
                contents.append(f"{label}   ·   {data[key]}")
        contents.extend(["", "Drift  ·  " + context["scenario"], *lines])
        contents.extend(
            f"{name}   ·   {no(amps)} A" for _, name, amps in context["loads"]
        )
        if motor:
            contents.extend(["", motor["name"] + "   ·   " + str(motor["ref"])])
            contents.extend(f"{no(a)} A   /   {no(t)} s" for t, a in motor["points"])
        contents.extend(["", *errors, *context["notes"]])
        detail.configure(state="normal")
        detail.delete("1.0", "end")
        detail.insert("end", "\n".join(contents))
        detail.configure(state="disabled")

    choice.bind("<<ComboboxSelected>>", update)
    canvas.bind("<Configure>", update)
    update()
    ttk.Button(outer, text="Lukk", command=window.destroy).pack(anchor="e")
    return window
