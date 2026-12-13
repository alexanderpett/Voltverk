"""Per-scenario electrical quantities and series paths for protection coordination.

Current values are primary amperes on the selected voltage level. Missing or
skipped evidence stays None. Terminal fault current in a coupled network is
not the current seen by any one breaker.
"""
from collections import defaultdict

from engine import number, ref
from engineering import CONVERTERS, LOADS, _active, _basis, evaluate

PROTECTION = {"breaker", "motor_protection"}


def _name(obj):
    return obj.get("data", {}).get("tag") or obj.get("name") or obj["id"]


def _operating_points(context, device, downstream, index):
    from time_current import motor_series

    ratings = index.get(("node", device["id"], "rating"), ())
    currents = [number(r, "current_a", zero=True) for r in ratings]
    context["load_a"] = max((a for a in currents if a is not None), default=None)
    if any(r.get("phase_currents_a") for r in ratings) or len(set(currents)) > 1:
        context["notes"].append("IB er største beregnede fasestrøm gjennom vernet.")
    for n in downstream:
        d = n["data"]
        if n["kind"] in LOADS:
            rows = index.get(("node", n["id"], "load"), ())
            amps = [number(r, "local_current_a" if "local_current_a" in r else "current_a", zero=True) for r in rows]
            context["loads"].append((n["id"], _name(n), max((a for a in amps if a is not None), default=None)))
        if n["kind"] != "motor" and not any(k in d for k in ("start_current_a", "start_duration_s", "start_trace")):
            continue
        context["motor_ids"].append(n["id"])
        try:
            points = motor_series(d)
        except ValueError as exc:
            context["notes"].append(str(exc))
            points = []
        if d.get("start_case") not in ("*", context["scenario"]) or not d.get("start_ref"):
            points = []
        if points:
            context["motors"].append({"id": n["id"], "name": _name(n), "points": points, "ref": d["start_ref"]})
        else:
            context["notes"].append(f"{_name(n)}: dokumentert startforløp mangler i valgt driftsbilde.")


def _point_values(index, scope, obj):
    """Bounds at one physical location; keep unlike fault types distinct."""
    by_kind = {}
    def add(kind, direction, value):
        if value is None:
            return
        point = by_kind.setdefault(kind, {
            "scope": scope, "id": obj["id"], "label": _name(obj), "kind": kind,
            "min_a": None, "max_a": None,
        })
        point[direction] = value
    ident = obj["id"]
    for r in index.get((scope, ident, "ac_fault"), ()):
        if scope == "node":
            bounds = r.get("fault_bounds_a") or {}
            for direction in ("min", "max"):
                add("3P", direction + "_a", number(bounds, direction))
        else:
            ka = number(r, "prospective_ka")
            add("3P", "min_a", ka * 1000 if ka is not None else None)
    for r in index.get((scope, ident, "loop_fault"), ()):
        bound = {"maks.": "max_a", "min.": "min_a"}.get(r.get("bound"))
        if bound:
            add(r["fault_type"], bound, number(r, "actual"))
            if bound == "max_a" and number(r, "actual") is not None:
                by_kind[r["fault_type"]]["fault_voltage_v"] = number(r, "loop_voltage_v")
    for r in index.get((scope, ident, "fault"), ()):
        if r.get("fault_type") == "DC":
            add("DC", "min_a", number(r, "actual"))
    return list(by_kind.values())


def conductor_limits(cables):
    """Thermal limit of each individual conductor, independent of breaker let-through."""
    from thermal_withstand import PE, PHASE, material_row
    result = []
    for edge in cables:
        for key, role, label in ((PHASE, "phase", "Fase"), (PE, "pe", "PE")):
            row = material_row(edge, key)
            if row["limit"] is not None:
                result.append({"role": role, "label": f"{label} · {_name(edge)}",
                               "ks_a_sqrt_s": row["limit"] ** 0.5, "reference": row["material_ref"]})
    return result


def _zone_cables(device, children, nodes, basis):
    """Visit only the active cables belonging to this device on its own level."""
    pending = [device["id"]]
    while pending:
        for edge in children[pending.pop()]:
            if _different_levels(edge, basis):
                continue
            if edge["data"].get("kind") != "wire":
                yield edge
            child = nodes[edge["target"]]
            if child["kind"] not in PROTECTION and child["kind"] not in CONVERTERS:
                pending.append(child["id"])


def _confirmed_pair(node, cables, index):
    """Require one confirmed working pair across the whole low-pole zone."""
    if number(node["data"], "poles") not in (1, 2) or not cables:
        return None
    pairs = set()
    for cable in cables:
        points = index.get(("edge", cable["id"], "endpoint_protection"))
        if not points:
            return None
        for point in points:
            ctx = point.get("evidence_context") or {}
            kind = point.get("fault_type")
            voltage = number(ctx, "voltage_v")
            if (point.get("device_id") != node["id"] or not point.get("connection_confirmed")
                    or kind not in ("LN", "LL") or ctx.get("system") != "AC1" or not voltage):
                return None
            pairs.add((kind, voltage))
    return next(iter(pairs)) if len(pairs) == 1 else None


def _terminal_context(node, basis, index, cables):
    cfg = basis["node", node["id"]]
    system = cfg.get("system")
    terminal = _point_values(index, "node", node)
    maxima = [p for p in terminal if p["max_a"] is not None]
    highest = max(maxima, key=lambda p: p["max_a"], default=None)
    kinds = {p["kind"] for p in maxima}
    # A lone earth-fault study cannot stand in for a device's prospective
    # short-circuit breaking duty. Keep its result available for readout.
    context = {
        "device_id": node["id"],
        "system": system,
        "voltage_v": number(cfg, "voltage"),
        "frequency_hz": None if system == "DC" else number(cfg, "frequency"),
        "ik_max_a": highest["max_a"] if highest else None,
        "ik_max_kind": highest["kind"] if highest else None,
        "fault_voltage_v": highest.get("fault_voltage_v") if highest else None,
        "ik_max_for_breaking": system == "AC3" and "3P" in kinds
                               or system == "AC1" and bool(kinds & {"LL", "LN"}),
        "fault_points": terminal,
    }
    if pair := _confirmed_pair(node, cables, index):
        kind, voltage = pair
        peak = next((p for p in maxima if p["kind"] == kind), {})
        context.update(system="AC1", voltage_v=voltage, fault_type=kind,
                       ik_max_a=peak.get("max_a"), ik_max_kind=kind,
                       fault_voltage_v=peak.get("fault_voltage_v"), ik_max_for_breaking=bool(peak))

    # Only the engine can establish the binding to this device, operating
    # case and fault range. A missing time criterion can leave an accepted
    # envelope pending, so identify the evidence by its structured fields.
    certified = [e for e in cables if e["data"].get("time_method") == "certified_range"]
    if certified:
        seconds = number(node["data"], "bound_t_s")
        valid = seconds and all(
            any(r.get("protection_id") == node["id"] and number(r, "actual") == seconds
                and number(r, "fault_min_a") and number(r, "fault_max_a")
                for r in index.get(("edge", e["id"], "time"), ()))
            for e in certified
        )
        context["certified_bound"] = (
            {k: v for k, v in node["data"].items() if k.startswith("bound_")} if valid else None
        )
    return context


def _design_limits(context, node, cables, index):
    terminal = context["fault_points"]
    ends = [point for e in cables for point in _point_values(index, "edge", e)]
    for edge in cables:
        for fault in index.get(("edge", edge["id"], "fault"), ()):
            if assumptions := ref(fault, "dc_model_assumptions"):
                context["notes"].append(f"{_name(edge)} · {assumptions}")
    context["fault_points"] = terminal + ends
    selected = ends if cables else terminal
    seen = {p["id"] for p in selected if p["min_a"] is not None}
    expected = {e["id"] for e in cables} if cables else {node["id"]}
    minima = [p for p in selected if p["min_a"] is not None]
    kinds = {p["kind"] for p in minima} | {p["kind"] for p in terminal if p["min_a"] is not None}
    complete = all({p["id"] for p in minima if p["kind"] == k} == expected for k in kinds)
    if minima and seen == expected and complete:
        least = min(minima, key=lambda p: p["min_a"])
        context.update(ik_min_a=least["min_a"], ik_min_kind=least["kind"], ik_min_id=least["id"])
    elif minima:
        context["notes"].append("Minste feilstrøm er uavklart for deler av vernesonen. Kjente delverdier vises per feilsted.")
    iz_values = []
    for e in cables:
        records = index.get(("edge", e["id"], "ampacity"), ())
        capacities = [number(r, "limit") or number(r.get("cable_capacity") or {}, "iz_a") for r in records]
        if any(v is not None for v in capacities):
            iz_values.append(min(v for v in capacities if v is not None))
    if cables and len(iz_values) == len(cables):
        context["iz_a"] = min(iz_values)
    elif iz_values:
        context["notes"].append("Korrigert strømføringsevne mangler på minst én kabel i vernesonen.")


def _different_levels(edge, basis):
    locations = (("node", edge["source"]), ("edge", edge["id"]), ("node", edge["target"]))
    for key in ("system", "voltage", "frequency"):
        values = [basis[loc].get(key) for loc in locations]
        if key != "system":
            values = [number({key: v}, key) for v in values]
        if len({v for v in values if v not in (None, "")}) > 1:
            return True
    return False


def study_context(project, selection, rows=None):
    """Report the radial device series and evidence applicable to a local fault.

    chain contains original drawing nodes, selected protector first. A cable's
    upstream end is used to find its protector. An independent converter
    secondary starts a new study; nominal current is never translated across it.
    """
    live, edges, topology = _active(project)
    basis = _basis(project, live, edges)
    nodes = {n["id"]: n for n in project["nodes"]}
    ctx = dict(device=None, chain=[], active=False, coupled=False, loads=[], motors=[], motor_ids=[],
               protected_cables=[], notes=[], load_a=None, system=None, frequency_hz=None, voltage_v=None,
               iz_a=None, ik_min_a=None, ik_max_a=None, ik_min_kind=None, ik_max_kind=None, ik_min_id=None,
               ik_max_for_breaking=False, fault_points=[], conductor_limits=[], terminal_by_device={}, scenario=project.get("settings", {}).get("scenario") or "Normal")
    if not selection:
        ctx["notes"].append("Velg et vern eller en kurs i tegningen.")
        return ctx
    scope, uid = selection
    node = nodes.get(uid) if scope == "node" else None
    if node and node["kind"] in PROTECTION:
        ctx["device"] = node
    unavailable = next((r for r in topology if (r["scope"], r["id"]) == selection and r["key"] in ("scenario", "connection")), None)
    if unavailable:
        ctx["coupled"] = unavailable.get("study_topology") == "coupled"
        ctx["notes"].append(unavailable["detail"])
        return ctx
    physical = [e for e in edges if not e.get("_ups_unused")]
    by_edge = {e["id"]: e for e in physical}
    upstream = {e["target"]: e for e in physical}
    children = defaultdict(list)
    for e in physical:
        children[e["source"]].append(e)
    if scope == "edge":
        edge = by_edge.get(uid)
        node = nodes.get(edge["source"]) if edge else None
    if not node:
        ctx["notes"].append("Valget mangler en aktiv matevei i dette driftsbildet.")
        return ctx
    rows = evaluate(project) if rows is None else rows
    index = defaultdict(list)
    for r in rows:
        if r["status"] != "skipped":
            index[r["scope"], r["id"], r["key"]].append(r)

    # _active orients a tree away from its sole source, including reverse
    # feed through a closed bus tie. Invalid or parallel groups are excluded.
    here = node
    while here:
        if here["kind"] in CONVERTERS:
            ctx["notes"].append(f"Sammenstillingen stopper ved {_name(here)}. Hver side har eget strømgrunnlag.")
            break
        if index.get(("node", here["id"], "topology")):
            ctx["notes"].append(f"Elektrisk grunnlag ved {_name(here)} er uavklart.")
            break
        if here["kind"] in PROTECTION:
            ctx["chain"].append(here)
        edge = upstream.get(here["id"])
        if edge is None:
            break
        parent = nodes[edge["source"]]
        if parent["kind"] not in CONVERTERS and _different_levels(edge, basis):
            ctx["notes"].append(f"Ulike spenningsnivåer, strømarter eller frekvenser ved {_name(edge)}.")
            break
        here = parent
    if not ctx["chain"]:
        if not ctx["notes"]:
            ctx["notes"].append("Ingen oppstrøms vern i den valgte delen av anlegget.")
        return ctx
    device = ctx["chain"][0]
    ident = device["id"]
    ctx["device"] = device
    ctx["active"] = any(n["id"] == ident for n in live)
    if not ctx["active"]:
        ctx["chain"] = []
        ctx["notes"].append("Vernet har ingen beregnet aktiv matevei.")
        return ctx
    for n in ctx["chain"]:
        zone = list(_zone_cables(n, children, nodes, basis))
        ctx["terminal_by_device"][n["id"]] = _terminal_context(n, basis, index, zone)
        if n["id"] == ident:
            cables = zone
    if here and here["kind"] in ("source", "board") and here["id"] not in upstream:
        from dc_supply import source_voltage
        for terminal in ctx["terminal_by_device"].values():
            if terminal["system"] == "DC":
                terminal["source_voltage_v"] = source_voltage(here["data"], terminal["voltage_v"])
    ctx.update(ctx["terminal_by_device"][ident])
    downstream = []
    pending = [ident]
    while pending:
        parent = pending.pop()
        for e in children[parent]:
            child = nodes[e["target"]]
            if _different_levels(e, basis):
                ctx["notes"].append(f"Ulike spenningsnivåer, strømarter eller frekvenser ved {_name(e)}.")
                continue
            if child["kind"] in CONVERTERS:
                ctx["notes"].append(f"{_name(child)}: strømmer på utgangen har eget strømgrunnlag.")
                continue
            downstream.append(child)
            pending.append(child["id"])
    ctx["protected_cables"] = [e["id"] for e in cables]
    ctx["conductor_limits"] = conductor_limits(cables)
    _operating_points(ctx, device, downstream, index)
    _design_limits(ctx, device, cables, index)
    ctx["notes"] = list(dict.fromkeys(ctx["notes"]))
    return ctx
