"""Display geometry for electronic protection. No calculated fault or trip limits.

Use the validated points from the actual stored curve, not a replacement
catalogue article. Only a recognised manufacturer characteristic may be
read at intermediate currents. Generic joins remain illustrative.
"""
from dataclasses import dataclass
from functools import lru_cache
from math import isfinite

from vern_electronic import electronic_profiles, display_points


@dataclass(frozen=True)
class Segment:
    points: tuple
    kind: str  # step, range, guide


@dataclass(frozen=True)
class Step:
    current: float
    time: float
    low: float | None
    high: float
    label: str
    above: bool
    limit: bool
    typical: bool


@lru_cache(maxsize=1)
def _published():
    return {(d["order_code"], d["rating"]): d
            for row in electronic_profiles() for d in (row["data"],)}


def _published_match(data):
    rating, code = data.get("rating"), data.get("order_code")
    if type(rating) not in (int, float) or not isinstance(code, str):
        return False
    known = _published().get((code, rating))
    return bool(known and all(data.get(k) == known.get(k) for k in
                ("manufacturer", "model", "curve_setting_a", "dc_trip_points", "curve_ref", "dc_limit_factor", "dc_voltage_range_v")))


def steps(curve, data):
    if (curve.system != "DC" or not curve.mcb_tests or not data.get("dc_trip_points")
            or not _published_match(data) or curve.mcb_tests != display_points(data, "DC")):
        return ()
    result = []
    for point in curve.mcb_tests:
        lo, hi = point.lower_s, point.upper_s
        # CBM E4/E8: use the explicitly specified typical values inside the
        # manufacturer's time bands. The CBMC has only an upper short-time bound.
        cbm = data["order_code"] in ("2905743", "2905744")
        typical = cbm or data["manufacturer"] == "ABB"
        t = (30 if point.label == "OL" else .020) if cbm else hi
        result.append(Step(point.current_a, t, lo, hi, point.label,
                           point.above_threshold, point.label == "LIM", typical))
    return tuple(result)


def geometry(curve, data, *, max_s, max_a):
    """Polylines in A and s. The active-limiting zone is a vertical time range."""
    if curve.system != "DC" or not data.get("dc_trip_points") or not curve.mcb_tests or curve.mcb_tests != display_points(data, "DC"):
        return ()
    rows = steps(curve, data)
    if not rows:
        # Unknown electronics: visually join matching upper/lower samples,
        # without manufacturing an intervening release step.
        result = []
        for attr in ("upper_s", "lower_s"):
            points = tuple(sorted((p.current_a, getattr(p, attr))
                                  for p in curve.mcb_tests if getattr(p, attr)))
            line = Segment(points, "guide")
            if len(points) > 1 and line not in result:
                result.append(line)
        return tuple(result)
    start = rows[0]
    lines = [Segment(((start.current, max_s), (start.current, start.time)), "step")]
    for i, here in enumerate(rows):
        a = here.current
        if here.limit:
            if rows[i-1].time != here.high:
                lines.append(Segment(((a, rows[i-1].time), (a, here.high)), "guide"))
            lines.append(Segment(((a, here.high), (a, here.low)), "range"))
            continue
        if i:
            lines.append(Segment(((a, rows[i-1].time), (a, here.time)), "step"))
        b = rows[i+1].current if i + 1 < len(rows) else max_a
        if b <= a:
            continue
        # CBM output current is limited. Its extension to the prospective
        # current axis is useful for comparison, but is not a measured time.
        limit = data.get("dc_limit_factor")
        stop = min(b, round(data["rating"] * limit, 9)) if limit else b
        if stop > a and here.low and here.low != here.high:
            lines.append(Segment(((a, here.low), (stop, here.low), (stop, here.high), (a, here.high)), "range"))
        if stop > a:
            lines.append(Segment(((a, here.time), (stop, here.time)), "step"))
        if b > stop:
            lines.append(Segment(((stop, here.time), (b, here.time)), "guide"))
    return tuple(lines)


def read_step(curve, data, amps):
    """Return an applicable display step only. Never give an inferred trip time."""
    if type(amps) not in (float, int) or not isfinite(amps) or amps <= 0:
        return None
    rows = steps(curve, data)
    if not rows:
        return None
    limit = data.get("dc_limit_factor")
    if limit and amps > round(data["rating"] * limit, 9):
        return None
    return next((p for p in reversed(rows) if amps > p.current or
                 (not p.above and amps == p.current)), None)


def reading(curve, data, amps, fmt):
    if type(amps) not in (float, int) or not isfinite(amps) or amps <= 0:
        return ""
    point = read_step(curve, data, amps)
    if point is None:
        if (amps and steps(curve, data) and data.get("dc_limit_factor")
                and amps > round(data["rating"] * data["dc_limit_factor"], 9)):
            return "Over typisk strømbegrensning · ingen bekreftet tid"
        return ""
    if point.limit:
        return f"Strømbegrensning · typisk {fmt(point.low)}–{fmt(point.high)} s"
    if point.low is None:
        return f"{point.label} · elektronisk utkobling ≤ {fmt(point.high)} s"
    bounds = f" ({fmt(point.low)}–{fmt(point.high)} s)" if point.low != point.high else ""
    kind = "typisk " if point.typical else ""
    return f"{point.label} · {kind}{fmt(point.time)} s{bounds}"
