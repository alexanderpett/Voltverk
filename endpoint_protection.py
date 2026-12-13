"""Far-end prospective phase-fault current and response of the installed series device."""
from collections import defaultdict, deque
from math import isclose

from engine import fmt, number, ref
from phase_loads import ALL, LINE_PAIRS, PHASES, nominal_phase_voltage


def endpoint_requirement(data, fault_type):
    """Seconds, source, and any unresolved requirement. Keep earth-fault criteria separate."""
    explicit = any(data.get(k) not in ("", None) for k in
                   ("endpoint_time_limit", "endpoint_time_ref", "endpoint_time_override", "endpoint_time_reason"))
    if explicit:
        limit, citation = number(data, "endpoint_time_limit"), ref(data, "endpoint_time_ref")
        override_key, reason_key = "endpoint_time_override", "endpoint_time_reason"
    elif ref(data, "time_fault_kind") == fault_type:
        limit, citation = number(data, "time_limit"), ref(data, "time_rule_ref")
        override_key, reason_key = "time_override", "time_reason"
    else:
        return None, "", "Tidskrav med referanse for metallisk kortslutning er ikke angitt."
    if not limit or not citation:
        return None, "", "Angi positiv maksimaltid og kravreferanse for metallisk kortslutning."
    if data.get(override_key) not in (None, ""):
        new, why = number(data, override_key), ref(data, reason_key)
        if not new or not why:
            return None, citation, "Overstyringen av kortslutningskravet mangler gyldig tid eller begrunnelse."
        return new, f"{citation}. Prosjektkrav: {why}", ""
    return limit, citation, ""


def _phase(parent, value):
    if not value:
        return parent
    if value == ALL:
        return ALL if parent == ALL else "konflikt"
    if (value == "LN" and parent in PHASES) or (value == "LL" and parent in LINE_PAIRS):
        return parent
    if value in PHASES and parent in (ALL, "1P?", "2P?", "LN", value):
        return value
    if value in LINE_PAIRS and parent in (ALL, "1P?", "2P?", "LL", value):
        return value
    if value in ("LL", "LN") and parent in (ALL, "1P?", "2P?", value):
        return value
    return "konflikt"


def endpoint_routes(model):
    """Carry conductor constraints, even through intermediate boards without a local declaration."""
    nodes = {n["id"]: n for n in model["nodes"]}
    children = defaultdict(list)
    fed = set()
    for e in model["edges"]:
        children[e["source"]].append(e)
        fed.add(e["target"])
    seen = set()
    routes = []
    assignments = defaultdict(set)
    queue = deque()
    for root in nodes.values():
        if root["id"] in fed:
            continue
        d = root["data"]
        phase = ALL
        if d.get("system") == "AC1":
            pair = ref(d, "network_pair")
            # A documented AC1 loop identifies the two conductors of a legacy source.
            if not pair:
                pair = ref(d, "loop_kind") if ref(d, "loop_source_ref") else ""
            phase = pair if pair in ("LN", "LL") else "1P?"
        neutral = ref(d, "network_neutral")
        if not neutral and d.get("neutral_available") in (True, "yes"):
            neutral = "N"
        queue.append((root, root, None, _phase(phase, ref(d, "phase")), neutral, None, False))
    while queue:
        node, root, device, phase, neutral, shared_pair, one_pole = queue.popleft()
        if node["id"] in seen:
            continue
        seen.add(node["id"])
        if node["kind"] == "breaker":
            device = node
            poles = number(device["data"], "poles")
            one_pole = one_pole or (poles == 1 and root["data"].get("system") == "AC3")
            if poles == 1 and phase in (ALL, "2P?"):
                phase = "1P?"
                shared_pair = shared_pair or ("node", node["id"])
            elif poles == 2 and phase == ALL:
                phase = "2P?"
                shared_pair = shared_pair or ("node", node["id"])
        for edge in children[node["id"]]:
            if edge["target"] not in nodes:
                continue
            target = nodes[edge["target"]]
            edge_pair = shared_pair
            edge_phase = ref(edge["data"], "phase")
            target_phase = ref(target["data"], "phase")
            selected = _phase(phase, edge_phase)
            if edge["data"].get("network_pair") in ("LL", "LN"):
                selected = _phase(selected, edge["data"]["network_pair"])
            selected = _phase(selected, target_phase)
            if one_pole and selected in ("LL", *LINE_PAIRS):
                selected = "konflikt"
            cable = edge["data"].get("cable_product") or edge["data"].get("cable_basis")
            if isinstance(cable, dict):
                cores = number(cable, "cores")
                working = number(cable, "equal_working_cores", zero=True)
                if selected == ALL and cores and cores >= 2 and working == 2:
                    # The total core count can include a protective conductor.
                    if ALL in (edge_phase, target_phase):
                        selected = "konflikt"
                    else:
                        selected = "2P?"
                        edge_pair = edge_pair or ("edge", edge["id"])
                elif selected in ("LL", *LINE_PAIRS) and cores and cores > 1 and working is not None and working < 2:
                    selected = "konflikt"
            routed_n = neutral
            for segment in (edge["data"], target["data"]):
                declared = ref(segment, "network_neutral")
                if declared:
                    routed_n = "none" if routed_n == "none" else declared
            if isinstance(cable, dict) and cable.get("neutral_model") == "none":
                routed_n = "none"
            if edge_pair and selected in (*PHASES, *LINE_PAIRS, "LN", "LL"):
                assignments[edge_pair].add(selected)
            routes.append((edge, root, device, selected, routed_n, edge_pair, one_pole))
            queue.append((target, root, device, selected, routed_n, edge_pair, one_pole))

    # Every branch downstream of the same pair restriction shares the same
    # conductors. A compatible named pair can resolve the rest of that route.
    resolved_pairs = {}
    for shared_pair, choices in assignments.items():
        named = choices.intersection((*PHASES, *LINE_PAIRS))
        kinds = {"LN" if pair in (*PHASES, "LN") else "LL" for pair in choices}
        resolved_pairs[shared_pair] = (
            "konflikt" if len(named) > 1 or len(kinds) > 1 else next(iter(named or kinds))
        )
    for edge, root, device, selected, neutral, shared_pair, one_pole in routes:
        resolved = resolved_pairs.get(shared_pair)
        if resolved and selected != "konflikt":
            selected = resolved
        if one_pole and selected in ("LL", *LINE_PAIRS):
            selected = "konflikt"
        yield edge, root, device, selected, neutral


def terminal_operating_voltages(model):
    """Known voltage across a device's working conductors, including 2P on AC3."""
    terminal = {}
    two_pole = {}
    for edge, root, device, phase, neutral in endpoint_routes(model):
        cfg = edge["data"]
        line = number(cfg, "voltage")
        if cfg.get("system") == "DC":
            from dc_supply import source_voltage
            terminal[edge["target"]] = source_voltage(root["data"], line)
        elif cfg.get("system") == "AC1" and line is not None:
            terminal[edge["target"]] = line
            two_pole[edge["target"]] = line
        elif cfg.get("system") == "AC3" and line is not None:
            terminal[edge["target"]] = line
            if phase in (*PHASES, "LN") and neutral != "none":
                actual = nominal_phase_voltage(root["data"])
            elif phase in ("LL", *LINE_PAIRS) or phase in (ALL, "2P?") and neutral == "none":
                actual = line
            else:
                actual = None
            if actual is not None:
                for ident in (edge["target"], device["id"] if device else edge["target"]):
                    two_pole[ident] = max(two_pole.get(ident, 0), actual)
    return terminal, two_pole


def endpoint_paths(model):
    """Yield edge, source, nearest upstream installed device, and conductor assignment."""
    for edge, root, device, phase, _ in endpoint_routes(model):
        yield edge, root, device, phase


def _modes(phase, n):
    """A missing phase assignment on a two-wire branch is a suggestion, never confirmation."""
    has_n = n in ("N", "PEN")
    if phase == "konflikt":
        return (("ukjent", False),)
    if phase in PHASES or phase == "LN":
        return (("LN", n != "none"),)
    if phase in ("LL", *LINE_PAIRS):
        return (("LL", True),)
    if phase == "2P?":
        return (("LL", False),) if n == "none" else (("LN", False), ("LL", False))
    if phase == "1P?":
        if n == "none":
            return (("LL", False),)
        if has_n:
            return (("LN", False),)
        return (("ukjent", False),)
    modes = [("3P", True), ("LL", True)]
    if has_n:
        modes.append(("LN", True))
    elif n != "none":
        modes.append(("ukjent", False))
    return tuple(modes)


def scope_fault_rows(model, rows):
    """Remove physically inapplicable multiphase currents before time checks or coordination."""
    phases = {}
    neutrals = {}
    for edge, root, _, phase, neutral in endpoint_routes(model):
        if root["data"].get("system") not in ("AC1", "AC3"):
            continue
        for pair in (("edge", edge["id"]), ("node", edge["target"])):
            phases[pair] = phase
            neutrals[pair] = neutral
    first_pole = {n["id"] for n in model["nodes"] if n["kind"] == "breaker" and number(n["data"], "poles") in (1, 2)}
    out = []
    for r in rows:
        phase = phases.get((r["scope"], r["id"]), ALL)
        key = r["key"]
        no_return = neutrals.get((r["scope"], r["id"])) == "none"
        mismatch = (key == "ac_fault" and (phase != ALL or r["scope"] == "node" and r["id"] in first_pole)
                    or key == "loop_fault" and (phase == "konflikt"
                       or phase in ("1P?", "2P?") and r.get("fault_type") in ("LL", "LN")
                       or r.get("fault_type") == "LL" and phase in (*PHASES, "LN")
                       or r.get("fault_type") == "LN" and (phase in ("LL", *LINE_PAIRS) or no_return)))
        if mismatch:
            out.append(dict(scope=r["scope"], id=r["id"], key=key, title=r["title"], status="skipped",
                            detail="Feiltypen krever en annen lederføring ved dette punktet."))
        elif key == "time" and phase in ("1P?", "2P?", "konflikt") and r["status"] not in ("skipped", "pending"):
            out.append(dict(scope=r["scope"], id=r["id"], key=key, title=r["title"], status="pending",
                            detail="Bekreft lederføring og feilsløyfe før tidsgrunnlaget brukes på denne kursen."))
        else:
            out.append(r)
    return out


def _fault_index(rows):
    by_id = defaultdict(dict)
    terminal_max = {}
    for r in rows:
        if r["scope"] == "node" and r["status"] != "skipped":
            # A pending capacity check can still have a calculated terminal current.
            if r["key"] == "ac_fault":
                terminal_max[r["id"], "3P"] = number(r.get("fault_bounds_a") or {}, "max")
            elif r["key"] == "loop_fault" and r.get("bound") == "maks." and r["status"] == "calculated":
                terminal_max[r["id"], r["fault_type"]] = number(r, "actual")
        if r["scope"] != "edge":
            continue
        if r["key"] == "ac_fault":
            amps = number(r, "prospective_ka")
            if amps and r["status"] in ("calculated", "pass"):
                by_id[r["id"]]["3P"] = (amps * 1000, r)
        elif r["key"] == "loop_fault" and r.get("bound") == "min.":
            if number(r, "actual") and r["status"] == "calculated":
                by_id[r["id"]][r["fault_type"]] = (r["actual"], r)
    return by_id, terminal_max


def _evidence_context(root, device, phase, kind, cfg):
    system, voltage = cfg.get("system"), number(cfg, "voltage")
    if (system == "AC3" and kind in ("LL", "LN") and
            (phase != ALL or device and number(device["data"], "poles") in (1, 2))):
        system = "AC1"
        if kind == "LN":
            voltage = nominal_phase_voltage(root["data"])
    context = dict(system=system, voltage_v=voltage, frequency_hz=number(cfg, "frequency"))
    if system == "AC3" and kind == "LN":
        context["fault_voltage_v"] = nominal_phase_voltage(root["data"])
    return context


def endpoint_rows(project, model, rows, basis, voltage_failures):
    from endpoint_cable import cable_reference_estimates
    from fault_trip_evidence import assess_fault, documented_ac_breaking_capacity, operating_voltage_conflict

    results = []
    available, terminal_max = _fault_index(rows)
    # Only a direct internal connection locates the breaker in that board.
    boards = {n["id"]: n["data"].get("board_temperature_c") for n in model["nodes"] if n["kind"] == "board"}
    ambient = {e["target"]: boards[e["source"]] for e in model["edges"]
               if e["data"].get("kind") == "wire" and e["source"] in boards}
    disabled = set(project.get("settings", {}).get("disabled_checks") or ())
    timed = defaultdict(list)
    for r in rows:
        if r["scope"] == "edge" and r["key"] == "time":
            timed[r["id"]].append(r)
    for edge, root, device, phase, neutral in endpoint_routes(model):
        d, id_ = edge["data"], edge["id"]
        if d.get("kind") == "wire" or d.get("system") not in ("AC3", "AC1"):
            continue
        cfg = basis["edge", id_]
        data = device["data"] if device else {}
        modes = _modes(phase, neutral)
        supply = root["data"]
        line = number(cfg, "voltage")
        ln = nominal_phase_voltage(root["data"]) if cfg.get("system") == "AC3" else line
        for kind, confirmed in modes:
            source_factor = number(supply, "ac_cmin") if kind == "3P" else None
            if kind in ("LL", "LN"):
                studies = supply.get("source_studies")
                saved = studies.get(kind) if isinstance(studies, dict) else None
                minimum_case = saved.get("min") if isinstance(saved, dict) else None
                source_factor = number(minimum_case, "c") if isinstance(minimum_case, dict) else None
                if source_factor is None and kind == ref(supply, "loop_kind"):
                    source_factor = number(supply, "loop_cmin")
            # A factor from the 3P study may illustrate an unresolved cable. It
            # does not establish a conductor-pair equivalent or the fault current.
            illustration_factor = source_factor or number(supply, "ac_cmin")
            estimates = cable_reference_estimates(
                edge, line_v=line, ln_v=ln, cmin=illustration_factor, modes=[kind] if kind == "LL" or kind == "LN" and ln else [],
                device_data=data, frequency_hz=number(cfg, "frequency"))
            need, criterion, missing_rule = endpoint_requirement(d, kind)
            ctx = _evidence_context(root, device, phase, kind, cfg)
            if device:
                uid = device["id"]
                if uid in voltage_failures:
                    ctx["operating_voltage_v"] = voltage_failures[uid]["actual"]
                ctx["board_temperature_c"] = ambient.get(uid)
                skip = "skip_ac_fault" if kind == "3P" else "skip_loop_fault"
                ctx["prospective_max_a"] = None if data.get(skip) is True else terminal_max.get((uid, kind))
            voltage_issue = operating_voltage_conflict(data, ctx.get("operating_voltage_v", ctx["voltage_v"]))
            observed, fault_row = available[id_].get(kind, (None, {}))
            prevented = ("ac_fault" in disabled or d.get("skip_ac_fault") is True) if kind == "3P" else (
                "loop_fault" in disabled or d.get("skip_loop_fault") is True)
            if kind in ("LL", "LN") and kind == ref(supply, "loop_kind") and source_factor != number(supply, "loop_cmin"):
                observed = None
            if prevented or not confirmed:
                observed = None
            if kind in ("LN", "LL") and observed is not None:
                expected_u = ln if kind == "LN" else line
                studied = number(fault_row, "loop_voltage_v")
                if not expected_u or not studied or not isclose(studied, expected_u, rel_tol=.02):
                    observed = None
            dynamic = supply.get("source_type") in ("generator", "inverter", "ups", "converter", "vfd")
            if dynamic:
                ctx["sustained"] = False
            evidence = assess_fault(data, ctx, observed, kind, need)
            duty = documented_ac_breaking_capacity(data, ctx, kind) if observed is not None else None
            duty_conflict = ""
            if duty and observed > duty:
                duty_conflict = (
                    f"Ik,min ({kind}) overstiger vernets dokumenterte bryteevne "
                    f"{fmt(duty, 4)} A ved denne spenningen og polkoblingen."
                )
                if ref(d, "time_fault_kind") in (kind, "external"):
                    for r in timed[id_]:
                        if r["status"] in ("pass", "fail"):
                            r.update(status="pending", actual=None, detail=duty_conflict)
            device_name = data.get("tag") or (device.get("name") if device else None)
            estimate = next((r for r in estimates if r.get("fault_type") == kind), {})
            if observed is not None or phase == ALL and estimate.get("relation") not in ("below", "inside"):
                estimate = {}
            message = []
            pickup_status = time_status = "pending"
            if not confirmed:
                message.append("Bekreft lederføringen og fasevalget ved kursenden." if kind != "ukjent"
                               else "Lederparet eller fremføring av N er uavklart. Angi fasevalg og lederføring.")
            if prevented:
                message.append("Kortslutningsberegningen for denne feiltypen er utelatt i kontrollvalget.")
            if observed is None and kind != "ukjent":
                message.append(f"Dokumentert Ik,min ({kind}) ved kursenden mangler. "
                               "Oppgi tilhørende kildestudie og varm impedans for hele feilveien.")
            if not device:
                message.append("Kursen mangler et aktivt oppstrøms overstrømsvern på samme spenningsnivå.")
            if observed is not None:
                message.append(f"Ik,min ({kind}) ved kursenden = {fmt(observed, 4)} A.")
            if estimate:
                message.append(estimate["note"])
            if evidence.pickup_a:
                message.append(f"Garantert innslagsterskel {fmt(evidence.pickup_a, 4)} A.")
            if device and confirmed:
                message.append(duty_conflict or evidence.reason)
            if dynamic and observed is not None:
                message.append("Generator- eller omformermating krever også dokumentert feilstrømsforløp gjennom utkoblingstiden.")
            elif confirmed and device and observed is not None and not duty_conflict:
                if evidence.status == "documented" and evidence.stage in ("S", "I", "I5", "Magnetutløser"):
                    pickup_status = "pass"
                if evidence.requirement == "met":
                    time_status = "pass"
                elif evidence.requirement == "not_met":
                    time_status = "fail"
            upper, lower, time_kind = evidence.upper_s, evidence.lower_s, evidence.time_kind
            protection_ref = evidence.reference or evidence.pickup_reference
            # External results concern one installed device, case and fault type.
            # Preserve validated total times without adopting an externally
            # assessed earth fault or a result from a previous setting.
            if (not voltage_issue and not duty_conflict and observed and confirmed and device and kind == ref(d, "time_fault_kind")
                    and device["id"] == ref(d, "time_device_id") and "time" not in disabled
                    and not d.get("skip_time") and not data.get("bound_invalidated_by")
                    and ref(d, "time_case") == (project.get("settings", {}).get("scenario") or "Normal")):
                envelope = next((r for r in timed[id_] if r.get("protection_id") == device["id"]
                                 and number(r, "fault_min_a") and r["status"] != "skipped"
                                 and isclose(r["fault_min_a"], observed, rel_tol=1e-6)), None)
                measured = number(d, "time_fault_a")
                qualified = any(r["status"] in ("pass", "fail") for r in timed[id_])
                seconds, citation = None, ""
                if envelope and ref(data, "bound_ref"):
                    seconds, citation = number(envelope, "actual"), ref(data, "bound_ref")
                elif measured and qualified and isclose(measured, observed, rel_tol=1e-6):
                    seconds, citation = number(d, "time"), ref(d, "time_ref")
                if seconds and citation and ref(data, "operating_system") in ("", "AC", ctx["system"]):
                    if time_kind != "total_clearing" or upper is None or seconds < upper:
                        upper, lower, time_kind = seconds, None, "total_clearing"
                        protection_ref = citation
                        time_status = "pass" if need and seconds <= need else "pending"
                        message.append(f"Dokumentert øvre total brytetid ved samme feil, vern og driftsbilde: {fmt(seconds,4)} s ({citation}).")
            if (time_status == "pending" and need and upper and upper > need and time_kind == "total_clearing"):
                message.append(f"Øvre dokumenterte brytetid {fmt(upper, 4)} s overstiger kravet {fmt(need, 4)} s. "
                               "Utkobling innen kravet er ikke garantert.")
            if missing_rule:
                message.append(missing_rule)
            status = ("fail" if time_status == "fail" else "pass" if time_status == "pass" else "pending")
            title = f"Kortslutning ved kursenden · {kind}"
            if kind == "ukjent":
                title = "Kortslutning ved kursenden · lederføring"
            results.append(dict(
                scope="edge", id=id_, key="endpoint_protection", title=title, status=status,
                fault_type=kind, required_fault_types=[k for k, _ in modes], device_id=device["id"] if device else None, device_name=device_name,
                source_node_id=root["id"], minimum_voltage_factor=source_factor,
                cable_reference_factor=illustration_factor if kind in ("LL", "LN") else None,
                voltage_factor_basis=kind if source_factor else "3P · kabelreferanse" if kind in ("LL", "LN") and illustration_factor else None,
                phase_assignment=phase,
                loop_nominal_v=ln if kind == "LN" else line if kind in ("3P", "LL") else None,
                end_node_id=edge["target"], connection_confirmed=confirmed, ik_min_a=observed,
                pickup_a=evidence.pickup_a, pickup_status=pickup_status, time_status=time_status,
                upper_s=upper if observed is not None else None,
                lower_s=lower if observed is not None else None, time_kind=time_kind,
                required_s=need, source_reference=fault_row.get("source_reference") or "",
                protection_reference=protection_ref, criterion_reference=criterion,
                stage=evidence.stage, end_device_rule=duty_conflict or evidence.reason,
                actual=observed, limit=evidence.pickup_a, unit="A", evidence_context=ctx, detail=" ".join(message),
                **{k:v for k,v in estimate.items() if k not in ("fault_type","note")},
            ))
    return results


def missing_endpoint_rows(project, rows):
    """Keep unresolved, inactive and meshed cable ends visible in project and reports."""
    existing = set()
    reasons = defaultdict(list)
    for row in rows:
        if row["scope"] != "edge":
            continue
        if row["key"] == "endpoint_protection":
            existing.add(row["id"])
        elif row["key"] in ("scenario", "topology", "connection", "mesh_topology") or row["key"].startswith("mesh_"):
            reasons[row["id"]].append(row)
    result = []
    for edge in project["edges"]:
        if edge["data"].get("kind") == "wire" or edge["id"] in existing:
            continue
        if any(r["key"] == "connection" and r["status"] == "skipped" for r in reasons[edge["id"]]):
            continue
        context = reasons[edge["id"]]
        skipped = any(r["key"] == "scenario" and r["status"] == "skipped" for r in context)
        why = next((r["detail"] for r in context if r["key"] in ("scenario", "topology")), "")
        detail = why or "Avklar nettform, aktiv radiell matevei og strømmen gjennom det enkelte vernet."
        result.append(dict(
            scope="edge", id=edge["id"], key="endpoint_protection", title="Kortslutning ved kursenden",
            status="skipped" if skipped else "pending", detail=detail, fault_type="ukjent",
            end_node_id=edge["target"], device_id=None, ik_min_a=None, connection_confirmed=False,
            pickup_status="pending", time_status="pending", unit="A"))
    return result
