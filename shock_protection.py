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
                "shock_ads_tt_ra_ohm", "shock_ads_tt_ul_v")
NODE_KINDS = {"board", "load", "lamp", "motor", "socket", "junction_box", "switch",
              "contactor", "breaker", "motor_protection", "bus_tie", "ups", "transformer",
              "inverter", "vfd"}
METAL_OBJECTS = {"board", "load", "lamp", "motor", "socket", "junction_box"}
CONVERTERS = {"ups", "transformer", "inverter", "vfd"}
PROTECTORS = {"breaker", "motor_protection"}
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
    return node["kind"] in CONVERTERS and node.get("_ups_path") != "ups_bypass"


def _affirmed(data, key, reference, subject):
    confirmation = ref(data, key)
    basis = ref(data, reference)
    if confirmation == "no":
        return "fail", f"{subject} er angitt som ikke oppfylt." + (f" Grunnlag {basis}." if basis else "")
    if confirmation != "yes" or not basis:
        return "pending", f"Bekreft {subject.lower()} og angi dokumentreferanse."
    return "pass", f"{subject} dokumentert i {basis}."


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

    def ads_signature(self, obj, cfg, case):
        upstream, lead = self.supply(obj)
        downstream, onward = self.downstream(obj)
        design_keys = ("system", "voltage", "frequency", "earthing", "standard", "standard_profile")
        inputs = tuple(obj["data"].get(k) for k in EXTERNAL_ADS)
        electrical = (
            inputs, case, tuple(cfg.get(k) for k in design_keys),
            [_physical(n) for n in (*upstream, *sorted(downstream, key=lambda n: n["id"]))],
            [_physical(e) for e in (*lead, *sorted(onward, key=lambda e: e["id"]))],
        )
        return sha256(json.dumps(electrical, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _physical(obj):
    # Keep case-relevant electrical input apart from names, load and unrelated
    # review choices. Include the conductor models and installed device data.
    display_and_load = {"tag", "description", "course_no", "terminal_ref", "kw", "pf", "feedthrough_kw",
                        "feedthrough_pf", "existing_a", "existing_a_ref", "report_notes"}
    shape = tuple(obj.get(k) for k in ("id", "kind", "source", "target"))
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
    return network.ads_signature(active, _basis(project, nodes, edges)[scope, ident], case)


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


def _alternative(data, method, cfg, has_socket, receiver_count, *, ground=""):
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
    grounded = ground in ("neutral", "pole", "mid", "impedance") or network in (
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
        if system == "DC" and ref(data, f"shock_{method}_dc") != "yes":
            checks.append(("fail" if ref(data, f"shock_{method}_dc") == "no" else "pending",
                           "Bekreft den dokumenterte utførelsen med rippelfri likespenning."))
    return checks


def _ads(data, cfg, upstream, circuit, case, signature, invalid_devices):
    reference, rule = ref(data, "shock_ads_ref"), ref(data, "shock_ads_rule_ref")
    mode = ref(data, "shock_ads_mode")
    ident = ref(data, "shock_ads_device_id")
    device = next((n for n in upstream if n["id"] == ident and n["kind"] in PROTECTORS), None)
    seconds, limit = number(data, "shock_ads_time_s"), number(data, "shock_ads_limit_s")
    network = _earth_scheme(cfg)
    schemes = ("TN", "TN-C", "TN-S", "TN-C-S", "TT", "IT", "IMPEDANSJORDET",
               "DC ISOLERT", "DC POLJORDET", "DC MIDTPUNKTSJORDET")
    if network not in schemes or not number(cfg, "voltage") or cfg.get("system") not in ("AC1", "AC3", "DC"):
        return [("pending", "Angi spenningssystem, nominell spenning og jordingssystem for aktiv mating.")]
    if mode not in ("overcurrent", "rcd") or not device:
        return [("pending", "Velg utkoblingsprinsipp og dokumentert aktivt oppstrøms vern.")]
    if (ref(data, "shock_ads_source_id") != upstream[-1]["id"]
            or ref(data, "shock_ads_case") != case):
        return [("pending", f"Knytt jordfeilstudien til aktiv kilde {upstream[-1]['id']} og driftsbilde {case}.")]
    if not all((reference, rule, seconds, limit)):
        return [("pending", "Angi dokumentert øvre total utkoblingstid ved jordfeil, tidsgrense og begge referansene.")]
    if ident in invalid_devices:
        return [("fail", f"{_label(device)} har dokumentert avvik i spenning eller strømart i aktiv krets.")]
    residual = {number(device["data"], k) for k in ("residual_ma", "rcd_ma")} - {None}
    if mode == "rcd":
        supply = circuit[circuit.index(device):]
        neutral = next((ref(obj["data"], "network_neutral").upper() for obj in supply
                        if ref(obj["data"], "network_neutral")), "")
        if network == "TN-C" or neutral == "PEN":
            return [("fail", "Jordfeilvern kan ikke brukes i delen med kombinert PEN.")]
        device_type = ref(device["data"], "rcd_type").upper()
        if device_type in ("NONE", "NO", "NEI", "INGEN"):
            return [("fail", "Valgt apparat er uttrykkelig angitt uten jordfeilfunksjon.")]
        if len(residual) != 1 or not device_type:
            return [("pending", "Angi dokumentert og entydig jordfeiltype og merkeutløsestrøm IΔn for det valgte vernet.")]
    elif ref(device["data"], "device_class").casefold() in ("rccb", "jordfeilbryter"):
        return [("fail", "Den valgte jordfeilbryteren har ingen dokumentert overstrømsfunksjon.")]
    if ref(data, "shock_ads_binding") != signature:
        return [("pending", "Bekreft at jordfeilstudien gjelder gjeldende matevei, nettdata og verninnstillinger.")]
    checks = [("pass" if seconds <= limit else "fail",
               f"Jordfeil i {network}, {_label(device)}, {case}. Total tid {fmt(seconds, 4)} s mot {fmt(limit, 4)} s. "
               f"Dokumentasjonskontroll av jordfeilstudie {reference}. Tidskrav {rule}. "
               "Kontroller eventuelle krav til tilleggsbeskyttelse på bruksstedet.")]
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
    unknown_transfers = {r["id"] for r in existing if r["scope"] == "node"
                         and r["key"] == "ups_path" and r["status"] == "pending"}
    case = project.get("settings", {}).get("scenario") or "Normal"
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
        source = upstream[-1]
        ground = ref(source["data"], "network_ground") if source["kind"] not in CONVERTERS else ""
        downstream, onward = network.downstream(active)
        devices = upstream[:-1]
        area = devices
        if method == "insulation" and scope == "node" and owner is active:
            # Class II equipment may itself connect to an ADS socket. Its
            # equipment insulation assessment covers the equipment alone.
            area, lead = [active], []
        if method == "ads":
            selected = ref(data, "shock_ads_device_id")
            for i, device in enumerate(devices):
                if device["id"] == selected and device["kind"] in PROTECTORS:
                    area = devices[:i]
                    lead = lead[:i + (scope == "edge")]
                    break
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
                                             part.get("kind") == "socket", receivers, ground=ground))
        pe = _pe((*lead, *onward)) if method == "ads" else []
        if method == "ads":
            signature = network.ads_signature(owner, settings.get(_key(owner), {}), case) if ref(data, "shock_ads_binding") else "unconfirmed"
            evidence = _ads(data, cfg, upstream, circuit, case, signature, invalid_devices)
        else:
            evidence = _alternative(data, method, cfg,
                                    any(n.get("kind") == "socket" for n in (*area, *downstream)),
                                    len(network.separated_receivers(source["id"])) if method == "separation" else 0,
                                    ground=ground)
        if cfg.get("standard_conflict"):
            evidence.append(("pending", cfg["standard_conflict"]))
        if scope == "node" and active["kind"] in NODE_KINDS and active not in metal:
            bond.append(_bonding(active, method))
        yield _row(active, method, [*evidence, *pe, *bond],
                   protection_basis_id=owner["id"],
                   circuit_pe_status=_status(pe) if pe else None,
                   bonding_status=_status(bond) if bond else None,
                   method_evidence_status=_status(evidence))
