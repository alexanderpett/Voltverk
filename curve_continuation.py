"""Drawing geometry for log–log plots. Never a source of protection times.

Curves, their physical bounds and their gaps stay untouched. A GuideLine has
no time lookup and no band semantics. Draw it dashed, without an area fill.
All coordinates, including residual-current ones, are amperes and seconds.
"""
from dataclasses import dataclass
from math import exp, isclose, isfinite, log

from mcb_characteristic import MCBTest


@dataclass(frozen=True)
class GuideLine:
    kind: str
    label: str
    points: tuple[tuple[float, float], ...]


def _positive(value):
    return type(value) in (int, float) and 0 < value < 1e300 and isfinite(value)


def _same(a, b):
    return isclose(a[0], b[0], rel_tol=1e-12) and isclose(a[1], b[1], rel_tol=1e-12)


def _clip(a, b, min_s, max_s, max_a):
    """Clip a screen segment at the axes. Intersections live only in this drawing."""
    lo, hi = 0., 1.
    for start, end, limit, lower in ((a[1], b[1], min_s, True), (a[1], b[1], max_s, False),
                                      (a[0], b[0], max_a, False)):
        if limit is None:
            continue
        outside_a = start < limit if lower else start > limit
        outside_b = end < limit if lower else end > limit
        if outside_a and outside_b:
            return None
        if outside_a != outside_b:
            span = log(end) - log(start)
            if not span:
                return None
            t = (log(limit) - log(start)) / span
            if outside_a:
                lo = max(lo, t)
            else:
                hi = min(hi, t)
    if lo >= hi:
        return None

    def point(t):
        if t == 0:
            return a
        if t == 1:
            return b
        x, y = (exp(log(u) * (1 - t) + log(v) * t) for u, v in zip(a, b))
        return (min(x, max_a) if max_a else x, min(max_s, max(min_s, y)))

    return point(lo), point(hi)


def _drawing(lines, min_s, max_s, max_a):
    if not (_positive(min_s) and _positive(max_s) and min_s < max_s
            and (max_a is None or _positive(max_a))):
        return ()
    result = []
    for line in lines:
        if not all(_positive(a) and _positive(t) for a, t in line.points):
            continue
        run = []
        for a, b in zip(line.points, line.points[1:]):
            pair = _clip(a, b, min_s, max_s, max_a)
            if not pair or _same(*pair):
                continue
            if run and not _same(run[-1], pair[0]):
                result.append(GuideLine(line.kind, line.label, tuple(run)))
                run = []
            if not run:
                run.append(pair[0])
            run.append(pair[1])
        if run:
            result.append(GuideLine(line.kind, line.label, tuple(run)))
    return tuple(dict.fromkeys(result))


def _residual_rows(data):
    """Validate as one set. An edited IΔn must not reuse another setting's tests."""
    nominal = data.get("residual_ma")
    tests = data.get("residual_tests")
    if (data.get("operating_system") not in ("AC", "AC1", "AC3")
            or data.get("_curve_warning") or data.get("curve_invalidated_by")
            or not all(isinstance(data.get(k), str) and data[k].strip()
                       for k in ("residual_ref", "residual_conditions"))
            or any(data.get(k) not in (None, "", 50, 60) for k in ("frequency", "frequency_hz"))
            or not _positive(nominal) or not isinstance(tests, (list, tuple))):
        return ()
    rows = {}
    for test in tests:
        if not isinstance(test, dict):
            return ()
        ma, outcome = test.get("current_ma"), test.get("outcome")
        lo, hi = test.get("lower_s"), test.get("upper_s")
        if (not _positive(ma) or not _positive(ma / 1000) or ma in rows
                or outcome not in ("no_trip", "trip")
                or lo is not None and (isinstance(lo, bool) or lo != 0 and not _positive(lo))
                or outcome == "trip" and (ma < nominal or not _positive(hi) or lo and lo > hi)
                or outcome == "no_trip" and (hi is not None or ma >= nominal)):
            return ()
        rows[ma] = (ma, outcome, lo or None, hi)
    return tuple(rows[k] for k in sorted(rows)) if nominal in rows else ()


def residual_points(data):
    """Test markers for a dedicated residual-current chart, never phase currents."""
    points = []
    for ma, outcome, lo, hi in _residual_rows(data):
        if lo is None and hi is None:
            continue
        factor = ma / data["residual_ma"]
        label = {1: "IΔn", 2: "2 IΔn", 5: "5 IΔn"}.get(factor, f"Δ{len(points) + 1}")
        trip = outcome == "trip"
        points.append(MCBTest(label, ma / 1000, lo, hi, "Skal løse ut" if trip else "Skal holde",
                              data["residual_conditions"], data["residual_ref"],
                              lower_inclusive=trip and lo is not None, upper_inclusive=trip))
    return tuple(points)


def residual_lines(data, *, min_s=0.001, max_s=10000, max_a=None):
    """Join like test limits only. A no-trip current alone has no time coordinate."""
    lines = []
    lower, upper = [], []
    for ma, outcome, lo, hi in _residual_rows(data):
        current = ma / 1000
        if outcome == "no_trip":
            lines.append(GuideLine("threshold", "Holdestrøm IΔ · ingen utløsetid",
                                   ((current, max_s), (current, lo or min_s))))
            continue
        if lo is not None:
            lower.append((current, lo))
        else:
            if len(lower) > 1:
                lines.append(GuideLine("residual", "Nedre IΔ-prøver", tuple(lower)))
            lower = []
        upper.append((current, hi))
    if len(lower) > 1:
        lines.append(GuideLine("residual", "Nedre IΔ-prøver", tuple(lower)))
    if len(upper) > 1:
        lines.append(GuideLine("residual", "Øvre IΔ-prøver", tuple(upper)))
    return _drawing(lines, min_s, max_s, max_a)


def continuation_lines(curve, data=None, *, min_s=0.001, max_s=10000, max_a=None):
    """Display-only continuations of the already filtered curve in the current view."""
    data = data or {}
    if (data.get("_curve_warning") or data.get("curve_invalidated_by")
            or data.get("dc_trip_points") or curve.system == "RCD"
            or curve.system == "DC" and curve.mcb_tests):
        return ()
    return _drawing(_guides(curve, data, min_s, max_s, max_a), min_s, max_s, max_a)


def _tail(before, end, min_s):
    """Continue the final *drawn* log slope down to the bottom of the paper."""
    x0, t0 = before
    x1, t1 = end
    if t0 > t1 > min_s > 0 and x1 > x0 > 0 and log(t0) > log(t1):
        log_x = log(x1) + (log(x1) - log(x0)) * (log(t1) - log(min_s)) / (log(t0) - log(t1))
        if log_x < log(1e300):
            return GuideLine("extension", "Forlenget retning etter siste punkt",
                             (end, (exp(log_x), min_s)))


def _iec(tests, min_s, max_s):
    if all(k in tests for k in ("Inf", "If", "G1", "G2", "G3", "G4")):
        for keys, attr in ((("Inf", "G1", "G3"), "lower_s"), (("If", "G2", "G4"), "upper_s")):
            points = tuple((tests[k].current_a, getattr(tests[k], attr)) for k in keys)
            yield GuideLine("iec", "gG · " + "–".join(keys), points)
            yield GuideLine("extension", "gG · over konvensjonell prøvetid",
                            ((points[0][0], max_s), points[0]))
            tail = _tail(*points[-2:], min_s)
            if tail:
                yield tail
    elif all(k in tests for k in ("I1", "I3", "I4")):
        # Start both outlines at the cold observation. The warm I2 test is
        # deliberately left as its own marker, even on the illustrative layer.
        first = (tests["I1"].current_a, tests["I1"].lower_s)
        yield GuideLine("extension", "I1 · over prøvetiden", ((first[0], max_s), first))
        for attr, end in (("lower_s", "I4"), ("upper_s", "I5")):
            middle = tests["I3"].current_a, getattr(tests["I3"], attr)
            points = (first, middle)
            if end in tests:
                last = tests[end].current_a, getattr(tests[end], attr)
                points += (last,)
                yield GuideLine("threshold", "Magnetisk prøve · " + end, (last, (last[0], min_s)))
            yield GuideLine("iec", "Kaldprøver · I1–I3" + ("–" + end if end in tests else ""), points)


def _guides(curve, data, min_s, max_s, max_a):
    tests = {p.label: p for p in curve.mcb_tests}
    # Keep already drawn graphics intact, including the independent transition
    # sketches. Do not draw a second curve over a supported manufacturer's plot.
    parts = [p.points for p in (*curve.bands, *curve.transitions) if p.points]
    for bound in curve.limits:
        if bound.low_a == bound.high_a:
            yield GuideLine("limit", "Tidsgrense ved én strøm",
                            ((bound.low_a, bound.max_s), (bound.low_a, min_s)))
        elif parts:
            parts.append(((bound.low_a, bound.max_s, bound.max_s),
                          (bound.high_a, bound.max_s, bound.max_s)))
        else:
            for x in (bound.low_a, bound.high_a):
                yield GuideLine("limit", "Gyldighetsområde for tidsgrense",
                                ((x, bound.max_s), (x, min_s)))
    if not parts:
        if tests:
            yield from _iec(tests, min_s, max_s)
        else:
            # No trip time may be inferred from a current-only declaration.
            for pickup in curve.thresholds:
                for x in (pickup.lo_a, pickup.hi_a):
                    yield GuideLine("threshold", pickup.name + " · tid ukjent", ((x, max_s), (x, min_s)))
        return

    parts.sort(key=lambda part: part[0][0])
    start = parts[0][0]
    last = parts[0]
    for part in parts[1:]:
        a, b = last[-1], part[0]
        if a[0] < b[0] and not isclose(a[0], b[0], rel_tol=1e-10):
            for side in (1, 2):
                yield GuideLine("bridge", "Mellom dokumenterte områder", ((a[0], a[side]), (b[0], b[side])))
        if part[-1][0] > a[0]:
            last = part

    # Anchor the upper-left end at an available cold test or Ir pickup.
    # With neither, the first published current is simply projected upwards.
    ir = next((t for t in curve.thresholds if t.name == "Ir" and t.hi_a < start[0]), None)
    cold = tests.get("I1")
    for side in (1, 2):
        x, t = start[0], start[side]
        if cold and cold.current_a < x and cold.lower_s >= t:
            path = ((cold.current_a, max_s), (cold.current_a, cold.lower_s), (x, t))
        elif ir:
            path = ((ir.lo_a if side == 1 else ir.hi_a, max_s), (x, t))
        elif side == 2:
            path = ((x, max_s), (x, t))
        else:
            continue
        yield GuideLine("extension", "Over første kurvepunkt", path)

    # Magnetic pickup determines a current, never a duration. When the
    # manufacturer supplies a full magnetic trace, it already covers this step.
    x, lo, hi = last[-1]
    later = sorted((t for t in curve.thresholds if t.lo_a >= x and t.name != "Ir"), key=lambda t: t.lo_a)
    magnetic = data.get("magnetic_setting_a")
    if later:
        bounds = later[0].lo_a, later[0].hi_a
    elif not curve.thresholds and data.get("curve_ref") and _positive(magnetic) and magnetic >= x:
        bounds = magnetic, magnetic
    else:
        bounds = None
    if bounds:
        # Where available, use the cold test level for the visual bend
        # inside the IEC pickup zone. Never replace product pickup currents
        # with the often wider IEC reference. Otherwise continue the final
        # screen tangent only as far as the known pickup.
        low_test, high_test = tests.get("I4"), tests.get("I5")
        within = (low_test and high_test and low_test.current_a <= bounds[0]
                  and bounds[1] <= high_test.current_a)
        bends = [lo, hi]
        if within:
            bends = [min(lo, low_test.lower_s), min(hi, high_test.upper_s)]
        elif len(last) > 1 and x > last[-2][0] and not isclose(x, last[-2][0]):
            for side, pickup in enumerate(bounds):
                prior = last[-2][side + 1]
                t = bends[side]
                if prior > t > min_s:
                    ratio = (log(pickup) - log(x)) / (log(x) - log(last[-2][0]))
                    bends[side] = exp(max(log(min_s), log(t) + ratio * (log(t) - log(prior))))
            bends[1] = max(bends)
        for pickup, t, y in zip(bounds, (lo, hi), bends):
            yield GuideLine("threshold", "Videreføring til oppgitt terskel",
                            ((x, t), (pickup, y), (pickup, min_s)))
    elif len(last) > 1 and (max_a is None or max_a > x):
        # Only extend a horizontal final branch horizontally. A falling
        # thermal branch cannot acquire a constant clearing time by accident.
        for side in (1, 2):
            t = last[-1][side]
            if isclose(last[-2][side], t):
                if max_a:
                    yield GuideLine("extension", "Utenfor vist strømområde", ((x, t), (max_a, t)))
            elif not curve.transitions and not curve.thresholds and not curve.limits:
                tail = _tail((last[-2][0], last[-2][side]), (x, t), min_s)
                if tail:
                    yield tail
