"""Conditional two-conductor cable reference, independent of network fault studies."""

from math import isfinite, sqrt

from engine import fmt, number, ref
from mcb_characteristic import test_points


def _cable_resistance(data, hz):
    """Prefer the documented hot AC value. A catalogue R90 is a reference value."""
    if hz not in (50, 60):
        return None
    manual = number(data, "ac_r_hot")
    manual_ref = ref(data, "ac_cable_ref")
    if manual is not None and manual_ref:
        cold = number(data, "ac_r_cold")
        if cold is not None and cold > manual:
            return None
        return manual, manual_ref, "oppgitt varm AC-motstand"
    row = data.get("cable_basis")
    if not isinstance(row, dict) or row.get("usage") in ("instrument", "data"):
        return None
    # Edits to an installed conductor may leave an older product snapshot.
    area = number(data, "area")
    if not area or area != number(row, "area"):
        return None
    r90 = number(row, "r90")
    reference = ref(row, "reference")
    if not r90 or not reference:
        return None
    product = data.get("cable_product")
    if product is not None and (not isinstance(product, dict) or any(
        product.get(k) != row.get(k) for k in ("name", "area", "r90", "reference")
    )):
        return None
    return r90, reference, "tabellens ledermotstand ved 90 °C"


def _return_r(data, r, mode):
    row = data.get("cable_basis") or {}
    if not isinstance(row, dict):
        return None
    cores = number(row, "equal_working_cores", zero=True)
    total = number(row, "cores")
    two_equal = cores is not None and total is not None and 2 <= cores <= total
    if mode == "LL":
        if total == 1 or cores is not None and not two_equal:
            return None
        return r
    if data.get("neutral_same") is True:
        if row.get("neutral_model") == "none" or data.get("neutral_area") not in (None, "") and (
            number(data, "neutral_area") != number(data, "area")
        ):
            return None
        return r
    if (data.get("neutral_overridden") or row.get("neutral_model") in ("none", "separate")
            or data.get("neutral_area") not in (None, "") or data.get("neutral_same") is False):
        # A separate neutral needs impedance at the same conductor temperature.
        return None
    return r if two_equal or row.get("neutral_model") == "same" else None


def cable_reference_estimates(edge, *, line_v, cmin, modes, device_data, frequency_hz, ln_v=None):
    """Show a cable-only screening comparison. Never return a verified Ik or clearing time.

    The caller selects plausible loop types for the cable. For LN on an AC1
    supply it supplies the actual LN voltage; absent that, line_v denotes
    three-phase line-line voltage. All impedances external to this cable and
    the cable reactance are omitted, keeping this distinct from a fault study.
    """
    data = edge.get("data") or {}
    inputs = dict(u=line_v, c=cmin, hz=frequency_hz, ln=ln_v)
    line = number(inputs, "u")
    factor = number(inputs, "c")
    hz = number(inputs, "hz")
    length = number(data, "length")
    cable = _cable_resistance(data, hz)
    if (not cable or not length or not line or not factor or factor > 1
            or data.get("kind") == "wire"):
        return []
    r, citation, temperature = cable
    device_data = device_data or {}
    points = {} if device_data.get("curve_invalidated_by") else {
        p.label: p for p in test_points(device_data, system="AC")
    }
    low = points["I4"].current_a if "I4" in points else None
    high = points["I5"].current_a if "I5" in points else None
    results = []
    for mode in dict.fromkeys(modes):
        if mode not in ("LN", "LL"):
            continue
        volts = line if mode == "LL" else number(inputs, "ln") if ln_v is not None else line / sqrt(3)
        ret = _return_r(data, r, mode)
        if not volts or ret is None:
            continue
        ohms = (r + ret) * length / 1000
        if not ohms or not isfinite(ohms):
            continue
        amps = factor * volts / ohms
        if not amps or not isfinite(amps):
            continue
        relation = "unknown"
        comparison = ""
        if low and high:
            relation = "below" if amps < low else "inside" if amps < high else "above"
            comparison = (f" Referanseverdien ligger under I₄ = {low:g} A og I₅ = {high:g} A."
                          if relation == "below" else f" Magnetisk prøveområde I₄–I₅ = {low:g}–{high:g} A.")
        label = {"LN": "L–N", "LL": "L–L"}[mode]
        note = (f"Hvis {label}, {fmt(volts, 2)} V og cmin = {fmt(factor, 4)}, blir kabelens referansestrøm "
                f"{fmt(amps, 2)} A ved {temperature} ({fmt(r, 5)} Ω/km, {fmt(length, 3)} m hver vei, "
                f"R sløyfe = {fmt(ohms, 6)} Ω). Kilde, øvrige ledninger og reaktans er utelatt."
                f"{comparison} Faktisk Ikmin og brytetid krever dokumentert feilsløyfe.")
        results.append(dict(fault_type=mode, cable_reference_a=amps, reference_v=volts,
                            resistance_ohm=ohms, source_ref=citation, magnetic_low_a=low,
                            magnetic_high_a=high, relation=relation, note=note))
    return results
