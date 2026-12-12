"""Incident-energy studies at defined points in the active radial network."""
from collections import defaultdict
from hashlib import sha256
import json

from engine import number, ref
from engineering import CONVERTERS, _active, _basis, _groups, evaluate
from fault_trip_evidence import assess_fault, documented_ac_breaking_capacity, operating_voltage_conflict

PROTECTORS = {"breaker", "motor_protection"}
CASE_LABELS = {"min": "Ik3p min", "max": "Ik3p maks", "extra": "Mellomliggende Ik3p"}
GEOMETRY = ("electrode", "gap_mm", "working_distance_mm", "height_mm", "width_mm", "depth_mm", "side")
TIME_FIELDS = ("time_mode", "time_ref", "extra_bolted_ka",
               *(f"{key}_{variation}_s" for key in CASE_LABELS for variation in ("full", "reduced")))
METHOD = "IEEE 1584-2018"
SCOPE = ("Gjelder undersøkte strømmer og valgte arbeidssteder. Undersøk også kritiske strømmer ved verntrinn "
         "og innkommerfelt foran lokalt vern når dette er relevant.")


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _case(project):
    return project.get("settings", {}).get("scenario") or ""


def _label(project):
    return _case(project) or ("Grunnstilling" if "Normal" in project.get("settings", {}).get("scenarios", {}) else "Normal")


def ppe_band(energy_cal_cm2):
    """NFEA rev. 2 (2021), inclusive upper bounds, evaluated before formatting."""
    energy = number({"e": energy_cal_cm2}, "e", zero=True)
    if energy is None:
        return None
    for category, upper in enumerate((1.2, 4, 8, 25, 40)):
        if energy <= upper:
            return f"PPE {category}"
    return "Over PPE 4"


def _flat(config, scenario):
    if "time_studies" not in config:
        return {k: v for k, v in config.items() if k in GEOMETRY + TIME_FIELDS}
    data = {k: config[k] for k in GEOMETRY if k in config}
    current = _mapping(_mapping(config.get("time_studies")).get(scenario))
    data.update({k: current[k] for k in TIME_FIELDS if k in current})
    return data


def config_for_scenario(project, node_id):
    node = next(n for n in project["nodes"] if n["id"] == node_id)
    return _flat(_mapping(node["data"].get("arc_flash")), _case(project))


def _network(project, rows):
    live, edges, topology = _active(project)
    indexed = defaultdict(list)
    for row in rows:
        if row["scope"] == "node":
            indexed[row["id"], row["key"]].append(row)
    nodes = {n["id"]: n for n in live}
    incoming = {e["target"]: e for e in edges if not e.get("_ups_unused")}
    motor_evidence = {}
    # A motor on a parallel outgoing feeder can contribute to the bus fault as well.
    # Power-electronic conversion separates the static AC sections.
    static_edges = [e for e in incoming.values()
                    if nodes[e["source"]]["kind"] not in ("vfd", "inverter", "ups")]
    for group in _groups(nodes, static_edges):
        motors = sorted((i, ref(nodes[i]["data"], "mesh_motor_ref"))
                        for i in group if nodes[i]["kind"] == "motor")
        if motors:
            motor_evidence.update((uid, motors) for uid in group)
    return (indexed, {r["id"]: r for r in topology if r["scope"] == "node" and r["key"] == "scenario"},
            nodes, incoming, _basis(project, live, edges), motor_evidence)


def _device_context(site):
    return dict(system="AC3", voltage_v=site["voltage_v"], frequency_hz=site["frequency_hz"],
                prospective_max_a=site.get("device_ik_max_a"),
                board_temperature_c=site.get("device_board_temperature_c"))


def _location(node, config, network):
    indexed, topology, nodes, incoming, basis, motor_evidence = network
    uid = node["id"]
    side = ref(config, "side") if node["kind"] in PROTECTORS else "bus"
    site = dict(id=uid, name=node["name"], side=side, method=METHOD, scope=SCOPE,
                status="pending", reason="", cases=[], complete=False, worst_case=None,
                energy_cal_cm2=None, known_energy_cal_cm2=None, ppe=None, boundary_mm=None,
                ik_min_ka=None, ik_max_ka=None, device_id=None, source_id=None, source_ref="",
                voltage_v=None, frequency_hz=None, working_distance_mm=number(config, "working_distance_mm"))
    if uid not in nodes:
        row = topology.get(uid, {})
        site["reason"] = row.get("detail") or "Tilkoblingen i aktivt driftsbilde er uavklart."
        if row.get("status") == "skipped":
            if node["kind"] in PROTECTORS:
                site["reason"] = "Åpen eller frakoblet bryter. Spenning og Ik på valgt klemmeside må avklares."
            else:
                site["status"] = "offline"
        return site, None, []
    if node["kind"] in PROTECTORS and side not in ("line", "load"):
        site["reason"] = "Velg inn- eller utgående side av vernet."
        return site, None, []
    resolved = basis["node", uid]
    site.update(voltage_v=number(resolved, "voltage"), frequency_hz=number(resolved, "frequency"))
    if resolved.get("system") != "AC3" or site["frequency_hz"] not in (50, 60):
        site["reason"] = "Modellen krever trefaset AC ved 50 eller 60 Hz."
        return site, None, []
    path = []
    device = section_source = None
    dynamic = False
    here = nodes[uid]
    while here is not None:
        data = {k: v for k, v in here["data"].items() if k not in ("arc_flash", "tag")}
        path.append(("node", here["id"], here["kind"], data))
        if here["kind"] in {"ups", "vfd", "inverter"} or data.get("source_type") in {
                "ups", "inverter", "converter", "generator", "vfd", "dc_converter", "rectifier"}:
            dynamic = True
        edge = incoming.get(here["id"])
        if section_source is None:
            if here["kind"] in CONVERTERS or edge is None:
                section_source = here
            elif here["kind"] in PROTECTORS and device is None and not (here["id"] == uid and side == "line"):
                device = here
        if edge is None:
            break
        path.append(("edge", edge["id"], edge["source"], edge["target"], edge["data"]))
        here = nodes.get(edge["source"])
    motors = motor_evidence.get(uid, [])
    path.append(("motor_studies", motors))
    if section_source:
        site.update(source_id=section_source["id"], source_ref=ref(section_source["data"], "ac_fault_ref"))
    if device:
        site["device_id"] = device["id"]
        site["device_model"] = " ".join(str(v) for v in (
            device["data"].get("manufacturer"), device["data"].get("model")) if v)
        # A direct internal link from a board identifies its outgoing device.
        # A feeder cable, another apparatus or the remote work site does not.
        connection = incoming.get(device["id"])
        board = (nodes[connection["source"]] if connection and connection["data"].get("kind") == "wire"
                 else None)
        ambient = board["data"].get("board_temperature_c") if board and board["kind"] == "board" else None
        if ambient in (None, ""):
            ambient = device["data"].get("board_temperature_c")
        if ambient not in (None, ""):
            site["device_board_temperature_c"] = ambient
    # Three-phase results are scoped by engineering.evaluate to this terminal, phase routing and case.
    for row in indexed[uid, "ac_fault"]:
        if row["status"] == "skipped":
            continue
        pair = _mapping(row.get("fault_bounds_a"))
        lo, hi = number(pair, "min"), number(pair, "max")
        if lo or hi:
            site.update(ik_min_ka=lo / 1000 if lo else None, ik_max_ka=hi / 1000 if hi else None)
            break
    if site["ik_min_ka"] and site["ik_max_ka"] and site["ik_min_ka"] > site["ik_max_ka"]:
        site["reason"] = "Nedre feilstrøm overstiger øvre feilstrøm."
    elif not (site["ik_min_ka"] or site["ik_max_ka"]):
        reasons = [r["detail"] for r in indexed[uid, "ac_fault"] if r["status"] == "skipped"]
        site["reason"] = "Dokumentert minste og største trefasede feilstrøm ved dette arbeidsstedet mangler."
        if reasons:
            site["reason"] += " " + reasons[0]
    elif dynamic or section_source is None:
        site["reason"] = "Tidsforløp og bidrag fra generator eller omformer må undersøkes særskilt."
    elif any(not reference for _, reference in motors):
        site["reason"] = "Dokumenter utelatte motorbidrag ved begge feilstrømsgrenser, eller utfør egen bidragsstudie."
    elif device is None:
        site["reason"] = "Mangler oppstrøms vern på samme spenningsnivå for valgt side."
    else:
        dev = device["data"]
        maximum = (site["ik_max_ka"] or site["ik_min_ka"]) * 1000
        # Breaking duty applies at the installed device, which may be closer to the source.
        terminal = indexed[device["id"], "ac_fault"]
        terminal_max = None
        for row in terminal:
            if row["status"] != "skipped":
                upper = number(_mapping(row.get("fault_bounds_a")), "max")
                if upper is not None:
                    terminal_max = max(terminal_max or 0, upper)
                    maximum = max(maximum, upper)
        if terminal_max and not any(r["status"] == "skipped" for r in terminal):
            site["device_ik_max_a"] = maximum
        duty = documented_ac_breaking_capacity(dev, _device_context(site), "3P")
        site["reason"] = operating_voltage_conflict(dev, site["voltage_v"])
        if any(r["status"] == "skipped" for r in terminal):
            site["reason"] = "Trefasekontrollen ved det beskyttende vernet er utelatt."
        elif ref(dev, "operating_system") not in ("", "AC", "AC3") or number(dev, "poles") not in (3, 4):
            site["reason"] = "Vernets polkobling eller strømart dekker ikke en trefasefeil."
        elif (duty and maximum > duty) or any(r["status"] == "fail" for r in terminal):
            site["reason"] = "Kjent konflikt med vernets bryteevne ved den aktuelle spenningen."
    return site, device, path


def _signature(project, config, site, path):
    contents = [METHOD, _case(project), site["id"], site["source_id"], site["device_id"], site["side"],
                site["ik_min_ka"], site["ik_max_ka"], site["voltage_v"], site["frequency_hz"],
                {k: config[k] for k in GEOMETRY + TIME_FIELDS if k in config}, path]
    return sha256(json.dumps(contents, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def save_site_config(project, node_id, flat, confirm=False):
    """Store geometry and preserve independent timing evidence for other operating cases."""
    node = next(n for n in project["nodes"] if n["id"] == node_id)
    old = _mapping(node["data"].get("arc_flash"))
    scenario = _case(project)
    studies = dict(_mapping(old.get("time_studies")))
    data = {k: flat[k] for k in TIME_FIELDS if flat.get(k) not in (None, "")}
    data.setdefault("time_mode", "curve")
    geometry = {k: flat[k] for k in GEOMETRY if flat.get(k) not in (None, "")}
    flat = {**geometry, **data}
    previous = _mapping(studies.get(scenario))
    if confirm and data["time_mode"] == "manual":
        if not ref(data, "time_ref"):
            raise ValueError("Oppgi dokumentreferanse for total brytetid.")
        times = [key for key in TIME_FIELDS if key.endswith("_s") and key in data]
        if not times or any(number(data, key) is None for key in times):
            raise ValueError("Oppgi en endelig, positiv total brytetid i sekund for minst ett strømtilfelle.")
        net = _network(project, evaluate(project))
        site, _, path = _location(node, flat, net)
        if site["reason"]:
            raise ValueError(site["reason"])
        data["signature"] = _signature(project, flat, site, path)
    elif previous.get("signature"):
        data["signature"] = previous["signature"]
    studies[scenario] = data
    return {**geometry, "time_studies": studies}


def bind_manual_times(project, node_id, config):
    return save_site_config(project, node_id, config, confirm=True)


def _calculate(site, device, config, signature_valid):
    from arc_flash_calc import arc_result, arcing_currents

    cases = {"min": site["ik_min_ka"], "max": site["ik_max_ka"]}
    if config.get("extra_bolted_ka") not in (None, ""):
        cases["extra"] = number(config, "extra_bolted_ka")
    geo = dict(voltage_v=site["voltage_v"], gap_mm=number(config, "gap_mm"), electrode=ref(config, "electrode"))
    enclosure = {k: number(config, k) for k in ("height_mm", "width_mm", "depth_mm")}
    mode = config.get("time_mode", "curve")
    ctx = _device_context(site)
    trials = [(key, CASE_LABELS[key], bolted, (False, True)) for key, bolted in cases.items()]
    if mode == "curve" and cases["min"] and cases["max"] and cases["min"] < cases["max"]:
        from arc_flash_transitions import transition_cases
        try:
            transitions = transition_cases(device["data"], ctx, geo, cases["min"], cases["max"],
                                           exposure=dict(enclosure, distance_mm=site["working_distance_mm"]))
        except ValueError as exc:
            # Preserve independently assessable endpoints whilst leaving this part unresolved.
            site["cases"].append(dict(id="transition_unknown", label="Mellomliggende strøm", bolted_ka=None,
                                      arcing_ka=None, duration_s=None, energy_cal_cm2=None, boundary_mm=None,
                                      time_ref="", reason=str(exc)))
        else:
            trials.extend((f"transition_{index}", "Mellompunkt · vern/eksponering", bolted, (reduced,))
                          for index, (bolted, reduced) in enumerate(transitions, start=1))
    for bound, label, bolted, variants in trials:
        common = dict(geo, bolted_ka=bolted)
        try:
            if bound == "extra" and (bolted is None or not cases["min"] or not cases["max"]
                                     or not cases["min"] <= bolted <= cases["max"]):
                raise ValueError("Mellomliggende Ik3p må ligge innenfor minste og største feilstrøm.")
            currents = arcing_currents(**common)
        except ValueError as exc:
            currents, issue = (None, None), str(exc)
        else:
            issue = ""
        for reduced in variants:
            current = currents[int(reduced)]
            variant = "reduced" if reduced else "full"
            case_id = bound + "_" + variant
            case = dict(id=case_id, label=label + (" · redusert" if reduced else " · full"),
                        bolted_ka=bolted, arcing_ka=current, duration_s=None, energy_cal_cm2=None,
                        boundary_mm=None, time_ref="", reason=issue)
            site["cases"].append(case)
            if issue:
                continue
            if mode == "curve":
                if ctx["prospective_max_a"] is None:
                    case["reason"] = "Dokumentert Ik3p maks ved det oppstrøms vernet mangler."
                    continue
                evidence = assess_fault(device["data"], ctx, current * 1000, "3P")
                if evidence.time_kind == "total_clearing" and evidence.upper_s and evidence.reference:
                    case.update(duration_s=evidence.upper_s, time_ref=evidence.reference, time_stage=evidence.stage)
                else:
                    case["reason"] = "Dokumentert total brytetid ved lysbuestrømmen mangler. " + evidence.reason
            elif mode == "manual" and signature_valid and ref(config, "time_ref"):
                case.update(duration_s=number(config, case_id + "_s"), time_ref=ref(config, "time_ref"))
                if not case["duration_s"]:
                    case["reason"] = "Mangler dokumentert total brytetid for dette strømtilfellet."
            else:
                case["reason"] = "Bekreft dokumenterte totale brytetider for aktivt driftsbilde og matevei."
            if case["duration_s"] is None:
                continue
            try:
                output = arc_result(**common, **enclosure, distance_mm=site["working_distance_mm"],
                                    duration_s=case["duration_s"], reduced=reduced)
            except ValueError as exc:
                case["reason"] = str(exc)
                continue
            case.update(energy_cal_cm2=output["energy_cal_cm2"], boundary_mm=output["boundary_mm"])


def _assess(project, node, net, limit, bad_limit):
    stored = _mapping(node["data"].get("arc_flash"))
    config = _flat(stored, _case(project))
    site, device, path = _location(node, config, net)
    if site["reason"]:
        return site
    signature = _mapping(_mapping(stored.get("time_studies")).get(_case(project))).get("signature")
    valid = signature is not None and signature == _signature(project, config, site, path)
    _calculate(site, device, config, valid)
    complete_cases = [c for c in site["cases"] if c["energy_cal_cm2"] is not None]
    worst = max(complete_cases, key=lambda c: c["energy_cal_cm2"], default=None)
    if worst:
        site["known_energy_cal_cm2"] = worst["energy_cal_cm2"]
    if worst and len(complete_cases) == len(site["cases"]):
        energy = worst["energy_cal_cm2"]
        site.update(energy_cal_cm2=energy, ppe=ppe_band(energy), complete=True, worst_case=worst["id"],
                    boundary_mm=max(c["boundary_mm"] for c in complete_cases),
                    status="pending" if bad_limit else "calculated" if limit is None else "pass")
        site["reason"] = "Oppgi en positiv, endelig prosjektgrense." if bad_limit else ""
    elif not site["reason"]:
        issues = dict.fromkeys(c["reason"] for c in site["cases"] if c["reason"])
        site["reason"] = " ".join(issues)
    if worst and limit is not None and worst["energy_cal_cm2"] > limit:
        site["status"] = "fail"
    return site


def _summary(items):
    states = {item["status"] for item in items}
    if "fail" in states:
        return "fail"
    if "pending" in states or not states:
        return "pending"
    if states == {"offline"}:
        return "offline"
    return "pass" if "pass" in states else "calculated"


def study(project, rows=None):
    """Assess listed locations at the specified current cases in this active scenario.

    Optional rows must be the engineering.evaluate output for this exact project snapshot.
    """
    options = _mapping(project.get("settings", {}).get("arc_flash"))
    limit = number(options, "limit_cal_cm2")
    result = dict(enabled=options.get("enabled") is True, scenario=_label(project), limit_cal_cm2=limit,
                  method=METHOD, scope=SCOPE, status="disabled", sites=[])
    if not result["enabled"]:
        return result
    net = _network(project, evaluate(project) if rows is None else rows)
    bad_limit = limit is None and options.get("limit_cal_cm2") not in (None, "")
    for node in project["nodes"]:
        if node["kind"] == "board" or node["kind"] in PROTECTORS and "arc_flash" in node["data"]:
            result["sites"].append(_assess(project, node, net, limit, bad_limit))
    result["status"] = _summary(result["sites"])
    return result


def all_scenarios(project):
    """Run the base switch positions and every named scenario without changing the drawing."""
    settings = project.get("settings", {})
    opts = _mapping(settings.get("arc_flash"))
    result = dict(enabled=opts.get("enabled") is True, status="disabled", scenarios=[], worst_scenario=None,
                  energy_cal_cm2=None, known_energy_cal_cm2=None)
    if not result["enabled"]:
        return result
    for scenario in dict.fromkeys((_case(project), "", *settings.get("scenarios", {}))):
        snapshot = dict(project, settings=dict(settings, scenario=scenario))
        result["scenarios"].append(study(snapshot))
    result["status"] = _summary(result["scenarios"])
    known = [(s["scenario"], point["known_energy_cal_cm2"]) for s in result["scenarios"] for point in s["sites"]
             if point["known_energy_cal_cm2"] is not None]
    if known:
        scenario, energy = max(known, key=lambda pair: pair[1])
        result["known_energy_cal_cm2"] = energy
        if all(s["sites"] and all(p["complete"] or p["status"] == "offline" for p in s["sites"])
               for s in result["scenarios"]):
            result.update(worst_scenario=scenario, energy_cal_cm2=energy)
    return result
