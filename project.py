"""Local Voltverk project files and migration of the previous radial model."""

from collections import defaultdict
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import tempfile


from equipment_types import GEAR_TOOLS, LOAD_TYPES, NAMES, object_data_sets, stored_gear_kind

NODE_KINDS = set(NAMES)
SYSTEM_NAMES = {"AC 3~": "AC3", "AC 1~": "AC1", "DC": "DC"}


def new_project(name="Nytt prosjekt"):
    from standard_basis import DEFAULT_PROFILE
    return {"version": 2, "name": name, "nodes": [], "edges": [],
            "settings": {"defaults": {"standard_profile": DEFAULT_PROFILE}}}


def _node(uid, kind, name, x, y, data=None):
    return {"id": uid, "kind": kind, "name": name, "x": x, "y": y, "data": data or {}}


def _edge(uid, start, end, kind, data=None):
    return {"id": uid, "source": start, "target": end, "data": {"kind": kind, **(data or {})}}


def start_supply(project, layout):
    """Populate an explicitly chosen initial drawing without inventing electrical ratings."""
    if project["nodes"] or project["edges"]:
        raise ValueError("Startoppsettet krever en tom tegning.")
    labels = {"network": "Foranliggende nett", "generator": "Generator",
              "dc": "DC-kilde", "transformer": "Foranliggende nett"}
    data = {"source_type": "network" if layout == "transformer" else layout}
    if layout == "dc":
        data["system"] = "DC"
    objects = [_node("G1", "source", labels[layout], 250, 80, data)]
    if layout == "transformer":
        objects.append(_node("TR1", "transformer", "Transformator", 250, 215))
    objects.append(_node("T1", "board", "Første fordeling", 250, 80 + len(objects) * 135))
    project["nodes"] = objects
    project["edges"] = [dict(_edge(f"e{i}", a["id"], b["id"], "cable"), name=f"W{i}")
                        for i, (a, b) in enumerate(zip(objects, objects[1:]), 1)]


def example_project():
    project = new_project("Eksempel · Utvidelse av tavle")
    project["nodes"] = [
        _node(
            "T1",
            "board",
            "Hovedtavle T1",
            280,
            90,
            {"system": "AC3", "voltage": 400, "capacity": 250, "existing_a": 160},
        ),
        _node("Q1", "breaker", "Avgang Q1", 280, 220, {"rating": 63}),
        _node("M1", "load", "Ny last M1", 280, 365, {"kw": 22, "pf": 0.9}),
    ]
    project["edges"] = [_edge("F1", "T1", "Q1", "wire")]
    return project


def _id(value):
    return isinstance(value, str) and bool(value.strip())


def _coord(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_project(project):
    """Check file and diagram structure only. Missing engineering data is valid."""
    if (
        not isinstance(project, dict)
        or type(project.get("version")) is not int
        or project["version"] != 2
    ):
        raise ValueError("Ukjent prosjektformat. Velg en Voltverk-prosjektfil.")
    if not isinstance(project.get("name"), str) or not isinstance(project.get("settings"), dict):
        raise ValueError("Prosjektet mangler navn eller innstillinger.")
    cfg = project["settings"]
    for key in ("defaults", "branches", "scenarios"):
        if key in cfg and not isinstance(cfg[key], dict):
            raise ValueError("Ugyldig prosjektinnstilling: " + key)
    if any(
        not isinstance(v, dict) for key in ("branches", "scenarios") for v in cfg.get(key, {}).values()
    ):
        raise ValueError("Ugyldige innstillinger for gren eller scenario.")
    if "scenario" in cfg and (
        not isinstance(cfg["scenario"], str)
        or cfg["scenario"]
        and cfg["scenario"] not in cfg.get("scenarios", {})
    ):
        raise ValueError("Aktivt driftsscenario mangler i prosjektet.")
    for key in ("import_notes", "disabled_checks"):
        if not isinstance(cfg.get(key, []), list) or not all(
            isinstance(t, str) for t in cfg.get(key, [])
        ):
            raise ValueError("Ugyldig prosjektinnstilling: " + key)
    if not isinstance(cfg.get("cable_table", []), list) or any(
        not isinstance(r, dict) for r in cfg.get("cable_table", [])
    ):
        raise ValueError("Ugyldig kabeltabell i prosjekt.")
    nodes = project.get("nodes")
    edges = project.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise ValueError("Prosjektfilen mangler lister over symboler eller forbindelser.")
    node_ids = set()
    for node in nodes:
        if not isinstance(node, dict) or not _id(node.get("id")) or node["id"] in node_ids:
            raise ValueError("Symbolene skal ha unike ID-er.")
        if not isinstance(node.get("kind"), str) or node["kind"] not in NODE_KINDS:
            raise ValueError(f"Ukjent symboltype for {node['id']}.")
        if not isinstance(node.get("name"), str) or not isinstance(node.get("data"), dict):
            raise ValueError(f"Ugyldig navn eller datafelt for {node['id']}.")
        inactive = node.get("inactive_load_data", {})
        if not isinstance(inactive, dict) or any(
            node["kind"] not in LOAD_TYPES or kind not in LOAD_TYPES or kind == node["kind"]
            or not isinstance(values, dict)
            for kind, values in inactive.items()
        ):
            raise ValueError(f"Ugyldige lagrede lastdata for {node['id']}.")
        stored = node.get("inactive_switchgear_data", {})
        if not isinstance(stored, dict) or any(
            node["kind"] not in ("breaker", "rcd", "motor_protection", "switch")
            or key not in GEAR_TOOLS or not isinstance(values, dict) for key, values in stored.items()
        ):
            raise ValueError(f"Ugyldige lagrede apparatdata for {node['id']}.")
        if not all(_coord(node.get(axis)) for axis in ("x", "y")):
            raise ValueError(f"Ugyldig plassering for {node['id']}.")
        if not _coord(node.get("rotation", 0)) or not 0 <= node.get("rotation", 0) < 360:
            raise ValueError(f"Ugyldig rotasjon for {node['id']}.")
        if "terminal_group" in node and (
            node["kind"] != "junction" or node["terminal_group"] not in ("in", "out")
        ):
            raise ValueError(f"Ugyldig felles tilkobling for {node['id']}.")
        node_ids.add(node["id"])
    from ups_operation import MODES

    ups_ids = {n["id"] for n in nodes if n["kind"] == "ups"}
    for states in cfg.get("scenarios", {}).values():
        for uid, state in states.items():
            if state not in ("open", "closed") and not (uid in ups_ids and isinstance(state, str) and state in MODES):
                raise ValueError("Ugyldig bryterstilling eller UPS-driftsform i scenario.")
    edge_ids = set()
    for edge in edges:
        if not isinstance(edge, dict) or not _id(edge.get("id")) or edge["id"] in edge_ids:
            raise ValueError("Forbindelsene skal ha unike ID-er.")
        if not all(_id(edge.get(k)) and edge[k] in node_ids for k in ("source", "target")):
            raise ValueError(f"Forbindelse {edge['id']} peker til et ukjent symbol.")
        if not isinstance(edge.get("data"), dict) or edge["data"].get("kind", "cable") not in (
            "cable",
            "wire",
        ):
            raise ValueError(f"Ugyldig forbindelsestype for {edge['id']}.")
        points = edge.get("waypoints", [])
        if not isinstance(points, list) or any(
            not isinstance(point, list) or len(point) != 2 or not all(map(_coord, point))
            for point in points
        ):
            raise ValueError(f"Ugyldig knekkpunkt for {edge['id']}.")
        if edge.get("routing", "orthogonal") not in ("orthogonal", "direct"):
            raise ValueError(f"Ugyldig linjeføring for {edge['id']}.")
        if edge.get("source_port", "out") != "out" or edge.get("target_port", "in") != "in":
            raise ValueError("Felles tilkoblinger må ha et eget knutepunkt.")
        edge_ids.add(edge["id"])
    for obj in nodes + edges:
        for data in object_data_sets(obj):
            for key in ("local_only_settings", "equipment_profile_fields"):
                if key in data and (
                    not isinstance(data[key], list) or any(not isinstance(v, str) for v in data[key])
                ):
                    raise ValueError(f"Ugyldig {key} på {obj['id']}.")
            for key in ("source_studies", "cable_basis"):
                if key in data and not isinstance(data[key], dict):
                    raise ValueError(f"Ugyldig {key} på {obj['id']}.")
    return project


def _unique_fields(pairs):
    obj = {}
    for field, value in pairs:
        if field in obj:
            raise ValueError(f"Feltet {field!r} står flere ganger i samme objekt.")
        obj[field] = value
    return obj


def _invalid_number(value):
    raise ValueError(f"Ugyldig tall i prosjektfilen: {value}")


def decode_project(text):
    try:
        project = json.loads(text, object_pairs_hook=_unique_fields, parse_constant=_invalid_number)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Ugyldig JSON på linje {exc.lineno}, kolonne {exc.colno}.") from exc
    if isinstance(project, dict) and project.get("version") == 1:
        return import_legacy(project)
    validate_project(project)
    for node in project["nodes"]:
        node["kind"] = stored_gear_kind(node["kind"], node["data"])
    return project


def load_project(path):
    project = decode_project(Path(path).read_text(encoding="utf-8-sig"))
    # Engineering callers (including MCP) operate on the current model only.
    project.pop("voltverk_history", None)
    return project


def save_project(project, path):
    """Save the current model while respecting active reservations and archived revisions."""
    from project_sessions import (
        HISTORY_KEY, ProjectConflict, ProjectSession, disk_state, lock_file, split_document,
    )

    validate_project(project)
    path = Path(path).resolve()
    guard = lock_file(path)
    try:
        raw, digest, _ = disk_state(path)
    except FileNotFoundError:
        raw, digest = b"", None
    if not guard.exists() and HISTORY_KEY.encode() not in raw:
        # Standalone data exports (including legacy callers) have no reservation sidecar.
        # Once a desktop session has opened a file, all subsequent writes use its shared guard.
        def unchanged():
            try:
                current = disk_state(path)[1]
            except FileNotFoundError:
                current = None
            if current != digest or guard.exists():
                raise ProjectConflict("Filen ble endret eller reservert mens eksporten pågikk.")

        if HISTORY_KEY in project:
            split_document(json.dumps(project, allow_nan=False).encode("utf-8"))
        _write_project(project, path, unchanged)
        return
    session = ProjectSession.open(path, create=True)
    try:
        session.check_writer()
        if session.model is None:
            if HISTORY_KEY in project:
                split_document(json.dumps(project, allow_nan=False).encode("utf-8"))
            _write_project(project, session.path, session.check_current)
            return
        model = dict(project)
        if model.pop(HISTORY_KEY, session.history) != session.history:
            raise ValueError("Opprett en separat fil for en annen revisjonshistorikk.")
        session.save(model)
    finally:
        session.close()


def _write_project(project, path, before_replace):
    """Replace the destination only after a complete write and a successful final ownership check."""
    validate_project(project)
    path = Path(path)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, prefix=".voltverk-", suffix=".tmp", delete=False
        ) as stream:
            temp_path = Path(stream.name)
            json.dump(project, stream, ensure_ascii=False, allow_nan=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        before_replace()
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def _optional_fields(source, mapping):
    return {new: source[old] for old, new in mapping.items() if source.get(old) is not None}


def _cable_data(line):
    data = _optional_fields(
        line,
        {
            "area": "area",
            "rho": "rho",
            "iz": "iz",
            "length": "length",
            "time": "time",
        },
    )
    # The v1 calculation expressly used zero reactance when this value was absent.
    data["x_ohm_km"] = line.get("reactance", 0)
    rules = line.get("rules", [])
    if not isinstance(rules, list):
        raise ValueError("Ugyldig regelliste i eldre prosjekt.")
    for rule, key in zip(rules, ("drop", "ampacity", "time")):
        if not isinstance(rule, dict):
            raise ValueError("Ugyldig regel i eldre prosjekt.")
        ref = " · ".join(str(rule[k]) for k in ("ref", "clause") if rule.get(k))
        data["time_rule_ref" if key == "time" else key + "_ref"] = ref
        data["skip_" + key] = rule.get("active") is False
        if key != "ampacity":
            data.update(
                _optional_fields(
                    rule,
                    {
                        "limit": key + "_limit",
                        "override": key + "_override",
                        "reason": key + "_reason",
                    },
                )
            )
    return data


def import_legacy(old):
    """Turn every v1 feeder into a cable, preserving branch loads and their parents."""
    if (
        not isinstance(old, dict)
        or type(old.get("version")) is not int
        or old["version"] != 1
        or not isinstance(old.get("name"), str)
        or not isinstance(old.get("roots"), list)
        or not old["roots"]
        or not isinstance(old.get("lines"), list)
    ):
        raise ValueError("Ugyldig eldre Voltverk-prosjekt.")
    roots, lines = old["roots"], old["lines"]
    identifiers = set()
    for item in [*roots, *lines]:
        if (
            not isinstance(item, dict)
            or not _id(item.get("id"))
            or item["id"] in identifiers
            or not isinstance(item.get("name"), str)
        ):
            raise ValueError("Ugyldig eller duplisert ID i eldre prosjekt.")
        identifiers.add(item["id"])
    roots_by_id = {r["id"]: r for r in roots}
    lines_by_id = {line["id"]: line for line in lines}
    children = defaultdict(list)
    for line in lines:
        root = line.get("root")
        parent = line.get("parent", "")
        if not _id(root) or root not in roots_by_id or not isinstance(parent, str):
            raise ValueError("Ukjent mating i eldre prosjekt.")
        if parent and (parent not in lines_by_id or lines_by_id[parent]["root"] != root):
            raise ValueError("Ukjent eller fremmed overordnet krets i eldre prosjekt.")
        children[parent or root].append(line)

    project = new_project(old["name"])
    project["legacy_original"] = deepcopy(old)
    notes = [
        "Matingene er tegnet som tavler. Legg inn tavlekapasitet og eventuell eksisterende last utenom tegnede laster.",
        "V1 brukte cos φ = 1 og reaktans 0 når disse feltene var tomme. De samme verdiene er overført.",
        "Vern er bare opprettet der den eldre modellen hadde et DC-utløsepunkt. Andre vern kan tegnes inn.",
        "Utkoblingstider uten dokumentkilde og maksimal lederresistivitet ved DC-feil må dokumenteres før de kan verifiseres.",
        "Hele originalmodellen er bevart i prosjektfilens legacy_original, også felt som mangler direkte tilsvar.",
    ]
    project["settings"]["import_notes"] = notes

    # Reserve widths in leaf units. A branch circuit's own load is a separate
    # leaf alongside the downstream circuits. Use iterative traversal for long feeders.
    order = []
    stack = list(reversed(roots))
    while stack:
        item = stack.pop()
        order.append(item)
        stack.extend(reversed(children.get(item["id"], [])))
    if len(order) != len(roots) + len(lines):
        raise ValueError("Den eldre modellen inneholder en sløyfe.")
    widths = {}
    for item in reversed(order):
        branch = children.get(item["id"], [])
        widths[item["id"]] = max(
            1, sum(widths[b["id"]] for b in branch) + int(bool(branch) and item["id"] in lines_by_id)
        )
    node = project["nodes"].append
    edge = project["edges"].append
    left = 0
    for root in roots:
        rid = root["id"]
        system = root.get("kind")
        if not isinstance(system, str) or system not in SYSTEM_NAMES:
            raise ValueError(f"Ukjent systemtype for mating {rid}.")
        b_id = "tavle-" + rid
        root_data = {"system": SYSTEM_NAMES[system], **_optional_fields(root, {"volt": "voltage"})}
        fault = root.get("dcFault")
        if fault is not None:
            if not isinstance(fault, dict):
                raise ValueError(f"Ugyldige kildedata for mating {rid}.")
            root_data.update(
                _optional_fields(fault, {"rMax": "dc_rmax", "uMin": "dc_umin", "source": "dc_ref"})
            )
        centre = lambda start, width: 120 + 224 * (start + (width - 1) / 2)
        node(_node(b_id, "board", f"{rid} · {root['name']}", centre(left, widths[rid]), 80, root_data))
        queue = [(b_id, rid, left, 80, False)]
        while queue:
            upstream, previous, start, y, reserve_own_load = queue.pop()
            cursor = start + int(reserve_own_load)
            for line in children.get(previous, []):
                lid = line["id"]
                x = centre(cursor, widths[lid])
                title = f"{lid} · {line['name']}"
                origin = upstream
                cable_y = y + 136
                trip = line.get("trip")
                if trip is not None:
                    if not isinstance(trip, dict):
                        raise ValueError(f"Ugyldige verndata for krets {lid}.")
                    breaker = "vern-" + lid
                    data = _optional_fields(
                        trip, {"current": "trip_a", "seconds": "trip_s", "source": "trip_ref"}
                    )
                    node(_node(breaker, "breaker", "Vern " + lid, x, cable_y, data))
                    edge(_edge("inntak-" + lid, origin, breaker, "wire"))
                    origin, cable_y = breaker, cable_y + 136
                load = "last-" + lid
                load_data = _optional_fields(line, {"kw": "kw"})
                load_data["pf"] = line.get("pf", 1)
                if children.get(lid):
                    end = "gren-" + lid
                    node(_node(end, "junction", lid, x, cable_y))
                    node(_node(load, "load", title, centre(cursor, 1), cable_y + 136, load_data))
                    edge(_edge("til-last-" + lid, end, load, "wire"))
                    queue.append((end, lid, cursor, cable_y, True))
                else:
                    end = load
                    node(_node(load, "load", title, x, cable_y, load_data))
                edge(_edge("kabel-" + lid, origin, end, "cable", _cable_data(line)))
                cursor += widths[lid]
        left += widths[rid] + 1
    return validate_project(project)
