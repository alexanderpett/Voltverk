"""Evidence checks for IEC 60364-4-41 protection against electric shock.

An ADS study concerns an earth fault on a particular active supply. Neither
load calculations nor a metallic phase-fault check establish its result.
"""
from collections import defaultdict
from hashlib import sha256
import json
import re

from engine import fmt, number, ref

METHODS = {
    "ads": ("Automatisk utkobling (ADS)", "411"),
    "insulation": ("Dobbel eller forsterket isolasjon", "412"),
    "separation": ("Elektrisk adskillelse", "413"),
    "selv": ("SELV", "414"),
    "pelv": ("PELV", "414"),
}
STANDARD = "IEC 60364-4-41:2005+AMD1:2017"
TITLE = "Beskyttelse mot elektrisk sjokk"
EXTERNAL_ADS = ("shock_ads_mode", "shock_ads_device_id", "shock_ads_source_id", "shock_ads_case",
                "shock_ads_time_s", "shock_ads_limit_s", "shock_ads_ref", "shock_ads_rule_ref",
                "shock_ads_tt_ra_ohm", "shock_ads_tt_ul_v", "shock_ads_it_first", "shock_ads_it_first_ref",
                "shock_ads_it_second_bonding")
IT_SCHEMES = {"IT", "IMPEDANSJORDET", "DC ISOLERT"}
DIRECT_AC_SCHEMES = {"TN", "TN-C", "TN-S", "TN-C-S", "TT"}
DIRECT_DC_SCHEMES = {"DC POLJORDET", "DC MIDTPUNKTSJORDET"}
IT_SECOND_BONDING = {
    "common": "felles beskyttelsesjord",
    "separate": "separate jordelektroder",
    "mixed": "felles beskyttelsesjord og separate jordelektroder",
}
NODE_KINDS = {"board", "load", "lamp", "motor", "socket", "junction_box", "rcd", "switch",
              "contactor", "breaker", "motor_protection", "bus_tie", "ups", "transformer",
              "inverter", "vfd"}
METAL_OBJECTS = {"board", "load", "lamp", "motor", "socket", "junction_box"}
CONVERTERS = {"ups", "transformer", "inverter", "vfd"}
PROTECTORS = {"breaker", "motor_protection", "rcd"}
BOUNDARIES = {"board", "socket", "source", *CONVERTERS, *PROTECTORS}


def _key(obj):
    return ("edge" if "source" in obj else "node", obj["id"])


def _has_review(obj):
    return any(k.startswith("shock_") and v not in (None, "") for k, v in obj["data"].items())


def _cable(obj):
    model = obj["data"].get("cable_basis")
    return (obj["data"].get("kind") != "wire" and
            not (isinstance(model, dict) and model.get("usage") in ("data", "instrument")))


def _label(obj):
    return obj["data"].get("tag") or obj.get("name") or obj["id"]


def _earth_scheme(cfg):
    return re.sub(r"^TN[ \u2013\u2011-]+", "TN-", ref(cfg, "earthing").upper())


def _conversion_boundary(node):
    return node.get("kind") in CONVERTERS and node.get("_ups_path") != "ups_bypass"


def _affirmed(data, key, reference, subject):
    confirmation = ref(data, key)
    basis = ref(data, reference)
    if confirmation == "no":
        return "fail", f"{subject} er angitt som ikke oppfylt." + (f" Grunnlag {basis}." if basis else "")
    if confirmation != "yes" or not basis:
        return "pending", f"Bekreft {subject.lower()} og angi dokumentreferanse."
    return "pass", f"{subject} dokumentert i {basis}."


def _bypass_basis(cfg, upstream, settings):
    inherited = ""
    for bypass in reversed(upstream):
        if bypass.get("_ups_path") != "ups_bypass":
            continue
        incoming = _earth_scheme(settings[_key(bypass)]) or inherited
        outgoing = _earth_scheme({"earthing": bypass["data"].get("output_earthing")})
        if ((incoming in DIRECT_AC_SCHEMES and outgoing in IT_SCHEMES)
                or (incoming in IT_SCHEMES and outgoing in DIRECT_AC_SCHEMES)
                or (incoming in DIRECT_AC_SCHEMES and outgoing in DIRECT_AC_SCHEMES
                    and (incoming == "TT") != (outgoing == "TT"))):
            return cfg, (f"{_label(bypass)}: Avklar jordingssystemet på bypassmating og utgang. "
                         "Direkte omløp gir ingen elektrisk adskillelse.")
        inherited = outgoing or incoming
    if inherited and not _earth_scheme(cfg):
        cfg = dict(cfg, earthing=inherited)
    return cfg, ""


def _bonding(obj, method):
    data = obj["data"]
    metal, bond = ref(data, "shock_metal"), ref(data, "shock_bonding")
    basis = ref(data, "shock_bonding_ref")
    label = _label(obj)
    if metal not in ("absent", "isolated", "present"):
        return "pending", f"{label}: Avklar om apparatet har berørbare ledende deler."
    if metal == "absent":
        if bond in ("via_pe", "separate"):
            return "pending", f"{label}: Avklar registrert utjevningsforbindelse når ledende deler er angitt som fraværende."
        return "pass", f"{label}: Berørbare ledende deler er angitt som fraværende."
    if metal == "isolated" and bond in ("via_pe", "separate"):
        return "pending", f"{label}: Avklar om den isolerte delen er tilkoblet utjevning."
    if method == "ads" and metal == "present":
        if bond == "none":
            return "fail", f"{label}: Utsatt ledende del mangler beskyttelsesforbindelse."
        if bond not in ("via_pe", "separate") or not basis:
            return "pending", f"{label}: Angi beskyttelsesforbindelse og referanse for den utsatte delen."
    elif method in ("insulation", "separation", "selv"):
        if bond in ("via_pe", "separate"):
            return "fail", f"{label}: Tilkoblet beskyttelsesutjevning strider mot valgt beskyttelse for denne delen."
        if metal == "present" and method == "insulation":
            return "pending", f"{label}: Avklar om delen er adskilt fra spenningsførende deler med dobbel eller forsterket isolasjon."
        if bond != "none" or not basis:
            return "pending", f"{label}: Dokumenter at den berørbare delen holdes adskilt fra beskyttelsesjord."
    elif not basis or (method == "pelv" and metal == "present" and bond not in ("none", "via_pe", "separate")):
        return "pending", f"{label}: Dokumenter hvordan den berørbare delen er beskyttet."
    choice = {"via_pe": "via kursens PE", "separate": "med egen forbindelse", "none": "uten jordforbindelse"}
    wording = choice.get(bond, "ved dokumentert isolasjon")
    return "pass", f"{label}: Beskyttelse {wording}. Grunnlag {basis}."


class _Network:
    def __init__(self, nodes, edges):
        self.nodes = {n["id"]: n for n in nodes}
        self.edges = {e["id"]: e for e in edges}
        self.incoming = {e["target"]: e for e in edges}
        self.children = defaultdict(list)
        for edge in edges:
            self.children[edge["source"]].append(edge)

    def supply(self, obj):
        """From the verification point to the upstream source or conversion output."""
        if "source" in obj:
            edges = [obj]
            here = obj["source"]
        else:
            edges = []
            here = obj["id"]
        nodes, seen = [], set()
        while here not in seen:
            seen.add(here)
            node = self.nodes[here]
            nodes.append(node)
            if (node is not obj and _conversion_boundary(node)) or here not in self.incoming:
                break
            edge = self.incoming[here]
            edges.append(edge)
            here = edge["source"]
        return nodes, edges

    def method_owner(self, obj, upstream_edges):
        if ref(obj["data"], "shock_method"):
            return obj
        if "source" in obj and self.nodes[obj["source"]]["kind"] in BOUNDARIES:
            return obj
        for edge in upstream_edges:
            if ref(edge["data"], "shock_method"):
                return edge
            if self.nodes[edge["source"]]["kind"] in BOUNDARIES:
                break
        return obj

    def downstream(self, obj):
        """Verify the entire outgoing section of the selected cable, up to equipment boundaries."""
        if "source" not in obj:
            return [], []
        edges, nodes, seen = [], [], set()
        todo = [self.nodes[obj["target"]]]
        while todo:
            node = todo.pop()
            if node["id"] in seen:
                continue
            seen.add(node["id"])
            nodes.append(node)
            if node["kind"] in BOUNDARIES:
                continue
            for edge in self.children[node["id"]]:
                if not ref(edge["data"], "shock_method"):
                    todo.append(self.nodes[edge["target"]])
                    edges.append(edge)
        return nodes, edges

    def separated_receivers(self, source_id):
        """Count sockets and electrically supplied equipment even past a distribution board."""
        todo = list(self.children[source_id])
        receivers, seen = [], {source_id}
        while todo:
            edge = todo.pop()
            node = self.nodes[edge["target"]]
            if node["id"] in seen:
                continue
            seen.add(node["id"])
            children = self.children[node["id"]]
            if (node["kind"] in ("load", "lamp", "motor", *CONVERTERS)
                    or node["kind"] == "socket" and not children):
                receivers.append(node)
            if not _conversion_boundary(node):
                todo.extend(children)
        return receivers

    def ads_signature(self, obj, settings, case):
        upstream, lead = self.supply(obj)
        downstream, onward = self.downstream(obj)
        source = upstream[-1]
        covered = {_key(part): part for part in (*upstream, *lead, *downstream, *onward)}
        design_keys = ("system", "voltage", "frequency", "earthing", "ambient_temp", "installation",
                       "standard", "standard_profile", "standard_conflict")
        output = source is not obj and _conversion_boundary(source)
        in_it_section = any(_earth_scheme(settings[key]) in IT_SCHEMES
                            for key, part in covered.items() if part is not source or not output)
        if in_it_section:
            # Energized sibling circuits contribute to leakage and can contain the other fault.
            todo = list(self.children[source["id"]])
            seen = {source["id"]}
            while todo:
                edge = todo.pop()
                node = self.nodes[edge["target"]]
                covered[_key(edge)] = edge
                covered[_key(node)] = node
                if node["id"] not in seen and not _conversion_boundary(node):
                    todo.extend(self.children[node["id"]])
                seen.add(node["id"])
        inputs = tuple(obj["data"].get(k) for k in EXTERNAL_ADS)
        electrical = []
        for key, part in sorted(covered.items()):
            cfg = {} if part is source and output else settings[key]
            it_earth = tuple(part["data"].get(k) for k in ("shock_metal", "shock_bonding", "shock_pe")) if in_it_section else ()
            electrical.append((_physical(part), tuple(cfg.get(k) for k in design_keys), it_earth))
        snapshot = (inputs, case, electrical)
        return sha256(json.dumps(snapshot, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _physical(obj):
    # Keep case-relevant electrical input apart from names, load and unrelated
    # review choices. Include the conductor models and installed device data.
    display_and_load = {"tag", "description", "course_no", "terminal_ref", "kw", "pf", "feedthrough_kw",
                        "feedthrough_pf", "existing_a", "existing_a_ref", "report_notes", "state"}
    shape = tuple(obj.get(k) for k in ("id", "kind", "source", "target", "_ups_path"))
    data = {k: v for k, v in obj["data"].items()
            if k not in display_and_load and not k.startswith(("shock_", "skip_", "_"))}
    return shape, data


def ads_binding(project, scope, ident):
    """Snapshot the active physical design that the entered ADS study covers."""
    from engineering import _active, _basis

    nodes, edges, _ = _active(project)
    network = _Network(nodes, [e for e in edges if not e.get("_ups_unused")])
    active = (network.edges if scope == "edge" else network.nodes).get(ident)
    if active is None:
        return ""
    case = project.get("settings", {}).get("scenario") or "Normal"
    return network.ads_signature(active, _basis(project, nodes, edges), case)


def _pe(edges):
    # Internal unannotated drawing links have no physical cable model. The
    # entered continuity evidence must still cover the connection end to end.
    reviewed = [edge for edge in edges if _cable(edge) or ref(edge["data"], "shock_pe")]
    if not reviewed:
        return [("pending", "Dokumenter PE-kontinuitet helt frem til beskyttelsespunktet.")]
    checked = []
    for edge in reviewed:
        status, detail = _affirmed(edge["data"], "shock_pe", "shock_pe_ref", "PE-kontinuitet")
        checked.append((status, f"{_label(edge)}: {detail}"))
    return checked


def _alternative(data, method, cfg, has_socket, receiver_count, *, ground="", supply=None):
    checks = []
    if method == "insulation":
        checks.append(_affirmed(data, "shock_insulation", "shock_insulation_ref", "Dobbel eller forsterket isolasjon"))
        if has_socket:
            checks.append(("pending", "Stikkontakten krever eget beskyttelsesgrunnlag. Bekreft kursens utførelse og bruk etter avsnitt 412.1.3."))
        return checks
    subject = ("Skillekilde og adskillelse fra andre kretser" if method == "separation" else
               f"Sikker strømkilde, kretsseparasjon og kontaktutførelse for {method.upper()}")
    checks.append(_affirmed(data, f"shock_{method}", f"shock_{method}_ref", subject))
    earth = ref(data, f"shock_{method}_earth")
    if earth not in ("isolated", "earthed"):
        checks.append(("pending", "Angi hvordan kretsens spenningsførende deler er utført mot jord."))
    elif earth == "earthed" and method != "pelv":
        checks.append(("fail", "Spenningsførende deler er angitt som jordet."))
    network = _earth_scheme(cfg)
    grounded = ground in ("neutral", "pole", "positive", "negative", "mid", "impedance") or network in (
        "TN", "TN-C", "TN-S", "TN-C-S", "TT", "DC POLJORDET", "DC MIDTPUNKTSJORDET", "IMPEDANSJORDET",
    )
    if earth == "isolated" and grounded:
        checks.append(("fail", "Angitt isolasjon fra jord strider mot aktivt nettgrunnlag."))
    if method == "pelv" and earth == "earthed" and ground == "isolated":
        checks.append(("pending", "Avklar jordforbindelsen for PELV mot registrert kildedata."))
    if method == "separation":
        if receiver_count != 1:
            checks.append(("pending", "Avsnitt 413 krever grunnlag for én forbruker. Flere forbrukere krever særskilt verifikasjon av utførelsen."))
        return checks
    system, voltage = cfg.get("system"), number(cfg, "voltage")
    if system not in ("AC1", "AC3", "DC") or not voltage:
        checks.append(("pending", "Angi nominell spenning og strømarten for ekstra lav spenning."))
    else:
        maximum = 120 if system == "DC" else 50
        checks.append(("pass" if voltage <= maximum else "fail",
                       f"{fmt(voltage)} V {'DC' if system == 'DC' else 'AC'} mot øvre grense {maximum} V i avsnitt 414."))
        if system == "DC" and supply:
            from dc_supply import source_voltage
            setting = source_voltage(supply, voltage)
            if not setting or setting > maximum and voltage <= maximum:
                checks.append(("pending", "Kontroller innstilt DC-spenning mot spenningsgrensen for ekstra lav spenning."))
        if system == "DC" and ref(data, f"shock_{method}_dc") != "yes":
            checks.append(("fail" if ref(data, f"shock_{method}_dc") == "no" else "pending",
                           "Bekreft den dokumenterte utførelsen med rippelfri likespenning."))
    return checks


def _supply_neutral(supply, settings):
    fallback = ""
    without_neutral = False
    for part in supply:
        if _conversion_boundary(part):
            neutral = ref(part["data"], "output_network_neutral")
            scheme = _earth_scheme({"earthing": part["data"].get("output_earthing")})
        else:
            neutral = ref(part["data"], "network_neutral")
            scheme = _earth_scheme(settings[_key(part)])
        if part is supply[-1] and scheme == "TN-C":
            return "PEN", without_neutral
        if neutral.upper() in ("N", "PEN"):
            return neutral.upper(), without_neutral
        if neutral.casefold() == "none":
            without_neutral = True
        if scheme == "TN-C":
            fallback = "PEN"
    return fallback, without_neutral


def _ads(data, cfg, upstream, circuit, settings, case, signature, invalid_devices):
    reference, rule = ref(data, "shock_ads_ref"), ref(data, "shock_ads_rule_ref")
    mode = ref(data, "shock_ads_mode")
    ident = ref(data, "shock_ads_device_id")
    device = next((n for n in upstream if n["id"] == ident and n["kind"] in PROTECTORS), None)
    seconds, limit = number(data, "shock_ads_time_s"), number(data, "shock_ads_limit_s")
    network = _earth_scheme(cfg)
    schemes = DIRECT_AC_SCHEMES | DIRECT_DC_SCHEMES | IT_SCHEMES
    voltage, system = number(cfg, "voltage"), cfg.get("system")
    if network not in schemes or not voltage or system not in ("AC1", "AC3", "DC"):
        return [("pending", "Angi spenningssystem, nominell spenning og jordingssystem for aktiv mating.")]
    if voltage > (1500 if system == "DC" else 1000):
        return [("pending", "Nominell spenning ligger utenfor denne lavspenningskontrollen. Vurder jordfeil etter relevant spenningsgrunnlag.")]
    source = upstream[-1]
    output = _conversion_boundary(source)
    ground = "" if output else ref(source["data"], "network_ground")
    supply_scheme = _earth_scheme({"earthing": source["data"].get("output_earthing")} if output else settings[_key(source)])
    direct = DIRECT_AC_SCHEMES | DIRECT_DC_SCHEMES
    dc_schemes = DIRECT_DC_SCHEMES | {"DC ISOLERT"}
    if ((system == "DC" and ground == "neutral")
            or (system != "DC" and (ground in ("pole", "positive", "negative", "mid") or bool({network, supply_scheme} & dc_schemes)))):
        return [("pending", "Jordreferansen ved aktiv kilde eller kursens jordingssystem strider mot strømarten.")]
    if ((network in IT_SCHEMES and (ground in ("neutral", "pole", "positive", "negative", "mid") or supply_scheme in direct))
            or (network in direct and (ground in ("isolated", "impedance") or supply_scheme in IT_SCHEMES))):
        return [("pending", "Jordreferansen ved aktiv kilde strider mot kursens jordingssystem. Avklar jordingsutførelsen.")]
    if mode not in ("overcurrent", "rcd") or not device:
        return [("pending", "Velg utkoblingsprinsipp og dokumentert aktivt oppstrøms vern.")]
    if (ref(data, "shock_ads_source_id") != source["id"]
            or ref(data, "shock_ads_case") != case):
        return [("pending", f"Knytt jordfeilstudien til aktiv kilde {source['id']} og driftsbilde {case}.")]
    if not all((reference, rule, seconds, limit)):
        return [("pending", "Angi dokumentert øvre total utkoblingstid ved jordfeil, tidsgrense og begge referansene.")]
    if ident in invalid_devices:
        return [("fail", f"{_label(device)} har dokumentert avvik i spenning eller strømart i aktiv krets.")]
    residual = {number(device["data"], k) for k in ("residual_ma", "rcd_ma")} - {None}
    if mode == "rcd":
        if system == "DC" and not output and source["data"].get("dc_mid_conductor") == "PEM":
            if network == "TN-C":
                return [("fail", "Jordfeilvern kan ikke brukes i delen med kombinert PEM.")]
            return [("pending", "Dokumenter deling av PEM i PE og M foran jordfeilvernet.")]
        neutral, without_neutral = _supply_neutral(circuit[circuit.index(device):], settings)
        if network != "TN-C" and neutral == "PEN" and without_neutral:
            return [("pending", "Dokumenter hvor separat PE er tatt ut fra PEN foran jordfeilvernet på kurs uten nøytralleder.")]
        if network == "TN-C" or neutral == "PEN":
            return [("fail", "Jordfeilvern kan ikke brukes i delen med kombinert PEN.")]
        device_type = ref(device["data"], "rcd_type").upper()
        if device_type in ("NONE", "NO", "NEI", "INGEN"):
            return [("fail", "Valgt apparat er uttrykkelig angitt uten jordfeilfunksjon.")]
        if len(residual) != 1 or not device_type:
            return [("pending", "Angi dokumentert og entydig jordfeiltype og merkeutløsestrøm IΔn for det valgte vernet.")]
    elif device["kind"] == "rcd" or ref(device["data"], "device_class").casefold() in ("rccb", "jordfeilbryter"):
        return [("fail", "Den valgte jordfeilbryteren har ingen dokumentert overstrømsfunksjon.")]
    if ref(data, "shock_ads_binding") != signature:
        return [("pending", "Bekreft at jordfeilstudien gjelder gjeldende matevei, nettdata og verninnstillinger.")]
    checks = []
    fault = "Jordfeil"
    if network in IT_SCHEMES:
        checks.append(_affirmed(data, "shock_ads_it_first", "shock_ads_it_first_ref",
                                "Beskyttelse ved første jordfeil"))
        bonding = IT_SECOND_BONDING.get(ref(data, "shock_ads_it_second_bonding"))
        if not bonding:
            return [*checks, ("pending", "Angi jordingsutførelsen som studien av andre jordfeil dekker.")]
        fault = f"Utkobling ved andre jordfeil på en annen spenningsførende leder ({bonding})"
    checks.append(("pass" if seconds <= limit else "fail",
                   f"{fault} i {network}, {_label(device)}, {case}. Total tid {fmt(seconds, 4)} s mot {fmt(limit, 4)} s. "
                   f"Dokumentasjonskontroll av jordfeilstudie {reference}. Tidskrav {rule}. "
                   "Kontroller eventuelle krav til tilleggsbeskyttelse på bruksstedet."))
    if mode == "rcd" and network == "TT":
        ra, ul = number(data, "shock_ads_tt_ra_ohm"), number(data, "shock_ads_tt_ul_v")
        if not ra or not ul:
            checks.append(("pending", "Angi jordelektrodens samlede motstand Rₐ og tillatt berøringsspenning Uₗ for TT-kontrollen."))
        else:
            touch = ra * next(iter(residual)) / 1000
            checks.append(("pass" if touch <= ul else "fail",
                           f"TT: Rₐ × IΔn = {fmt(touch, 4)} V mot tillatt {fmt(ul, 4)} V."))
    return checks


def _status(checks):
    states = {status for status, _ in checks}
    return "fail" if "fail" in states else "pending" if "pending" in states else "pass"


def _row(obj, method, checks, **values):
    scope, uid = _key(obj)
    name, clause = METHODS.get(method, ("", ""))
    return dict(scope=scope, id=uid, key="shock_protection", title=f"{TITLE} · {name}" if name else TITLE,
                status=_status(checks), detail=" ".join(detail for _, detail in checks),
                protection_method=method, protection_method_label=name,
                criterion_reference=f"{STANDARD}, avsnitt {clause}" if clause else "",
                **values)


def shock_rows(project, nodes, edges, settings, existing):
    """Evaluate configured protection and flag unassessed equipment and power cables."""
    network = _Network(nodes, [e for e in edges if not e.get("_ups_unused")])
    unavailable = {(r["scope"], r["id"]): r["status"] for r in existing
                   if r["key"] in ("scenario", "topology") and r["status"] in ("skipped", "pending", "fail")}
    invalid_devices = {r["id"] for r in existing if r["scope"] == "node"
                       and r["key"] in ("protection_system", "protection_voltage") and r["status"] == "fail"}
    conflicting_conductors = {(r["scope"], r["id"]) for r in existing
                              if r.get("phase_assignment") == "konflikt" or r.get("phase_connection") == "konflikt"}
    unknown_transfers = {r["id"] for r in existing if r["scope"] == "node"
                         and r["key"] == "ups_path" and r["status"] == "pending"}
    case = project.get("settings", {}).get("scenario") or "Normal"
    signatures = {}
    for original in (*project["nodes"], *project["edges"]):
        scope, uid = key = _key(original)
        if not (_has_review(original) or (_cable(original) if scope == "edge" else original["kind"] in METAL_OBJECTS)):
            continue
        active = (network.edges if scope == "edge" else network.nodes).get(uid)
        method = ref(original["data"], "shock_method")
        if active is None or key in unavailable:
            status = "skipped" if unavailable.get(key) == "skipped" else "pending"
            yield _row(original, method, [("pending", "Beskyttelsen krever en avklart aktiv matevei.")]) | {"status": status}
            continue
        upstream, lead = network.supply(active)
        if scope == "edge":
            circuit = [part for pair in zip(lead, upstream) for part in pair]
        else:
            circuit = [active, *(part for pair in zip(lead, upstream[1:]) for part in pair)]
        owner = network.method_owner(active, lead)
        data = owner["data"]
        method = ref(data, "shock_method")
        if method not in METHODS:
            yield _row(active, method, [("pending", "Velg beskyttelsesmetode i kursdata.")])
            continue
        if any(n["id"] in unknown_transfers for n in upstream):
            yield _row(active, method, [("pending", "Avklar aktiv matevei gjennom UPS før beskyttelsen vurderes.")])
            continue
        cfg = settings.get(key, {})
        bypass_conflict = ""
        if method == "ads":
            cfg, bypass_conflict = _bypass_basis(cfg, upstream, settings)
        source = upstream[-1]
        supply = source["data"] if source["kind"] not in CONVERTERS else {}
        ground = ref(supply, "network_ground")
        downstream, onward = network.downstream(active)
        conductor_conflict = any(_key(part) in conflicting_conductors for part in (*upstream, *lead, *downstream, *onward))
        devices = upstream[:-1]
        area = devices
        if method == "insulation" and scope == "node" and owner is active:
            # Class II equipment may itself connect to an ADS socket. Its
            # equipment insulation assessment covers the equipment alone.
            area, lead = [active], []
        pe_lead = lead
        if method == "ads":
            selected = ref(data, "shock_ads_device_id")
            for i, device in enumerate(devices):
                if device["id"] == selected and device["kind"] in PROTECTORS:
                    area = devices[:i]
                    lead = lead[:i + (scope == "edge")]
                    break
            # In TN the fault return includes the supply-side PE/PEN. TT and IT
            # may instead terminate at an installation or local earth electrode.
            if not _earth_scheme(cfg).startswith("TN"):
                pe_lead = lead
        # The documented scope can include adjoining boards, boxes and
        # terminations. A load fed through a socket never defines the socket.
        metal = [obj for obj in (*area, *downstream, *lead, *onward)
                 if obj.get("kind") in METAL_OBJECTS or ref(obj["data"], "shock_metal")]
        bond = []
        for part in metal:
            local = ref(part["data"], "shock_method")
            bond.append(_bonding(part, local if local in METHODS else method))
            if local in METHODS and local != method:
                if local == "ads":
                    bond.append(("pending", f"{_label(part)}: Avklar samvirkende beskyttelsesmetoder for samme kurs."))
                else:
                    receivers = len(network.separated_receivers(upstream[-1]["id"])) if local == "separation" else 0
                    bond.extend(_alternative(part["data"], local, settings.get(_key(part), {}),
                                             part.get("kind") == "socket", receivers, ground=ground, supply=supply))
        pe = _pe((*pe_lead, *onward)) if method == "ads" else []
        if method == "ads":
            evidence = [("pending", bypass_conflict)] if bypass_conflict else []
            if conductor_conflict:
                evidence.append(("pending", "Motstridende lederføring på kursen. Avklar fasevalg og vernets tilkobling."))
            if not evidence:
                owner_key = _key(owner)
                if owner_key not in signatures:
                    signatures[owner_key] = network.ads_signature(owner, settings, case) if ref(data, "shock_ads_binding") else "unconfirmed"
                evidence = _ads(data, cfg, upstream, circuit, settings, case, signatures[owner_key], invalid_devices)
        else:
            evidence = _alternative(data, method, cfg,
                                    any(n.get("kind") == "socket" for n in (*area, *downstream)),
                                    len(network.separated_receivers(source["id"])) if method == "separation" else 0,
                                    ground=ground, supply=supply)
        if cfg.get("standard_conflict"):
            evidence.append(("pending", cfg["standard_conflict"]))
        if scope == "node" and active["kind"] in NODE_KINDS and active not in metal:
            bond.append(_bonding(active, method))
        yield _row(active, method, [*evidence, *pe, *bond],
                   protection_basis_id=owner["id"],
                   circuit_pe_status=_status(pe) if pe else None,
                   bonding_status=_status(bond) if bond else None,
                   method_evidence_status=_status(evidence))
