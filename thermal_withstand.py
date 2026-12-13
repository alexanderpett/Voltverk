"""Short-circuit energy verification, scoped to a conductor, case and installed protection."""
import hashlib
import json
from collections import defaultdict
from copy import deepcopy
from math import isclose, isfinite
import re

from engine import fmt, number, ref

PHASE = "adiabatic"
PE = "pe_adiabatic"
FIELDS = {
    PHASE: ("area", "adiabatic_k", "adiabatic_ref", "let_through_i2t", "let_through_i2t_ref"),
    PE: ("pe_area", "pe_k", "pe_thermal_ref", "pe_i2t", "pe_i2t_ref"),
}
SIEMENS = ("Siemens 5SL6, L1V30914799-01, s. 84, C20/16. "
           "https://cache.industry.siemens.com/dl/files/792/45302792/att_1130773/v1/"
           "MAN_L1V30914799-01_en_en-US.pdf#page=86")
DEVICE_RATINGS = ("equipment_ref", "icn_ka", "icn_voltage", "icn_standard", "icn_ref",
                  "icn1_ka", "icn1_voltage", "icn1_ref", "icu_ka", "icu_voltage",
                  "icu_standard", "icu_ref", "icu_ratings", "icu_frequencies_hz")


def material_row(edge, key):
    from special_checks import _roles
    d = edge["data"]
    a, k, material, energy, source = FIELDS[key]
    area, factor = number(d, a), number(d, k)
    reference, document = ref(d, material), ref(d, source)
    pe = key == PE
    missing = []
    if pe and "PE" not in _roles(d.get("earth_roles")):
        missing.append("PE-funksjon")
    if not area:
        missing.append("tverrsnitt")
    if not factor:
        missing.append("materialfaktor k")
    if not reference:
        missing.append("material- og temperaturgrunnlag")
    if not pe:
        for name in ("cable_basis", "cable_product"):
            profile = d.get(name)
            known = number(profile, "area") if isinstance(profile, dict) else None
            if area and known and not isclose(area, known, rel_tol=1e-8):
                missing.append("samsvar mellom faseleder og valgt kabeltverrsnitt")
                break
    ks = area * factor if not missing else None
    limit = ks * ks if ks else None
    if limit is not None and (not isfinite(limit) or limit <= 0):
        limit = None
        missing.append("tall innenfor beregningsområdet")
    detail = ("Mangler " + ", ".join(missing) + ". " if missing else
              f"(kS)² = ({fmt(factor)} × {fmt(area)} mm²)² = {fmt(limit)} A²s. ")
    reported = number(d, energy)
    if reported and limit and reported > limit:
        detail += (f"Oppgitt verdi {fmt(reported)} A²s overstiger lederens grense. "
                   "Bekreft at verdien gjelder denne lederen, dette vernet og feilområdet. ")
    return dict(scope="edge", id=edge["id"], key=key,
                title=("PE-leder" if pe else "Faseleder") + " · termisk holdfasthet ved kortslutning",
                status="pending", actual=None, limit=limit, unit="A²s", material_ref=reference,
                reported_i2t_a2s=reported, energy_ref=document,
                detail=detail + "Oppgi dokumentert øvre total gjennomsluppet I²t for feilområdet og bekreft grunnlaget.")


def _ranges(rows, endpoints, key, pe_return, pe_voltage):
    """Use far-end minimum and near-end maximum of the same fault and conductor pair."""
    if key == PE:
        kinds = ["LPE"]
    else:
        kinds = list(dict.fromkeys(e.get("fault_type") for e in endpoints))
        if pe_return and "LPE" not in kinds:
            kinds.append("LPE")
    bands = {}
    for r in rows:
        if r["status"] not in ("calculated", "pass"):
            continue
        if r["key"] == "ac_fault":
            kind, ka = "3P", number(r, "prospective_ka")
            low = ka * 1000 if ka else None
        elif r["key"] == "loop_fault" and r.get("bound") == "min.":
            kind, low = r.get("fault_type"), number(r, "actual")
            if kind == "LPE":
                u = number(r, "loop_voltage_v")
                if not pe_voltage or not u or not isclose(u, pe_voltage, rel_tol=.01):
                    continue
        else:
            continue
        high = number(r, "near_max_a")
        if kind in kinds and low and high and low <= high * (1 + 1e-12):
            bands[kind] = dict(min_a=low, max_a=max(low, high), source_reference=ref(r, "source_reference"),
                               voltage_v=(number(r, "loop_voltage_v") if kind != "3P" else
                                          next((e.get("loop_nominal_v") for e in endpoints if e.get("fault_type") == "3P"), None)))
    for e in endpoints:
        kind = e.get("fault_type")
        minimum = number(e, "ik_min_a")
        if kind in bands and (not e.get("connection_confirmed") or not minimum
                              or not isclose(bands[kind]["min_a"], minimum, rel_tol=1e-9)):
            bands.pop(kind, None)
    return kinds, bands


def _path(incoming, edge, source_id, device_id, aliases):
    """Bind the active route, requiring the protector in the local voltage section."""
    here = edge["target"]
    seen = set()
    path = []
    reached = False
    while here not in seen:
        seen.add(here)
        if here == source_id:
            if device_id not in seen:
                return None
            reached = True
        if segment := incoming.get(here):
            here = segment["source"]
            path.append(dict(edge=segment["id"], source=here, target=segment["target"],
                             ac_ref=ref(segment["data"], "ac_cable_ref"), loop_ref=ref(segment["data"], "loop_ref")))
        elif here in aliases:
            converter = aliases[here]
            if converter not in incoming:
                return None
            path.append(dict(converter=converter, output=here))
            here = converter
        else:
            return list(reversed(path)) if reached else None
    return None


def _duty(dev, kind, context, voltage):
    """Return published breaking ratings that apply to the selected conductors."""
    from fault_trip_evidence import _capacity, breaking_test_scope
    from protection_picker import capacity_applies

    system, hz = context["system"], context["frequency_hz"]
    poles = number(dev, "poles")
    if (kind == "LPE" and poles != 1) or (kind == "LN" and (
            poles not in (1, 2) or number(dev, "icn1_ka"))):
        # Require a documented individual-pole rating for these applications.
        _, nominal, _ = breaking_test_scope(dev, "AC1", voltage, kind)
        rating = number(dev, "icn1_ka")
        if rating and ref(dev, "icn1_ref") and capacity_applies(
                ref(dev, "icn1_voltage"), nominal, "AC1", hz, dev.get("poles")):
            return {"Icn1": rating * 1000}
        return {}
    if kind in ("LN", "LPE"):
        system = "AC1"
    elif kind == "LL" and poles != 2:
        return {}
    return {name: rating for name, mcb in (("Icn", True), ("Icu", False))
            if (rating := _capacity(dev, voltage, system, hz, mcb, kind)) is not None}


def _basis(project, row, edge, endpoints, cfg, device, kinds, bands, incoming, aliases):
    from protection_picker import IDENTITY, characteristic_data
    if not kinds or set(kinds) != set(bands) or not device or not endpoints:
        return None
    expected = cfg.get("system")
    hz = number(cfg, "frequency")
    voltage = number(cfg, "voltage")
    if expected not in ("AC1", "AC3", "DC") or not voltage or (expected != "DC" and not hz):
        return None
    source_ids = {e.get("source_node_id") for e in endpoints}
    if len(source_ids) != 1 or None in source_ids:
        return None
    if any((e.get("evidence_context") or {}).get("sustained") is False for e in endpoints):
        return None
    dev = device["data"]
    if not (ref(dev, "order_code") or ref(dev, "model")) or not (ref(dev, "equipment_ref") or ref(dev, "curve_ref")):
        return None
    root_id = next(iter(source_ids))
    path = _path(incoming, edge, root_id, device["id"], aliases)
    if not path:
        return None
    local = {"system": expected, "voltage_v": voltage, "frequency_hz": hz}
    if expected == "DC":
        if ref(dev, "operating_system") != "DC" or not ref(dev, "dc_connection_ref"):
            return None
        spec = re.match(r"([0-9]+(?:[.,][0-9]+)?)\s*V\s*DC\b", ref(dev, "icu_voltage"), flags=re.I)
        setting = bands["DC"]["voltage_v"]
        if not setting or spec and max(voltage, setting) > float(spec[1].replace(",", ".")):
            return None
        if number(dev, "dc_trip_voltage") and not isclose(number(dev, "dc_trip_voltage"), setting):
            return None
    contexts = {e["fault_type"]: dict(e.get("evidence_context") or local, fault_type=e["fault_type"])
                for e in endpoints if e.get("connection_confirmed")}
    if not contexts or any(characteristic_data(dev, ctx).get("_curve_warning") for ctx in contexts.values()):
        return None
    for kind, band in bands.items():
        context = contexts.get(kind, local)
        ratings = _duty(dev, kind, context, band["voltage_v"])
        maximum = band["max_a"]
        exceeded = [name for name, duty in ratings.items()
                    if maximum > duty and not isclose(maximum, duty, rel_tol=1e-12)]
        if not exceeded:
            continue
        limits = ", ".join(f"{name} {fmt(duty)} A" for name, duty in ratings.items())
        row["detail"] += f" {kind}: Ik,maks {fmt(maximum)} A. Dokumentert bryteevne: {limits}. "
        if len(exceeded) == len(ratings):
            row["detail"] += "Maksimal feilstrøm overstiger bryteevnen."
        else:
            row["detail"] += ("Bryteevnen avhenger av produktstandarden. "
                              "Avklar hvilken prøving som gjelder I²t-grunnlaget ved dette feilnivået.")
        return None
    meta = {k: dev[k] for k in (*IDENTITY, *DEVICE_RATINGS) if k in dev}
    settings_digest = hashlib.sha256(json.dumps(meta, ensure_ascii=False, sort_keys=True,
                                                separators=(",", ":")).encode()).hexdigest()
    return dict(case=project.get("settings", {}).get("scenario") or "Normal",
                source=root_id, device=device["id"], model=dev.get("order_code") or dev["model"],
                device_fingerprint=settings_digest, system=expected, voltage_v=voltage, frequency_hz=hz if expected != "DC" else None,
                settings={k: dev[k] for k in ("rating", "ir_a", "tr_s", "isd_a", "short_delay_s",
                          "short_i2t", "ii_a", "magnetic_setting_a") if dev.get(k) is not None},
                geometry={k: edge["data"][k] for k in ("length", "area", "adiabatic_k", "pe_area", "pe_k",
                          "earth_roles", "phase") if k in edge["data"]},
                edge=edge["id"], ends=[edge["source"], edge["target"]], path=path, role=row["key"], ranges=bands,
                phase_assignments={e["fault_type"]: e["phase_assignment"] for e in endpoints
                                   if e.get("connection_confirmed") and e.get("phase_assignment")},
                material_ref=row["material_ref"], limit=row["limit"], energy=row["reported_i2t_a2s"],
                energy_ref=row["energy_ref"])


def assess_rows(project, model, rows, settings, aliases):
    """Enrich material rows after all active-path and fault calculations have completed."""
    from special_checks import _roles
    by_edge = defaultdict(list)
    nodes = {n["id"]: n for n in model["nodes"]}
    edges = {e["id"]: e for e in model["edges"]}
    stored_edges = {e["id"]: e for e in project["edges"]}
    incoming = {e["target"]: e for e in model["edges"]}
    for r in rows:
        if r["scope"] == "edge":
            by_edge[r["id"]].append(r)
    for records in by_edge.values():
        endpoints = [r for r in records if r["key"] == "endpoint_protection"]
        device_ids = {r.get("device_id") for r in endpoints}
        device = nodes.get(next(iter(device_ids))) if len(device_ids) == 1 else None
        for row in records:
            if row["key"] not in FIELDS or row["status"] == "skipped":
                continue
            edge = edges.get(row["id"])
            stored_edge = stored_edges.get(row["id"])
            if not edge or not stored_edge:
                continue
            d, key = edge["data"], row["key"]
            cfg = settings.get(("edge", edge["id"]), {})
            from phase_loads import nominal_phase_voltage
            root = nodes.get(endpoints[0].get("source_node_id")) if endpoints else None
            pe_voltage = None
            if root:
                if cfg.get("system") == "AC1" and ref(root["data"], "network_pair") == "LN":
                    pe_voltage = number(cfg, "voltage")
                elif cfg.get("system") == "AC3":
                    pe_voltage = nominal_phase_voltage(root["data"])
            kinds, bands = _ranges(records, endpoints, key, "PE" in _roles(d.get("earth_roles")), pe_voltage)
            if cfg.get("system") == "DC":
                if key == PE:
                    row["detail"] = row["detail"].partition("Oppgi dokumentert øvre")[0] + (
                        "DC-jordfeil krever egen vurdering av jordingssystemet, feilstrømforløpet og PE. "
                        "Voltverk verifiserer bare pol–pol-feilen i DC-modellen.")
                    row["fault_ranges_a"] = {}
                    continue
                kinds, bands = ["DC"], {}
                e = next((e for e in endpoints if e.get("fault_type") == "DC"), {})
                low, high = number(e, "ik_min_a"), number(d, "dc_i2t_ik_max_a")
                maximum_ref = ref(d, "dc_i2t_ik_ref")
                device_data = device["data"] if device else {}
                row["detail"] += (" DC-kontrollen gjelder pol–pol. Oppgi dokumentert prospektiv Ik,maks ved kabelstart "
                                  "og grunnlaget for maksimalverdien.")
                if not ref(device_data, "dc_connection_ref"):
                    row["detail"] += " Dokumenter vernets DC-polkobling, polaritet og tidskonstant L/R."
                if (root and root.get("kind") in ("source", "board") and not root["id"].startswith("@output:")
                        and root["data"].get("source_type") not in ("inverter", "generator", "vfd", "converter",
                                                                   "ups", "rectifier", "dc_converter")
                        and e.get("connection_confirmed") and low and high and low <= high and maximum_ref):
                    bands["DC"] = dict(min_a=low, max_a=high, voltage_v=number(e, "source_voltage_v"),
                                       max_reference=maximum_ref, min_reference=ref(e, "source_reference"))
            row["fault_ranges_a"] = bands
            if bands:
                row["detail"] += " " + ", ".join(
                    f"{kind}: {fmt(bounds['min_a'])}–{fmt(bounds['max_a'])} A" for kind, bounds in bands.items()) + "."
            missing = [kind for kind in kinds if kind not in bands]
            if missing:
                row["detail"] += " Mangler feilstrømsområde for " + ", ".join(k.replace("LPE", "L–PE") for k in missing) + "."
            if (device and ref(device["data"], "order_code") == "5SL6316-7"
                    and ref(device["data"], "manufacturer").lower() == "siemens"
                    and device["data"].get("characteristic") == "C" and number(device["data"], "rating") == 16
                    and number(device["data"], "poles") == 3 and cfg.get("system") == "AC3"
                    and number(cfg, "voltage") == 400 and number(cfg, "frequency") in (50, 60)):
                row["product_energy_curve"] = SIEMENS
                row["detail"] += " Produktkurve for grafisk avlesning: Siemens 5SL6 C20/16, s. 84."
            if not row.get("limit") or not row.get("reported_i2t_a2s") or not row.get("energy_ref"):
                continue
            binding = _basis(project, row, stored_edge, endpoints, cfg, device, kinds, bands, incoming, aliases)
            if binding is None:
                row["detail"] += " Vern, anvendelse og hele feilområdet må være dokumentert før sammenligning."
                continue
            row["available_energy_binding"] = binding
            if stored_edge["data"].get(key + "_binding") != binding:
                row["detail"] += " Bruk «Bekreft I²t-grunnlag» i Kursdata for aktivt vern og driftsbilde."
                continue
            energy, limit = row["reported_i2t_a2s"], row["limit"]
            row.update(status="pass" if energy <= limit else "fail", actual=energy,
                       detail=(f"Øvre total gjennomsluppet I²t = {fmt(energy)} A²s. (kS)² = {fmt(limit)} A²s. "
                               f"{binding['device']} ({binding['model']}), {binding['case']}. "
                               + ", ".join(f"{k}: {fmt(v['min_a'])}–{fmt(v['max_a'])} A"
                                           for k, v in bands.items()) + ". Grunnlag: " + row["energy_ref"] + "."))


def bind_energy(edge_data, row):
    """Record explicit human confirmation after the user has seen all ranges and conditions."""
    binding = row.get("available_energy_binding")
    if row.get("key") not in FIELDS or not binding:
        raise ValueError("Fullfør energi-, vern- og feilstrømgrunnlaget før bekreftelse.")
    edge_data[row["key"] + "_binding"] = deepcopy(binding)
