"""Find arcing-current time-band crossings between two bolted-fault study points."""
from functools import lru_cache
from math import cos, expm1, log, log10, pi

from arc_flash_calc import _interpolate, arc_result, arcing_currents
from arc_flash_coefficients import FITS
from fault_trip_evidence import _capacity, assess_fault
from manufacturer_clearing import clearing_domains
from protection_characteristics import setting_characteristic


def _polynomial_bounds(coefficients, low, high):
    """Horner interval on positive bolted current. Negative coefficients are common."""
    left = right = 0.0
    for coefficient in coefficients:
        left = min(left * low, left * high) + coefficient
        right = max(right * low, right * high) + coefficient
    return left, right


def _increasing(low, high, geometry):
    """Bound dIarc/dIbf before inversion; the low-voltage fit can have turning points."""
    kv = geometry["voltage_v"] / 1000
    gap = geometry["gap_mm"]
    fits = FITS[geometry["electrode"]]
    # The HV current is a linear combination of the reference fits at fixed voltage.
    # Some interpolation (and extrapolation) weights are negative.
    if kv > 0.6:
        weights = [_interpolate(kv, tuple(float(j == k) for k in range(3))) for j in range(3)]
    else:
        weights = [1.0]

    def proven(left, right):
        derivative_low = 0.0
        for weight, (amps_fit, polynomial, _) in zip(weights, fits):
            offset, exponent, gap_slope = amps_fit
            amplitude = 10 ** (offset + gap_slope * log10(gap))
            m, n = sorted((amplitude * left ** (exponent - 1), amplitude * right ** (exponent - 1)))
            # Iref = A b^p P(b), so Iref' = A b^(p-1) [p P(b) + b P'(b)].
            slope_poly = [c * (exponent + len(polynomial) - 1 - i) for i, c in enumerate(polynomial)]
            q_lo, q_hi = _polynomial_bounds(slope_poly, left, right)
            if kv <= 0.6:
                # With r = Iref / b, the derivative of IEEE equation 25 has the
                # sign of q - (1 - (V/.6)^2) r² P, provided its radicand is positive.
                p_lo, p_hi = _polynomial_bounds(polynomial, left, right)
                factor = (1 - (kv / 0.6) ** 2) * (n * p_hi) ** 2
                return p_lo > 0 and factor < 1 - 1e-12 and q_lo > factor * p_hi + 1e-12
            estimates = (m * q_lo, m * q_hi, n * q_lo, n * q_hi)
            derivative_low += min(weight * val for val in estimates)
        return derivative_low > 1e-12

    intervals = [(low, high)]
    # Tighten naturally conservative polynomial bounds only where needed. An
    # ambiguous interval must stay open; a few sample points cannot prove its sign.
    for _ in range(256):
        if not intervals:
            return True
        left, right = intervals.pop()
        if not proven(left, right):
            middle = (left + right) / 2
            if middle == left or middle == right:
                return False
            intervals.extend(((middle, right), (left, middle)))
    return not intervals


def _bracket(current_at, low, high, target):
    """Closest bracketing bolted kA on either side of a device-domain threshold."""
    while True:
        middle = (low + high) / 2
        if middle == low or middle == high:
            return low, high
        if current_at(middle) <= target:
            low = middle
        else:
            high = middle


def _time(device_data, context, amps):
    evidence = assess_fault(device_data, context, amps, "3P")
    if evidence.time_kind == "total_clearing" and evidence.reference and evidence.upper_s:
        return evidence.stage, evidence.upper_s
    return None


def constant_time_peaks(geometry, exposure, min_ka, max_ka, *, reduced, duration_s):
    """Numerical interior maxima of dose and boundary for one documented duration.

    Search in log bolted-current space, clustering nodes near both endpoints.
    Refine each bracket separately. Energy and boundary use different
    interpolation above 600 V and can peak at different bolted currents.
    """
    if min_ka >= max_ka:
        return []
    cache = {}

    def values(bolted):
        if bolted not in cache:
            row = arc_result(**geometry, **exposure, bolted_ka=bolted, reduced=reduced, duration_s=duration_s)
            cache[bolted] = (row["energy_cal_cm2"], row["boundary_mm"])
        return cache[bolted]

    span = log(max_ka / min_ka)
    interior = (min_ka + min_ka * expm1(span * (1 - cos(pi * i / 64)) / 2) for i in range(1, 64))
    grid = sorted({min_ka, max_ka, *(x for x in interior if min_ka < x < max_ka)})
    readings = [values(x) for x in grid]
    winners = []
    for col in (0, 1):
        best_value = max(readings[0][col], readings[-1][col])
        best_position = None
        brackets = [(i - 1, i + 1, i) for i in range(1, len(grid) - 1)
                    if readings[i - 1][col] < readings[i][col] >= readings[i + 1][col]]
        # A peak arbitrarily close to an endpoint need not appear as a sampled
        # interior maximum. Also refine the edge intervals that climb outwards.
        if readings[0][col] >= readings[1][col]:
            brackets.append((0, 1, 0))
        if readings[-1][col] >= readings[-2][col]:
            brackets.append((len(grid) - 2, len(grid) - 1, len(grid) - 1))
        for first, last, i in brackets:
            left, right = grid[first], grid[last]
            # Ternary search on the local, bracketed peak of this smooth fit.
            for _ in range(52):
                third = (right - left) / 3
                a, b = left + third, right - third
                if a >= b:
                    break
                if values(a)[col] >= values(b)[col]:
                    right = b
                else:
                    left = a
            peak = max((grid[i], (left + right) / 2), key=lambda b: values(b)[col])
            if values(peak)[col] > best_value * (1 + 1e-12):
                best_position, best_value = peak, values(peak)[col]
        if best_position is not None and all(abs(best_position - x) > 1e-7 * best_position for x in winners):
            winners.append(best_position)
    return sorted(winners)


def transition_cases(device_data, context, geometry, min_ka, max_ka, *, exposure=None):
    """Return interior (bolted kA, reduced) points covering clearing stages and gaps.

    Limits and S/I bands come from the same installed product as assess_fault.
    Raises ValueError if an interval cannot be resolved conservatively. Times
    and energies are calculated by the caller for each returned variant.
    """
    if min_ka == max_ka:
        return []
    local = dict(device_data, frequency=context["frequency_hz"], voltage_v=context["voltage_v"])
    model = setting_characteristic(local, context["system"])
    cuts = {a for domain in clearing_domains(local, context)
            for a in (domain.low_a, domain.high_a)}
    if model and model.get("status") == "available":
        for band in model["bands"]:
            if band["kind"] == "trip_to_clearing" and band["points"]:
                cuts.update((band["points"][0][0], band["points"][-1][0]))
        for limit in model.get("limits", ()):
            cuts.update((limit["low_a"], limit["high_a"]))
        duty = _capacity(local, context["voltage_v"], context["system"], context["frequency_hz"], False, "3P")
        if cuts and duty:
            cuts.add(duty)
    if not cuts:
        return []

    geo = dict(geometry)
    lows = arcing_currents(bolted_ka=min_ka, **geo)
    highs = arcing_currents(bolted_ka=max_ka, **geo)
    if min_ka > max_ka or not _increasing(min_ka, max_ka, geo):
        raise ValueError("Lysbuestrømmen kan ikke avgrenses entydig mellom Ik3p min og maks. Undersøk verntrinnene separat.")

    result = []
    for variant, (start, end) in enumerate(zip(lows, highs)):
        start, end = start * 1000, end * 1000
        boundaries = sorted({start, end, *(c for c in cuts if start < c < end)})

        def amps(bolted):
            return arcing_currents(**geo, bolted_ka=bolted)[variant] * 1000

        @lru_cache(maxsize=None)
        def bracket(target):
            if target == start:
                return min_ka, min_ka
            if target == end:
                return max_ka, max_ka
            return _bracket(amps, min_ka, max_ka, target)

        def same_stage(bolted, stage, lower, upper):
            current = amps(bolted)
            return lower <= current <= upper and _time(device_data, context, current) == stage

        stages = [_time(device_data, context, (a + b) / 2) for a, b in zip(boundaries, boundaries[1:])]
        probes = set()
        for i, stage in enumerate(stages):
            lower, upper = boundaries[i:i + 2]
            if stage:
                # Bracket each limiting current, then check the actual current and
                # time lookup on the resulting representable bolted-fault point.
                lo = next((b for b in bracket(lower) if same_stage(b, stage, lower, upper)), None)
                hi = next((b for b in reversed(bracket(upper)) if same_stage(b, stage, lower, upper)), None)
                if lo is None or hi is None or lo > hi:
                    raise ValueError("Et dokumentert verntrinn kan ikke avgrenses numerisk innenfor Ik3p-intervallet.")
                probes.update((lo, hi))
                if exposure is not None:
                    probes.update(constant_time_peaks(geo, exposure, lo, hi, reduced=bool(variant), duration_s=stage[1]))
            elif len(boundaries) > 2 or all(_time(device_data, context, a) for a in (start, end)):
                # Even if only the two endpoints are documented, an unresolved
                # open interval between them must appear in the study.
                mid = (lower + upper) / 2
                points = [b for b in bracket(mid) if same_stage(b, None, lower, upper)]
                if not points:
                    raise ValueError("Mellomsonen i vernkurven krever en særskilt kontroll av total brytetid.")
                probes.add(min(points, key=lambda b: abs(amps(b) - mid)))

        for i, cut in enumerate(boundaries[1:-1], start=1):
            # A single exact threshold may have different evidence than both
            # neighbouring open regions. Keep it, or withhold an interval claim.
            if _time(device_data, context, cut) not in (stages[i - 1], stages[i]):
                exact = next((b for b in bracket(cut) if amps(b) == cut), None)
                if exact is None:
                    raise ValueError("Brytetiden i selve terskelpunktet må avklares separat.")
                probes.add(exact)
        result.extend((b, bool(variant)) for b in sorted(probes) if min_ka < b < max_ka)
    return result
