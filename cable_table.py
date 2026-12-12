"""Project-owned cable tables, with a documented ampacity basis for every row."""

import csv
import math
import os
import tempfile
import tkinter as tk
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from engineering import resolve_settings
from field_guidance import guided_input
import cable_method_e
from cable_catalog import (
    standard_rows,
    temperature_value,
    conductor_limit,
    apply_operating_impedance,
    rating_issue,
    unrated_usage,
    configure,
    read_company,
    save_company,
    GENERAL,
    CUSTOM,
    GROUPS,
    WIRE_A1,
    WIRE_B1,
    WIRE_GROUPS,
    DRAKA,
    NEXANS,
)

FIELDS = {
    "name": "Kabeltype / betegnelse",
    "manufacturer": "Fabrikat",
    "family": "Familie",
    "cores": "Antall ledere",
    "equal_working_cores": "Like strømførende ledere uten PE/skjerm",
    "neutral_model": "N-utførelse",
    "n_area": "Dokumentert tverrsnitt N (mm²)",
    "n_rho": "Dokumentert resistivitet N (Ω·mm²/m)",
    "n_x": "Dokumentert reaktans N (Ω/km)",
    "voltage": "Merkespenning",
    "usage": "Anvendelse (power, unrated, data, instrument)",
    "method": "Tabellmetode",
    "installation": "Forlegningsmåte",
    "temperature": "Omgivelsestemperatur (°C)",
    "grouping": "Valgt gruppering",
    "cable_e_circuits": "Flest kurser per bro eller stige",
    "cable_e_clearance": "Avstand til vegg og mellom broer",
    "cable_e_spacing": "Avstand mellom kablene",
    "cable_e_support": "Underlag / bæresystem",
    "cable_e_trays": "Antall kabelbroer",
    "conductor_limit": "Maks. kontinuerlig ledertemperatur (°C)",
    "rating_status": "Temperaturstatus",
    "rating_reason": "Begrensning for Iz",
    "manual_ref": "Kilde for egen forlegning",
    "ampacity_dc": "Dokumentert strømføringsevne ved DC (A)",
    "frequency": "Frekvens for kabeldata",
    "r20": "Maks. R20 (Ω/km)",
    "r90": "Maks. R90 (Ω/km)",
    "x50": "X ved 50 Hz (Ω/km)",
    "x60": "X ved 60 Hz (Ω/km)",
    "material": "Ledermateriale",
    "area": "Tverrsnitt (mm²)",
    "ampacity": "Tabellverdi for strømføringsevne (A)",
    "factor": "Samlet korreksjonsfaktor",
    "reference": "Dokument, utgave og tabell / rad",
    "ampacity_table_ref": "Tabellgrunnlag for Iz",
    "conditions": "Installasjon og gyldighetsbetingelser",
    "rho": "Resistivitet ved drift (Ω·mm²/m)",
    "x_ohm_km": "Reaktans per leder (Ω/km)",
    "dc_rho_max": "Maks. resistivitet ved feil (Ω·mm²/m)",
}
REQUIRED = {"name", "area", "ampacity", "factor", "reference", "conditions"}
IMPEDANCE = ("rho", "x_ohm_km", "dc_rho_max")
NUMERIC = {
    "area",
    "ampacity",
    "factor",
    "cable_e_circuits", "cable_e_trays",
    "cores", "equal_working_cores", "n_area", "n_rho", "n_x",
    "ampacity_dc",
    "temperature",
    "conductor_limit",
    "r20",
    "r90",
    "x50",
    "x60",
    *IMPEDANCE,
}
DEPENDENT = {
    "mesh_op_r_km": "Dokumentert kabelmotstand i stasjonær drift",
    "ac_r_cold": "AC-motstand, kald leder",
    "ac_r_hot": "AC-motstand, varm leder",
    "ac_cable_ref": "Referanse for AC-kabeldata",
    "time": "Dokumentert brytetid",
    "time_ref": "Dokumentreferanse for brytetid",
}


def normalized(row):
    if not isinstance(row, dict):
        raise ValueError("Ugyldig kabelrad.")
    answer = {}
    unrated = row.get("usage") in ("data", "instrument", "unrated")
    required = {"name", "reference", "conditions"} if unrated else REQUIRED
    if row.get("usage") in ("data", "instrument") and row.get("ampacity") not in (
        "",
        None,
    ):
        raise ValueError(
            "Strømføringsevne for en kraftkabel kan bare brukes på en kraftkabel."
        )
    for field, label in FIELDS.items():
        value = row.get(field)
        if value is None or isinstance(value, str) and not value.strip():
            if field in required:
                raise ValueError(f"Fyll ut {label.lower()}.")
            continue
        if field in ("temperature", "conductor_limit"):
            answer[field] = temperature_value(value, label)
            continue
        if field in NUMERIC:
            try:
                value = float(str(value).strip().replace(",", "."))
            except (ValueError, TypeError, OverflowError):
                raise ValueError(f"{label} må være et tall.") from None
            if (
                not math.isfinite(value)
                or value < 0
                or value == 0
                and field not in ("x_ohm_km", "n_x")
            ):
                raise ValueError(f"Ugyldig verdi for {label.lower()}.")
            if field in ("cable_e_circuits", "cable_e_trays") and not value.is_integer():
                raise ValueError(f"{label} må være et heltall.")
        elif not isinstance(value, str) or len(value) > 2000:
            raise ValueError(f"Ugyldig tekst i {label.lower()}.")
        else:
            value = value.strip()
        answer[field] = value
    if answer.get("rating_status") and (
        answer["rating_status"] not in ("no_margin", "no_table")
        or not answer.get("rating_reason") or "ampacity" in answer
    ):
        raise ValueError("En ugyldig temperaturbasis krever begrunnelse og tom strømverdi.")
    if "ampacity" in answer and ("area" not in answer or "factor" not in answer):
        raise ValueError("Kabelrad med strømføringsevne krever tverrsnitt og faktor.")
    cores = answer.get("equal_working_cores")
    if cores is not None and (cores != int(cores) or cores > answer.get("cores", 0)):
        raise ValueError("Antall like strømførende ledere må stemme med kabelens lederantall.")
    if answer.get("neutral_model") not in (None, "same", "separate", "none"):
        raise ValueError("Ukjent N-utførelse i kabelraden.")
    if answer.get("neutral_model") == "same" and answer.get("n_area", answer.get("area")) != answer.get("area"):
        raise ValueError("Ulikt tverrsnitt for N og fase krever egne N-data.")
    if any(k in answer for k in ("n_area", "n_rho", "n_x")) and answer.get("neutral_model") != "separate":
        raise ValueError("Velg «Egne N-data» ved registrering av separat N-tverrsnitt eller impedans.")
    iz = answer.get("ampacity", 1) * answer.get("factor", 1)
    if not math.isfinite(iz) or iz <= 0:
        raise ValueError("Korrigert strømføringsevne er utenfor tallområdet.")
    return answer


def read_rows(filename):
    rows = []
    try:
        with Path(filename).open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source, delimiter=";", strict=True)
            headers = reader.fieldnames or []
            if (
                len(set(headers)) != len(headers)
                or not REQUIRED <= set(headers)
                or set(headers) - FIELDS.keys()
            ):
                raise ValueError(
                    "Ugyldige kolonneoverskrifter. Eksporter en CSV-mal fra kabeltabellen."
                )
            for row in reader:
                if None in row:
                    raise ValueError(f"For mange felt på linje {reader.line_num}.")
                try:
                    rows.append(normalized(row))
                except ValueError as exc:
                    raise ValueError(f"Linje {reader.line_num}: {exc}") from None
    except (csv.Error, UnicodeError) as exc:
        raise ValueError(f"Ugyldig semikolondelt UTF-8-fil. {exc}") from None
    return rows


def write_rows(filename, rows):
    rows = [normalized(row) for row in rows]
    target = Path(filename)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8-sig", newline="", dir=target.parent, delete=False
    ) as stream:
        temp = Path(stream.name)
    try:
        with temp.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS.keys(), delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def cable_manufacturer(row):
    """Read the brand of an installed or library product, including frozen pre-brand rows."""
    if not isinstance(row, dict):
        return ""
    if row.get("manufacturer"):
        return str(row["manufacturer"]).strip()
    reference = str(row.get("reference") or "")
    if reference.startswith("Draka Oil & Gas 2016, s. ") and DRAKA in reference:
        return "Draka"
    if reference.startswith("Nexans Installasjonskabelkatalogen 2022–2023, s. ") and NEXANS in reference:
        return "Nexans"
    return ""


def product_key(row):
    row = row or {}
    return (row.get("name"), row.get("family"), row.get("area"),
            row.get("reference"), cable_manufacturer(row))


def cable_manufacturers(project):
    try:
        company = read_company()
    except (OSError, ValueError):
        company = []
    brands = {cable_manufacturer(row) for row in
              (*standard_rows(), *company, *project.get("settings", {}).get("cable_table", []))}
    return sorted(brands - {""}, key=str.casefold)


def apply_neutral(data, old, row, electrical):
    from phase_loads import LINE_PAIRS, PHASES

    old_row = old.get("cable_basis", {})
    changed = product_key(old_row) != product_key(row)
    phase = data.get("phase") or electrical.get("phase")
    no_n = (electrical.get("system") == "DC" or electrical.get("network_neutral") == "none"
            or phase in ("LL", *LINE_PAIRS) or electrical.get("network_pair") == "LL"
            or row.get("usage") in ("data", "instrument") or row.get("neutral_model") == "none")
    one_phase = phase in ("LN", *PHASES) or electrical.get("system") == "AC1"
    cores = row.get("equal_working_cores", 0)
    same = row.get("neutral_model") == "same" or (
        row.get("neutral_model") is None and cores >= (2 if one_phase else 4))
    if not changed and not no_n and old.get("neutral_overridden"):
        return
    if changed:
        data.pop("neutral_overridden", None)
    if changed or no_n or old.get("neutral_auto"):
        for key in ("neutral_same", "neutral_area", "neutral_rho", "neutral_x_ohm_km", "neutral_auto"):
            data.pop(key, None)
    if changed or no_n:
        data.pop("neutral_iz", None)
    if changed and old.get("neutral_ref"):
        history = list(old.get("neutral_reference_history", []))
        history.append({"cable": old_row.get("name", ""), "reference": old["neutral_ref"]})
        data["neutral_reference_history"] = history
        data.pop("neutral_ref", None)
    if no_n:
        return
    if same:
        data.update(neutral_same=True, neutral_auto=True)
    elif row.get("neutral_model") == "separate":
        data.pop("neutral_same", None)
        data["neutral_auto"] = True
        for source, target in (("n_area", "neutral_area"), ("n_rho", "neutral_rho"), ("n_x", "neutral_x_ohm_km")):
            if source in row:
                data[target] = row[source]


def apply_profile(edge_data, row, electrical=None):
    """Replace material-dependent values together, preserving the drawing and unrelated checks."""
    row = normalized(row)
    result = deepcopy(edge_data)
    result.update(kind="cable", cable_basis=row)
    # The old Iz document can describe a previous installation, even for the
    # same cable geometry. A separate ampacity_rule_ref still names the criterion.
    result["ampacity_ref"] = row.get("ampacity_table_ref") or row["reference"]
    for key in ("area", "iz"):
        result.pop(key, None)
    if "area" in row:
        result["area"] = row["area"]
    if "temperature" in row:
        result["ambient_temp"] = row["temperature"]
        local = result.get("local_only_settings", [])
        if "ambient_temp" not in local:
            result["local_only_settings"] = [*local, "ambient_temp"]
    if "ampacity" in row and not rating_issue(result)[0]:
        result["iz"] = row["ampacity"] * row["factor"]
    prior = edge_data.get("cable_basis") or {}
    same_product = product_key(prior) == product_key(row)
    for field in IMPEDANCE:
        if field in row:
            result[field] = row[field]
        elif not same_product or field in prior:
            result.pop(field, None)
    # A change of conductor also changes prospective fault current and can
    # invalidate a clearing time calculated from the old cable impedance.
    replaced = any(
        edge_data.get(k) != result.get(k)
        for k in ("kind", "area", "iz", "ambient_temp", "cable_basis", *IMPEDANCE)
    )
    if replaced:
        for key in DEPENDENT:
            result.pop(key, None)
    if not same_product:
        # A measured loop and declared return geometry belong to the installed
        # conductor. Reusing them for another candidate can give a false pass.
        for k in ("loop_r_cold", "loop_r_hot", "loop_x", "loop_ref", "dc_return_path",
                  "adiabatic_k", "adiabatic_ref", "let_through_i2t"):
            result.pop(k, None)
    apply_neutral(result, edge_data, row, electrical or {})
    if product_key(row) != product_key(edge_data.get("cable_product")):
        result.pop("cable_product", None)
        result.pop("cable_context", None)
    return result


E_LAYOUT = ("cable_e_circuits", "cable_e_spacing", "cable_e_support", "cable_e_trays")
ROUTE_KEYS = {"ambient_temp", "installation", "cable_grouping", "cable_factor", "cable_factor_ref",
              "cable_extra_factor", "cable_e_clearance", *E_LAYOUT}
PRODUCT_SETTINGS = {"installation": "installation", "cable_grouping": "grouping",
                    "cable_factor": "factor", "cable_factor_ref": "manual_ref"}


@lru_cache(maxsize=1)
def _catalogue_products():
    return {product_key(row): row for row in standard_rows()}


def _legacy_product(basis):
    """Recover missing product details without replacing contrary evidence in a saved row."""
    fields = ("method", "conductor_limit", "material", "voltage", "cores", "equal_working_cores")
    saved = dict(basis)
    for key in ("area", "cores", "equal_working_cores", "conductor_limit"):
        if saved.get(key) not in (None, ""):
            try:
                saved[key] = float(str(saved[key]).replace(",", "."))
            except ValueError:
                pass  # A nonnumeric value cannot match a numeric catalogue entry.
    product = _catalogue_products().get(product_key(saved))
    if product and all(saved.get(k) in (None, "", product.get(k)) for k in fields):
        return product
    if not product and basis.get("installation") != "E":
        return None
    # An installed rating (e.g. 36 A in method E) is not the base current for
    # another table. Preserve conflicting details for review, never the rating.
    for key in ("ampacity", "ampacity_dc", "factor", "ampacity_table_ref"):
        saved.pop(key, None)
    saved.update(usage=unrated_usage(basis), rating_status="no_table",
                 rating_reason="Lagrede kabeldata samsvarer ikke med katalogen. Velg kabel på nytt.")
    return saved


def source_row(data):
    """Recover the catalogue source when an older project only saved the installed row."""
    if data.get("cable_product"):
        return data["cable_product"]
    basis = data.get("cable_basis") or {}
    if basis.get("method") in ("B4", "PVC70"):
        return _legacy_product(basis) or basis
    return basis


def rating_product(data, inherited=None):
    product = data.get("cable_product")
    if product:
        return product
    basis = data.get("cable_basis") or {}
    if basis.get("method") == "B4" and (data.get("installation") or basis.get("installation") or inherited) == "E":
        return _legacy_product(basis)
    return None


def course_installation(data, *, legacy=True):
    values = {key: data[key] for key in ROUTE_KEYS if key in data}
    basis = data.get("cable_basis") or {}
    if legacy and not data.get("cable_product"):
        if ("ambient_temp" not in values and basis.get("temperature") is not None
                and "ambient_temp" in data.get("local_only_settings", ())):
            values["ambient_temp"] = basis["temperature"]
        if (values.get("installation") or basis.get("installation")) == "E":
            for key in (*E_LAYOUT, "cable_e_clearance", "cable_extra_factor"):
                if key not in values and basis.get(key) not in (None, ""):
                    values[key] = basis[key]
        for key, old_key in PRODUCT_SETTINGS.items():
            if (key in ("cable_factor", "cable_factor_ref") and basis.get("installation") != CUSTOM):
                continue
            if key not in values and basis.get(old_key) not in ("", None):
                values[key] = basis[old_key]
    return values


def terminal_context(incoming, node, edge):
    """A converter starts a new conductor arrangement on its output."""
    conversion = node.get("kind") in ("ups", "inverter", "vfd", "transformer")
    out = {} if conversion else dict(incoming)
    for key in ("phase", "network_neutral", "network_pair"):
        value = edge["data"].get(key) or node.get("data", {}).get(("output_" if conversion else "") + key)
        if value:
            out[key] = value
    return out


def rating_context(network, data=None):
    keys = ("system", "frequency", "ambient_temp", "installation", "phase", "network_neutral", "network_pair")
    context = {k: network[k] for k in keys if network.get(k) not in ("", None)}
    if data:
        route = {k: data[k] for k in ROUTE_KEYS if data.get(k) not in (None, "")}
        if route:
            context["route"] = route
        basis = data.get("cable_basis") or {}
        if (data.get("installation") or network.get("installation") or basis.get("installation")) == "E":
            context["method_e_table"] = cable_method_e.REFERENCE
            # A cached calculation for a full product cannot validate a recovered row.
            if basis.get("method") == "B4" and not data.get("cable_product"):
                context["legacy_method_e_basis"] = True
            if network.get("voltage") is not None:
                context["voltage"] = network["voltage"]
    return context


def _positive_factor(value, label):
    try:
        number = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        number = 0
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{label} må være et positivt tall.")
    return number


def cable_network(project, edge):
    """Carry the nearest explicit N and phase configuration across a single incoming path."""
    context = dict(resolve_settings(project, "edge", edge["id"]))
    nodes = {n["id"]: n for n in project["nodes"]}
    incoming = {}
    for item in project["edges"]:
        incoming.setdefault(item["target"], []).append(item)
    current = edge
    seen = set()
    while current and current["source"] not in seen:
        node_id = current["source"]
        seen.add(node_id)
        node = nodes.get(node_id, {})
        data = node.get("data", {})
        conversion = node.get("kind") in ("ups", "inverter", "vfd", "transformer")
        for key in ("phase", "network_neutral", "network_pair"):
            value = current["data"].get(key) or data.get(("output_" if conversion else "") + key)
            if value and key not in context:
                context[key] = value
        parents = incoming.get(node_id, ())
        current = parents[0] if len(parents) == 1 and not conversion else None
    return context


def select_installed_cable(data, raw, electrical):
    from phase_loads import LINE_PAIRS, PHASES

    raw = normalized(raw)
    route = course_installation(data)
    method = raw.get("method")
    wire = method == "PVC70"
    setting = route.get("installation") or electrical.get("installation") or (
        WIRE_A1 if wire else GENERAL if method == "B4" else raw.get("installation", ""))
    grouping = route.get("cable_grouping") or (next(iter(WIRE_GROUPS)) if wire else GROUPS[0])
    if setting == "E":
        circuits = route.get("cable_e_circuits")
        grouping = f"{circuits:g} kretser" if isinstance(circuits, (int, float)) else route.get("cable_grouping", "")
    ambient = route.get("ambient_temp", electrical.get("ambient_temp", raw.get("temperature")))
    frequency = electrical.get("frequency")
    if electrical.get("system") == "DC":
        hz = 0
    else:
        try:
            hz = float(str(frequency).replace(",", "."))
            if hz.is_integer():
                hz = int(hz)
        except ValueError:
            hz = None
    factor = route.get("cable_factor")
    if factor is not None:
        factor = _positive_factor(factor, "Samlet korreksjonsfaktor")
    extra_factor = _positive_factor(route.get("cable_extra_factor", 1), "Annen korreksjonsfaktor")
    reason = str(route.get("cable_factor_ref") or "").strip()
    if method == "B4" and setting == CUSTOM and factor is None:
        issue = "Oppgi samlet korreksjonsfaktor og dokumentreferanse i kursdata."
    elif factor is not None and not reason:
        issue = "Oppgi dokumentreferanse for den egendefinerte korreksjonsfaktoren i kursdata."
    else:
        issue = ""
    phase = data.get("phase") or electrical.get("phase")
    if wire and (electrical.get("system") in ("DC", "AC1")
                 or phase in ("LN", "LL", *PHASES, *LINE_PAIRS)):
        issue = "PVC-tabellen gjelder tre belastede AC-ledere."
    unsupported = (wire and (setting not in (WIRE_A1, WIRE_B1) or grouping not in WIRE_GROUPS)
                   or method == "B4" and factor is None and (setting not in (GENERAL, CUSTOM, "E")
                       or setting == GENERAL and (grouping not in GROUPS or
                       grouping == GROUPS[-1] and raw.get("cores") == 1)))
    if unsupported:
        issue = "Valgt forlegning eller gruppering mangler tabellgrunnlag for denne kabelen."
    e_row = None
    if setting == "E" and method == "B4" and not issue:
        if factor is not None:
            issue = "En samlet faktor for B.4 kan ikke overføres til metode E. Kontroller kursens forlegning."
        else:
            try:
                e_row = cable_method_e.rated_row(raw, route, electrical, phase, ambient, hz)
            except ValueError as exc:
                issue = str(exc)
    if method not in ("B4", "PVC70") and (setting == "E" or raw.get("installation") == "E"):
        geometry = (*E_LAYOUT, "cable_e_clearance") if raw.get("cable_e_clearance") else E_LAYOUT
        if raw.get("installation") != setting or any(
            route.get(key) in (None, "") or route[key] != raw.get(key) for key in geometry
        ):
            issue = "Kabelraden mangler strømverdi for den valgte metode E-forlegningen og grupperingen."
    if method in ("B4", "PVC70"):
        if electrical.get("system") not in ("DC", "AC1", "AC3") or hz is None:
            issue = "Angi strømart og eventuell AC-frekvens på mateveien for å beregne strømføringsevnen."
        elif hz not in (0, 50, 60):
            issue = "Kabeltabellen mangler data ved mateveiens frekvens."
    if issue:
        row = {k: v for k, v in raw.items() if k not in ("ampacity", "factor", "x_ohm_km")}
        row.update(usage=unrated_usage(raw), rating_status="no_table", rating_reason=issue,
                   conditions=issue, installation=setting, grouping=grouping, temperature=ambient)
        if method == "B4":
            apply_operating_impedance(row, hz)
    else:
        if e_row is None:
            row = configure(raw, installation=CUSTOM if factor is not None and method == "B4" else setting,
                            temperature=ambient, grouping=grouping, hz=hz or 0, manual_factor=factor, manual_ref=reason)
        else:
            row = apply_operating_impedance(e_row, hz)
            row.update(grouping=grouping, **{k: route[k] for k in (*E_LAYOUT, "cable_e_clearance") if k in route})
        if factor is not None and row.get("ampacity") is not None:
            row.update(factor=factor, manual_ref=reason, installation=setting)
            if method != "B4":
                row["conditions"] += f" Samlet korreksjonsfaktor {factor:g} · {reason}."
        elif extra_factor != 1 and row.get("ampacity") is not None:
            row["factor"] *= extra_factor
            row["conditions"] += f" Annen korreksjonsfaktor {extra_factor:g}."
    result = apply_profile(data, row, electrical)
    result["cable_product"] = raw
    result.update(route)
    # A rating evaluated at an inherited temperature must follow later project edits.
    if "ambient_temp" not in route:
        result.pop("ambient_temp", None)
    hidden = [k for k in result.get("local_only_settings", []) if k not in ("ambient_temp", "installation")]
    hidden += [k for k in ("ambient_temp", "installation") if k in route]
    if hidden:
        result["local_only_settings"] = hidden
    else:
        result.pop("local_only_settings", None)
    result["cable_context"] = rating_context(electrical, result)
    return result


def update_cable_route(project, edge, old, values, edited):
    """Re-evaluate one product against the changed route before committing the draft."""
    if not set(edited) & (ROUTE_KEYS | {"phase"}):
        return values
    if not values.get("cable_basis"):
        return values
    raw = source_row(old)
    if not raw or not raw.get("reference") or not raw.get("conditions"):
        # Incomplete legacy evidence cannot recreate a rating.
        if set(edited) & ROUTE_KEYS:
            values.pop("iz", None)
            values.pop("neutral_iz", None)
        return values
    working = dict(values)
    for key, value in course_installation(old).items():
        if key not in edited:
            working.setdefault(key, value)
    layout_changed = any(working.get(k) != old.get(k) for k in (*E_LAYOUT, "cable_e_clearance") if k in edited)
    if (layout_changed or "installation" in edited) and "E" in (
        (old.get("cable_basis") or {}).get("installation"), working.get("installation")
    ):
        # A total documented for one arrangement cannot silently follow another.
        if not set(edited) & {"cable_factor", "cable_factor_ref"}:
            working.pop("cable_factor", None)
            working.pop("cable_factor_ref", None)
    working["cable_product"] = raw
    pending = dict(edge, data=working)
    trial = dict(project, edges=[pending if obj["id"] == edge["id"] else obj for obj in project["edges"]])
    result = select_installed_cable(working, raw, cable_network(trial, pending))
    if set(edited) & ROUTE_KEYS:
        if "neutral_iz" not in edited:
            result.pop("neutral_iz", None)
    return result


def _fmt(value):
    return format(value, ".8g").replace(".", ",")


def _product_details(row):
    fields = ("family", "usage", "voltage", "material", "cores", "area",
              "cable_e_circuits", "cable_e_spacing", "cable_e_support", "cable_e_trays",
              "r20", "r90", "x50", "x60", "reference")
    applications = {"power": "Kraftkabel", "instrument": "Instrumentkabel",
                    "data": "Datakabel", "unrated": "Uten oppgitt strømføringsevne"}
    rows = [(FIELDS["manufacturer"], cable_manufacturer(row) or "Ikke oppgitt")]
    for key in fields:
        if row.get(key) not in (None, ""):
            value = row[key]
            if key == "usage":
                value = applications.get(value, value)
            rows.append(("Bruksområde" if key == "usage" else FIELDS[key], value))
    ceiling = conductor_limit(row)
    if ceiling is not None:
        rows.append(("Tillatt kontinuerlig ledertemperatur (°C)", ceiling))
    return rows


def _detail_text(rows):
    return "\n".join(f"{label}   {_fmt(value) if isinstance(value, (int, float)) else value}"
                     for label, value in rows)


def show_cable_data(master, project, edge):
    """Inspect the actual chosen row and route without entering a second cable picker."""
    from circuit_fields import E_ROUTE_FIELDS, installed_cable_summary
    from native_layout import place_dialog

    data = edge["data"]
    context = cable_network(project, edge)
    product = rating_product(data, context.get("installation"))
    if product and rating_context(context, data) != data.get("cable_context"):
        try:
            data = select_installed_cable(data, product, context)
        except (TypeError, ValueError) as exc:
            messagebox.showinfo("Kabeldata", f"Kan ikke hente data for valgt forlegning. {exc}", parent=master)
            return
    basis = data.get("cable_basis") or {}
    sections = []
    if basis:
        sections.append(("Produktdata", _product_details(data.get("cable_product") or basis)))
    installed = installed_cable_summary(data, context)
    manual_fields = {"rho": FIELDS["rho"], "x_ohm_km": FIELDS["x_ohm_km"],
                     "dc_rho_max": FIELDS["dc_rho_max"],
                     "ac_r_cold": "Laveste AC-resistans per fase (Ω/km)",
                     "ac_r_hot": "Høyeste AC-resistans per fase (Ω/km)",
                     "ac_cable_ref": DEPENDENT["ac_cable_ref"],
                     "cable_extra_factor": "Annen korreksjonsfaktor"}
    installed.extend((label, data[key]) for key, label in manual_fields.items() if data.get(key) not in ("", None))
    if (data.get("installation") or context.get("installation") or basis.get("installation")) == "E":
        installed.extend((f.label, data[f.key]) for f in E_ROUTE_FIELDS if data.get(f.key) not in ("", None))
    if basis.get("ampacity_table_ref"):
        installed.append(("Tabellgrunnlag for Iz", basis["ampacity_table_ref"]))
    if basis.get("conditions"):
        installed.append(("Tabellbetingelser", basis["conditions"]))
    sections.append(("Data for kabelstrekket", installed))

    win = tk.Toplevel(master)
    win.transient(master)
    win.title("Kabeldata")
    place_dialog(win, master, (690, 510))
    body = ttk.Frame(win, padding=12)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text=basis.get("name") or data.get("tag") or edge.get("name") or edge["id"],
              font=("TkDefaultFont", 13, "bold")).pack(anchor="w", pady=(0, 6))
    close = ttk.Button(body, text="Lukk", command=win.destroy)
    close.pack(side="bottom", anchor="e", pady=(8, 0))
    content = tk.Text(body, wrap="word", font="TkDefaultFont", padx=8, pady=5, relief="flat")
    scroll = ttk.Scrollbar(body, command=content.yview)
    content.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    content.pack(fill="both", expand=True)
    content.tag_configure("heading", font=("TkDefaultFont", 10, "bold"))
    for heading, rows in sections:
        content.insert("end", heading + "\n", "heading")
        content.insert("end", _detail_text(rows) + "\n\n")
    content.configure(state="disabled")
    prev = master.grab_current()
    win.bind("<Escape>", lambda event: win.destroy())
    win.grab_set()
    close.focus_set()
    win.wait_window()
    if prev is not None and prev.winfo_exists() and master.grab_current() is None:
        prev.grab_set()


def _edit_row(parent, original):
    popup = tk.Toplevel(parent)
    popup.title("Bedriftens kabelrad")
    popup.transient(parent)
    from circuit_fields import E_ROUTE_FIELDS, METHOD_E_LABEL
    from native_layout import ScrollableForm, place_dialog
    place_dialog(popup, parent, (700, 680))
    footer = ttk.Frame(popup, padding=(10, 6))
    footer.pack(side="bottom", fill="x")
    viewport = ScrollableForm(popup)
    viewport.pack(fill="both", expand=True)
    frame = viewport.content
    frame.configure(padding=10)
    frame.columnconfigure(1, weight=1)
    entries = {}
    # Imported manufacturer rows retain read-only engineering metadata. Editing a
    # copy creates a company basis with its own manual factor.
    e_specs = {field.key: field for field in E_ROUTE_FIELDS}
    keys = (
        "name",
        "manufacturer",
        "family",
        "usage",
        "voltage",
        "cores",
        "area",
        "neutral_model",
        "n_area",
        "n_rho",
        "n_x",
        "material",
        "ampacity",
        "factor",
        "temperature",
        "installation",
        *e_specs,
        "conductor_limit",
        "reference",
        "conditions",
        "rho",
        "x_ohm_km",
        "dc_rho_max",
    )
    hints = {
        "name": ("Betegnelse i datablad", "Bruk produsentens fullstendige kabelbetegnelse, inkludert lederoppbygning."),
        "manufacturer": ("Fabrikat", "Oppgi kabelprodusenten som står i databladet."),
        "neutral_model": ("Fra kabeldatablad", "Velg dokumentert utførelse for nøytrallederen. Et tomt valg lar N stå uavklart."),
        "n_area": ("Ved egne N-data", "Angi tverrsnittet til en separat dokumentert N-leder."),
        "n_rho": ("Ved egne N-data", "Angi dokumentert resistivitet ved driftstemperaturen til N."),
        "n_x": ("Ved egne N-data", "Angi dokumentert reaktans ved kursens frekvens."),
        "family": ("Velg eller skriv familie", "Familien brukes ved filtrering og sammenligning av kabeltverrsnitt."),
        "usage": ("Velg anvendelse", "Velg kraft, signal eller instrument etter kabelens bruksområde."),
        "voltage": ("U₀/U, f.eks. 0,6/1 kV", "Angi kabelens merkespenning fra databladet, med enhet."),
        "cores": ("Antall ledere", "Angi antallet ledere i den aktuelle kabelutførelsen."),
        "area": ("Fra kabelbetegnelse", "Bruk nominelt ledertverrsnitt i mm² fra databladet."),
        "material": ("Velg ledermateriale", "Oppgi materialet i strømførende faseledere."),
        "ampacity": ("Tabellstrøm i A", "Bruk strømføringsevnen i produsentens tabell ved de angitte referansebetingelsene."),
        "factor": ("Dokumentert faktor", "Oppgi samlet korreksjonsfaktor. Velg 1 bare når tabellverdien gjelder prosjektets faktiske forhold."),
        "temperature": ("Tabellens omgivelse", "Oppgi omgivelsestemperaturen som produsentens strømverdi gjelder ved, i °C."),
        "installation": ("Forlegning i tabellen", "Velg referanseinstallasjonsmetode E når strømverdien gjelder flerlederkabel i luft."),
        "cable_e_circuits": ("Kurser per bro", "Angi største antall belastede kurser på én bro eller stige."),
        "cable_e_clearance": ("Geometri", "Ved tabell 52B-20 kreves minst 20 mm til vegg og 300 mm vertikalt mellom broer."),
        "cable_e_spacing": ("Kabelavstand i tabellen", "Velg avstanden som den dokumenterte strømføringsevnen gjelder for."),
        "cable_e_support": ("Føring i tabellen", "Velg typen bro eller stige i tabellgrunnlaget."),
        "cable_e_trays": ("Antall broer eller stiger", "Oppgi antall broer eller stiger som inngår i tabellgrunnlaget."),
        "conductor_limit": ("Fra kabeldatablad", "Bruk høyeste tillatte ledertemperatur ved kontinuerlig belastning, i °C."),
        "reference": ("Datablad, utgave og rad", "Angi kilden som dokumenterer strømføringsevnen ved valgt installasjon."),
        "conditions": ("Forlegning og temperatur", "Beskriv referanseinstallasjon, antall belastede ledere og andre betingelser for tabellverdien."),
        "rho": ("Resistivitet i Ω·mm²/m", "Bruk resistivitet ved kabelens driftstemperatur fra dokumentert grunnlag."),
        "x_ohm_km": ("Reaktans i Ω/km", "Bruk reaktans per leder ved aktuell frekvens fra kabeldata."),
        "dc_rho_max": ("Resistivitet i Ω·mm²/m", "Oppgi ledermaterialets dokumenterte resistivitet ved temperaturen brukt for minste DC-feilstrøm."),
    }
    options = {"family": ("BFOU", "RFOU", "PN", "RK", "RKK"), "cores": (1, 2, 3, 4, 5),
               "installation": (METHOD_E_LABEL, WIRE_A1, WIRE_B1, GENERAL, CUSTOM),
               "material": ("Cu", "Al"), "area": (1.5, 2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120),
               "factor": ("1",), "temperature": (30, 40, 45, 50, 60, 70, 80, 85, 90)}
    purposes = {"Kraftkabel": "power", "Strømføringsevne ikke oppgitt": "unrated", "Datakabel": "data", "Instrumentkabel": "instrument"}
    n_models = {"Samme impedans som fase": "same", "Egne N-data": "separate", "Ingen N-leder": "none"}
    e_widgets = []
    for i, key in enumerate(keys):
        label = "Bruksområde" if key == "usage" else FIELDS[key]
        caption = ttk.Label(frame, text=label)
        caption.grid(row=i, column=0, sticky="w", pady=2)
        value = cable_manufacturer(original) if key == "manufacturer" else original.get(key, "")
        if key == "installation" and value == "E":
            value = METHOD_E_LABEL
        options_by_label = purposes if key == "usage" else n_models if key == "neutral_model" else None
        if key in e_specs and e_specs[key].choices:
            options_by_label = {label: value for value, label in e_specs[key].choices if value}
        if options_by_label:
            value = next((text for text, code in options_by_label.items() if code == value), value)
        var = tk.StringVar(frame, value=value)
        entries[key] = var
        prompt, hint = hints[key]
        widget = guided_input(
            frame, var, "cable_record_" + key, name=key, width=35, label=label,
            prompt=prompt, hint=hint, choices=("", *options_by_label) if options_by_label else None,
            suggestions=tuple(_fmt(x) if isinstance(x, (int, float)) else str(x)
                              for x in options.get(key, ())), numeric=key in NUMERIC,
        )
        widget.grid(row=i, column=1, sticky="ew", pady=2)
        if key in e_specs:
            e_widgets.extend((caption, widget))
    def show_e_route(*_):
        is_e = entries["installation"].get().strip() in ("E", METHOD_E_LABEL)
        for widget in e_widgets:
            if is_e:
                widget.grid()
            else:
                widget.grid_remove()
    entries["installation"].trace_add("write", show_e_route)
    show_e_route()
    answer = None

    def save():
        nonlocal answer
        try:
            row = {k: var.get() for k, var in entries.items()}
            if row["installation"].strip() in ("E", METHOD_E_LABEL):
                row["installation"] = "E"
                for key, field in e_specs.items():
                    if field.choices and row[key]:
                        row[key] = field.read(row[key])
            else:
                for key in e_specs:
                    row.pop(key)
            row["usage"] = purposes.get(row["usage"], row["usage"])
            row["neutral_model"] = n_models.get(row["neutral_model"], row["neutral_model"])
            answer = normalized(row)
        except ValueError as exc:
            messagebox.showerror("Kontroller kabeldata", str(exc), parent=popup)
            return
        popup.destroy()

    ttk.Button(footer, text="Lagre rad", command=save).pack(side="right")
    ttk.Button(footer, text="Avbryt", command=popup.destroy).pack(side="right", padx=4)
    viewport.bind_fields()
    popup.grab_set()
    popup.wait_window()
    parent.grab_set()
    return answer


def _library(master, project=None, edge=None, *, ambient=None, manufacturer=None):
    manager = edge is None
    try:
        original = read_company()
        company = [normalized(row) for row in original]
        standard = [normalized(row) for row in standard_rows()]
        project_rows = (
            []
            if manager
            else [
                normalized(r)
                for r in project.get("settings", {}).get("cable_table", [])
            ]
        )
    except (ValueError, TypeError, OSError) as exc:
        messagebox.showerror("Kabelbibliotek", str(exc), parent=master)
        return None
    previous_grab = master.grab_current()
    win = tk.Toplevel(master)
    win.transient(master)
    win.title("Administrer kabelbibliotek" if manager else "Velg kabel")
    from native_layout import filter_grid, place_dialog, ui_font, wrap_at_width
    place_dialog(win, master, (1040, 760), (620, 480))
    body = ttk.Frame(win, padding=12)
    body.pack(expand=True, fill="both")
    body.columnconfigure(0, weight=1)
    font = ui_font(win)
    row_height = max(font.metrics("linespace") + 4,
                     int(ttk.Style(win).lookup("Treeview", "rowheight") or 26))
    body.rowconfigure(2, weight=3, minsize=row_height * 5 + 22)
    body.rowconfigure(3, weight=2)
    ttk.Label(
        body,
        text="Kabelbibliotek" if manager else "Kabelvalg",
        font=("TkDefaultFont", 16, "bold"),
    ).grid(sticky="w")
    filters = ttk.Frame(body)
    filters.grid(row=1, sticky="ew", pady=4)
    top = ttk.Frame(filters)
    top.pack(fill="x")
    edge_data = {} if manager else edge["data"]
    current_basis = edge_data.get("cable_basis", {})
    previous_search = getattr(master, "_voltverk_last_cable_name", "")
    q = tk.StringVar(value=previous_search if not manager and not current_basis and not manufacturer else "")
    family = tk.StringVar(value="Alle familier")
    origin = tk.StringVar(value="Alle kataloger")
    all_brands = "Alle fabrikater"
    brand = tk.StringVar(value=manufacturer or all_brands)
    bc = ttk.Combobox(top, name="manufacturer", textvariable=brand, state="readonly", width=14)
    search = guided_input(top, q, "filter_cable", name="product_search", width=24, prompt="Søk i kabelbetegnelse", hint="Skriv hele eller deler av betegnelsen fra kabeldatabladet.")
    fc = ttk.Combobox(top, textvariable=family, state="readonly", width=18)
    oc = ttk.Combobox(
        top,
        textvariable=origin,
        state="readonly",
        width=16,
        values=("Alle kataloger", "Standard", "Bedrift")
        if manager
        else ("Alle kataloger", "Standard", "Bedrift", "Prosjekt"),
    )
    filter_grid(top, [(ttk.Label(top, text=label), field) for label, field in (
        ("Søk i kabelbetegnelse", search), ("Fabrikat", bc), ("Kabeltype / familie", fc), ("Katalog", oc)
    )], columns=4, min_width=140)
    dims = ttk.Frame(filters)
    dims.pack(fill="x", pady=(4,0))
    conductor_filter = tk.StringVar(win, "Alle")
    area_filter = tk.StringVar(win, "Alle")
    total = tk.StringVar(win)
    def dimension(label, var, key):
        ttk.Label(dims, text=label).pack(side="left")
        choices = sorted({r[key] for r in [*standard, *company, *project_rows] if key in r})
        ttk.Combobox(dims, name=key, state="readonly", width=8, textvariable=var,
                     values=("Alle", *(_fmt(v) for v in choices))).pack(side="left", padx=(3,10))
    dimension("Ledere", conductor_filter, "cores")
    dimension("Tverrsnitt (mm²)", area_filter, "area")
    def reset_filters():
        q.set("")
        brand.set(all_brands)
        family.set("Alle familier")
        origin.set("Alle kataloger")
        conductor_filter.set("Alle")
        area_filter.set("Alle")
    ttk.Button(dims, text="Nullstill filtre", command=reset_filters).pack(side="left")
    ttk.Label(dims, textvariable=total).pack(side="right", padx=4)
    holder = ttk.Frame(body)
    holder.grid(row=2, sticky="nsew")
    columns = [("name", "Kabeltype/-lederløsning", 285), ("area", "mm²", 58)]
    if not manager:
        columns.extend([("fit", "Kabelreferanse", 126), ("overload", "Overlastvern", 108)])
    columns.extend([("voltage", "U₀/U", 86), ("ampacity", "Tabellstrøm [A]", 116), ("source", "Katalog", 80)])
    fields = [c[0] for c in columns]
    tree = ttk.Treeview(
        holder, columns=fields, show="headings", height=7, selectmode="browse"
    )
    hbar = ttk.Scrollbar(holder, orient="horizontal", command=tree.xview)
    hbar.pack(side="bottom", fill="x")
    tree.configure(xscrollcommand=hbar.set)
    scroll = ttk.Scrollbar(holder, command=tree.yview)
    scroll.pack(side="right", fill="y")
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", expand=True, fill="both")
    for key, label, width in columns:
        tree.heading(key, text=label)
        minimum = max(ui_font(tree, "Treeview.Heading").measure(label) + 16, 175 if key == "name" else 40)
        tree.column(key, width=max(width, minimum), minwidth=minimum, stretch=key == "name")
    details = ttk.Notebook(body)
    details.grid(row=3, sticky="nsew", pady=4)
    electrical = cable_network(project, edge) if edge else {}
    if ambient is not None:
        electrical["ambient_temp"] = ambient

    def detail_pane(title):
        frame = ttk.Frame(details)
        details.add(frame, text=title)
        text = tk.Text(frame, height=4, width=24, font="TkDefaultFont", wrap="word", relief="flat", padx=8, pady=4)
        bar = ttk.Scrollbar(frame, command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        return text
    screening = None
    if not manager:
        from cable_screening import CableScreening
        screening = CableScreening(project, edge, electrical)
        assessment = detail_pane("Vurdering i kursen")
        comparison = ttk.Frame(assessment.master, padding=(6, 4))
        comparison.pack(side="top", fill="x", before=assessment.master.winfo_children()[0])
        suggested = tk.StringVar(win)
        btn_min = ttk.Button(comparison, text="Vis minste kandidat", command=lambda: reveal_minimum())
        btn_min.pack(side="right", padx=4)
        hint_min = ttk.Label(comparison, textvariable=suggested, justify="left", foreground="#28505d")
        hint_min.pack(side="left", fill="x", expand=True)
        wrap_at_width(hint_min, comparison, .72, 10)
        tree.tag_configure("below", foreground="#923c25")
        tree.tag_configure("unresolved", foreground="#53646e")
    preview = detail_pane("Strømføringsevne og forlegning")
    impedance = detail_pane("Kabeldata og impedans")
    actions = ttk.Frame(body)
    actions.grid(row=4, sticky="ew")
    rating_text = tk.StringVar(win)
    if not manager:
        status_label = ttk.Label(actions, textvariable=rating_text, justify="left")
        status_label.pack(side="left")
        wrap_at_width(status_label, actions, .48, 10)
    rows = []
    result = None

    def selection():
        sel = tree.selection()
        return rows[int(sel[0])] if sel else (None, None, None)

    variants = {product_key(r): r for r in standard}
    installed_pairs = [(item["data"]["cable_basis"], item["data"]["cable_product"])
                       for item in (project or {}).get("edges", [])
                       if item["data"].get("cable_basis") and item["data"].get("cable_product")]

    def raw_row(source, row):
        if source == "Prosjekt":
            # Old project catalogues contain configured rows. The same physical
            # product can have several documented installation-specific ratings.
            for installed, product in installed_pairs:
                if installed == row:
                    return product
            if row.get("method") in ("B4", "PVC70"):
                return variants.get(product_key(row), row)
        return row

    def proposed():
        source, _, row = selection()
        return select_installed_cable(edge_data, raw_row(source, row), electrical) if row else None

    # The cable, upstream source and installation are fixed for this dialog. Only the
    # selected variant needs a full calculation; catalogue rows use the quick screen.
    indications, minimum, coordinated_minimum, selection_results = {}, {}, {}, {}
    if screening:
        for src, catalog in (("Prosjekt", project_rows), ("Bedrift", company), ("Standard", standard)):
            for idx, item in enumerate(catalog):
                candidate = raw_row(src, item)
                key = (src, idx)
                try:
                    after = select_installed_cable(edge_data, candidate, electrical)
                    fit = screening.indication(candidate, after)
                except (ValueError, KeyError):
                    indications[key] = None
                    continue
                indications[key] = fit
                if fit.sufficient_cable_reference and fit.group is not None and fit.area is not None:
                    prior = minimum.get(fit.group)
                    if prior is None or fit.area < prior[0]:
                        minimum[fit.group] = (fit.area, key)
                    if fit.qualifies and fit.overload_label == "Innen krav":
                        previous = coordinated_minimum.get(fit.group)
                        if previous is None or fit.area < previous[0]:
                            coordinated_minimum[fit.group] = (fit.area, key)

    def review(source, idx, after):
        key = (source, idx)
        fit = indications.get(key)
        if not fit:
            return "Uavklart. Grunnlaget for denne kabelvarianten er ufullstendig."
        lines = [f"{fit.label} · {fit.detail}", f"Overlastbeskyttelse · {fit.overload_label}"]
        if key not in selection_results:
            selection_results[key] = list(screening.selection_checks(after))
        if selection_results[key]:
            lines.append("Beregning med valgt kabel")
            lines.append("\n".join(f"{label} · {text}" for label, text in selection_results[key]))
        return "\n\n".join(lines)

    def reveal_minimum():
        source, idx, _ = selection()
        fit = indications.get((source, idx))
        best = (coordinated_minimum.get(fit.group) or minimum.get(fit.group)) if fit else None
        if not best:
            return
        target = next((str(i) for i, (src, j, _) in enumerate(rows) if (src, j) == best[1]), "")
        if target:
            if not tree.exists(target):
                reset_filters()
            tree.selection_set(target)
            tree.see(target)
            tree.focus(target)
            update()

    def update(*_):
        source, idx, row = selection()
        notes = "Velg en rad. Søk på navn, ledertall, spenning eller tverrsnitt."
        ready = False
        rating_text.set("")
        technical = ""
        evaluation = "Velg en kabelvariant for å se vurderingen i denne kursen."
        if row:
            tech = _product_details(row)
            tech.extend((FIELDS[k], row[k]) for k in ("rho", "x_ohm_km") if k in row)
            technical = _detail_text(tech)
            try:
                after = None if manager else proposed()
                picked = row if manager else after["cable_basis"]
                notes = (
                    picked["name"]
                    + "\n"
                    + picked["conditions"]
                    + "\n"
                    + picked["reference"]
                )
                if not manager:
                    if "ampacity" in picked:
                        rating_text.set(f"Korrigert Iz   {_fmt(picked['ampacity'] * picked['factor'])} A")
                    elif picked.get("rating_status") == "no_margin":
                        rating_text.set("Ingen termisk margin for kontinuerlig last")
                    elif picked.get("usage") not in ("data", "instrument"):
                        rating_text.set("Korrigert Iz   mangler grunnlag")
                if picked.get("rating_reason"):
                    notes = picked["name"] + "\n" + picked["rating_reason"] + "\n" + picked["reference"]
                if "ampacity" in picked:
                    notes += f"\nIz = {_fmt(picked['ampacity'])} A × {_fmt(picked['factor'])} = {_fmt(picked['ampacity'] * picked['factor'])} A."
                if not manager:
                    if after.get("neutral_same"):
                        technical += "\nN-lederens impedans følger faselederens."
                    removed = [
                        FIELDS.get(k, DEPENDENT.get(k, k))
                        for k in ("iz", "rho", "x_ohm_km", "dc_rho_max", *DEPENDENT)
                        if k in edge["data"] and k not in after
                    ]
                    if removed:
                        notes += "\nTømmes ved bytte: " + ", ".join(removed) + "."
                ready = True
                if screening:
                    try:
                        evaluation = review(source, idx, after)
                    except (ValueError, KeyError) as exc:
                        evaluation = f"Vurderingen er uavklart. {exc}"
            except (ValueError, KeyError) as exc:
                evaluation = notes = str(exc)
        if screening:
            fit = indications.get((source, idx))
            geometric = minimum.get(fit.group) if fit else None
            coordinated = coordinated_minimum.get(fit.group) if fit else None
            best = coordinated or geometric
            if geometric:
                text = f"Minste tverrsnitt ved ideell kilde er {_fmt(geometric[0])} mm²."
                if coordinated:
                    text += f" Minste som også oppfyller overlastkravene er {_fmt(coordinated[0])} mm²."
                else:
                    state = indications[geometric[1]].overload_label.lower()
                    text += f" Overlastbeskyttelse for denne kabelreferansen er {state}."
                suggested.set(text)
            elif row:
                suggested.set("Ingen sammenlignbar kandidat med dokumentert tilstrekkelig kabelreferanse.")
            else:
                suggested.set("")
            btn_min.state(["!disabled" if best and best[1] != (source, idx) else "disabled"])
            assessment.configure(state="normal")
            assessment.delete("1.0", "end")
            assessment.insert("1.0", evaluation)
            assessment.configure(state="disabled")
        impedance.configure(state="normal")
        impedance.delete("1.0", "end")
        impedance.insert("1.0", technical)
        impedance.configure(state="disabled")
        preview.configure(state="normal")
        preview.delete("1.0", "end")
        preview.insert("1.0", notes)
        preview.configure(state="disabled")
        if not manager:
            apply_btn.state(["!disabled" if ready else "disabled"])
        else:
            edit_btn.state(["!disabled" if source == "Bedrift" else "disabled"])
            del_btn.state(["!disabled" if source == "Bedrift" else "disabled"])
            clone_btn.state(["!disabled" if row else "disabled"])

    def refresh(*_, seek=None):
        nonlocal rows
        rows = [
            (src, i, row)
            for src, items in (
                ("Prosjekt", project_rows),
                ("Bedrift", company),
                ("Standard", standard),
            )
            for i, row in enumerate(items)
        ]
        brands = sorted({cable_manufacturer(r) for _, _, r in rows} - {""}, key=str.casefold)
        bc.configure(values=(all_brands, *brands))
        families = sorted({r.get("family") or "Egendefinert" for _, _, r in rows})
        fc.configure(values=("Alle familier", *families))
        tree.delete(*tree.get_children())
        words = q.get().casefold().replace("×", "x").replace(",", ".").split()
        selected = None
        for i, (src, idx, r) in enumerate(rows):
            if brand.get() != all_brands and cable_manufacturer(r) != brand.get():
                continue
            if any(var.get() != "Alle" and (k not in r or var.get() != _fmt(r[k]))
                   for var, k in ((conductor_filter,"cores"),(area_filter,"area"))):
                continue
            text = (
                (r["name"] + " " + r.get("family", "") + " " + r.get("voltage", ""))
                .casefold()
                .replace("×", "x")
                .replace(",", ".")
            )
            if src != origin.get() and origin.get() != "Alle kataloger":
                continue
            if family.get() not in (
                "Alle familier",
                r.get("family") or "Egendefinert",
            ) or not all(w in text for w in words):
                continue
            values = [r["name"], _fmt(r["area"]) if "area" in r else "—"]
            tags = ()
            if screening:
                effect = indications.get((src, idx))
                label = effect.label if effect else "Uavklart"
                values.extend((label, effect.overload_label if effect else "Uavklart"))
                if label.startswith("Under ") or label == "Ingen margin" or effect and effect.overload_label == "Avvik":
                    tags = ("below",)
                elif label == "Uavklart":
                    tags = ("unresolved",)
            values.extend((r.get("voltage", "—"), _fmt(r["ampacity"]) if "ampacity" in r else "—", src))
            tree.insert(
                "",
                "end",
                iid=str(i),
                values=values,
                tags=tags,
            )
            if seek and (r == seek or selected is None and product_key(r) == product_key(seek)):
                selected = str(i)
        total.set(f"{len(tree.get_children())} varianter")
        if selected:
            tree.selection_set(selected)
            tree.see(selected)
        update()

    def save():
        nonlocal result
        if manager:
            try:
                save_company(company, original)
            except (ValueError, OSError) as exc:
                messagebox.showerror("Lagre bedriftsbibliotek", str(exc), parent=win)
                return
            result = True
        else:
            try:
                local = proposed()
            except ValueError as exc:
                messagebox.showerror("Kabeldata", str(exc), parent=win)
                return
            if not local:
                return
            row = local["cable_basis"]
            # A case-specific correction is applied anew whenever this product
            # is selected in another course, from its original documented row.
            keep_product = (row.get("installation") == "E" or local.get("cable_factor") is not None
                            or local.get("cable_extra_factor", 1) != 1)
            catalogue_row = local["cable_product"] if keep_product else row
            result = (project_rows if catalogue_row in project_rows else [*project_rows, catalogue_row], local)
            master._voltverk_last_cable_name = row["name"]
        win.destroy()

    def edit(action):
        src, idx, row = selection()
        if action == "delete":
            if src == "Bedrift" and messagebox.askyesno(
                "Slett bedriftsrad",
                f"Slette {row['name']} fra bedriftsbiblioteket?",
                parent=win,
            ):
                company.pop(idx)
                refresh()
            return
        base = {} if action == "new" else dict(row)
        if action == "clone":
            base["name"] += " (kopi)"
        new = _edit_row(win, base)
        if not new:
            return
        if action == "edit":
            company[idx] = new
        else:
            company.append(new)
        brand.set(all_brands)
        family.set("Alle familier")
        origin.set("Bedrift")
        q.set("")
        refresh(seek=new)

    def transfer(importing):
        if importing:
            path = filedialog.askopenfilename(parent=win, filetypes=[("CSV", "*.csv")])
        else:
            path = filedialog.asksaveasfilename(
                parent=win, filetypes=[("CSV", "*.csv")], defaultextension=".csv"
            )
        if not path:
            return
        try:
            if importing:
                for row in read_rows(path):
                    if row not in company:
                        company.append(row)
                origin.set("Bedrift")
                refresh()
            else:
                write_rows(path, company)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Bedriftskatalog", str(exc), parent=win)

    if manager:
        for key, label in [
            ("new", "Ny"),
            ("edit", "Rediger"),
            ("clone", "Kopier"),
            ("delete", "Slett"),
        ]:
            btn = ttk.Button(actions, text=label, command=lambda k=key: edit(k))
            btn.pack(side="left", padx=2)
            if key == "edit":
                edit_btn = btn
            if key == "clone":
                clone_btn = btn
            if key == "delete":
                del_btn = btn
        ttk.Button(actions, text="Importer CSV", command=lambda: transfer(True)).pack(
            side="left", padx=2
        )
        ttk.Button(actions, text="Eksporter CSV", command=lambda: transfer(False)).pack(
            side="left", padx=2
        )
    apply_btn = ttk.Button(
        actions, text="Lagre bibliotek" if manager else "Bruk valgt kabel", command=save
    )
    apply_btn.pack(side="right")
    ttk.Button(actions, text="Avbryt", command=win.destroy).pack(side="right", padx=4)
    for var in (q, brand, family, origin, conductor_filter, area_filter):
        var.trace_add("write", refresh)
    tree.bind("<<TreeviewSelect>>", update)
    tree.bind(
        "<Double-1>",
        lambda e: (
            save() if not manager and not apply_btn.instate(["disabled"]) else None
        ),
    )
    refresh(seek=edge["data"].get("cable_basis") if edge else None)
    search.focus_set()
    win.bind("<Escape>", lambda e: win.destroy())
    win.grab_set()
    win.wait_window()
    if previous_grab is not None and previous_grab.winfo_exists() and master.grab_current() is None:
        previous_grab.grab_set()
    return result


def choose_cable(master, project, edge, *, ambient=None, manufacturer=None):
    return _library(master, project, edge, ambient=ambient, manufacturer=manufacturer)


def manage_cables(master):
    return _library(master)


def larger_installations(edge_data, network):
    """Evaluate larger sizes in this series with the same actual route and supply."""
    from re import search

    basis = edge_data.get("cable_basis") or {}
    # A documented override for the installed cross-section cannot qualify a different product.
    if (basis.get("method") not in ("B4", "PVC70") or
        basis.get("installation") not in (GENERAL, WIRE_A1, WIRE_B1, "E") or
        basis.get("manual_ref") or course_installation(edge_data).get("cable_factor") is not None):
        return []
    if rating_issue(edge_data)[0] or basis.get("usage") != "power" or not basis.get("area"):
        return []

    def construction(row):
        match = search(r"(.*?)\d+[Gx]\d+", row["name"])
        # Conductor with integral protective core is distinct from a current-carrying core.
        return match.group(1).strip(), "G" if "G" in match.group().split()[-1] else "x"

    if not search(r"\d+[Gx]\d+", basis["name"]):
        return []
    found = []
    for row in standard_rows():
        if not all(
            row.get(k) == basis.get(k) for k in ("method", "family", "voltage", "cores")
        ):
            continue
        if row.get("area", 0) <= basis["area"] or construction(row) != construction(
            basis
        ):
            continue
        data = select_installed_cable(edge_data, row, network)
        if data.get("iz") is not None:
            found.append(data)
    return sorted(found, key=lambda data: data["area"])


def larger_profiles(edge_data):
    """Return candidate catalogue profiles using the stored installation context."""
    basis = edge_data.get("cable_basis") or {}
    frequency = basis.get("frequency")
    network = {"ambient_temp": basis.get("temperature"), "installation": basis.get("installation"),
               "system": "DC" if frequency == "DC" else "AC3",
               "frequency": str(frequency or "").removesuffix(" Hz"), **(edge_data.get("cable_context") or {})}
    return [data["cable_basis"] for data in larger_installations(edge_data, network)]
