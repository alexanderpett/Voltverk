"""Object-specific engineering checks for an active single-line diagram.

The motor check compares a certified tE with a documented upper total
clearing time at the same operating point. The extension calculation uses
the same nominal-voltage, longitudinal-drop assumptions as the feeder.
Earthing design evidence and conductor thermal withstand are separate checks.
"""
import math
import re
from collections import defaultdict

from engine import fmt, number, ref
from phase_loads import LINE_PAIRS, PHASES


def _result(obj, key, title, status, detail, *, actual=None, limit=None, unit="", **values):
    return dict(scope="edge" if "source" in obj else "node", id=obj["id"], key=key,
                title=title, status=status, detail=detail, actual=actual,
                limit=limit, unit=unit, **values)


def _roles(value):
    if isinstance(value, (tuple, list)):
        return {v.strip().upper() for v in value if isinstance(v, str) and v.strip()}
    return set(re.findall(r"[^\s,;+/|]+", value.upper())) if isinstance(value, str) else set()


EARTH = {
    "PE": "beskyttelsesjordleder (PE), kontinuitet og utjevningsforbindelse",
    "IS": "jordings-/skjermopplegg og separasjon for egensikre kretser",
    "IE": "instrumentjord, terminering og tilkobling til jordingssystem",
    "FE": "funksjonsjording og terminering av funksjonsjordleder",
}


def _earthing(obj):
    data = obj["data"]
    roles = _roles(data.get("earth_roles"))
    for role in sorted(roles):
        key = "earth_" + role.lower()
        if role not in EARTH:
            yield _result(obj, "earth_roles", "Jordingsfunksjon", "pending",
                          f"Ukjent funksjon {role}. Angi PE, IS, IE eller FE.")
            continue
        document = ref(data, key + "_ref")
        detail = (f"Registrert grunnlag for {EARTH[role]}: {document}. "
                  "Kontrollen gjelder at vurderingen har en dokumentreferanse."
                  if document else f"Angi dokumentreferanse for vurdering av {EARTH[role]}.")
        yield _result(obj, key, f"{role} · dokumentasjon", "pass" if document else "pending",
                      detail, actual=document or None, limit="Dokumentert vurdering")
    if "source" in obj and data.get("kind") != "wire" and (
        "PE" in roles or any(k in data for k in ("pe_area", "pe_k", "pe_i2t", "pe_thermal_ref"))
    ):
        from thermal_withstand import PE, material_row
        yield material_row(obj, PE)


def _motor(node, nodes, incoming, topology):
    data = node["data"]
    protection = ref(data, "ex_type").lower().strip()
    active = protection in ("ex e", "ex eb", "e", "eb") or any(
        k in data for k in ("ex_te_s", "ex_ia_in", "ex_trip_s", "ex_protection_id"))
    if not active:
        return None
    title = "Ex e-motor · utkobling før tE"

    def pending(detail):
        return _result(node, "ex_te", title, "pending", detail)

    if protection not in ("ex e", "ex eb", "e", "eb"):
        return pending("Bekreft utførelse Ex e eller Ex eb på motorens sertifikat.")
    # Find the actual series motor protection in the active operating state.
    device = None
    visited = set()
    current = node["id"]
    while current not in visited:
        visited.add(current)
        if current in topology:
            return pending("Matevei eller driftstilstand har uavklart topologi.")
        parents = incoming.get(current, ())
        if len(parents) > 1:
            return pending("Flere aktive foreldre. Kontroller hvilken vernkjede som forsyner motoren.")
        if not parents:
            break
        current = parents[0]["source"]
        upstream = nodes[current]
        if upstream["kind"] == "vfd":
            return pending("Frekvensomformer i mateveien. Bekreft motor–omformer–vernkombinasjon og temperaturbeskyttelse separat.")
        if upstream["kind"] in ("inverter", "ups"):
            return pending("Vekselretter eller UPS i mateveien. Dokumenter motorens beskyttelse for den aktive driftsformen separat.")
        if upstream["kind"] == "transformer" and device is None:
            return pending("Intet aktivt motorvern funnet på transformatorens sekundærside. "
                           "Vurder eventuell beskyttelse fra primærsiden separat.")
        if device is None and upstream["kind"] in ("motor_protection", "breaker"):
            device = current
    te = number(data, "ex_te_s")
    ratio = number(data, "ex_ia_in")
    trip = number(data, "ex_trip_s")
    trip_ratio = number(data, "ex_trip_ia_in")
    motor_doc = ref(data, "ex_motor_ref")
    trip_doc = ref(data, "ex_trip_ref")
    if not all((te, ratio, trip, trip_ratio, motor_doc, trip_doc)):
        return pending("Angi sertifisert tE og IA/IN, motorreferanse, dokumentert øvre total brytetid "
                       "ved det aktuelle strømforholdet samt grunnlaget for faktisk verninnstilling.")
    if not device or ref(data, "ex_protection_id") != device:
        return pending(f"Oppgi ID for vernet i brytetidsdokumentasjonen. Nærmeste aktive vern er {device or 'ukjent'}.")
    if not math.isclose(ratio, trip_ratio, rel_tol=1e-9, abs_tol=0):
        return pending(f"Motorens IA/IN = {fmt(ratio, 4)}, dokumentert brytetid gjelder IA/IN = {fmt(trip_ratio, 4)}. "
                       "Bruk samme referansestrøm og dokumentert verninnstilling.")
    margin = te - trip
    return _result(node, "ex_te", title, "pass" if trip < te else "fail",
                   f"{device} ved IA/IN = {fmt(ratio, 4)}: øvre total brytetid {fmt(trip, 4)} s. "
                   f"Sertifisert tE {fmt(te, 4)} s, tidsmargin {fmt(margin, 4)} s. "
                   f"Kriterium tvern < tE. Motor: {motor_doc}. Vern: {trip_doc}.",
                   actual=trip, limit=te, unit="s", margin_s=margin, protection_id=device)


def _section_text(data, area):
    count = number(data, "ext_cores")
    return f"{int(count)} × {fmt(area)} mm²" if count is not None else f"{fmt(area)} mm²"


def _extension_drop(node, resolved, incoming, index, topology, *, combined=False):
    data = node["data"]
    title = "Skjøtekabel · lengdegrense fra spenningsfall"

    def pending(detail):
        return _result(node, "extension", title, "pending", detail)

    supply = incoming.get(node["id"], ())
    if node["id"] in topology or len(supply) != 1:
        return pending("Krever én beregnbar aktiv matevei frem til kontakten.")
    feed = supply[0]
    feed_rows = index[("edge", feed["id"])]
    base = next((r for r in feed_rows if r.get("total_drop_pct") is not None
                 and (r["status"] != "skipped" or feed["data"].get("kind") == "wire")), None)
    if not base:
        return pending("Beregn samlet spenningsfall frem til kontakten med dimensjonerende last tilkoblet.")
    upstream = base["total_drop_pct"]
    system = resolved.get("system")
    volts = number(resolved, "voltage")
    if base.get("phase_connection") in (*PHASES, *LINE_PAIRS) and system == "AC3":
        system, volts = "AC1", number(base,"nominal_voltage")
    if system not in ("DC", "AC1", "AC3") or not volts or not isinstance(upstream, (int, float)) or not math.isfinite(upstream):
        return pending("Angi nominell spenning og system på den aktive matingen.")
    if base.get("nominal_voltage") is not None and base["nominal_voltage"] != volts:
        return pending("Spenningsgrunnlaget for mateveien avviker fra kontakten.")
    load = next((r for r in index[("node", node["id"])] if r["key"] == "load"
                 and r.get("current_a") is not None and r["status"] in ("calculated", "pass")), {})
    load_a = load.get("current_a")
    area = number(data, "ext_area")
    rho = number(data, "ext_rho")
    amps = load_a if data.get("ext_current") in (None, "") else number(data, "ext_current")
    pf = load.get("equivalent_pf") if data.get("ext_pf") in (None, "") else number(data, "ext_pf")
    if system == "DC":
        pf = 1
    x = number(data, "ext_x_ohm_km", zero=True)
    has_limit = data.get("ext_drop_limit") not in (None, "")
    limit = number(data, "ext_drop_limit", zero=True) if has_limit else number(resolved, "drop_limit", zero=True)
    basis = ref(data, "ext_ref")
    rule = basis if has_limit else ref(resolved, "drop_ref")
    if (not all((area, rho, amps, pf, basis, rule)) or pf > 1 or limit is None
            or (system != "DC" and pf < 1 and x is None)):
        return pending("Angi skjøtekabelens tverrsnitt, varm resistivitet, laststrøm, AC-effektfaktor "
                       "og reaktans ved induktiv last. Angi total spenningsfallsgrense med dokumentreferanse.")
    if not load_a or not math.isclose(amps, load_a, rel_tol=1e-4, abs_tol=1e-5):
        return pending("Skjøtekabelens driftsstrøm må samsvare med dimensjonerende last i mateveiens "
                       f"spenningsfallsberegning ({fmt(load_a, 4) + ' A' if load_a is not None else 'ukjent'}).")
    if system != "DC" and (load.get("equivalent_pf") is None
                           or not math.isclose(load["equivalent_pf"], pf, rel_tol=1e-6)):
        return pending("Angi samme induktive effektfaktor for skjøtekabelen og den dimensjonerende lasten i mateveien.")
    line_factor = math.sqrt(3) if system == "AC3" else 2
    reactive = 0 if system == "DC" else ((x or 0) / 1000) * math.sqrt((1-pf)*(1+pf))
    # Use the larger of the declared and modelled currents if display rounding differs.
    slope = line_factor * max(amps, load_a) * (rho * pf / area + reactive)
    available_v = (limit - upstream) * volts / 100
    if not math.isfinite(slope) or slope <= 0 or not math.isfinite(available_v):
        return pending("Kontroller driftsdata for skjøtekabelen.")
    maximum = max(0, available_v) / slope
    if not math.isfinite(maximum):
        return pending("Inndata overskrider beregningsområdet.")
    proposed = number(data, "ext_length", zero=True)
    if data.get("ext_length") not in (None, "") and proposed is None:
        return pending("Foreslått lengde må være et endelig, ikke-negativt tall.")
    status = ("fail" if available_v < 0 else "calculated" if proposed is None
              else "pass" if proposed <= maximum or math.isclose(proposed, maximum, rel_tol=1e-13) else "fail")
    # Round displayed maxima down. Conductor count and other criteria remain explicit in the record.
    display_length = math.floor(math.nextafter(maximum, math.inf) * 100) / 100 if maximum < 1e15 else maximum
    text = (f"Maks. {fmt(display_length)} m ved {_section_text(data, area)} etter ΔU-kriteriet. "
            f"Matevei {fmt(upstream, 4)} % av {fmt(volts)} V. Total grense {fmt(limit, 4)} %, "
            f"tilgjengelig {fmt(available_v, 4)} V. Kabel {fmt(slope, 6)} V/m ved {fmt(amps, 4)} A. "
            f"Krav: {rule}. Kabel og driftspunkt: {basis}.")
    if not combined:
        text += " Utkoblingstid, strømføringsevne og kontakt-/vernkrav vurderes separat."
    return _result(node, "extension", title, status, text,
                   actual=proposed, limit=maximum, unit="m", max_length_m=maximum,
                   ext_area_mm2=area, drop_limit_pct=limit, basis_drop_pct=upstream,
                   voltage_basis=volts, criterion="voltage_drop", criterion_label="ΔU")


def _socket_fault_path(node, wanted, incoming, nodes, index, topology):
    """Follow ideal internal links only when retrieving the socket loop.

    A more distant protective device may supply the extension, but impedance
    beyond an incomplete cable or on the input side of a converter is unusable.
    """
    here = node["id"]
    visited = set()
    device = None
    station = None
    inspect_loop = True

    def get_row(scope, ident):
        return next((r for r in index[(scope, ident)]
                     if r["key"] in ("loop_fault", "fault")
                     and r.get("fault_type") == wanted and r["status"] in ("calculated", "pass")
                     and (wanted == "DC" or r.get("bound") == "min.")
                     and r.get("min_loop_voltage_v") is not None), None)

    while here not in visited:
        visited.add(here)
        if here in topology:
            return None, None
        component = nodes[here]
        if component["kind"] in ("vfd", "ups", "inverter", "transformer"):
            # Motor/transformer primary protection does not certify the outlet side.
            break
        if device is None and component["kind"] in ("breaker", "motor_protection"):
            device = here
        if inspect_loop and station is None:
            station = get_row("node", here)
        parents = incoming.get(here, ())
        if len(parents) != 1:
            break
        link = parents[0]
        if inspect_loop and link["data"].get("kind") != "wire":
            station = station or get_row("edge", link["id"])
            inspect_loop = False
        here = link["source"]
    return station, device


def _fault_length(v_min, trip_a, r0, x0, r_per_m, x_per_m):
    """Solve |Zsocket + l·Zcable/m| <= Umin/Ia, including non-collinear R/X."""
    allowed = v_min / trip_a
    zm = math.hypot(r_per_m, x_per_m)
    z0 = math.hypot(r0, x0)
    if not all(math.isfinite(v) and v > 0 for v in (allowed, zm, z0)):
        raise ValueError("Ugyldig impedansgrunnlag for lengdeberegningen.")
    if z0 > allowed and not math.isclose(z0, allowed, rel_tol=1e-13):
        return 0.0, False
    if z0 >= allowed:
        return 0.0, True
    # Scale the quadratic to eliminate cancellation when the outlet already
    # lies close to the maximum impedance. Direction cosines are bounded.
    norm = z0 / allowed
    gap = (1 - norm) * (1 + norm)
    projection = (r0 / allowed) * (r_per_m / zm) + (x0 / allowed) * (x_per_m / zm)
    length = (gap / (math.sqrt(projection * projection + gap) + projection)) * allowed / zm
    if not math.isfinite(length):
        raise ValueError("Tallområdet for beregnet kabelgrense er overskredet.")
    return length, True


def _extension_fault(node, resolved, incoming, index, topology, nodes):
    data = node["data"]
    title = "Skjøtekabel · lengdegrense fra minste feilstrøm"

    def pending(text):
        return _result(node, "extension", title, "pending", text)

    wanted = ref(data, "ext_fault_kind")
    system = resolved.get("system")
    valid = {"DC": {"DC"}, "AC1": {"LL", "LN", "LPE"}, "AC3": {"LL", "LN", "LPE"}}
    if not isinstance(system, str) or wanted not in valid.get(system, set()):
        return pending("Velg en metallisk feiltype som samsvarer med kontaktens system og den aktive sløyfestudien.")
    station, device = _socket_fault_path(node, wanted, incoming, nodes, index, topology)
    if station is None:
        return pending(f"Mangler aktiv minste feilsløyfe {wanted} frem til kontakten. "
                       "Angi dokumentert øvre sløyfeimpedans og minste drivspenning i forsyning og kabler.")
    target_device = ref(data, "ext_fault_protection_id")
    if not device or device != target_device:
        return pending(f"Bekreft samme vern i garantien og aktiv matevei. Aktivt vern: {device or 'ukjent'}.")
    area = number(data, "ext_area")
    r_km = number(data, "ext_fault_r_km")
    x_km = 0 if wanted == "DC" else number(data, "ext_fault_x_km", zero=True)
    trip_a, trip_s = number(data, "ext_fault_trip_a"), number(data, "ext_fault_trip_s")
    doc = ref(data, "ext_fault_trip_ref")
    cable_ref = ref(data, "ext_ref")
    explicit = data.get("ext_fault_time_limit") not in (None, "")
    time_limit = number(data, "ext_fault_time_limit") if explicit else number(resolved, "time_limit")
    rule = ref(data, "ext_fault_rule_ref") if explicit else ref(resolved, "time_rule_ref")
    if not all((area, r_km, trip_a, trip_s, doc, cable_ref, time_limit, rule)) or x_km is None:
        return pending("Angi tverrsnitt, varm sløyfemotstand inklusive retur og AC-sløyfereaktans for "
                       "skjøtekabelen, samt dokumentert strømterskel og øvre total brytetid for valgt vern. "
                       "Angi tidsgrense og kravreferanse.")
    if trip_s > time_limit:
        return pending(f"Garantien gir {fmt(trip_s, 4)} s fra {fmt(trip_a)} A. Tidskravet er "
                       f"{fmt(time_limit, 4)} s ({rule}). Dokumenter et garantert punkt som dekker kravet.")
    r0 = number(station, "loop_r_ohm", zero=True)
    x0 = number(station, "loop_x_ohm", zero=True)
    voltage = number(station, "min_loop_voltage_v")
    if None in (r0, x0, voltage):
        return pending("Mangler numerisk sløyfe-R/X eller drivspenning ved kontakten.")
    try:
        maximum, feasible = _fault_length(voltage, trip_a, r0, x0, r_km / 1000, x_km / 1000)
    except ValueError as exc:
        return pending(str(exc))
    proposed = number(data, "ext_length", zero=True)
    if data.get("ext_length") not in (None, "") and proposed is None:
        return pending("Foreslått lengde må være et endelig, ikke-negativt tall.")
    assumptions = ref(station, "dc_model_assumptions")
    if assumptions:
        status = "calculated" if proposed is None else "pending"
    else:
        status = ("fail" if not feasible else "calculated" if proposed is None else
                  "pass" if proposed <= maximum or math.isclose(proposed, maximum, rel_tol=1e-13) else "fail")
    display = math.floor(math.nextafter(maximum, math.inf) * 100) / 100 if maximum < 1e15 else maximum
    info = (f"Maks. {fmt(display)} m ved {_section_text(data, area)} etter Ik,min-kriteriet. " if feasible else
            "Strømterskelen nås ikke ved selve kontakten. Ingen lengde tilfredsstiller kriteriet. ")
    info += (f"{wanted}, Umin {fmt(voltage, 4)} V. Sløyfe før skjøtekabel "
             f"{fmt(r0, 6)} + j{fmt(x0, 6)} Ω ({station.get('source_reference', '')}). "
             f"Varm forlengelsessløyfe {fmt(r_km, 5)} + j{fmt(x_km, 5)} Ω/km ({cable_ref}). "
             f"{device}: garantert øvre total brytetid {fmt(trip_s, 4)} s fra {fmt(trip_a)} A "
             f"i hele aktuelt feilstrømområde ({doc}), tillatt {fmt(time_limit, 4)} s ({rule}). ")
    info += assumptions or "Gjelder metallisk feil med dokumentert returvei."
    info += " Strømføringsevne, temperaturholdfasthet og kontaktkrav vurderes separat."
    return _result(node, "extension", title, status, info, actual=proposed, limit=maximum, unit="m",
                   max_length_m=maximum, ext_area_mm2=area, criterion="minimum_fault_current",
                   criterion_label="Ik,min", min_loop_voltage_v=voltage, fault_kind=wanted,
                   guaranteed_trip_a=trip_a, source_r_ohm=r0, source_x_ohm=x0, feasible=feasible)


def _selected_extension(node, resolved, incoming, index, topology, nodes):
    selection = node["data"].get("ext_criteria") or "drop"
    if selection == "drop":
        return _extension_drop(node, resolved, incoming, index, topology)
    if selection not in ("fault", "both"):
        return _result(node, "extension", "Skjøtekabel · kriterier", "pending", "Velg gyldige lengdekriterier.")
    fault = _extension_fault(node, resolved, incoming, index, topology, nodes)
    if selection == "fault":
        return fault
    drop = _extension_drop(node, resolved, incoming, index, topology, combined=True)
    title = "Skjøtekabel · spenningsfall og minste feilstrøm"
    text = drop["detail"] + " " + fault["detail"]
    statuses = {drop["status"], fault["status"]}
    if "max_length_m" not in drop or "max_length_m" not in fault:
        return _result(node, "extension", title, "fail" if "fail" in statuses else "pending",
                       "Samlet lengdegrense uavklart. " + text, criterion_label="ΔU + Ik,min")
    max_drop, max_fault = drop["max_length_m"], fault["max_length_m"]
    smallest = min(max_drop, max_fault)
    governs = "ΔU" if max_drop <= max_fault else "Ik,min"
    status = next(status for status in ("fail", "pending", "pass", "calculated") if status in statuses)
    return _result(node, "extension", title, status, f"Dimensjonerende kriterium: {governs}. " + text,
                   actual=drop["actual"], limit=smallest, unit="m", max_length_m=smallest,
                   max_voltage_drop_m=max_drop, max_fault_m=max_fault, ext_area_mm2=drop["ext_area_mm2"],
                   criterion="voltage_drop_and_minimum_fault_current", criterion_label="ΔU + Ik,min",
                   governing_criterion=governs, basis_drop_pct=drop["basis_drop_pct"],
                   fault_kind=fault["fault_kind"], guaranteed_trip_a=fault["guaranteed_trip_a"])


def _extension(node, resolved, incoming, index, topology, nodes):
    data = node["data"]
    count = number(data, "ext_cores")
    if data.get("ext_cores") not in (None, "") and (count is None or not count.is_integer()):
        return _result(node, "extension", "Skjøtekabel · kabelbetegnelse", "pending",
                       "Ledertallet i kabelbetegnelsen må være et positivt heltall.")
    row = _selected_extension(node, resolved, incoming, index, topology, nodes)
    if count is not None:
        row["ext_cores"] = int(count)
    return row


def _nek_small_wiring(edge, settings):
    """Flag possible national limits while the circuit uses the general IEC rule."""
    area = number(edge["data"], "area")
    if (edge["data"].get("kind") == "wire" or area is None or area > 4
            or not settings.get("criterion_scope")):
        return None
    if not re.search(r"(?:^|[;\n])\s*NEK\s+400\b", ref(settings, "standard"), re.IGNORECASE):
        return None
    return _result(
        edge, "nek_small_wiring", "NEK 400 · overbelastning for små tverrsnitt", "pending",
        "Avklar særkrav i valgt NEK 400-utgave ut fra ledermateriale, isolasjon, "
        "forlegning og anleggsdelens dokumenterte bruk. Kontroller eventuell grense "
        "for vernets merkestrøm og bruk en egen I₂-grense med kravreferanse der den gjelder.",
        actual=area, unit="mm²",
    )


def supplemental(project, rows, settings_map):
    """Return specialty rows for active objects. Leave disabled checks explicit."""
    nodes = {n["id"]: n for n in project["nodes"]}
    incoming = defaultdict(list)
    for edge in project["edges"]:
        incoming[edge["target"]].append(edge)
    index = defaultdict(list)
    topology = set()
    for row in rows:
        index[(row["scope"], row["id"])].append(row)
        if (row["scope"] == "node" and row["key"] in ("scenario", "topology")
                and row["status"] in ("pending", "skipped", "fail")):
            topology.add(row["id"])
    out = []
    disabled = project.get("settings", {}).get("disabled_checks") or []
    for obj in (*nodes.values(), *project["edges"]):
        scope = "edge" if "source" in obj else "node"
        settings = settings_map.get((scope, obj["id"]), {})
        results = list(_earthing(obj))
        if scope == "edge":
            if row := _nek_small_wiring(obj, settings):
                results.append(row)
        if obj.get("kind") == "motor":
            motor = _motor(obj, nodes, incoming, topology)
            if motor:
                results.append(motor)
        if obj.get("kind") == "socket":
            results.append(_extension(obj, settings, incoming, index, topology, nodes))
        for row in results:
            key = row["key"]
            if key in disabled or obj["data"].get("skip_" + key) is True:
                row = _result(obj, key, row["title"], "skipped", "Utelatt i kontrollvalget.")
            out.append(row)
    return out
