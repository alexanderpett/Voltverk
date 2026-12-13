"""Read-only quantities for the selected cable in the current operating scenario."""
from math import isfinite

from cable_catalog import conductor_limit
from engine import number
from engineering import evaluate


METRIC_HINTS = {
    "ib_a": "Dimensjonerende laststrøm på valgt strekning. Ved fasefordelt last vises høyeste fasestrøm.",
    "iz_a": "Korrigert strømføringsevne fra kabelkontrollen i valgt driftsbilde.",
    "conductor_limit_c": "Høyeste tillatte ledertemperatur ved kontinuerlig drift, fra produktdata for valgt kabel. "
                         "Temperaturen lederen faktisk oppnår, avhenger av last, omgivelse og forlegning.",
    "total_drop_pct": "Samlet spenningsfall fra matingen til denne kabelenden i beregnet spenningsnivå.",
    "upstream_drop_pct": "Samlet spenningsfall fram til kabelstart, for samme lederpar som ved kabelenden.",
    "segment_drop_pct": "Spenningsfall på den valgte kabelen, for dimensjonerende lederpar.",
    "max_drop_length_m": "Lengde ved strengeste dokumenterte spenningsfallsgrense for kabelenden, "
                         "med uendret last og øvrig matevei. Kortslutningsvernets rekkevidde kontrolleres separat.",
    "nominal_v": "Nominell spenning brukt i spenningsfallsberegningen for dimensjonerende lederpar.",
    "loss_kw": "Ledertap beregnet fra belastningsstrøm og lederresistans i modellen. Ved DC kreves bekreftet returleder.",
    "voltages": "Spenning ved kabelenden fra beregnet langsgående spenningsfall. Hver rad gjelder angitt lederpar.",
}


def _maximum_length(length, limit, paths):
    """Intersection of each conductor pair's linear drop constraint for L >= 0."""
    if length is None or limit is None or not paths:
        return None
    lower, upper = 0.0, float("inf")
    for segment_pct, total_pct in paths:
        available = limit - (total_pct - segment_pct)
        if segment_pct > 0:
            upper = min(upper, available / segment_pct * length)
        elif segment_pct < 0:
            lower = max(lower, available / segment_pct * length)
        elif available < 0:
            return 0.0
    if upper < lower:
        return 0.0
    return upper if isfinite(upper) else None


def installed_conductor_limit(data):
    product = data.get("cable_product") or data.get("cable_basis")
    if isinstance(product, dict):
        try:
            return conductor_limit(product)
        except (ValueError, TypeError):
            # A legacy/imported product can lack a usable manufacturer rating.
            return None
    return None


def cable_overview(project, edge, results=None):
    """Read the evaluated edge, retaining independent known quantities when criteria are pending."""
    if results is None:
        results = evaluate(project)
    rows = [r for r in results
            if r["scope"] == "edge" and r["id"] == edge["id"] and r.get("status") != "skipped"]
    overload = next((r for r in rows if r["key"] == "protection"), {})
    ampacity = next((r for r in rows if r["key"] == "ampacity"), {})
    drops = [r for r in rows if r["key"] == "drop"]
    drop = drops[0] if drops else {}
    segment = drop.get("segment_drop_pct")
    total = drop.get("total_drop_pct")
    nominal = drop.get("nominal_voltage")
    nominal_by_pair = drop.get("per_phase_nominal_v") or {}
    totals_by_pair = drop.get("per_phase_total_v") or {}
    segments_by_pair = drop.get("per_phase_segment_v") or {}
    voltages = {}
    paths = []
    if nominal_by_pair:
        for pair, volts in nominal_by_pair.items():
            if volts and pair in totals_by_pair:
                voltages[pair] = volts - totals_by_pair[pair]
                if pair in segments_by_pair:
                    paths.append((100 * (segments_by_pair[pair] / volts), 100 * (totals_by_pair[pair] / volts)))
        # A partial set can show individual known voltages but cannot size the whole cable.
        if len(paths) != len(nominal_by_pair):
            paths = []
    elif nominal and total is not None and drop.get("total_drop_v") is not None:
        connection = {"AC3": "L–L (balansert)", "AC1": "Enfase", "DC": "+/−"}.get(drop.get("drop_system"))
        if connection:
            voltage = drop.get("end_voltage_v", nominal - drop["total_drop_v"])
            if voltage is not None:
                voltages[connection] = voltage
        if segment is not None:
            paths.append((segment, total))
    limit = None
    if drops and all(r.get("status") in ("pass", "fail") and r.get("limit") is not None for r in drops):
        limit = min(r["limit"] for r in drops)
    iz = overload.get("iz_a", ampacity.get("limit") or ampacity.get("cable_capacity", {}).get("iz_a"))
    ib = overload.get("ib_a", ampacity.get("current_a", ampacity.get("actual")))
    return {
        "iz_a": iz, "ib_a": ib,
        "conductor_limit_c": installed_conductor_limit(edge["data"]),
        "conductor_temp_c": None,
        "total_drop_pct": total, "upstream_drop_pct": total - segment if total is not None and segment is not None else None,
        "segment_drop_pct": segment,
        "max_drop_length_m": _maximum_length(number(edge["data"], "length"), limit, paths),
        "length_limit_pct": limit, "nominal_v": nominal, "loss_kw": drop.get("cable_loss_kw"),
        "voltages": voltages,
    }
