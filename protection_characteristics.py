"""Physical trip-unit dials and setting-dependent evidence, in amperes and seconds."""

import nsx630_characteristic as nsx
import vern_industrial_catalog as xt4

from math import exp, isclose, isfinite, log, nextafter

GUIDE = (
    "https://productinfo.se.com/compactnsmicrologic/"
    "doca0217-compact-ns-micrologic-trip-unit-basic/English/DOCA0217EN.pdf"
)
PICKUP_REFERENCE = (
    "Schneider Electric, ComPacT NS, SCDOC1689 s. 15. "
    "https://download.se.com/files?p_Doc_Ref=SCDOC1689#page=17"
)
MODEL = "micrologic_5_0_ns_standard"
PRODUCTS = {
    "C063N350FM": ("NS630bN", 630),
    "C080N350FM": ("NS800N", 800),
    "C100N350FM": ("NS1000N", 1000),
    "C125N350FM": ("NS1250N", 1250),
    "C160N350FM": ("NS1600N", 1600),
}
IR_STEPS = (.4, .5, .6, .7, .8, .9, .95, .98, 1)
ISD_STEPS = (1.5, 2, 2.5, 3, 4, 5, 6, 8, 10)
# The actual front dial (guide p.21) and both catalogues (SCDOC1689 p.15,
# LVPED211021EN p.A-9) omit 5 × In, despite the prose below the dial.
II_STEPS = (2, 3, 4, 6, 8, 10, 12, 15)
# DOCA0217EN-00 p.17. Columns correspond to tr. The first column has two
# exceptions to both the displayed time and the usual tolerance.
TR_STEPS = (.5, 1, 2, 4, 8, 12, 16, 20, 24)
TIME_AT_7_2_IR = (.7, .69, 1.38, 2.7, 5.5, 8.3, 11, 13.8, 16.6)
# p.19: maximum resettable time and maximum BREAK time. Stored separately
# from the long-time trip-unit response; they have different meanings.
SHORT_TIMES = {0: (.020, .080), .1: (.080, .140), .2: (.140, .200),
               .3: (.230, .320), .4: (.350, .500)}
SETTING_KEYS = ("ir_a", "tr_s", "isd_a", "short_i2t", "short_delay_s", "ii_a")


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        n = float(str(value).strip().replace(",", "."))
    except (ValueError, TypeError, OverflowError):
        return None
    return n if isfinite(n) else None


def _supported(data):
    item = PRODUCTS.get(str(data.get("order_code", "")))
    return (item is not None and data.get("protection_model") == MODEL
            and _number(data.get("rating")) == item[1] and _number(data.get("poles")) == 3
            and data.get("rating_plug") == "C33542"
            and data.get("manufacturer") == "Schneider Electric"
            and data.get("trip_unit") == "MicroLogic 5.0"
            and data.get("operating_system") == "AC")


def setting_ranges(data, system=None):
    """Closed bounds for registering actual settings, without inferring detents."""
    if system not in (None, "", "AC", "AC1", "AC3"):
        return {}
    if (data.get("manufacturer") != "Eaton" or data.get("order_code") != "259077"
            or data.get("model") != "NZMB1-A63" or _number(data.get("poles")) != 3
            or _number(data.get("rating")) != 63 or data.get("operating_system") != "AC"
            or data.get("adjustable_ir") is not True or data.get("protection_model")):
        return {}
    # Eaton CA013003EN (2024), p. 58, 259077. Ii = 6–10 × In, independent of Ir.
    # https://www.eaton.com/gr/en-gb/skuPage.259077.html gives 378 A for
    # non-delayed release, but 380 A in a separate Ii field. Use the catalogue
    # multiplier and the matching explicit 378 A. No time follows from either.
    bounds = {"ir_a": (50, 63), "magnetic_setting_a": (378, 630)}
    for key, field in (("ir_a", "thermal_setting_range_a"), ("magnetic_setting_a", "magnetic_setting_range_a")):
        declared = data.get(field)
        if declared is not None and (not isinstance(declared, (list, tuple))
                                     or tuple(map(_number, declared)) != bounds[key]):
            return {}
    return bounds


def _xt1_current(data):
    from protective_catalog import ABB_XT1_TRIPS

    if data.get("manufacturer") != "ABB" or data.get("trip_unit") != "TMD":
        return None
    part = ABB_XT1_TRIPS.get(str(data.get("order_code", "")))
    if (part and _number(data.get("rating")) == part[0] and _number(data.get("poles")) == 3
            and data.get("operating_system") == "AC3"):
        return part[0]
    return None


def _multiples(base, factors):
    return tuple(round(base * v, 6) for v in factors)


def discrete_ir_steps(data):
    """Only stepped dials, never endpoints of continuous ranges."""
    if xt4.supported(data):
        return xt4.options(data)["ir_a"]
    if nsx.supported(data):
        return nsx.IR
    return _multiples(_number(data.get("rating")), IR_STEPS) if _supported(data) else ()


def setting_options(data, system=None):
    """Documented dial positions. The two Eaton fields list documented endpoints only."""
    if system not in (None, "", "AC", "AC1", "AC3"):
        return {}
    if xt4.supported(data):
        return xt4.options(data) if system != "AC1" else {}
    if nsx.supported(data):
        return nsx.options(data)
    if ranges := setting_ranges(data, system):
        return ranges
    xt1 = _xt1_current(data)
    if xt1:
        return {"ir_a": _multiples(xt1, (.7, .85, 1))} if system != "AC1" else {}
    if not _supported(data):
        return {}
    amps = _number(data.get("rating"))
    irs = discrete_ir_steps(data)
    ir = _number(data.get("ir_a"))
    isds = _multiples(ir, ISD_STEPS) if ir in irs else ()
    return {
        "ir_a": irs, "tr_s": TR_STEPS, "isd_a": isds, "short_i2t": ("off", "on"),
        "short_delay_s": tuple(t for t in SHORT_TIMES if t or data.get("short_i2t") != "on"),
        "ii_a": (*_multiples(amps, II_STEPS), "off"),
    }


def setting_defaults(data):
    """Trial settings for an explicit user action. Not unverified installed settings."""
    if xt4.supported(data):
        amps = _number(data.get("rating"))
        return {"ir_a": amps, "tr_s": 12, "isd_a": 3.5 * amps, "short_i2t": "off",
                "short_delay_s": .1, "ii_a": 10 * amps}
    if nsx.supported(data):
        return {"ir_a": 630, "isd_a": 5 * (_number(data.get("ir_a")) or 630)}
    if ranges := setting_ranges(data):
        return {key: high for key, (_, high) in ranges.items()}
    xt1 = _xt1_current(data)
    if xt1:
        return {"ir_a": xt1}
    if not _supported(data):
        return {}
    amps = _number(data.get("rating"))
    return {"ir_a": amps, "tr_s": 8, "isd_a": 5 * (_number(data.get("ir_a")) or amps), "short_i2t": "off",
            "short_delay_s": .1, "ii_a": 10 * amps}


def apply_setting(data, key, value):
    """Apply one physical dial, preserving an Ir-relative S setting where applicable."""
    bounds = setting_ranges(data).get(key)
    if bounds:
        low, high = bounds
        amps = _number(value)
        if amps is None or not low <= amps <= high:
            name = "Ir" if key == "ir_a" else "Ii"
            raise ValueError(f"Oppgi avlest {name} i området {low}–{high} A.")
        return {**data, key: amps}
    values = setting_options(data).get(key, ())
    if value not in ("off", "on"):
        try:
            if isinstance(value, bool):
                raise ValueError()
            value = float(str(value).replace(",", "."))
        except (ValueError, TypeError, OverflowError):
            raise ValueError("Velg en dokumentert innstilling for utløseren.") from None
    if value not in values:
        raise ValueError("Verdien finnes ikke blant innstillingene for denne utløseren.")
    result = dict(data)
    if key == "ir_a" and (_supported(data) or nsx.supported(data)) and "isd_a" in data:
        old_ir = _number(data.get("ir_a"))
        old_values = setting_options(data)["isd_a"]
        old_isd = _number(data["isd_a"])
        if old_ir and old_isd in old_values:
            result["isd_a"] = round(value * old_isd / old_ir, 6)
        else:
            result.pop("isd_a", None)
    if key == "short_i2t" and value == "on" and result.get("short_delay_s") == 0:
        result.pop("short_delay_s")
    result[key] = value
    return result


def _thermal_points(ir, delay, stop):
    i = TR_STEPS.index(delay)
    t6 = .7 if i == 0 else delay
    t72 = TIME_AT_7_2_IR[i]
    times = [(1.5 * ir, .7 * 25 * delay, 25 * delay),
             (6 * ir, (.6 if i == 0 else .8) * t6, t6),
             (7.2 * ir, (.4 if i == 0 else .8) * t72, t72)]
    points = [p for p in times if p[0] < stop]
    anchors = [p[0] for p in points]
    if points and len(points) < len(times):
        x, low, hi = points[-1]
        xn, ln, hn = times[len(points)]
        end = nextafter(stop, 0)
        if end > x and not isclose(end, x):
            fraction = log(end / x) / log(xn / x)
            points.append((end, low * exp(fraction * log(ln / low)),
                           hi * exp(fraction * log(hn / hi))))
    return points, anchors


def _pickup_sketch(ir, tr, stop):
    """Drawing only. Approximate shape of the L bend, anchored at the 1.5 Ir table point."""
    # DOCA0217EN-00 p.33: the two extreme tr curves have the same shape
    # on the logarithmic plot. Sample each edge relative to its own ordinate
    # at 1.5 Ir. The guide does not tabulate times here for each dial.
    # Before the upper pickup limit the top is the figure's ceiling, not a
    # maximum trip time. The actual pickup range is separately sourced.
    t_high = 25 * tr
    t_low = .7 * t_high
    ceiling = 10000
    points = [(1.05 * ir, ceiling, ceiling), (1.1 * ir, 3.9 * t_low, ceiling),
              (1.2 * ir, 2.2 * t_low, ceiling)]
    for multiple, low_factor, high_factor in (
            (1.21, 2.11, 3.74), (1.25, 1.83, 2.66), (1.3, 1.57, 1.99),
            (1.4, 1.22, 1.33), (1.5, 1, 1)):
        points.append((multiple * ir, low_factor * t_low, high_factor * t_high))
    # A lower S or I pickup can interrupt the sketch before 1.5 Ir.
    for i, (a, lo, hi) in enumerate(points):
        if a > stop:
            x, lo0, hi0 = points[i - 1]
            if stop <= x:
                return points[:i]
            part = log(stop / x) / log(a / x)
            return [*points[:i], (stop, lo0 * (lo / lo0) ** part, hi0 * (hi / hi0) ** part)]
    return points


def _stage_transition(out, label, pickup, left, right):
    """Hatch the pickup uncertainty only when both adjacent sections exist."""
    if not left or not right:
        return
    low, high = .9 * pickup, 1.1 * pickup
    x_before, lo_before, hi_before = left[-1]
    x_after, lo_after, hi_after = right[0]
    if not (isclose(x_before, low) and isclose(x_after, high)):
        return
    lower = min(lo_before, lo_after)
    upper = max(hi_before, hi_after)
    out["transitions"].append({
        "name": label, "points": [(low, lower, upper), (high, lower, upper)],
        "reference": f"{GUIDE}#page=33",
        "conditions": "Skravuren forbinder nabotrinnene innenfor terskeltoleransen. "
                      "Utløsertid og tidsmargin kan ikke avleses i overgangen.",
    })


def setting_characteristic(data, system=None):
    """Return only covered operating sections. Pickup tolerance gaps are intentional."""
    if xt4.supported(data):
        return xt4.characteristic(data, system)
    if nsx.supported(data):
        return nsx.characteristic(data, system)
    if not _supported(data):
        return None
    common = "50/60 Hz AC, kaldt vern, sammenhengende overstrøm, standard innstillingsplugg C33542."
    reference = f"Schneider Electric DOCA0217EN-00, s. 16–21, 33 og 35. {GUIDE}"
    out = {"bands": [], "thresholds": [], "transitions": [], "reference": reference, "conditions": common,
           "status": "missing", "warnings": []}
    if system not in (None, "", "AC", "AC1", "AC3") or (
            data.get("frequency") not in (None, "") and _number(data.get("frequency")) not in (50, 60)):
        out["warnings"].append("Denne MicroLogic-karakteristikken gjelder 50/60 Hz AC.")
        return out
    options = setting_options(data, system)
    settings = {k: data.get(k) if data.get(k) in ("on", "off") else _number(data.get(k))
                for k in SETTING_KEYS}
    # A known current threshold still exists while other dials are unset.
    for key, name, low, high, ref in (
            ("isd_a", "Isd", .9, 1.1, f"{GUIDE}#page=19"),
            ("ii_a", "Ii", .9, 1.1, f"{GUIDE}#page=21"),
            ("ir_a", "Ir", 1.05, 1.20, PICKUP_REFERENCE)):
        value = settings[key]
        if value in options[key] and value != "off":
            out["thresholds"].append({"name": name, "lo_a": low * value,
                                      "hi_a": high * value, "reference": ref})
    missing = [k for k in SETTING_KEYS if settings[k] not in options[k]]
    if missing:
        names = dict(zip(SETTING_KEYS, ("Ir", "tr", "Isd", "I²t", "tsd", "Ii")))
        out["warnings"].append("Mangler dokumentert innstilling for " + ", ".join(names[k] for k in missing) + ".")
        return out
    ir, tr, isd, i2t, tsd, ii = (settings[k] for k in SETTING_KEYS)
    # Limit operation to the proven non-reflex region. Product Icw is 19.2 kA
    # for one second on each included 3P N frame. Figure p.33 ends at 30 ×In.
    upper = min(19200, 30 * _number(data.get("rating")))
    instant_start = .9 * ii if ii != "off" else float("inf")
    def band(name, points, kind, page, **extra):
        out["bands"].append({"name": name, "kind": kind, "points": points,
                             "reference": f"{GUIDE}#page={page}", "conditions": common, **extra})
    stop = min(.9 * isd, instant_start)
    sketch = _pickup_sketch(ir, tr, stop)
    out["transitions"].append({
        "name": "L · terskelområde ved Ir", "points": sketch,
        "reference": f"{GUIDE}#page=33",
        "conditions": "Kurveform nær Ir, skalert til valgt tr fra figuren og tabellen ved 1,5 × Ir. "
                      "10 000 s er figurens tegnegrense. Skravuren gir ingen beregnet utløsertid.",
    })
    points, anchors = _thermal_points(ir, tr, stop)
    if points:
        band("L · kald utløsertid", points, "trip", 17, interpolated=True, anchor_currents_a=anchors)
    short_start = nextafter(1.1 * isd, float("inf"))
    short_end = min(nextafter(instant_start, 0), upper)
    short_sketch = []
    lo, hi = SHORT_TIMES[tsd]
    if i2t == "on":
        knee = 10 * ir
        inverse_end = min(knee, short_end)
        if short_start < inverse_end:
            # Figure p.33 shows the I²t slope. The reset and break tolerances
            # on p.19 are tabulated at 10 Ir; neither defines an absolute
            # numerical tolerance at smaller currents.
            short_sketch = [(a, lo * (knee / a) ** 2, hi * (knee / a) ** 2)
                            for a in (short_start, inverse_end)]
            out["transitions"].append({
                "name": "S · invers I²t-del", "points": short_sketch,
                "reference": f"{GUIDE}#page=18",
                "conditions": "Skjematisk I²t-form under 10 × Ir, skalert fra tidsgrensene ved kneet. "
                              "Produsenten oppgir ingen tidsgrenser her i tabellen.",
            })
            out["warnings"].append("S med I²t på har en skjematisk invers del under 10 × Ir. "
                                   "Skravuren gir ingen tidsmargin.")
        short_start = max(short_start, knee)
    short_points = []
    if short_end > short_start:
        short_points = [(short_start, lo, hi), (short_end, lo, hi)]
        band("S · korttidsforsinket", short_points,
             "trip_to_clearing", 19, absolute_lower_bound=True)
    _stage_transition(out, "L → S · terskelområde", isd, points or sketch, short_sketch or short_points)
    if ii != "off":
        instant_begin = nextafter(1.1 * ii, float("inf"))
        if instant_begin < upper:
            inst_points = [(instant_begin, .020, .080), (upper, .020, .080)]
            band("I · momentant", inst_points,
                 "trip_to_clearing", 21, absolute_lower_bound=True)
            if short_points or short_sketch:
                _stage_transition(out, "S → I · terskelområde", ii, short_points or short_sketch, inst_points)
            elif 1.1 * ii <= .9 * isd:
                _stage_transition(out, "L → I · terskelområde", ii, points or sketch, inst_points)
    out["warnings"].append("L er kald utløsertid. S/I viser maksimal resetterbar tid og maksimal brytetid. "
                           "Mellom terskelgrensene er aktivt trinn uavklart.")
    out["status"] = "available"
    return out
