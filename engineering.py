"""Active operating cases, design basis inheritance and scoped engineering checks."""

from collections import defaultdict, deque
from math import isfinite

from ac_fault import analyze_ac, analyze_loops
from engine import analyze, fmt, number, protection_current, ref
from standard_basis import FIELDS as STANDARD_FIELDS, apply_effective, installation_bases, project_basis

SWITCHES = {"source", "switch", "rcd", "contactor", "breaker", "motor_protection", "bus_tie"}
CONVERTERS = {"vfd", "ups", "inverter", "transformer"}
LOADS = {"load", "motor", "socket", "lamp"}
INHERITED = (
    "system",
    "voltage",
    "frequency",
    "earthing",
    "drop_limit",
    "drop_ref",
    "time_limit",
    "time_rule_ref",
    "endpoint_time_limit",
    "endpoint_time_ref",
    "endpoint_time_override",
    "endpoint_time_reason",
    "ambient_temp",
    "installation",
)


def _row(obj, key, title, status, detail, **values):
    return dict(
        scope="edge" if "source" in obj else "node",
        id=obj["id"],
        key=key,
        title=title,
        status=status,
        detail=detail,
        **values,
    )


def state_of(project, node):
    cfg = project.get("settings", {})
    cases, selected = cfg.get("scenarios", {}), cfg.get("scenario", "")
    if not isinstance(cases, dict) or not isinstance(selected, str):
        return "unknown"
    case = cases.get(selected, {})
    if not isinstance(case, dict):
        return "unknown"
    default = "open" if node["kind"] == "bus_tie" else "closed"
    return case.get(node["id"], node["data"].get("state", default))


def _groups(nodes, edges):
    adjacency = defaultdict(list)
    for e in edges:
        adjacency[e["source"]].append(e["target"])
        adjacency[e["target"]].append(e["source"])
    visited = set()
    for key in nodes:
        if key in visited:
            continue
        seen = {key}
        queue = [key]
        while queue:
            i = queue.pop()
            for j in adjacency[i]:
                if j not in seen:
                    seen.add(j)
                    queue.append(j)
        visited.update(seen)
        yield seen


def _active(project, coupled=None):
    from ups_operation import case_network

    project, transfers = case_network(project)
    nodes = {n["id"]: n for n in project["nodes"]}
    edges = project["edges"]
    opened = {
        i
        for i, n in nodes.items()
        if n["kind"] in SWITCHES and state_of(project, n) == "open"
    }
    uncertain = {
        i
        for i, n in nodes.items()
        if n["kind"] in SWITCHES and state_of(project, n) not in ("open", "closed")
    }
    data_links = {
        e["id"]
        for e in edges
        if isinstance(e["data"].get("cable_basis"), dict)
        and e["data"]["cable_basis"].get("usage") in ("data", "instrument")
    }
    candidates = [
        e
        for e in edges
        if e["source"] not in opened
        and e["target"] not in opened
        and e["id"] not in data_links
    ]
    original_in = {e["target"] for e in edges}
    origins = {
        i
        for i, n in nodes.items()
        if n["kind"] == "source" or n["kind"] == "board" and i not in original_in
    }
    # A root board acts as a legacy source only where no explicit source is
    # drawn, or where the board itself has an independently declared source.
    # Use the original electrical component: opening all actual sources must
    # not turn an outgoing-only board into a new supply.
    power_edges = [e for e in edges if e["id"] not in data_links]
    originally_fed = set()
    originally_coupled = set()
    for original_group in _groups(nodes, power_edges):
        explicit = {i for i in original_group if nodes[i]["kind"] == "source"}
        if explicit:
            passive = {i for i in origins & original_group if i not in explicit
                       and not any(ref(nodes[i]["data"], k)
                                   for k in ("mesh_source_ref", "ac_fault_ref", "mesh_op_ref"))}
            origins -= passive
        source_group = origins & original_group
        if source_group:
            originally_fed.update(original_group)
        if len(source_group) > 1:
            originally_coupled.update(original_group)
    rows = [_row(n, "ups_path", "Matevei gjennom UPS", status, detail)
            for n, status, detail in transfers]
    live_nodes, live_edges = [], []
    by_source = defaultdict(list)
    for e in candidates:
        by_source[e["source"]].append(e)
    included = set()
    for group in _groups(nodes, candidates):
        subset = [e for i in group for e in by_source[i]]
        roots = origins & group
        reason = ""
        if group & uncertain:
            reason = "Ukjent bryterstilling i valgt driftsbilde."
        elif roots and (len(roots) > 1 or len(subset) >= len(group)):
            if coupled is not None and not group & opened:
                coupled.append(([nodes[i] for i in sorted(group)],
                                sorted(subset, key=lambda e: e["id"]), roots, False))
                included.update(e["id"] for e in subset)
                continue
            reason = "Flere aktive kilder eller maske. Se resultatene for koblet nett."

        elif not roots:
            reason = (
                "Frakoblet i valgt driftsbilde."
                if group & originally_fed
                else "Tegningen mangler tilkoblet mating."
            )
        if not reason:
            origin = next(iter(roots))
            adjacency = defaultdict(list)
            for e in subset:
                adjacency[e["source"]].append((e, e["target"]))
                adjacency[e["target"]].append((e, e["source"]))
            oriented = []
            seen = {origin}
            queue = deque([origin])
            while queue:
                i = queue.popleft()
                for e, j in adjacency[i]:
                    if j in seen:
                        continue
                    seen.add(j)
                    queue.append(j)
                    if i != e["source"] and not any(
                        nodes[k]["kind"] == "bus_tie" for k in (i, j)
                    ):
                        reason = "Aktiv forsyning krever reversering av en ordinær forbindelse. Kontroller materetningen."
                    oriented.append(
                        e if i == e["source"] else dict(e, source=i, target=j)
                    )
        if (coupled is not None and group & originally_coupled and len(roots) == 1
                and group.isdisjoint(opened | uncertain) and subset
                and any(ref(nodes[i]["data"], "mesh_source_ref") for i in roots)):
            # Preserve radial load/protection checks in the one-source case
            # while providing the same terminal-fault quantities across cases.
            coupled.append(([nodes[i] for i in sorted(group)],
                            sorted(subset, key=lambda e: e["id"]), roots, not reason))
        if group & opened:
            reason = "Åpen eller frakoblet i valgt driftsbilde."
        if reason:
            off = (
                bool(group & opened) or not roots and bool(group & originally_fed)
            ) and not bool(group & uncertain)
            # A switch with unknown state can never certify any adjacent active component.
            for obj in [nodes[i] for i in group] + subset:
                rows.append(
                    _row(
                        obj,
                        "scenario",
                        "Aktiv matevei",
                        "skipped" if off else "pending",
                        reason,
                        study_topology="coupled" if roots and (
                            len(roots) > 1 or len(subset) >= len(group)
                        ) else "unavailable",
                    )
                )
        else:
            live_nodes.extend(nodes[i] for i in group)
            live_edges.extend(oriented)
        included.update(e["id"] for e in subset)
    for e in edges:
        if e["id"] in data_links:
            rows.append(
                _row(
                    e,
                    "connection",
                    "Signal-/instrumentkabel",
                    "skipped",
                    "Bruksområdet inngår ikke i elektrisk kraftflyt.",
                )
            )
        elif e["id"] not in included:
            rows.append(
                _row(
                    e,
                    "scenario",
                    "Aktiv matevei",
                    "skipped",
                    "Tilstøtende apparat er åpent. Kabelen er utenfor beregnet matevei.",
                )
            )
    for row in rows:
        obj = nodes.get(row["id"]) if row["scope"] == "node" else None
        if obj and "_ups_owner" in obj:
            row.update(id=obj["_ups_owner"], title=obj["_ups_terminal"] + " · " + row["title"])
    return live_nodes, live_edges, rows


def active_edges(project):
    """Oriented links in energized, single-source radial components of this case."""
    return [e for e in _active(project)[1] if not e.get("_ups_unused")]


def _basis(project, nodes, edges):
    settings = project.get("settings", {})
    base, local = {}, {}

    def overlay(parent, values, label):
        out = dict(parent)
        src = dict(out.get("_sources", {}))
        old_system = parent.get("system")
        new_system = values.get("system") if isinstance(values, dict) else None
        if old_system in ("AC1", "AC3", "DC") and new_system in ("AC1", "AC3", "DC") and (
            (old_system == "DC") != (new_system == "DC")
        ):
            for key in ("voltage", "frequency", "earthing"):
                out.pop(key, None)
                src.pop(key, None)
        for key in INHERITED:
            if isinstance(values, dict) and values.get(key) not in (None, ""):
                out[key] = values[key]
                src[key] = label
        out["_sources"] = src
        return out

    base = overlay({}, settings.get("defaults", {}), "Prosjekt")
    allnodes = {n["id"]: n for n in (*project["nodes"], *nodes)}
    by_parent = defaultdict(list)
    incoming = {e["target"] for e in edges}
    for e in edges:
        by_parent[e["source"]].append(e)

    def on(obj, parent, scope):
        d = obj["data"]
        inherited = parent if d.get("inherit_settings", True) else {}
        if scope == "node":
            inherited = overlay(
                inherited,
                (
                    settings["branches"].get(obj["id"], {})
                    if isinstance(settings.get("branches"), dict)
                    else {}
                ),
                "Gren " + obj["id"],
            )
        out = overlay(inherited, d, obj["id"])
        local[(scope, obj["id"])] = out
        hidden = d.get("local_only_settings") or []
        if not isinstance(hidden, list):
            hidden = []
        return overlay(
            inherited, {k: v for k, v in d.items() if k not in hidden}, obj["id"]
        )

    queue = deque((n, base) for n in nodes if n["id"] not in incoming)
    while queue:
        n, inherited = queue.popleft()
        forwarded = on(n, inherited, "node")
        if n["kind"] in CONVERTERS:
            d = n["data"]
            forwarded = dict(forwarded)
            forwarded["_sources"] = dict(forwarded.get("_sources", {}))
            for k in ("system", "voltage", "frequency", "earthing"):
                forwarded.pop(k, None)
                forwarded["_sources"].pop(k, None)
            output = {k: d.get("output_" + k) for k in ("system", "voltage", "frequency", "earthing")}
            if n["kind"] == "transformer" and output["frequency"] in ("", None):
                output["frequency"] = local["node", n["id"]].get("frequency")
            forwarded = overlay(
                forwarded,
                output,
                n["id"] + " · utgang",
            )
        for e in by_parent[n["id"]]:
            queue.append((allnodes[e["target"]], on(e, forwarded, "edge")))
    # Ambiguous/inactive paths cannot identify one upstream branch. Only
    # explicit project/object settings are available for their editor.
    for scope, objects in (("node", project["nodes"]), ("edge", project["edges"])):
        for obj in objects:
            if (scope, obj["id"]) not in local:
                on(obj, base, scope)
    assigned = installation_bases(project)
    project_default = project_basis(project)
    for key, resolved in local.items():
        normative = assigned.get(key, project_default)
        src = {k: v for k, v in resolved.get("_sources", {}).items() if k not in STANDARD_FIELDS}
        local[key] = {**apply_effective(resolved, normative), "_sources": {**src, **normative["_sources"]}}
    return local


def resolve_settings(project, scope, id):
    nodes, edges, _ = _active(project)
    return _basis(project, nodes, edges).get((scope, id), {})


def _prepared(project, nodes, edges, basis):
    model = {"nodes": [], "edges": [], "settings": project.get("settings", {})}
    rows = []
    aliases = {}
    output_id = {}
    order = []
    by_parent = defaultdict(list)
    for e in edges:
        by_parent[e["source"]].append(e)
    index = {n["id"]: n for n in nodes}
    incoming_source = {e["target"]: e["source"] for e in edges}
    inbounds = set(incoming_source)
    queue = deque(n["id"] for n in nodes if n["id"] not in inbounds)
    while queue:
        i = queue.popleft()
        order.append(i)
        queue.extend(e["target"] for e in by_parent[i])
    # Real input power on conversion boundaries. Include all drawn real loads,
    # verified conversion losses, and conservatively bound board baseline kW
    # at unity PF. Unknown demand remains unknown for upstream calculations.
    kw_total = {}
    uncertain_outputs = set()
    for i in reversed(order):
        n = index[i]
        kind = n["kind"]
        d = n["data"]
        b = basis["node", i]
        children = [kw_total[e["target"]] for e in by_parent[i]]
        derived = sum(children) if None not in children else None
        if kind in CONVERTERS:
            if kind == "ups":
                from ups_operation import input_model
                d, transfer = input_model(n, incoming_source.get(i), b)
                if transfer:
                    rows.append(_row(n, "ups_path", "Matevei gjennom UPS", *transfer))
            eta = number(d, "efficiency")
            doc = ref(d, "input_ref")
            ext = number(d, "input_kw", zero=True)
            if not doc or not eta or eta > 1 or derived is None:
                derived = None
            else:
                derived = derived / eta
                # A documented input bound may add auxiliary load or extra
                # conservatism; it can never suppress actual connected output.
                if ext is not None:
                    derived = max(derived, ext)
            if kind == "transformer":
                primary_hz = number(b, "frequency")
                secondary_hz = number(d, "output_frequency")
                invalid = (b.get("system") == "DC" or d.get("output_system") == "DC"
                           or primary_hz and secondary_hz and primary_hz != secondary_hz)
                if invalid:
                    d = dict(d, output_ref="")
                    rows.append(_row(n, "transformer_system", "Spenningsart og frekvens på transformator",
                                     "pending", "En passiv transformator krever vekselstrøm med samme "
                                     "frekvens på primær- og sekundærsiden. Kontroller tilkobling og merkedata."))
            if (
                not ref(d, "output_ref")
                or d.get("output_system") not in ("DC", "AC1", "AC3")
                or not number(d, "output_voltage")
            ):
                uncertain_outputs.add(i)
                derived = None
            d = dict(d, kw=derived, pf=d.get("input_pf"))
            rows.append(
                _row(
                    n,
                    "conversion",
                    "Omforming · inngangseffekt",
                    "calculated" if derived is not None else "pending",
                    (
                        f"Dimensjonerende aktiv inngangseffekt {fmt(derived)} kW, η = {fmt(eta, 4)}. {doc}"
                        if derived is not None
                        else "Krever dokumentert utgangsekvivalent, utgangslast, virkningsgrad, inngangsgrunnlag og AC-effektfaktor for strøm."
                    ),
                    actual=derived,
                )
            )
            alias = "@output:" + i
            while alias in index or alias in aliases:
                alias = "@" + alias
            aliases[alias] = i
            output_id[i] = alias
            out = {
                "source_type": n["kind"],
                "system": d.get("output_system"),
                "voltage": d.get("output_voltage"),
                "frequency": d.get("output_frequency"),
            }
            if n["kind"] == "transformer" and out["frequency"] in (None, ""):
                out["frequency"] = b.get("frequency")
            if n["kind"] == "transformer" and ref(d, "output_earthing"):
                out["earthing"] = ref(d, "output_earthing")
            # Supplied secondary fault parameters refer exclusively to output.
            out.update(
                {k: v for k, v in d.items() if k.startswith(("ac_", "dc_", "loop_"))}
            )
            for key in ("ln_voltage","network_neutral","network_secondary","neutral_available"):
                if d.get("output_"+key) not in (None,""):
                    out[key] = d["output_"+key]
            if i in uncertain_outputs:
                out.pop("voltage", None)
            model["nodes"].append(dict(n, id=alias, kind="source", data=out))
            kind = "load"
        else:
            if kind in LOADS:
                own = number(d, "kw", zero=True)
            else:
                own = (
                    number(d, "feedthrough_kw", zero=True)
                    if d.get("feedthrough_kw") not in (None, "")
                    else 0
                )
            if derived is None or own is None:
                derived = None
            else:
                derived += own
            if kind == "board" or d.get("existing_a") not in (None, ""):
                existing = number(d, "existing_a", zero=True)
                v = number(b, "voltage")
                if existing is None or not v:
                    derived = None
                elif derived is not None:
                    derived += (
                        existing
                        * v
                        * (3**0.5 if b.get("system") == "AC3" else 1)
                        / 1000
                    )
            if kind in LOADS:
                d = dict(d, _feedthrough=kind in ("socket", "lamp", "load"))
                kind = "load"
            elif kind == "motor_protection":
                kind = "breaker"
        if n["data"].get("_unqualified"):
            derived = None
            d = dict(d, kw="ukjent", feedthrough_kw="ukjent")
        kw_total[i] = derived if derived is not None and isfinite(derived) else None
        data = {
            **{k: v for k, v in b.items() if k != "_sources"},
            **{k: v for k, v in d.items() if v not in (None, "")},
        }
        model["nodes"].append(dict(n, kind=kind, data=apply_effective(data, b)))
    # A cable can be chosen before either end has a defined supply or installation.
    # Re-rate its frozen product on the active feed without changing the project file.
    route_at = {}
    products = {}
    if any(e["data"].get("cable_product") or e["data"].get("cable_basis") for e in edges):
        from cable_table import rating_context, rating_product, select_installed_cable, terminal_context

        products = {e["id"]: rating_product(e["data"], basis["edge", e["id"]].get("installation")) for e in edges}

        for i in order:
            for e in by_parent[i]:
                route_at[e["target"]] = terminal_context(route_at.get(i, {}), index[i], e)
    for e in edges:
        active = {k: v for k, v in basis["edge", e["id"]].items() if k != "_sources"}
        data = e["data"]
        if products.get(e["id"]):
            context = {**active, **route_at.get(e["target"], {})}
            if rating_context(context, data) != data.get("cable_context"):
                try:
                    data = select_installed_cable(data, products[e["id"]], context)
                except (ValueError, TypeError):
                    # Imported or manually edited product evidence may be incomplete.
                    data = dict(data)
                    for key in ("iz", "neutral_iz", "rho", "x_ohm_km", "dc_rho_max", "time", "ac_r_cold", "ac_r_hot"):
                        data.pop(key, None)
        d = apply_effective({**active, **data}, active)
        model["edges"].append(
            dict(e, source=output_id.get(e["source"], e["source"]), data=d)
        )
    return model, rows, aliases


def _documented_source_values(nodes, rows):
    for n in nodes:
        if n["kind"] not in ("board", "source"):
            continue
        d = n["data"]
        studies = d.get("source_studies", {})
        if not isinstance(studies, dict):
            continue
        for kind in ("3P", "LL", "LN", "LPE"):
            study = studies.get(kind)
            if not isinstance(study, dict) or not ref(study, "reference"):
                continue
            u = number(study, "voltage")
            if not u:
                continue
            for key in ("min", "max"):
                case = study.get(key, {})
                if not isinstance(case, dict) or case.get("mode") != "ik":
                    continue
                ka = number(case, "ik")
                if ka is None:
                    continue
                rows.append(
                    _row(
                        n,
                        "source_data",
                        f"Oppgitt {kind} ved mating · {key}",
                        "calculated",
                        f"Dokumentert verdi ved {fmt(u)} V: {fmt(ka, 4)} kA rms. "
                        f"{study['reference']}. Gjelder angitt driftspunkt ved matingen.",
                        actual=ka * 1000,
                        unit="A",
                        basis="supplied",
                    )
                )


def _protection_voltage_rows(model, unqualified):
    from endpoint_protection import terminal_operating_voltages
    from fault_trip_evidence import ac_operating_limit, operating_voltage_conflict

    nominal_at, pair_at = terminal_operating_voltages(model)
    for node in model["nodes"]:
        data = node["data"]
        if node["kind"] != "breaker" or node["id"] in unqualified:
            continue
        if data.get("operating_system") == "DC" and data.get("dc_trip_points"):
            from vern_electronic import voltage_conflict
            system = data.get("system")
            volts = number(data, "voltage")
            conflict = ("Det elektroniske DC-vernet er koblet til et AC-nett."
                        if system in ("AC1", "AC3") else
                        voltage_conflict(data, volts) if system == "DC" else "")
            if not conflict and system == "DC":
                conflict = voltage_conflict(data, nominal_at.get(node["id"]))
                if conflict:
                    conflict = "Innstilt kildespenning ved tomgang · " + conflict
            if conflict:
                yield _row(node, "protection_voltage", "Driftsspenning for elektronisk vern", "fail",
                           conflict, criterion_reference=ref(data, "equipment_ref"))
            continue
        if data.get("system") not in ("AC1", "AC3"):
            continue
        limit, reference = ac_operating_limit(data)
        if limit is None:
            continue
        volts = (pair_at if number(data, "poles") in (1, 2) else nominal_at).get(node["id"])
        conflict = operating_voltage_conflict(data, volts)
        status = "fail" if conflict else "pass" if volts is not None else "pending"
        detail = conflict or (
            f"Driftsspenning {fmt(volts)} V AC. Dokumentert maksimum {fmt(limit)} V AC. {reference}"
            if volts is not None else
            f"Bekreft driftsspenningen mellom vernets ledere. Dokumentert maksimum {fmt(limit)} V AC. {reference}"
        )
        yield _row(node, "protection_voltage", "Maksimal driftsspenning for vern", status, detail,
                   actual=volts, limit=limit, unit="V", criterion_reference=reference)


def _verify_external_times(project, model, rows, voltage_failures):
    # External reports certify a particular device and operating condition.
    # A single point must match that same fault at the cable end. A documented
    # envelope is separately identified as externally assessed.
    by_edge = {e["id"]: e for e in model["edges"]}
    nodes = {n["id"]: n for n in model["nodes"]}
    incoming = {e["target"]: e["source"] for e in model["edges"]}
    case = project.get("settings", {}).get("scenario") or "Normal"
    available = {}
    for r in rows:
        if r["scope"] != "edge" or r["status"] not in ("calculated", "pass"):
            continue
        if r["key"] == "ac_fault" and r.get("prospective_ka") is not None:
            available[r["id"], "3P"] = r["prospective_ka"] * 1000
        if r["key"] == "fault":
            available[r["id"], "DC"] = r.get("actual")
        if r["key"] == "loop_fault" and r.get("bound") == "min.":
            available[r["id"], r["fault_type"]] = r.get("actual")
    for r in rows:
        if r["key"] != "time" or r["status"] not in ("pass", "fail"):
            continue
        e = by_edge.get(r["id"])
        if e is None:
            continue
        d = e["data"]
        here = e["source"]
        while here in incoming and nodes[here]["kind"] != "breaker":
            here = incoming[here]
        if here in voltage_failures:
            r.update(status="pending", actual=None, detail=voltage_failures[here]["detail"])
            continue
        if not number(d, "time"):
            continue
        expected = ref(d, "time_device_id")
        fault_kind = ref(d, "time_fault_kind")
        actual_current = available.get((e["id"], fault_kind))
        documented = number(d, "time_fault_a")
        match = (
            actual_current is not None
            and documented is not None
            and abs(actual_current - documented) <= max(1e-8, actual_current * 1e-6)
        )
        if (
            here != expected
            or nodes[here]["kind"] != "breaker"
            or ref(d, "time_case") != case
            or fault_kind != "external"
            and not match
        ):
            r.update(
                status="pending",
                detail="Knytt tidsdokumentasjonen til aktivt vern, driftsbilde og samme feiltype/feilstrøm. "
                f"Aktivt vern: {here if nodes[here]['kind'] == 'breaker' else 'ukjent'}. Driftsbilde: {case}.",
            )
        else:
            r["detail"] += f" Vern {here}, driftsbilde {case}. "
            r["detail"] += (
                "Eksternt dokumentert øvre tid for hele feilområdet."
                if fault_kind == "external"
                else f"{fault_kind}, kontrollert ved {fmt(actual_current, 4)} A."
            )


def _certified_envelopes(project, model, rows, basis, voltage_failures):
    """Apply an independently documented upper TOTAL time across a continuous RMS range.

    The early symmetrical current itself is insufficient for generator and
    converter-fed faults. Require a separate study qualifying these upper and
    lower bounds over the whole prospective clearing interval.
    """
    selected = {
        e["id"]: e
        for e in model["edges"]
        if e["data"].get("time_method") == "certified_range"
        and e["data"].get("kind") != "wire"
    }
    if not selected:
        return rows
    result = [
        r
        for r in rows
        if not (r["scope"] == "edge" and r["id"] in selected and r["key"] == "time")
    ]
    nodes = {n["id"]: n for n in model["nodes"]}
    parents = {e["target"]: e["source"] for e in model["edges"]}
    envelopes = {}
    for r in rows:
        if r["scope"] != "edge" or r["status"] not in ("pass", "calculated"):
            continue
        if r["key"] == "ac_fault" and r.get("prospective_ka") is not None:
            envelopes[r["id"], "3P"] = (r["prospective_ka"] * 1000, r.get("near_max_a"))
        if r["key"] == "loop_fault" and r.get("bound") == "min.":
            envelopes[r["id"], r["fault_type"]] = (r.get("actual"), r.get("near_max_a"))
    case = project.get("settings", {}).get("scenario") or "Normal"
    for id, edge in selected.items():
        d = edge["data"]
        kind = ref(d, "time_fault_kind")
        small, large = envelopes.get((id, kind), (None, None))
        i = edge["source"]
        while nodes[i]["kind"] != "breaker" and i in parents:
            i = parents[i]
        device = nodes[i]
        b = device["data"]
        cfg = basis["edge", id]

        def pending(reason, edge=edge):
            result.append(
                _row(edge, "time", "Garantert øvre total brytetid", "pending", reason)
            )

        if (
            device["kind"] != "breaker"
            or i != ref(d, "time_device_id")
            or i != ref(b, "bound_device_id")
            or b.get("bound_invalidated_by")
        ):
            pending(
                "Knytt kabelens tidskontroll og verndokumentet til det aktive seriekoblede vernet."
            )
            continue
        if i in voltage_failures:
            pending(voltage_failures[i]["detail"])
            continue
        if (
            not all(
                (
                    ref(b, "bound_ref"),
                    ref(b, "bound_conditions"),
                    ref(d, "time_source_ref"),
                )
            )
            or ref(d, "time_case") != case
        ):
            pending(
                "Angi kilde og gyldighetsvilkår for vernet, driftsbilde og dokumentasjon av strømgrensene gjennom hele brytetiden."
            )
            continue
        if (
            kind not in ("LL", "LN", "LPE", "3P")
            or kind != ref(b, "bound_fault_kind")
            or cfg.get("system") not in ("AC1", "AC3")
            or cfg["system"] != ref(b, "bound_system")
            or protection_current(b) is None
            or number(b, "bound_setting_a") != protection_current(b)
            or any(
                number(b, key) is None or number(b, key) != number(src, other)
                for key, src, other in (
                    ("bound_voltage", cfg, "voltage"),
                    ("bound_hz", cfg, "frequency"),
                )
            )
        ):
            pending(
                "Verndata må gjelde samme feiltype, AC-system, nominelle spenning, frekvens og verninnstilling."
            )
            continue
        lower, upper, seconds = (
            number(b, k) for k in ("bound_i_min", "bound_i_max", "bound_t_s")
        )
        if (
            not all((small, large, lower, upper, seconds))
            or not all(isfinite(v) for v in (small, large))
            or small > large
            or lower >= upper
        ):
            pending(
                "Krever beregnet min. feilstrøm ved kabelenden, maks. ved kabelstart og et dokumentert sammenhengende strømområde."
            )
            continue
        if small < lower or large > upper:
            pending(
                f"Feilområdet {fmt(small)}–{fmt(large)} A rms ligger delvis utenfor dokumentert {fmt(lower)}–{fmt(upper)} A rms."
            )
            continue
        limit = number(d, "time_limit")
        rule = ref(d, "time_rule_ref")
        context = (
            f"{kind}, {case}. Beregnet område {fmt(small)}–{fmt(large)} A rms (kabelende/kabelstart), "
            f"innenfor {fmt(lower)}–{fmt(upper)} A rms. {i}: øvre total brytetid {fmt(seconds, 4)} s. "
            f"Vern: {b['bound_ref']}. Vilkår: {b['bound_conditions']}. Strømvarighet: {d['time_source_ref']}."
        )
        vals = {
            "actual": seconds,
            "unit": "s",
            "fault_min_a": small,
            "fault_max_a": large,
            "protection_id": i,
        }
        result.append(
            _row(
                edge,
                "time",
                "Brytetid · dokumentert strømområde",
                ("pass" if seconds <= limit else "fail")
                if limit and rule
                else "pending",
                context
                + (
                    f" Krav {fmt(limit, 4)} s ({rule})."
                    if limit and rule
                    else " Angi tidsgrense og grunnlag."
                ),
                limit=limit,
                **vals,
            )
        )
        if d.get("time_override") not in (None, ""):
            chosen = number(d, "time_override")
            reason = ref(d, "time_reason")
            qualified = bool(chosen and reason and limit and rule)
            result.append(
                _row(
                    edge,
                    "time",
                    "Brytetid · prosjektkrav",
                    ("pass" if seconds <= chosen else "fail")
                    if qualified
                    else "pending",
                    context
                    + (
                        f" Prosjektgrense {fmt(chosen, 4)} s ({reason})."
                        if qualified
                        else " Angi referansekrav, prosjektgrense og begrunnelse."
                    ),
                    limit=chosen,
                    **vals,
                )
            )
    return result


def _missing_local_basis(nodes, edges, basis):
    """An explicit opt-out never silently substitutes upstream electrical data."""
    by_id = {n["id"]: n for n in nodes}
    children = defaultdict(list)
    unresolved = set()
    for scope, objects in (("node", nodes), ("edge", edges)):
        for obj in objects:
            cfg = basis[scope, obj["id"]]
            if obj["data"].get("inherit_settings") is False and (
                cfg.get("system") not in ("AC1", "AC3", "DC")
                or not number(cfg, "voltage")
            ):
                unresolved.add(obj["target"] if scope == "edge" else obj["id"])
            if scope == "edge":
                children[obj["source"]].append(obj["target"])
    queue = list(unresolved)
    while queue:
        i = queue.pop()
        if by_id[i]["kind"] in CONVERTERS:
            continue
        for j in children[i]:
            if j not in unresolved:
                unresolved.add(j)
                queue.append(j)
    return unresolved


def evaluate(project):
    """Analyze the selected operating case without mutating project data."""
    coupled = []
    nodes, edges, rows = _active(project, coupled)
    basis = _basis(project, nodes, edges)
    if coupled:
        from coupled_sources import analyze_group
        for group_nodes, group_edges, sources, radial in coupled:
            rows.extend(analyze_group(group_nodes, group_edges, sources, basis, radial=radial))
    # A single electrically continuous section cannot mix voltage levels,
    # frequency or system. Explicit conversion devices separate sections.
    unqualified = _missing_local_basis(nodes, edges, basis)
    nodes = [
        dict(n, data=dict(n["data"], _unqualified=True))
        if n["id"] in unqualified
        else n
        for n in nodes
    ]
    model, conversion, aliases = _prepared(project, nodes, edges, basis)
    by_id = {n["id"]: n for n in model["nodes"]}
    incompatible = set()
    for e in model["edges"]:
        for key in ("system", "frequency", "voltage"):
            values = [
                d.get(key)
                for d in (
                    by_id[e["source"]]["data"],
                    e["data"],
                    by_id[e["target"]]["data"],
                )
            ]
            values = [
                str(v) if key == "system" else number({key: v}, key)
                for v in values
                if v not in (None, "")
            ]
            if len(set(values)) > 1:
                incompatible.add(e["source"])
    blocked = set().union(
        *(g for g in _groups(by_id, model["edges"]) if g & incompatible)
    )
    if blocked:
        rejected = [n for n in model["nodes"] if n["id"] in blocked] + [
            e for e in model["edges"] if e["source"] in blocked
        ]
        for obj in rejected:
            rows.append(
                _row(
                    obj,
                    "topology",
                    "Elektrisk sammenheng",
                    "pending",
                    "Ulike spenninger, frekvenser eller systemer uten dokumentert omforming.",
                )
            )
        model["nodes"] = [n for n in model["nodes"] if n["id"] not in blocked]
        model["edges"] = [e for e in model["edges"] if e["source"] not in blocked]
    voltage_rows = list(_protection_voltage_rows(model, unqualified))
    voltage_failures = {r["id"]: r for r in voltage_rows if r["status"] == "fail"}
    rows.extend(conversion)
    rows.extend(voltage_rows)
    rows.extend(analyze(model))
    rows.extend(analyze_ac(model))
    rows.extend(analyze_loops(model))
    from phase_loads import apply_phase_results
    from endpoint_protection import endpoint_rows, missing_endpoint_rows, scope_fault_rows
    from dc_endpoint import dc_endpoint_rows
    rows = scope_fault_rows(model, apply_phase_results(model, rows))
    _verify_external_times(project, model, rows, voltage_failures)
    rows = _certified_envelopes(project, model, rows, basis, voltage_failures)
    rows.extend(endpoint_rows(project, model, rows, basis, voltage_failures))
    rows.extend(dc_endpoint_rows(project, model, rows, basis))
    _documented_source_values(nodes, rows)
    for r in rows:
        if r["scope"] == "node" and r["id"] in aliases:
            r["id"] = aliases[r["id"]]
    if unqualified:
        affected = {("node", i) for i in unqualified} | {
            ("edge", e["id"]) for e in edges if e["target"] in unqualified
        }
        rows = [r for r in rows if (r["scope"], r["id"]) not in affected]
        for obj in [n for n in nodes if n["id"] in unqualified] + [
            e for e in edges if e["target"] in unqualified
        ]:
            rows.append(
                _row(
                    obj,
                    "topology",
                    "Lokalt spenningsgrunnlag",
                    "pending",
                    "Arv er deaktivert på mateveien. Oppgi lokalt spenningssystem og nominell spenning.",
                )
            )
    from shock_protection import shock_rows
    from special_checks import supplemental

    rows.extend(supplemental(dict(project, nodes=nodes, edges=edges), rows, basis))
    for node in nodes:
        data = node["data"]
        documented = data.get("operating_system")
        if node["kind"] not in ("breaker", "motor_protection"):
            continue
        system = basis[("node", node["id"])].get("system")
        if documented not in ("AC", "DC"):
            continue
        actual = {"AC1": "AC", "AC3": "AC", "DC": "DC"}.get(system)
        source = ref(data, "equipment_ref") or ref(data, "curve_ref")
        qualified = actual and source and node["id"] not in blocked and node["id"] not in unqualified
        status = ("pass" if actual == documented else "fail") if qualified else "pending"
        detail = (f"Produktgrunnlaget gjelder {documented}. Aktiv krets: {actual or 'uavklart'}. "
                  + (source or "Oppgi produktkilde."))
        rows.append(_row(node, "protection_system", "Spenningsart for valgt vernprofil",
                         status, detail, actual=actual, limit=documented))
    rows.extend(shock_rows(project, nodes, edges, basis, rows))
    rows.extend(missing_endpoint_rows(project, rows))
    from thermal_withstand import assess_rows
    assess_rows(project, model, rows, basis, aliases)
    auxiliary = {n["id"]: n for n in nodes if "_ups_owner" in n}
    for row in rows:
        if row["scope"] == "node" and row["id"] in auxiliary:
            terminal = auxiliary[row["id"]]
            row.update(id=terminal["_ups_owner"], title=terminal["_ups_terminal"] + " · " + row["title"],
                       key="ups_terminal_" + row["key"])
    all_objects = {
        (scope, obj["id"]): obj
        for scope, key in (("node", "nodes"), ("edge", "edges"))
        for obj in project[key]
    }
    for r in rows:
        key = (r["scope"], r["id"])
        cfg = basis.get(key, {})
        d = all_objects.get(key, {}).get("data", {})
        r.setdefault("actual", r.get("prospective_ka"))
        r.setdefault("limit", r.get("breaking_ka"))
        r.setdefault(
            "unit",
            {
                "capacity": "A",
                "load": "A",
                "rating": "A",
                "ampacity": "A",
                "protection": "A",
                "i2": "A",
                "drop": "%",
                "time": "s",
                "fault": "A",
                "ac_fault": "kA",
                "adiabatic": "A²s",
                "conversion": "kW",
            }.get(r["key"], ""),
        )
        r.setdefault(
            "standard",
            ref(d, r["key"] + "_standard") or cfg.get("standard") or "Ikke angitt",
        )
        r["standard_source"] = (
            r["id"]
            if ref(d, r["key"] + "_standard")
            else cfg.get("_sources", {}).get("standard", "")
        )
        r["criterion_reference"] = (
            r.get("criterion_reference") or ref(d, r["key"] + "_rule_ref")
            or ref(cfg, r["key"] + "_rule_ref")
            or ref(d, r["key"] + "_ref")
            or ref(cfg, r["key"] + "_ref")
            or (ref(d, "equipment_ref") if r["key"] == "protection_system" else "")
        )
        r["standard_profile"] = cfg.get("standard_profile", "")
        if cfg.get("standard_conflict"):
            r["standard_conflict"] = cfg["standard_conflict"]
        if r["key"] in ("i2", "protection"):
            if cfg.get("criterion_conflict"):
                r["criterion_conflict"] = cfg["criterion_conflict"]
            if cfg.get("criterion_scope") and r.get("criterion_reference") in (
                    cfg.get("i2_rule_ref"), "IEC 60364-4-43:2023, 431.4.2 (2)"):
                r["criterion_scope"] = cfg["criterion_scope"]
            if r.get("criterion_reference"):
                explicit_first = r["key"] == "protection" and (
                    ref(d, "protection_rule_ref") or ref(d, "protection_ref"))
                r["criterion_source"] = r["id"] if explicit_first else cfg.get("_sources", {}).get("i2_rule_ref", "")
        if (
            r["key"] in ("load", "fault", "loop_fault")
            and r["status"] == "pass"
            and r["limit"] is None
        ):
            r["status"] = "calculated"
        if r["key"] == "ac_fault" and r["scope"] == "edge" and r["status"] == "pass":
            r["status"] = "calculated"
        disabled = project.get("settings", {}).get("disabled_checks") or []
        mesh_fault = r["key"] in ("mesh_fault_max", "mesh_fault_min")
        if (
            r["key"] in disabled
            or mesh_fault and ("ac_fault" in disabled or d.get("skip_ac_fault") is True)
            or d.get("skip_" + r["key"]) is True
        ):
            r["status"] = "skipped"
            r["detail"] = "Utelatt i kontrollvalget."
    return rows
