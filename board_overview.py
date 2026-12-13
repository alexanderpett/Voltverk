"""Read-only operating quantities at a selected distribution board."""
from math import isfinite

from localization import tr

from cable_overview import cable_overview
from engineering import active_edges


def reading(value, unit=""):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value):
        return format(value, ".6g").replace(".", ",") + (" " + unit if unit else "")
    return tr("Uavklart")


def board_summary(rows, effective):
    """Keep partial, phase-resolved and balanced demand visibly distinct."""
    if any(r["key"] == "topology" and r.get("status") == "pending" for r in rows):
        rows = ()
    board = next((r for r in rows if r["key"] == "capacity" and r.get("status") != "skipped"), {})
    system = effective.get("system")
    current = board.get("current_a")
    result = [(tr("Belastningsstrøm Ib"), reading(current, "A"))]
    phases = board.get("phase_currents_a") or board.get("modeled_phase_currents_a") or {}
    if phases and system != "DC":
        connection = board.get("phase_connection")
        if connection and connection not in ("LN", "LL"):
            result.append((tr("Fasekobling i beregningen"), "L1–L2–L3" if connection == "ABC"
                           else connection.replace("-", "–")))
        title = tr("Sammenlagret strøm") if board.get("phase_currents_a") else tr("Tegnet last alene")
        result.append((title, "   ".join(
            f"{phase}  {reading(phases[phase], 'A')}" for phase in ("L1", "L2", "L3") if phase in phases
        )))
        if board.get("nominal_ln_voltage") and "N" in phases:
            result.append((tr("Strøm i nøytralleder") if board.get("phase_currents_a") else tr("Nøytralstrøm i tegnet last"),
                           reading(phases["N"], "A")))
    elif system == "AC3" and current is not None:
        result.append((tr("L1 = L2 = L3 (balansert modell)"), reading(current, "A")))
    p, s = board.get("active_kw"), board.get("apparent_kva")
    result.append((tr("Aktiv effekt P"), reading(p, "kW")))
    if system in ("AC1", "AC3"):
        result.append((tr("Tilsynelatende effekt S"), reading(s, "kVA")))
        result.append((tr("Effektfaktor cos φ"), reading(p / s if p is not None and s else None)))
    result.append((tr("Strømreserve"), reading(board.get("margin_a"), "A")))
    return result


def board_supply(project, ident, results):
    """Use only the active incoming segment and fault bounds evaluated at this board."""
    nodes = {n["id"]: n for n in project["nodes"]}
    rows = []
    incoming = [e for e in active_edges(project) if e["target"] == ident]
    if len(incoming) == 1:
        edge = incoming[0]
        source = nodes.get(edge["source"], {})
        rows.append((tr("Mates fra"), source.get("data", {}).get("tag") or source.get("name") or edge["source"]))
        if edge["data"].get("kind", "cable") == "cable":
            rows.append((tr("Tilførselskabel"), edge["data"].get("tag") or edge["id"]))
            cable = cable_overview(project, edge, results)
            rows.append((tr("Strømføringsevne Iz"), reading(cable["iz_a"], "A")))
            overload = next((r for r in results if r["scope"] == "edge" and r["id"] == edge["id"]
                             and r["key"] == "protection" and r.get("status") != "skipped"), {})
            device = nodes.get(overload.get("device_id"), {})
            if device:
                rows.append((tr("Vern for tilførselskabel"), device["data"].get("tag") or device["name"]))
                symbol = overload.get("rating_symbol") or "In"
                rows.append((tr("Innstilt strøm Ir") if symbol == "Ir" else tr("Merkestrøm In"),
                             reading(overload.get("device_rating_a"), "A")))
            for pair, voltage in cable["voltages"].items():
                rows.append((tr("Spenning {pair}", pair=pair), reading(voltage, "V")))
    else:
        has_incoming = any(e["target"] == ident for e in project["edges"])
        rows.append((tr("Innmating"), tr("Ingen entydig aktiv matevei") if has_incoming else tr("Ingen innkommende forbindelse i tegningen")))

    fault_currents = {}
    for row in results:
        if (row["scope"], row["id"], row["key"]) != ("node", ident, "ac_fault") or row.get("status") == "skipped":
            continue
        bounds = row.get("fault_bounds_a") or {}
        for key, title in (("max", tr("Ik3p maks")), ("min", "Ik3p min")):
            if bounds.get(key) is not None:
                fault_currents[title] = bounds[key]
        if bounds:
            break
    if len(incoming) == 1:
        captions = {"3P": "Ik3p min", "LL": "Ik min L–L", "LN": "Ik min L–N", "DC": "Ik min DC"}
        for row in results:
            title = captions.get(row.get("fault_type"))
            if (row["key"] == "endpoint_protection" and (row["scope"], row["id"]) == ("edge", incoming[0]["id"])
                    and row.get("end_node_id") == ident and row.get("connection_confirmed") is True
                    and row.get("status") != "skipped" and title and row.get("ik_min_a") is not None):
                fault_currents.setdefault(title, row["ik_min_a"])
    rows.extend((title, reading(value / 1000, "kA")) for title, value in fault_currents.items())
    return rows
