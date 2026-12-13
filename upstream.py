"""Upstream fault levels. Currents are RMS kA. Source impedances are ohms."""

import re
import tkinter as tk
from copy import deepcopy
from math import hypot, isclose, isfinite, sqrt
from tkinter import ttk

from field_guidance import guided_input
from dc_supply import DC_GROUND, DC_POWER_KEYS, MID_CONDUCTOR, psu_count, source_voltage, wiring_error
from equipment_types import source_kind, source_caption

TYPES = {
    "3P": "Trefaset kortslutning · Ik3p",
    "LL": "Kortslutning L–L · Ik2p",
    "LN": "Kortslutning L–N · Ik1p",
    "LPE": "Jordfeil L–PE",
}
SYSTEMS = {"AC3": "Trefase AC", "AC1": "Enfase AC"}
MODES = {"ik": "Ik og cos φ", "rx": "R og X"}
CASES = (("max", "Største feilstrøm"), ("min", "Minste feilstrøm"))


def numeric(raw, label, *, allow_zero=False):
    if raw is None or str(raw).strip() == "":
        return None
    try:
        value = float(str(raw).strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"{label} må være et tall.") from None
    if not isfinite(value) or value < 0 or (not allow_zero and value == 0):
        raise ValueError(f"Ugyldig verdi for {label}.")
    return value


# A named template represents an explicitly configured source, not a property
# inferred for all networks with the same earthing designation.
NETWORK_SYSTEMS = {**SYSTEMS, "DC": "Likestrøm"}
SECONDARY = {
    "": "Uavklart",
    "Y": "Stjerne (Y)",
    "D": "Trekant (Δ)",
    "Z": "Sikksakk (Z)",
}
NEUTRALS = {
    "": "Uavklart",
    "N": "N fremført",
    "PEN": "PEN fremført",
    "none": "Ingen N/PEN fremført",
}
GROUND = {
    "": "Uavklart",
    "neutral": "Direkte jordet nøytralpunkt",
    "isolated": "Isolert",
    "impedance": "Jordet gjennom impedans",
}
PAIRS = {"": "Uavklart", "LL": "L–L", "LN": "L–N"}
SCHEMES = (
    "TN-S",
    "TN-C",
    "TN-C-S",
    "TT",
    "IT",
    "Impedansjordet",
)
CUSTOM = "Egendefinert"


def _ac3(volts, earth, ground, secondary="", neutral="none"):
    return {
        "system": "AC3",
        "voltage": volts,
        "earthing": earth,
        "network_ground": ground,
        "network_secondary": secondary,
        "network_neutral": neutral,
    }


def _dc(volts, scheme, ground, mid="none"):
    return dict(system="DC", voltage=volts, earthing=scheme, network_ground=ground, dc_mid_conductor=mid)


NETWORK_PRESETS = {
    "230 V IT · 3L + PE": _ac3(230, "IT", "isolated"),
    "400 V TN-S · 3L + N + PE": _ac3(400, "TN-S", "neutral", "Y", "N"),
    "400 V TN-C · 3L + PEN": _ac3(400, "TN-C", "neutral", "Y", "PEN"),
    "400 V TN-C-S · etter PEN-deling": _ac3(400, "TN-C-S", "neutral", "Y", "N"),
    "400 V TT · 3L + N + PE": _ac3(400, "TT", "neutral", "Y", "N"),
    "690 V IT · 3L + PE": _ac3(690, "IT", "isolated"),
    "690 V TN-S · 3L + PE": _ac3(690, "TN-S", "neutral", "Y"),
    "6,6 kV · impedansjordet stjerne": _ac3(6600, "Impedansjordet", "impedance", "Y"),
    "11 kV · impedansjordet stjerne": _ac3(11000, "Impedansjordet", "impedance", "Y"),
    "230 V IT · enfase L–L": {
        "system": "AC1",
        "voltage": 230,
        "earthing": "IT",
        "network_ground": "isolated",
        "network_pair": "LL",
        "network_neutral": "none",
    },
    "230 V TN-S · enfase L–N": {
        "system": "AC1",
        "voltage": 230,
        "earthing": "TN-S",
        "network_ground": "neutral",
        "network_pair": "LN",
        "network_neutral": "N",
    },
    "24 V DC IT · isolert": _dc(24, "IT", "isolated"),
    "24 V DC TN-S · L− til jord": _dc(24, "TN-S", "negative"),
    "48 V DC TN-S · L+ til jord (telekom)": _dc(48, "TN-S", "positive"),
    "110 V DC IT · isolert": _dc(110, "IT", "isolated"),
    "220 V DC TN-S · jordet midtpunkt, M": _dc(220, "TN-S", "mid", "M"),
    "24 V DC TT · L− til jord": _dc(24, "TT", "negative"),
}
# Retain old profiles without inferring polarity, conductor routing or an unknown TN/TT system.
LEGACY_DC_PRESETS = {
    "110 V DC · isolert": dict(system="DC", voltage=110, earthing="DC isolert", network_ground="isolated"),
    "24 V DC · poljordet": dict(system="DC", voltage=24, earthing="DC poljordet", network_ground="pole"),
}
NETWORK_KEYS = (
    "system",
    "voltage",
    "earthing",
    "network_ground",
    "network_secondary",
    "network_neutral",
    "network_pair",
    "network_vector_group",
    "ln_voltage",
    "network_reference",
    "network_profile",
    "network_motor_delta_v",
    "network_motor_star_v",
    "dc_mid_conductor",
)
ELECTRICAL_KEYS = (*NETWORK_KEYS[:9], "frequency", "source_type", "dc_mid_conductor", "dc_set_voltage", "dc_psu_count")


def _v(v):
    return f"{v:.4g}".replace(".", ",") + " V"


def motor_connection_text(voltage, delta, star):
    """Plate voltages are rated *line* voltages at the specified running connections."""
    if not voltage or not delta or not star:
        return "Driftskobling krever motorens merkeverdier for Δ og Y."
    if not isclose(star / delta, sqrt(3), rel_tol=0.02):
        return "Merkeverdiene beskriver ikke et vanlig Δ/Y-par for samme vikling. Følg koblingsskjemaet."
    if isclose(voltage, delta, rel_tol=1e-9):
        return f"Merkeplate Δ {_v(delta)} / Y {_v(star)}: Δ i drift ved {_v(voltage)}."
    if isclose(voltage, star, rel_tol=1e-9):
        return f"Merkeplate Δ {_v(delta)} / Y {_v(star)}: Y i drift ved {_v(voltage)}."
    return f"Nominelt nettnivå {_v(voltage)} samsvarer ikke med oppgitte Δ/Y-linjespenninger."


def vector_group_text(group):
    """Read the common IEC two-winding group notation; custom groups remain documentary."""
    m = re.fullmatch(r"([DYZ])(N)?([dyz])(n)?([0-9]|1[01])", group)
    if not m:
        return (
            "Koblingsgruppe " + group + "; tolk etter merkeskilt og tilkoblingsskjema."
        )
    shapes = {"D": "trekant", "Y": "stjerne", "Z": "sikksakk"}
    hv, hn, lv, ln, clock = m.groups()
    return (
        f"{group}: høyspenning {shapes[hv]}"
        + (" med utført nøytralpunkt" if hn else "")
        + f", lavspenning {shapes[lv.upper()]}"
        + (" med utført nøytralpunkt" if ln else "")
        + f", klokketall {clock}."
    )


def network_expectations(d):
    system = d.get("system")
    u = numeric(d.get("voltage"), "nominell spenning")
    sec = d.get("network_secondary")
    n = d.get("network_neutral")
    g = d.get("network_ground")
    pair = d.get("network_pair")
    scheme = d.get("earthing")
    ln = pe = winding = None
    ll = None
    if system == "AC3" and u:
        ll = u
        if sec == "Y":
            winding = u / sqrt(3)
        elif sec == "D":
            winding = u
        if n in ("N", "PEN") and sec != "D":
            ln = numeric(d.get("ln_voltage"), "dokumentert U L–N")
            if ln is None and sec in ("Y", "Z"):
                ln = u / sqrt(3)
        if (
            sec in ("Y", "Z")
            and g == "neutral"
            and scheme in ("TN-S", "TN-C", "TN-C-S", "TT")
        ):
            pe = u / sqrt(3)
    elif system == "AC1" and u:
        if pair == "LL":
            ll = u
        if pair == "LN" and n in ("N", "PEN"):
            ln = u
            if g == "neutral" and scheme in ("TN-S", "TN-C", "TN-C-S", "TT"):
                pe = u
    earth_note = {
        "TN-S": "Separat N og PE der N føres.",
        "TN-C": "PEN har kombinert beskyttelses- og nøytralfunksjon.",
        "TN-C-S": "Registrer delingspunkt og om denne delen har PEN eller separat PE og N.",
        "TT": "Installasjonens jordelektrode og jordretur må vurderes særskilt.",
        "IT": "Første jordfeil avhenger av isolasjon, nettets kapasitans og eventuell jordingsimpedans.",
        "Impedansjordet": "Jordingsimpedans og nullsystem må inngå i jordfeilstudien.",
        "DC isolert": "Polspenning mot jord flyter med isolasjon og kapasitans.",
        "DC poljordet": "Dokumenter hvilken pol som er jordet.",
        "DC midtpunktsjordet": "Dokumenter midtpunkt og faktisk polspenning.",
    }.get(scheme, "Dokumenter jordingsprinsipp og returvei.")
    if system == "DC":
        setting = source_voltage(d, u)
        voltage_line = (f"Pol–pol · Un {_v(u) if u else 'mangler'}, "
                        f"innstilt {_v(setting) if setting else 'mangler'}.")
        ground = DC_GROUND.get(g, "Velg systemjording")
        mid = MID_CONDUCTOR.get(d.get("dc_mid_conductor"), "Velg midtleder")
        earth_note = f"{ground}. {mid}. PE er beskyttelsesleder. Beregningen gjelder L+ til L−."
    else:
        voltage_line = f"L–L: {_v(ll) if ll else 'uavklart'}. L–N/PEN: {_v(ln) if ln else 'ingen utledet verdi'}."
        if pe:
            voltage_line += f" Nominell L–jord-referanse ved kilden: {_v(pe)}."
        else:
            voltage_line += " L–jord krever eget grunnlag."
    notes = [voltage_line, earth_note]
    if system == "AC3":
        notes.append(
            f"Sekundær viklingsspenning: {_v(winding)}."
            if winding
            else "Sekundær viklingsspenning krever dokumentert kobling."
        )
        if d.get("network_vector_group"):
            notes.append(vector_group_text(d["network_vector_group"]))
        notes.append(
            motor_connection_text(
                u,
                numeric(d.get("network_motor_delta_v"), "Δ"),
                numeric(d.get("network_motor_star_v"), "Y"),
            )
        )
    return {
        "ll": ll,
        "ln": ln,
        "phase_earth": pe,
        "winding": winding,
        "text": " ".join(notes),
    }


SOURCE_TYPES = {
    "network": "Nett med oppgitte verdier (AC)",
    "generator": "Generator (AC)",
    "dc": "Likestrømskilde (DC)",
}


def compatible_faults(data):
    system = data.get("system")
    if system == "DC":
        return ()
    available = []
    for kind in TYPES:
        if kind == "3P" and system == "AC1":
            continue
        try:
            _check_fault_type(data, kind, system)
        except ValueError:
            continue
        available.append(kind)
    return tuple(available)


def parallel_source(project, obj, effective=None):
    """Show parallel-source inputs only for an actual electrical connection or saved study."""
    if obj["data"].get("system", (effective or {}).get("system")) in ("AC1", "DC"):
        return False
    if any(key.startswith("mesh_") for key in obj["data"]):
        return True
    from collections import defaultdict
    graph = defaultdict(list)
    types = {node["id"]: node["kind"] for node in project["nodes"]}
    for edge in project["edges"]:
        a, b = edge["source"], edge["target"]
        graph[a].append(b)
        graph[b].append(a)
    visited, todo = {obj["id"]}, [obj["id"]]
    while todo:
        for nid in graph[todo.pop()]:
            if nid in visited:
                continue
            if types[nid] == "source":
                return True
            visited.add(nid)
            if types[nid] not in ("transformer", "ups", "vfd", "inverter"):
                todo.append(nid)
    return False


def _signature(values):
    result = []
    for key in ELECTRICAL_KEYS:
        value = values.get(key)
        if key == "source_type" and value in (None, "", "network", "dc"):
            value = "dc" if values.get("system") == "DC" else "network"
        if values.get("system") == "DC":
            if key == "dc_set_voltage" and value in ("", None):
                value = values.get("voltage")
            if key == "dc_psu_count" and value in ("", None):
                value = 1
        if key in ("voltage", "ln_voltage", "frequency", "dc_set_voltage", "dc_psu_count"):
            try:
                value = numeric(value, key)
            except ValueError:
                pass  # Keep unfinished legacy voltage entries editable.
        result.append(value if value not in (None, "") else None)
    return tuple(result)


def apply_network(data, values):
    """Save only supplied network fields. Retain displaced studies as dated-basis data."""
    out = deepcopy(data)
    for key in (*NETWORK_KEYS, *DC_POWER_KEYS):
        if key not in values:
            continue
        v = values[key]
        if key in (
            "voltage",
            "ln_voltage",
            "network_motor_delta_v",
            "network_motor_star_v", "dc_set_voltage", "dc_psu_count", "dc_bank_current_a",
        ):
            v = numeric(v, key)
        if v in ("", None):
            out.pop(key, None)
        else:
            out[key] = v
    if values.get("network_neutral") in ("N", "PEN", "none"):
        out.pop("neutral_available", None)
    if out.get("system") not in NETWORK_SYSTEMS:
        raise ValueError("Velg spenningssystem.")
    grounds = out.get("network_ground")
    scheme = out.get("earthing")
    if out["system"] == "DC":
        error = wiring_error(out)
        if error:
            raise ValueError(error)
        if psu_count(out) is None:
            raise ValueError("Oppgi et helt antall strømforsyninger, minst én.")
        for key in ("dc_bank_current_a", "dc_set_voltage"):
            numeric(out.get(key), "tilgjengelig strøm" if key == "dc_bank_current_a" else "innstilt spenning")
    elif (
        scheme == "IT"
        and grounds not in (None, "isolated", "impedance")
        or scheme in ("TN-C", "TN-S", "TN-C-S", "TT")
        and grounds not in (None, "neutral")
        or scheme == "Impedansjordet"
        and grounds not in (None, "impedance")
    ):
        raise ValueError(
            "Kontroller at valgt jordreferanse samsvarer med nettsystemet."
        )
    group = out.get("network_vector_group", "")
    match = re.fullmatch(r"[DYZ](?:N)?([dyz])(?:n)?(?:[0-9]|1[01])", group)
    if (
        match
        and out.get("network_secondary")
        and match.group(1).upper() != out["network_secondary"]
    ):
        raise ValueError("Sekundærkoblingen samsvarer ikke med angitt koblingsgruppe.")
    if out.get("network_neutral") == "none" and out.get("network_pair") == "LN":
        raise ValueError("L–N krever fremført nøytral eller PEN.")
    if scheme == "TN-S" and out.get("network_neutral") == "PEN":
        raise ValueError("TN-S har separat PE. Velg riktig lederføring.")
    if out.get("system") == "DC" and (
        out.get("network_secondary") or out.get("network_pair")
    ):
        raise ValueError(
            "AC-kobling og fasepar kan ikke brukes på DC. Tøm feltene i nettgrunnlaget."
        )
    return archive_changed_studies(data, out)


def archive_changed_studies(before, new_data):
    """Archive displaced source evidence, including for an incomplete draft.

    Keep explicitly newly entered values while dropping untouched stale fields.
    Previously published currents and their original physical basis stay in the
    project archive. Do not validate or require a complete replacement network.
    """
    out = deepcopy(new_data)
    original, current = _signature(before), _signature(out)
    changed = original != current
    altered = {key for key, a, b in zip(ELECTRICAL_KEYS, original, current) if a != b}
    bank_changed = bool(altered.intersection(("system", "voltage", "dc_set_voltage", "dc_psu_count")))
    # A trim set for one voltage level cannot be carried over to a different bus.
    # A new setting explicitly entered alongside Un is retained by the comparison below.
    reset_setting = bool(altered.intersection(("system", "voltage")))
    ac_keys = ("ac_fault_ref", "ac_source_un", "ac_r_min", "ac_x_min", "ac_r_max",
               "ac_x_max", "ac_cmin", "ac_cmax")
    def ac_value(values, k):
        v = values.get(k)
        if k == "ac_fault_ref":
            return str(v or "").strip()
        try:
            return numeric(v, k, allow_zero=True)
        except (TypeError, ValueError, OverflowError):
            return v

    replaced_ac = any(ac_value(before, k) != ac_value(out, k) for k in ac_keys)
    if not changed and not replaced_ac:
        return out
    moved = {}
    for k, v in before.items():
        study = k == "source_studies" or k.startswith((
            "ac_fault_", "ac_source_", "ac_r_", "ac_x_", "ac_cmin", "ac_cmax",
            "loop_", "dc_umin", "dc_rmax", "dc_ref", "mesh_source_", "mesh_op_",
        ))
        if not (changed and study or replaced_ac and k == "mesh_source_ref"
                or bank_changed and k in ("dc_bank_current_a", "dc_bank_ref")
                or reset_setting and k == "dc_set_voltage"):
            continue
        moved[k] = deepcopy(v)
        if k == "source_studies" and isinstance(v, dict) and isinstance(out.get(k), dict):
            retained = {case: entry for case, entry in out[k].items() if entry != v.get(case)}
            if retained:
                out[k] = retained
                continue
            out.pop(k, None)
        if out.get(k) == v:
            out.pop(k, None)
    # A raw R/X edit supersedes a published Ik or former wizard entry even
    # when Un is unchanged. Keep different fault types and newly supplied 3P.
    old_studies = before.get("source_studies")
    new_studies = out.get("source_studies")
    if (not changed and replaced_ac and isinstance(old_studies, dict) and "3P" in old_studies):
        moved["source_studies"] = {"3P": deepcopy(old_studies["3P"])}
        moved.update({k: deepcopy(before[k]) for k in ac_keys if k in before})
        if isinstance(new_studies, dict) and new_studies.get("3P") == old_studies["3P"]:
            new_studies.pop("3P", None)
            if not new_studies:
                out.pop("source_studies", None)
    if moved:
        if not isinstance(out.get("network_study_archive", []), list):
            raise ValueError("Ugyldig arkiv for tidligere nettgrunnlag.")
        out.setdefault("network_study_archive", []).append({
            "network": {k: before[k] for k in ELECTRICAL_KEYS if k in before},
            "data": moved,
        })
    return out


def _check_fault_type(data, kind, system):
    has_ground_basis = data.get("network_profile") in NETWORK_PRESETS or data.get("network_ground") or data.get("earthing")
    if kind == "LPE" and has_ground_basis and data.get("earthing") not in ("TN-S", "TN-C", "TN-C-S"):
        raise ValueError(
            "Den metalliske L–PE-modellen krever dokumentert retur i TN. IT-førstefeil, impedansjording og TT-jordretur krever en egen studie."
        )
    if kind == "LN" and data.get("network_neutral") == "none":
        raise ValueError("L–N-feil krever at N eller PEN er fremført i denne delen.")
    pair = data.get("network_pair")
    if (
        system == "AC1"
        and pair in ("LL", "LN")
        and kind in ("LL", "LN")
        and kind != pair
    ):
        raise ValueError("Feiltypen samsvarer ikke med lederparet på enfasematingen.")


def equivalent(kind, voltage, row):
    """Return per-phase Z1 for 3P or full driving-point loop for a two-pole fault.

    Incomplete source reports can be retained. A missing factor or fault PF
    must never silently turn the current level into a downstream impedance.
    """
    if kind not in TYPES or row.get("mode") not in MODES:
        raise ValueError("Velg feiltype og datagrunnlag.")
    factor = numeric(row.get("c"), "spenningsfaktor")
    if row["mode"] == "ik":
        current = numeric(row.get("ik"), "Ik")
        pf = numeric(row.get("pf"), "cos φ", allow_zero=True)
        if pf is not None and pf > 1:
            raise ValueError("Feilens cos φ skal være mellom 0 og 1.")
        if None in (current, pf, factor, voltage):
            return None
        divisor = sqrt(3) if kind == "3P" else 1
        magnitude = factor * voltage / (1000 * current * divisor)
        result = magnitude * pf, magnitude * sqrt(1 - pf * pf)
    else:
        r = numeric(row.get("r"), "R", allow_zero=True)
        x = numeric(row.get("x"), "X", allow_zero=True)
        if r is None or x is None:
            return None
        result = r, x
    if not isfinite(hypot(*result)) or hypot(*result) == 0:
        raise ValueError("Samlet impedans må være positiv og endelig.")
    return result


def _row_from_existing(data, kind, case):
    prefix = "ac" if kind == "3P" else "loop"
    zcase = "min" if case == "max" else "max"
    return {
        "mode": "rx",
        "c": data.get(f"{prefix}_c{case}", ""),
        "r": data.get(f"{prefix}_r_{zcase}", ""),
        "x": data.get(f"{prefix}_x_{zcase}", ""),
    }


def existing(data, kind):
    studies = data.get("source_studies", {})
    if not isinstance(studies, dict):
        raise ValueError("Ugyldig liste over nettgrunnlag i prosjektfilen.")
    saved = studies.get(kind)
    if saved is not None:
        if not isinstance(saved, dict) or not isinstance(saved.get("reference"), str):
            raise ValueError("Ugyldig kildegrunnlag i prosjektfilen.")
        for case, _ in CASES:
            row = saved.get(case)
            if not isinstance(row, dict) or row.get("mode") not in MODES:
                raise ValueError("Ugyldig maks-/min-grunnlag i prosjektfilen.")
        return deepcopy(saved)
    applicable = kind == "3P" or data.get("loop_kind") == kind
    values = data if applicable else {}
    reference = values.get("ac_fault_ref" if kind == "3P" else "loop_source_ref", "")
    return {
        "reference": reference,
        "voltage": values.get("voltage" if kind == "3P" else "loop_u", ""),
        **{case: _row_from_existing(values, kind, case) for case, _ in CASES},
    }


def apply_study(data, system, nominal, kind, study):
    """Replace one fault model atomically; preserve studies for the other types."""
    if system not in SYSTEMS or kind not in TYPES or (kind == "3P" and system != "AC3"):
        raise ValueError(
            "Trefasefeil krever trefase AC. Velg riktig system og feiltype."
        )
    _check_fault_type(data, kind, system)
    nominal = numeric(nominal, "nominell spenning")
    if nominal is None:
        raise ValueError("Oppgi nominell spenning på matingen.")
    voltage = (
        nominal
        if kind == "3P"
        else numeric(study.get("voltage"), "feilsløyfens spenning")
    )
    if voltage is None:
        raise ValueError("Oppgi spenning mellom lederne i den valgte feilsløyfen.")
    reference = str(study.get("reference", "")).strip()
    if not reference:
        raise ValueError("Oppgi driftsbilde og dokumentreferanse.")
    result = archive_changed_studies(data, dict(data, system=system, voltage=nominal))
    is_three = kind == "3P"
    prefix = "ac" if is_three else "loop"
    for key in (
        f"{prefix}_r_min",
        f"{prefix}_x_min",
        f"{prefix}_r_max",
        f"{prefix}_x_max",
        f"{prefix}_cmax",
        f"{prefix}_cmin",
    ):
        result.pop(key, None)
    result.update(system=system, voltage=nominal)
    if is_three:
        result.update(
            ac_fault_ref=reference, ac_fault_mode="single_source", ac_source_un=nominal
        )
    else:
        result.update(
            loop_kind=kind,
            loop_u=voltage,
            loop_source_ref=reference,
            loop_source_un=nominal,
            loop_source_system=system,
        )
    normalized = {"reference": reference, "voltage": voltage}
    for case, _ in CASES:
        row = study[case]
        impedance = equivalent(kind, voltage, row)
        clean = {"mode": row["mode"]}
        for key in ("c", "ik", "pf") if row["mode"] == "ik" else ("c", "r", "x"):
            val = numeric(row.get(key), key, allow_zero=key in ("pf", "r", "x"))
            if val is not None:
                clean[key] = val
        normalized[case] = clean
        if "c" in clean:
            result[f"{prefix}_c{case}"] = clean["c"]
        if impedance:
            zcase = "min" if case == "max" else "max"
            result[f"{prefix}_r_{zcase}"], result[f"{prefix}_x_{zcase}"] = impedance
    hi, lo = normalized["max"], normalized["min"]
    for key, name in (("ik", "feilstrøm"), ("c", "spenningsfaktor")):
        if key in hi and key in lo and hi[key] < lo[key]:
            raise ValueError(f"Maksimal {name} er lavere enn minimal {name}.")
    result.setdefault("source_studies", {})[kind] = normalized
    if is_three and _signature(data) == _signature(result):
        result = archive_changed_studies(data, result)
    return result


def edit_network_fields(data, changes, *, is_source, effective=None):
    """Apply one course-form edit, removing identifiers and evidence tied to a displaced basis."""
    if not changes:
        return deepcopy(data)
    patch = dict(changes)
    profile = patch.get("network_profile")
    picked = NETWORK_PRESETS.get(profile) or LEGACY_DC_PRESETS.get(profile)
    if picked:
        for key in NETWORK_KEYS:
            if key not in ("network_profile", "network_reference", "network_motor_delta_v", "network_motor_star_v"):
                patch[key] = picked.get(key)
    elif any(key in changes for key in NETWORK_KEYS if key not in ("network_reference", "network_profile")):
        patch["network_profile"] = None

    previous_system = data.get("system") or (effective or {}).get("system")
    target = patch.get("system", previous_system)
    if "source_type" in patch:
        if patch["source_type"] == "dc":
            target = patch["system"] = "DC"
        elif target == "DC":
            target = patch["system"] = "AC3"
    elif is_source and "system" in patch:
        if target == "DC":
            patch["source_type"] = "dc"
        elif source_kind(data) == "dc":
            patch["source_type"] = "network"

    old_dc = previous_system == "DC" or data.get("source_type") == "dc"
    if ("system" in patch or "source_type" in patch) and (target == "DC") != old_dc:
        for key in (*NETWORK_KEYS[1:], *DC_POWER_KEYS, "frequency"):
            if key != "network_reference":
                patch.setdefault(key, None)
        if old_dc:
            # Discard any unapplied DC draft values when the user changes to an AC source.
            patch.update({key: None for key in (*DC_POWER_KEYS, "dc_mid_conductor", "dc_umin", "dc_rmax", "dc_ref")})
    if target != data.get("system") and target == "AC1":
        for key in ("network_secondary", "network_vector_group", "network_motor_delta_v", "network_motor_star_v"):
            patch.setdefault(key, None)
    if target != data.get("system") and target == "AC3":
        patch.setdefault("network_pair", None)
    if target == "DC" and "earthing" in patch and not picked:
        # Changing families may invalidate the previous choice. Never infer a grounded pole.
        new_scheme = patch["earthing"]
        ground = data.get("network_ground")
        if new_scheme == "IT":
            patch.setdefault("network_ground", ground if ground in ("isolated", "impedance") else "isolated")
        elif new_scheme in ("TN", "TN-S", "TN-C", "TN-C-S", "TT") and ground in ("isolated", "impedance", "neutral"):
            patch.setdefault("network_ground", None)
        if (data.get("dc_mid_conductor") == "PEM" and new_scheme not in ("TN", "TN-C", "TN-C-S")
                or data.get("dc_mid_conductor") == "M" and new_scheme == "TN-C"):
            patch.setdefault("dc_mid_conductor", None)
    elif "earthing" in patch and not picked:
        grounding = {"IT": "isolated", "Impedansjordet": "impedance", "TT": "neutral",
                     "TN-C": "neutral", "TN-S": "neutral", "TN-C-S": "neutral",
                     "DC isolert": "isolated", "DC poljordet": "pole", "DC midtpunktsjordet": "mid"}
        if patch["earthing"] in grounding:
            patch.setdefault("network_ground", grounding[patch["earthing"]])
        if patch.get("earthing") == "TN-S" and data.get("network_neutral") == "PEN":
            patch.setdefault("network_neutral", "N")
    if patch.get("network_neutral") == "none":
        patch.setdefault("ln_voltage", None)
    if is_source and source_kind(data) == "generator" and patch.get("source_type") in ("dc", "network"):
        generator_data = {k: v for k, v in data.items() if k == "rated_kva" or k.startswith("generator_")}
        if generator_data:
            patch["source_nameplate_history"] = [*data.get("source_nameplate_history", []), generator_data]
            patch.update({k: None for k in generator_data})

    out = deepcopy(data)
    for key, value in patch.items():
        if value is None:
            out.pop(key, None)
        else:
            out[key] = value
    if out.get("network_neutral") in ("N", "PEN", "none") and "network_neutral" in patch:
        out.pop("neutral_available", None)
    if target in NETWORK_SYSTEMS and any(key in patch for key in (*ELECTRICAL_KEYS, *DC_POWER_KEYS)):
        # Validate a root board with inherited system values as well as an explicit source.
        basis = dict(out, system=target)
        if "earthing" not in patch and "earthing" not in out and (effective or {}).get("system") == target:
            basis["earthing"] = effective.get("earthing")
        apply_network(basis, {})
    return archive_changed_studies(data, out)


def stored_study(data, system, nominal, typ, study):
    """Leave partial input editable without using an unsupported model in calculations."""
    nominal = numeric(nominal, "nominell spenning")
    if system in SYSTEMS and nominal and study.get("reference", "").strip() and (typ == "3P" or study["voltage"]):
        return apply_study(data, system, nominal, typ, study)
    out = deepcopy(data)
    prefix = "ac" if typ == "3P" else "loop"
    if typ == "3P" or out.get("loop_kind") == typ:
        for key in list(out):
            if key.startswith(prefix + "_") and (prefix == "loop" or key.startswith(
                ("ac_fault_", "ac_source_", "ac_r_", "ac_x_", "ac_cmin", "ac_cmax")
            )):
                out.pop(key)
    voltage = nominal if typ == "3P" else numeric(study["voltage"], "spenning ved feil")
    clean = {"reference": study["reference"].strip(), "voltage": voltage}
    for case, _ in CASES:
        row = study[case]
        equivalent(typ, voltage, row)
        clean[case] = {"mode": row["mode"]}
        for key in (("ik", "pf", "c") if row["mode"] == "ik" else ("r", "x", "c")):
            value = numeric(row.get(key), key, allow_zero=key in ("r", "x", "pf"))
            if value is not None:
                clean[case][key] = value
    for key in ("ik", "c"):
        high, low = clean["max"].get(key), clean["min"].get(key)
        if high is not None and low is not None and low > high:
            raise ValueError("Minste verdi må være lavere enn eller lik største verdi.")
    previous = out.setdefault("source_studies", {})
    previous[typ] = clean
    return archive_changed_studies(data, out)


class FaultInputs:
    """Short-circuit inputs embedded in the ordinary course notebook."""

    def __init__(self, page, data, effective):
        self.page = page
        self.data = data
        self.network = {**effective, **data}
        permitted = compatible_faults(self.network)
        self.kind = self.network.get("loop_kind")
        if self.kind not in permitted:
            self.kind = permitted[0]
        self.edits = {}
        self.changed = False
        self.loading = False
        common = page.block("Feil ved tilkoblingspunktet")
        self.kind_var = tk.StringVar(common, TYPES[self.kind])
        self.fault_voltage = tk.StringVar(common)
        self.reference = tk.StringVar(common)
        self.kind_widget = self.add(common, 0, "Feiltype", self.kind_var, "fault_kind",
                                    choices=[TYPES[kind] for kind in permitted])
        self.kind_widget.bind("<<ComboboxSelected>>", self.switch_kind)
        self.voltage_widget = self.add(common, 1, "Spenning mellom feilpunktene (V)", self.fault_voltage,
                                       "fault_voltage", numeric=True)
        references = [data.get("network_reference"), data.get("ac_fault_ref"), data.get("loop_source_ref")]
        studies = data.get("source_studies")
        if isinstance(studies, dict):
            references.extend(record.get("reference") for record in studies.values() if isinstance(record, dict))
        self.add(common, 2, "Driftsbilde og dokumentreferanse", self.reference, "source_reference",
                 prompt="Rapport, revisjon og driftsbilde", suggestions=tuple(dict.fromkeys(
                     ref for ref in references if isinstance(ref, str) and ref.strip()
                 )))
        self.status = tk.StringVar(page)
        summary = page.block("Beregnet kildeimpedans")
        ttk.Label(summary, textvariable=self.status, wraplength=330, justify="left").pack(anchor="w")
        self.activate_loop = ttk.Button(common, text="Bruk denne feilsløyfen i beregningen", command=self.use_loop)
        self.activate_loop.grid(row=3, column=0, columnspan=2, sticky="w", pady=(3, 0))
        self.case_vars = {}
        self.case_widgets = {}
        for case, title in CASES:
            group = page.block(title)
            values = self.case_vars[case] = {}
            widgets = self.case_widgets[case] = {}
            for i, (key, label) in enumerate((
                ("mode", "Datagrunnlag"), ("ik", "Kortslutningsstrøm Ik (RMS)"), ("unit", "Strømenhet"),
                ("pf", "cos φ ved feil"), ("r", "Resistans R (Ω)"), ("x", "Reaktans X (Ω)"),
                ("c", "Spenningsfaktor c"),
            )):
                var = values[key] = tk.StringVar(group)
                opts = list(MODES.values()) if key == "mode" else ["kA", "A"] if key == "unit" else None
                widgets[key] = self.add(group, i, label, var, "fault_" + key, choices=opts,
                         numeric=opts is None, prompt={"ik": "Fra kortslutningsrapport", "r": "Resistans i Ω",
                         "x": "Reaktans i Ω", "pf": "Effektfaktor ved feil", "c": "Fra feilgrunnlaget"}.get(key))
            values["mode"].trace_add("write", lambda *_, case=case: self.show_case(case))
        for var in [self.fault_voltage, self.reference, *(v for row in self.case_vars.values() for v in row.values())]:
            var.trace_add("write", self.mark)
        self.refresh()

    def add(self, group, row, label, variable, key, **options):
        from native_layout import field_label_width
        caption = ttk.Label(group, text=label, wraplength=field_label_width(group, label), justify="left")
        caption.grid(row=row, column=0, sticky="w", pady=3, padx=(0, 8))
        widget = guided_input(group, variable, key, label=label, on_help=self.page.help_text.set, **options)
        widget.grid(row=row, column=1, sticky="ew", pady=3)
        widget.field_label = caption
        return widget

    def show_case(self, case):
        mode = self.case_vars[case]["mode"].get()
        for key in ("ik", "unit", "pf", "r", "x"):
            active = (key in ("ik", "unit", "pf")) == (mode == MODES["ik"])
            control = self.case_widgets[case][key]
            for widget in (control, control.field_label):
                if active:
                    widget.grid()
                else:
                    widget.grid_remove()

    def read(self):
        study = {"reference": self.reference.get(), "voltage": self.fault_voltage.get()}
        for case, fields in self.case_vars.items():
            values = {key: field.get() for key, field in fields.items()}
            values["mode"] = next(key for key, label in MODES.items() if label == values["mode"])
            if values["mode"] == "ik" and values.pop("unit") == "A":
                amps = numeric(values["ik"], "Ik")
                values["ik"] = amps / 1000 if amps is not None else None
            study[case] = values
        return study

    def mark(self, *_):
        if self.loading:
            return
        self.changed = True
        self.preview()

    def use_loop(self):
        self.changed = True
        self.activate_loop.grid_remove()
        self.page.help_text.set("Feilsløyfen tas i bruk når du velger OK.")

    def preview(self):
        try:
            raw = self.read()
            voltage = numeric(raw["voltage"], "spenning")
            lines = []
            for case, title in CASES:
                row = raw[case]
                z = equivalent(self.kind, voltage, row)
                reported = numeric(row.get("ik"), "Ik") if row["mode"] == "ik" else None
                values = [f"Ik = {reported:.4g} kA"] if reported is not None else []
                if z:
                    values.extend((f"R = {z[0]:.5g} Ω", f"X = {z[1]:.5g} Ω"))
                    c = numeric(row.get("c"), "spenningsfaktor")
                    if not reported and voltage and c:
                        divisor = sqrt(3) if self.kind == "3P" else 1
                        amps = c * voltage / (divisor * hypot(*z))
                        values.insert(0, f"Ik = {amps / 1000:.4g} kA")
                shown = ", ".join(value.replace(".", ",") for value in values)
                lines.append(title + " · " + (shown or "mangler grunnlag"))
            self.status.set("\n".join(lines))
        except ValueError as exc:
            self.status.set(str(exc))

    def switch_kind(self, _event=None):
        selected = next(key for key, label in TYPES.items() if label == self.kind_var.get())
        if selected == self.kind:
            return
        try:
            if self.changed:
                record = self.read()
                self.edits.pop(self.kind, None)
                self.edits[self.kind] = record
        except ValueError as exc:
            self.kind_var.set(TYPES[self.kind])
            self.page.help_text.set(str(exc))
            return
        self.kind = selected
        self.refresh()

    def refresh(self):
        self.loading = True
        try:
            typ = self.kind
            if typ in self.edits:
                study = self.edits[typ]
            else:
                try:
                    study = existing(self.data, typ)
                except ValueError as exc:
                    self.page.help_text.set(str(exc))
                    study = existing({}, typ)
            if typ != "3P" and typ != self.data.get("loop_kind") and study.get("reference"):
                self.activate_loop.grid()
            else:
                self.activate_loop.grid_remove()
            self.reference.set(study.get("reference", ""))
            voltage = study.get("voltage")
            if typ == "3P":
                voltage = self.network.get("voltage")
            elif voltage in (None, ""):
                try:
                    model = network_expectations(self.network)
                except ValueError:
                    model = {}
                voltage = model.get({"LN": "ln", "LL": "ll", "LPE": "phase_earth"}[typ])
                if voltage is not None:
                    voltage = round(voltage, 6)
            self.fault_voltage.set("" if voltage is None else str(voltage))
            self.voltage_widget.configure(state="disabled" if typ == "3P" else "normal")
            for case, fields in self.case_vars.items():
                values = study[case]
                mode = values["mode"] if any(values.get(k) not in (None, "") for k in ("r", "x", "ik", "pf", "c")) else "ik"
                for key, var in fields.items():
                    value = MODES[mode] if key == "mode" else "kA" if key == "unit" else values.get(key, "")
                    var.set("" if value is None else str(value))
            self.preview()
            self.changed = False
        finally:
            self.loading = False

    def apply(self, data):
        changes = dict(self.edits)
        if self.changed:
            changes.pop(self.kind, None)
            changes[self.kind] = self.read()
        result = data
        for kind, study in changes.items():
            current = {**self.network, **result}
            result = stored_study(result, current.get("system"), current.get("voltage"), kind, study)
        return result


def edit_source(master, node):
    """Compatibility entry point for the optional inspector operating on a detached draft."""
    from circuit_editor import edit_circuit
    from project import new_project
    if node.get("kind") not in ("source", "board"):
        return None
    project = new_project(node.get("name") or "Foranliggende nett")
    project["nodes"].append(deepcopy(node))
    result = edit_circuit(master, project, ("node", node["id"]))
    return result["nodes"][0]["data"] if result else None
