"""IEEE 1584-2018 three-phase AC regression model, one fault and duration per call.

Inputs are line-to-line rms volts, symmetrical bolted rms kA, millimetres and
total seconds until interruption. The project layer establishes the frequency,
supply topology and the clearing time at each actual arcing current.
Numerical fits and the reference implementation's MIT notice are in
arc_flash_coefficients.py. Benchmark cases are in tests/test_arc_flash_calc.py.
"""
from math import isfinite, log10, sqrt

from arc_flash_coefficients import BOX_FITS, FITS, VARIATION


def _positive(value, title):
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError):
        result = 0
    if isinstance(value, bool) or not isfinite(result) or result <= 0:
        raise ValueError(f"{title} må være et positivt, endelig tall.")
    return result


def _poly(coefficients, x):
    result = 0.0
    for coefficient in coefficients:
        result = result * x + coefficient
    return result


def _interpolate(kv, values):
    """IEEE equations 16–24, applied separately to current, energy and boundary."""
    if len(values) == 1:
        return values[0]
    at_600, at_2700, at_14300 = values
    upper = at_2700 + (at_14300 - at_2700) * (kv - 2.7) / 11.6
    if kv >= 2.7:
        return upper
    weight = (kv - 0.6) / 2.1
    lower = at_600 + (at_2700 - at_600) * weight
    return (1 - weight) * lower + weight * upper


def _current_basis(voltage_v, bolted_ka, gap_mm, electrode):
    kv = _positive(voltage_v, "Nettspenning") / 1000
    bolted = _positive(bolted_ka, "Trefaset kortslutningsstrøm")
    gap = _positive(gap_mm, "Elektrodeavstand")
    if not isinstance(electrode, str) or electrode not in FITS:
        raise ValueError("Velg VCB, VCBB, HCB, VOA eller HOA som elektrodekonfigurasjon.")
    if not 0.208 <= kv <= 15:
        raise ValueError("IEEE 1584-2018 gjelder nominell spenning 208–15 000 V.")
    low_voltage = kv <= 0.6
    min_ka, max_ka = (0.5, 106) if low_voltage else (0.2, 65)
    if not min_ka <= bolted <= max_ka:
        raise ValueError(f"Trefaset kortslutningsstrøm må være {min_ka:g}–{max_ka:g} kA ved denne spenningen.")
    min_gap, max_gap = (6.35, 76.2) if low_voltage else (19.05, 254)
    if not min_gap <= gap <= max_gap:
        raise ValueError(f"Elektrodeavstanden må være {min_gap:g}–{max_gap:g} mm ved denne spenningen.")

    fits = FITS[electrode][:1] if low_voltage else FITS[electrode]
    reference_currents = []
    for (offset, i_slope, g_slope), polynomial, _ in fits:
        log_base = offset + i_slope * log10(bolted) + g_slope * log10(gap)
        reference_currents.append(10 ** log_base * _poly(polynomial, bolted))

    if low_voltage:
        # Equation 25, using the reference current at 600 V.
        i600 = reference_currents[0]
        nominal = 1 / sqrt((0.6 / kv) ** 2 *
                            (1 / i600 ** 2 - (1 - (kv / 0.6) ** 2) / bolted ** 2))
    else:
        nominal = _interpolate(kv, reference_currents)
    reduction = 1 - 0.5 * _poly(VARIATION[electrode], kv)
    return kv, bolted, gap, fits, reference_currents, nominal, reduction


def arcing_currents(*, voltage_v, bolted_ka, gap_mm, electrode):
    """Return (nominal rms kA, reduced rms kA) for separate time lookups."""
    *_, nominal, reduction = _current_basis(voltage_v, bolted_ka, gap_mm, electrode)
    return nominal, nominal * reduction


def _enclosure_factor(electrode, kv, gap, height_mm, width_mm, depth_mm):
    if electrode in ("VOA", "HOA"):
        return 1.0
    height = _positive(height_mm, "Kapslingshøyde")
    width = _positive(width_mm, "Kapslingsbredde")
    depth = _positive(depth_mm, "Kapslingsdybde")
    if width < 4 * gap:
        raise ValueError("Kapslingsbredden må være minst fire ganger elektrodeavstanden.")
    shallow = kv < 0.6 and max(height, width) < 508 and depth <= 203.2
    a, b = {"VCB": (4, 20), "VCBB": (10, 24), "HCB": (10, 22)}[electrode]

    def equivalent_inches(dimension, is_height):
        # Table 6. The published rounded factor 0.03937 is intentional.
        if dimension < 508 and not shallow:
            return 20.0
        if dimension <= 660.4:
            return dimension * 0.03937
        if is_height and electrode == "VCB":
            return dimension * 0.03937 if dimension <= 1244.6 else 49.0
        return (660.4 + (min(dimension, 1244.6) - 660.4) * (kv + a) / b) / 25.4

    size = (equivalent_inches(height, True) + equivalent_inches(width, False)) / 2
    typical, shallow_fit = BOX_FITS[electrode]
    correction = _poly(shallow_fit if shallow else typical, size)
    if correction <= 0:
        raise ValueError("Oppgitte kapslingsmål gir ingen gyldig geometrifaktor.")
    return 1 / correction if shallow else correction


def arc_result(*, voltage_v, bolted_ka, gap_mm, electrode, distance_mm, duration_s,
               reduced=False, height_mm=None, width_mm=None, depth_mm=None):
    """Calculate one energy (cal/cm²) and 1.2 cal/cm² boundary (mm) at its own clearing time."""
    distance = _positive(distance_mm, "Arbeidsavstand")
    if distance < 305:
        raise ValueError("IEEE 1584-2018 krever minst 305 mm arbeidsavstand.")
    seconds = _positive(duration_s, "Total utkoblingstid")
    kv, bolted, gap, fits, references, nominal, reduction = _current_basis(voltage_v, bolted_ka, gap_mm, electrode)
    correction = _enclosure_factor(electrode, kv, gap, height_mm, width_mm, depth_mm)
    arcing = nominal * reduction if reduced else nominal
    energies = []
    boundaries = []
    for (_, polynomial, energy_fit), reference in zip(fits, references):
        if kv <= 0.6:
            # Equation 6 always uses the full 600 V reference in the quotient.
            quotient_current, log_current = reference, arcing
        else:
            log_current = reference * reduction if reduced else reference
            quotient_current = log_current
        offset, gap_slope, i_scale, bolted_slope, distance_slope, arc_slope = energy_fit
        quotient = i_scale * quotient_current / (bolted * _poly(polynomial, bolted))
        # IEEE equations 3–6 in cal/cm². 1000 ms/s × 12.552 / (50 × 4.184 J/cal) = 60.
        log_factor = (log10(60) + log10(seconds) - log10(correction) + offset
                      + gap_slope * log10(gap) + quotient + bolted_slope * log10(bolted)
                      + arc_slope * log10(log_current))
        try:
            energies.append(10 ** (log_factor + distance_slope * log10(distance)))
            boundaries.append(10 ** ((log10(1.2) - log_factor) / distance_slope))
        except OverflowError as exc:
            raise ValueError("Lysbueresultatet er utenfor beregnbart tallområde.") from exc

    return dict(arcing_ka=arcing,
                energy_cal_cm2=_positive(_interpolate(kv, energies), "Beregnet hendelsesenergi"),
                boundary_mm=_positive(_interpolate(kv, boundaries), "Beregnet lysbuegrense"))
