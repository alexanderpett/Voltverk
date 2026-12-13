"""Point-in-time readout of adjacent overcurrent devices for reports and MCP."""

from dataclasses import asdict
from math import isfinite

from equipment_library import supplied_profiles
from protection_curves import curve_evidence, margin_at, table_assessment
from protection_picker import characteristic_data
from protection_study import study_context
from time_current import resolve_device


SETTINGS = {
    "ir_a": ("Ir", "A"),
    "tr_s": ("tr", "s"),
    "isd_a": ("Isd", "A"),
    "short_delay_s": ("tsd", "s"),
    "short_i2t": ("I²t", ""),
    "ii_a": ("Ii", "A"),
    "magnetic_setting_a": ("Im", "A"),
}


def setting_text(key, value):
    label, unit = SETTINGS[key]
    if value in ("off", "on"):
        return f"{label} {'av' if value == 'off' else 'på'}"
    text = f"{value:g}" if isinstance(value, (float, int)) else str(value)
    return f"{label} {text.replace('.', ',')} {unit}".rstrip()


def read_current(value):
    """None requests evaluation at the downstream device's terminal Ik max."""
    if value is None or value == "":
        return None
    try:
        number = float(str(value).strip().replace(",", "."))
    except ValueError:
        number = 0
    if not isfinite(number) or number <= 0:
        raise ValueError("Oppgi en positiv, endelig avlesningsstrøm i ampere.")
    return number


def pair_readout(project, downstream_id, current_a=None, *, rows=None, profiles=None):
    current_a = read_current(current_a)
    context = study_context(project, ("node", downstream_id), rows)
    chain = context["chain"]
    summary = {
        "scenario": project["settings"].get("scenario") or "Normal",
        "downstream_id": downstream_id,
        "chain_ids": [node["id"] for node in chain],
        "ik_max_a": context.get("ik_max_a"), "ik_max_kind": context.get("ik_max_kind"),
        "system": context.get("system"), "voltage_v": context.get("voltage_v"),
        "current_a": current_a if current_a is not None else context.get("ik_max_a"),
        "notes": list(context["notes"]),
    }
    if len(chain) < 2 or chain[0]["id"] != downstream_id:
        summary["notes"].append("Vernparet krever to påfølgende vern på samme aktive matevei.")
        return summary
    catalogue = supplied_profiles() if profiles is None else profiles
    devices, curves = [], []
    summary["devices"] = []
    for node in chain[:2]:
        snapshot, origin = resolve_device(node, catalogue)
        data = {**node["data"], **snapshot}
        terminal = context["terminal_by_device"].get(node["id"], context)
        evidence = characteristic_data(data, terminal)
        curves.append(curve_evidence(evidence, terminal["system"]))
        devices.append(data)
        summary["devices"].append({
            "id": node["id"], "name": node["data"].get("tag") or node["name"] or node["id"],
            "model": data.get("model"), "origin": origin,
            "settings": {k: data[k] for k in SETTINGS if data.get(k) is not None},
            "references": list(dict.fromkeys(b.reference for b in curves[-1].bands)),
        })
    down, up = devices
    summary["margin"] = asdict(margin_at(curves[1], curves[0], summary["current_a"]))
    summary["table"] = asdict(table_assessment(up, down, context))
    return summary
