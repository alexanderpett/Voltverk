"""Build a native drawing from the ordered circuits of a Febdok study."""
from collections import Counter, defaultdict
from copy import deepcopy
from math import hypot, isclose, isfinite
import re

from engine import number
from equipment_types import NAMES, stored_gear_kind
from project import new_project, validate_project


EQUIPMENT = {"CircuitCable", "CircuitProtectiveDevice", "CircuitRCD"}
KINDS = {
    "StartDistributionBoard": "board", "DistributionBoard": "board",
    "JunctionBox": "junction_box", "GroupNode": "junction",
    "CircuitTransformer": "transformer", "CircuitSwitchDisconnector": "switch",
    "CircuitMotorLoad": "motor", "CircuitFixedLoad": "load",
    "CircuitVariableLoad": "load", "CircuitDistributedLoad": "load",
    "CircuitSpareCircuit": "junction",
}
PHASES = {
    "L1_L2_L3": "ABC", "L1_L2_L3_N": "ABC", "L1_L2_L3_PEN": "ABC",
    "L1_N": "L1-N", "L2_N": "L2-N", "L3_N": "L3-N",
    "L1_L2": "L1-L2", "L2_L3": "L2-L3", "L1_L3": "L3-L1",
}
SLOT_WIDTH = 252
LEVEL_HEIGHT = 136


def _network_fields(fields, voltage_key, earthing_key):
    data = {}
    voltage = number(fields, voltage_key)
    if voltage is not None:
        data["voltage"] = voltage
    layout = fields.get("LiveConductorArrangement", "")
    phase = PHASES.get(layout)
    if phase:
        data["system"] = "AC3" if phase == "ABC" else "AC1"
        data["phase"] = phase
        if phase != "ABC":
            data["network_pair"] = "LN" if phase.endswith("-N") else "LL"
        data["network_neutral"] = "PEN" if layout.endswith("_PEN") else "N" if layout.endswith("_N") else "none"
    if fields.get(earthing_key):
        data["earthing"] = fields[earthing_key].replace("_", "-")
    frequency = number(fields, "SystemFrequency")
    if frequency:
        data["frequency"] = frequency
    return data


def _source_studies(source, fields):
    """Native editable current entries (RMS kA), without assumed voltage factors."""
    if fields.get("DataDefined") != "true" or not source.get("voltage"):
        return {}
    studies = {}
    for kind, code in (("3P", "Ik3p"), ("LL", "Ik2p")):
        if kind == "3P" and source.get("system") != "AC3":
            continue
        if kind == "LL" and source.get("network_pair") == "LN":
            continue
        rows = {"reference": "Oppgitt i Febdok, foranliggende nett", "voltage": source["voltage"]}
        for case in ("max", "min"):
            field = code + case.title()
            row = {"mode": "ik"}
            level = number(fields, field)
            if level:
                row["ik"] = level
                pf = number(fields, "Cosphi" + field, zero=True)
                if pf is not None and pf <= 1:
                    row["pf"] = pf
            rows[case] = row
        if any("ik" in rows[k] for k in ("min", "max")):
            studies[kind] = rows
    return studies


def _standard(fields):
    code = fields.get("DesignBasis", "")
    match = re.fullmatch(r"NEK400_(\d{4})", code)
    return f"NEK 400:{match.group(1)}" if match else code


def already_imported(project, study):
    """A copied or renamed symbol still belongs to its original import."""
    return study["root"]["guid"] in import_guids(project["nodes"])


def import_guids(nodes):
    roots = set()
    for node in nodes:
        guid = node.get("febdok_root_guid")
        if not guid and node.get("febdok_type") == "StartDistributionBoard":
            guid = node.get("febdok_guid")
        if isinstance(guid, str) and guid:
            roots.add(guid)
    return roots


def _start_boards(nodes):
    starts = defaultdict(list)
    for node in nodes:
        guid = node.get("febdok_guid")
        if node.get("febdok_type") == "StartDistributionBoard" and isinstance(guid, str):
            starts[guid].append(node["id"])
    return starts


def import_records(project):
    records = project.get("settings", {}).get("febdok_imports", {})
    if not isinstance(records, dict):
        raise ValueError("Ugyldig register over Febdok-importer.")
    return records


def remap_imports(project, ids, *, clipboard=False):
    """Keep source GUIDs intact. Only the two drawing references are local IDs."""
    records = import_records(project)
    if not records:
        return {}
    included = import_guids(n for n in project["nodes"] if n["id"] in ids)
    if clipboard:
        # A single copied board must not disclose the rest of its installation.
        included -= import_guids(n for n in project["nodes"] if n["id"] not in ids)
    starts = _start_boards(project["nodes"])
    result = {}
    for guid, entry in records.items():
        if guid not in included:
            continue
        if not isinstance(entry, dict) or any(
            not isinstance(entry.get(field, {}), dict) for field in ("circuits", "criteria", "network")
        ) or any(entry.get(field) is not None and not isinstance(entry[field], str)
                 for field in ("root_id", "connected_to")):
            raise ValueError("Ugyldige kildedata for Febdok-import.")
        roots = starts[guid]
        # Projects saved by older versions may point to a pre-cut ID.
        root = entry.get("root_id")
        if root not in roots:
            root = roots[0] if roots else None
        if clipboard and root is None:
            continue
        result[guid] = dict(deepcopy(entry), root_id=ids.get(root),
                            connected_to=ids.get(entry.get("connected_to")))
    return result


def update_import_links(project, additions=None):
    """Keep a live original on duplication, and rebind a cut or deleted board."""
    cfg = project["settings"]
    if not additions and not cfg.get("febdok_imports"):
        return
    records = cfg.setdefault("febdok_imports", {})
    if not isinstance(records, dict):
        return
    starts = _start_boards(project["nodes"])
    for guid, entry in (additions or {}).items():
        previous = records.get(guid)
        if not isinstance(previous, dict) or previous.get("root_id") not in starts[guid]:
            records[guid] = entry
    boards = {n["id"] for n in project["nodes"] if n["kind"] == "board"}
    # Only an original attachment wire identifies an upstream board. A supply
    # symbol or an unrelated wire to a copied start is not an attachment.
    attachments = {e["target"]: e["source"] for e in project["edges"]
                   if e["source"] in boards and e.get("febdok_root_guid") and e.get("febdok_circuit_guid") == ""}
    for guid, entry in records.items():
        if not isinstance(entry, dict):
            continue
        roots = starts[guid]
        if entry.get("root_id") not in roots:
            entry["root_id"] = roots[0] if roots else None
        entry["connected_to"] = attachments.get(entry["root_id"])


def check_attachment(existing, study, board_id):
    board = next((n for n in existing["nodes"] if n["id"] == board_id and n["kind"] == "board"), None)
    if board is None:
        raise ValueError("Velg en eksisterende fordeling som tilkoblingspunkt.")
    from engineering import resolve_settings
    expected = _network_fields(study["network"], "SystemVoltage", "SystemEarthingArrangement")
    expected.update(_network_fields(study["root"]["fields"], "Un", "EarthingArrangement"))
    available = resolve_settings(existing, "node", board_id)
    for field, title in (("voltage", "spenning"), ("system", "strømart og faseantall"),
                         ("earthing", "fordelingssystem"), ("frequency", "frekvens")):
        a, b = available.get(field), expected.get(field)
        if a is None or b is None or a == "" or b == "":
            continue
        if field in ("voltage", "frequency"):
            x = number(available, field)
            if x is None or isclose(x, b, rel_tol=1e-6):
                continue
        elif str(a).casefold() == str(b).casefold():
            continue
        raise ValueError(f"Ulik {title} ved innkobling ({a} og {b}). Velg en annen fordeling eller separat nett.")
    return board


def _set_numbers(data, fields, keys):
    for source, target in keys.items():
        n = number(fields, source)
        if n is not None:
            data[target] = n


def _load_data(comp, kind):
    f = comp["fields"]
    data = {}
    pf = number(f, "CosPhi")
    if pf is not None and pf <= 1:
        data["pf"] = pf
    power = number(f, "Pn", zero=True)
    if kind == "motor":
        # Febdok Pn is mechanical shaft power. Voltverk kw is electrical input.
        efficiency = number(f, "Efficiency")
        power = power / efficiency if power is not None and efficiency and efficiency <= 1 else None
        _set_numbers(data, f, {"StartCurrentRatio": "ex_ia_in", "StartingTime": "start_duration_s", "TeTime": "ex_te_s"})
    elif comp["type"] == "CircuitDistributedLoad":
        count = number(f, "NoOfLoads")
        power = power * count if power is not None and count and count.is_integer() else None
        data["febdok_load_model"] = "Samlet endelast. Avstandene mellom lastpunktene ligger i eksportdataene."
    # Native kw represents installed input power. Source diversity/utilization are
    # retained on the object and must not silently scale the equipment's rating.
    if power is not None and isfinite(power):
        data["kw"] = power
    return data


def _transformer_data(comp):
    product = comp["product"]
    values = {}
    _set_numbers(values, product, {"RatedTotalPower": "rated_kva", "ShortCircuitVoltageR": "transformer_ur_pct",
                                   "ShortCircuitVoltageX": "transformer_ux_pct"})
    ur = number(product, "ShortCircuitVoltageR", zero=True)
    ux = number(product, "ShortCircuitVoltageX", zero=True)
    if ur is not None and ux is not None and 0 < hypot(ur, ux) < float("inf"):
        values.update(transformer_ur_pct=ur, transformer_ux_pct=ux, transformer_uk_pct=hypot(ur, ux))
    fields = comp["fields"]
    reversed_winding = fields.get("PrimaryWindingDownstream", fields.get("PrimaryWindingDowstream"))
    # The stored voltages are labelled by winding, not by direction of supply.
    if reversed_winding in ("false", "true"):
        primary, secondary = (("voltage", "output_voltage") if reversed_winding == "false"
                              else ("output_voltage", "voltage"))
        _set_numbers(values, product, {"RatedVoltagePrimary": primary, "RatedVoltageSecondary": secondary})
    if product.get("VectorGroup", "").lower() not in ("", "none", "unspecified"):
        values["transformer_group"] = product["VectorGroup"]
    for key, dest in (("TransformerManufacturer", "manufacturer"), ("TransformerTypeDesignation", "model")):
        if product.get(key):
            values[dest] = product[key]
    return values


def _component(comp):
    typ, fields = comp["type"], comp["fields"]
    kind = KINDS[typ]
    if fields.get("FixedLoadType") == "Luminaire" and typ == "CircuitFixedLoad":
        kind = "lamp"
    data = {}
    if kind == "board":
        data.update(_network_fields(fields, "Un", "EarthingArrangement"))
        try:
            t = float(fields.get("AmbientTemperature", ""))
            if isfinite(t) and t >= -273.15:
                data["board_temperature_c"] = t
        except (TypeError, ValueError, OverflowError):
            pass
        operator = {"Skilled": "skilled", "Ordinary": "ordinary", "Dwelling": "dwelling"}.get(
            fields.get("DistributionBoardOperation"))
        if operator:
            data["board_operator"] = operator
    elif kind in ("load", "lamp", "motor"):
        data.update(_load_data(comp, kind))
    elif kind == "switch":
        data.update(device_class="Lastskillebryter", state="unknown")
    elif kind == "transformer":
        data.update(_transformer_data(comp))
    return kind, data


def _layout(nodes, edges, left, top):
    """Reserve one horizontal band per leaf, keeping every subtree contiguous."""
    children = defaultdict(list)
    for edge in edges:
        children[edge["source"]].append(edge["target"])
    widths = {}
    for node in reversed(nodes):
        uid = node["id"]
        widths[uid] = max(1, sum(widths[child] for child in children[uid]))
    position = {nodes[0]["id"]: (0, 0)}
    for node in nodes:
        uid = node["id"]
        first, level = position[uid]
        node.update(x=left + SLOT_WIDTH * (first + (widths[uid] - 1) / 2), y=top + LEVEL_HEIGHT * level)
        for child in children[uid]:
            position[child] = (first, level + 1)
            first += widths[child]


class _Drawing:
    def __init__(self, root, occupied, equipment_review, resolutions):
        self.root = root
        self.occupied = occupied
        self.nodes = []
        self.edges = []
        self.by_source = {}
        self.review = equipment_review
        self.resolutions = resolutions

    def uid(self, key):
        base = "FD-" + key
        uid = base
        suffix = 1
        while uid in self.occupied:
            suffix += 1
            uid = f"{base}-{suffix}"
        self.occupied.add(uid)
        return uid

    def node(self, key, kind, name, data, **provenance):
        uid = self.uid(key)
        obj = dict(id=uid, kind=kind, name=name, data=data, febdok_root_guid=self.root, **provenance)
        self.nodes.append(obj)
        return obj

    def edge(self, source, target, circuit, cable=None):
        from febdok_equipment import equipment_data
        label = circuit["reference"]
        data = {"kind": "wire"}
        provenance = {}
        key = "til-" + target["id"]
        name = f"Kurs {label}" if label else "Intern forbindelse"
        if cable is not None:
            key = cable["guid"]
            name = cable["reference"] or cable["description"] or f"Kabel · {name}"
            data = equipment_data(cable, self.resolutions, self.review)
            data["kind"] = "cable"
            if cable["reference"]:
                data["tag"] = cable["reference"]
            provenance.update(febdok_guid=cable["guid"], febdok_type="CircuitCable")
        if label:
            data["course_no"] = label
        phase = PHASES.get(circuit["fields"].get("LiveConductorArrangement"))
        if phase:
            data["phase"] = phase
        self.edges.append(dict(id=self.uid(key), source=source["id"], target=target["id"],
                               name=name, data=data, febdok_root_guid=self.root,
                               febdok_circuit_guid=circuit["guid"], **provenance))

    def component(self, comp, circuit=None):
        from febdok_equipment import equipment_kind, equipment_data
        typ = comp["type"]
        provenance = {"febdok_guid": comp["guid"], "febdok_type": typ}
        if typ in EQUIPMENT:
            data = equipment_data(comp, self.resolutions, self.review)
            data["state"] = "unknown"
            kind = stored_gear_kind(equipment_kind(comp), data)
        else:
            if typ not in KINDS:
                label = (circuit["reference"] or circuit["guid"]) if circuit else comp["guid"]
                raise ValueError(f"Ukjent Febdok-komponent {typ} på kurs {label}. "
                                 "Forbindelsene gjennom denne komponenten kan ikke tolkes.")
            kind, data = _component(comp)
            provenance["febdok_fields"] = dict(comp["fields"])
            if comp["product"]:
                provenance["febdok_product"] = dict(comp["product"])
        phase = PHASES.get(comp["fields"].get("LiveConductorArrangement"))
        if phase:
            data["phase"] = phase
        norm = _standard(comp["fields"])
        if norm:
            data.update(design_basis=norm, standard_profile="custom", standard=norm)
        if comp["reference"]:
            data["tag"] = comp["reference"]
        if comp["description"]:
            data["description"] = comp["description"]
        title = data.get("device_class") or NAMES[kind]
        if typ == "CircuitSpareCircuit":
            title = "Reservekurs"
        if circuit is not None:
            provenance["febdok_circuit_guid"] = circuit["guid"]
            if circuit["reference"]:
                data["course_no"] = circuit["reference"]
            if circuit["fields"].get("TerminalNumber"):
                data["terminal_ref"] = circuit["fields"]["TerminalNumber"]
            title += " · " + (circuit["reference"] or str(circuit["index"] + 1))
        name = comp["reference"] or comp["description"] or title
        obj = self.node(comp["guid"], kind, name, data, **provenance)
        self.by_source[comp["guid"]] = obj
        return obj

    def circuit(self, route):
        parent = self.by_source.get(route["owner_guid"])
        if parent is None:
            raise ValueError("En kurs viser til et ukjent fordelingspunkt.")
        cable = None
        elements = route["elements"]
        for index, comp in enumerate(elements):
            if comp["type"] == "CircuitCable":
                if cable is not None:
                    # Consecutive segments need a drawing endpoint at their joint.
                    joint = self.node("skjot-" + cable["guid"], "junction", "Kabelskjøt", {},
                                      febdok_circuit_guid=route["guid"])
                    self.edge(parent, joint, route, cable)
                    parent = joint
                cable = comp
            else:
                current = self.component(comp, route)
                if comp["type"] == "CircuitTransformer":
                    end = elements[-1]["fields"] if index < len(elements) - 1 else {}
                    after = _network_fields(end, "Un", "EarthingArrangement")
                    for k in ("system", "earthing", "network_neutral"):
                        if k in after:
                            current["data"]["output_" + k] = after[k]
                    before = _network_fields(route["fields"], "Un", "EarthingArrangement")
                    if "system" in before:
                        current["data"]["system"] = before["system"]
                self.edge(parent, current, route, cable)
                parent, cable = current, None
        if cable is not None or not route["elements"]:
            name = "Kurs " + (route["reference"] or str(route["index"] + 1))
            end = self.node("ende-" + route["guid"], "junction", name, {}, febdok_circuit_guid=route["guid"])
            self.edge(parent, end, route, cable)


def _import_notes(drawing, review, study, title, attached):
    equipment = [obj for obj in (*drawing.nodes, *drawing.edges) if "febdok_equipment" in obj["data"]]
    statuses = Counter(obj["data"]["febdok_equipment"]["status"] for obj in equipment)
    notes = [f"Febdok · {title} · {len(study['circuits'])} kurser. "
             f"{statuses['catalog']} katalogvalg, {statuses['source']} fra eksportens produktregister, "
             f"{statuses['manual']} manuelt identifisert og {statuses['missing']} uten produktvalg."]
    if attached:
        notes.append("Startfordelingen er tilkoblet valgt fordeling med en intern forbindelse. "
                     "Eksportens foranliggende nett er lagret som kildeopplysning for importen.")
    elif study["network"]:
        notes.append("Foranliggende nett er tegnet ved startfordelingen. Oppgitte trefase- og "
                     "fase–fase-feilstrømmer med kjent spenningsnivå kan leses i nettdataene. "
                     "Spenningsfaktorer og kildeimpedans må kontrolleres særskilt.")
    notes.append("Bryterstillinger må avklares for valgt driftsbilde. Kabeldata og verninnstillinger "
                 "må kontrolleres for aktuell forlegning, kobling og spenning før dimensjonering.")
    kinds = {obj.get("febdok_type") for obj in drawing.nodes}
    if "CircuitDistributedLoad" in kinds:
        notes.append("En fordelt last er tegnet som én endelast med samlet installert effekt. "
                     "Spenningsfall frem til de enkelte lastpunktene krever fordelingen langs kabelen.")
    if "CircuitSpareCircuit" in kinds:
        notes.append("Reservekurser vises som egne endepunkter. Oppgitt tavlelast og samtidighets- og "
                     "utnyttelsesfaktorer fra eksporten er bevart som kildeverdier.")
    criteria = study.get("criteria", {})
    limits = []
    for field, title_part in (("VoltageDropWarningLevelTotal", "til belastning"),
                              ("VoltageDropWarningLevelDistributor", "til fordeling")):
        value = number(criteria, field)
        if value:
            limits.append(f"{title_part} {value:g} %".replace(".", ","))
    if limits:
        notes.append("Varselgrenser for spenningsfall i Febdok: " + ", ".join(limits)
                     + ". Grunnlaget for anleggets dimensjoneringskrav må vurderes særskilt.")
    for obj in equipment:
        if obj["data"]["febdok_equipment"]["status"] == "missing":
            item = review.by_guid[obj["febdok_guid"]]
            label = "Kabel" if obj["data"].get("kind") == "cable" else NAMES[obj["kind"]]
            notes.append(f"{item['location']} · {label} · {obj['name']} · ID {obj['id']}: "
                         f"{item['reason']}")
    return notes


def build_project(study, resolutions=None, existing=None, attach_to=None, review=None):
    """Create a project or return a merged copy. Source and destination remain untouched."""
    from febdok_equipment import inspect_equipment
    start = study["root"]
    if existing is not None and already_imported(existing, study):
        raise ValueError("Dette Febdok-anlegget er allerede importert i prosjektet.")
    if attach_to and existing is None:
        raise ValueError("Velg et eksisterende prosjekt før du kobler til en fordeling.")
    attachment = check_attachment(existing, study, attach_to) if attach_to else None
    title = start["reference"] or start["description"] or "Anlegg fra Febdok"
    project = deepcopy(existing) if existing is not None else new_project(title)
    occupied = {obj["id"] for group in ("nodes", "edges") for obj in project[group]}
    if review is None:
        review = inspect_equipment(study, existing)
    if resolutions and any(key not in review.by_guid for key in resolutions):
        raise ValueError("Et utstyrsvalg viser til en ukjent forekomst i eksporten.")
    drawing = _Drawing(start["guid"], occupied, review, resolutions or {})
    supply = None
    if study["network"] and not attachment:
        source = _network_fields(study["network"], "SystemVoltage", "SystemEarthingArrangement")
        source.update(source_type="network", state="unknown")
        source_studies = _source_studies(source, study["network"])
        if source_studies:
            source["source_studies"] = source_studies
        supply = drawing.node("nett-" + start["guid"], "source", "Foranliggende nett", source)
    board = drawing.component(start)
    if supply:
        drawing.edge(supply, board, {"guid": "", "reference": "", "fields": {}})
    routes = {}
    for circuit in study["circuits"]:
        drawing.circuit(circuit)
        routes[circuit["guid"]] = {k: circuit[k] for k in ("owner_guid", "reference", "description", "index", "fields")}
    left = max((n["x"] for n in project["nodes"]), default=-SLOT_WIDTH + 120) + SLOT_WIDTH
    top = attachment["y"] + LEVEL_HEIGHT if attachment else 80
    _layout(drawing.nodes, drawing.edges, left, top)
    if attachment:
        drawing.edge(attachment, board, {"guid": "", "reference": "", "fields": {}})
    project["nodes"].extend(drawing.nodes)
    project["edges"].extend(drawing.edges)
    imported = project["settings"].setdefault("febdok_imports", {})
    imported[start["guid"]] = {
        "version": study["version"], "root_id": board["id"], "network": deepcopy(study["network"]),
        "connected_to": attach_to, "circuits": deepcopy(routes), "criteria": dict(study.get("criteria", {})),
    }
    project["settings"].setdefault("import_notes", []).extend(
        _import_notes(drawing, review, study, title, attachment is not None))
    if existing is None:
        norm = _standard(start["fields"]) or _standard(study["network"])
        project["settings"]["defaults"] = ({"standard_profile": "custom", "standard": norm}
                                           if norm else {"standard_profile": "none"})
    return validate_project(project)
