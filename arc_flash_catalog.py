"""Audit each built-in protective device at the endpoint arcing currents of one site.

Generate the same CSV as the study window:
  python arc_flash_catalog.py examples/Lysbuestudie-8-cal.voltverk T1 vern.csv
"""

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path

from arc_flash import _device_context, _label, _location, _network, config_for_scenario
from arc_flash_calc import arcing_currents
from engine import number
from engineering import evaluate
from equipment_library import supplied_profiles
from fault_trip_evidence import assess_fault, documented_ac_breaking_capacity, operating_voltage_conflict
from manufacturer_clearing import clearing_source
from protection_characteristics import setting_characteristic, setting_defaults


@dataclass
class Audit:
    site: str
    scenario: str
    voltage: float
    frequency: float
    device: str
    terminal_amps: float
    board_temperature: float | str | None
    # (label, bolted kA, arcing kA), including every min/max full/reduced point
    points: list
    rows: list


def _catalogue_evidence(profile):
    reference = clearing_source(profile)
    if reference:
        return "Fast karakteristikk med dokumentert maksimal brytetid", reference
    # Identify catalogue capability only. Trial dial positions never determine site times.
    settings = setting_defaults(profile)
    if settings:
        characteristic = setting_characteristic(dict(profile, **settings), "AC3") or {}
        sources = [b["reference"] for b in characteristic.get("bands", ())
                   if b["kind"] == "trip_to_clearing" and b["points"]]
        sources.extend(limit["reference"] for limit in characteristic.get("limits", ()))
        if sources:
            return "Dokumentert maksimal brytetid for bestemte verninnstillinger", " | ".join(dict.fromkeys(sources))
    return "Numerisk øvre total brytetid mangler i katalogen", ""


def _settings(data):
    labels = (("ir_a", "Ir", "A"), ("tr_s", "tr", "s"), ("isd_a", "Isd", "A"),
              ("short_delay_s", "tsd", "s"), ("short_i2t", "I²t", ""),
              ("ii_a", "Ii", "A"), ("magnetic_setting_a", "Im", "A"))
    parts = []
    for key, name, unit in labels:
        value = data.get(key)
        if value in (None, ""):
            continue
        if value in ("off", "on"):
            parts.append(f"{name} {'av' if value == 'off' else 'på'}")
        else:
            parts.append(f"{name} {_cell(value)} {unit}".strip())
    return ", ".join(parts)


def _one(row, installed, context, required_duty, points):
    profile = row["data"]
    mounted = all(installed.get(field) == profile.get(field) for field in
                  ("manufacturer", "order_code", "model", "rating", "poles", "operating_system",
                   "characteristic", "protection_model"))
    data = installed if mounted else profile
    duty = documented_ac_breaking_capacity(data, context, "3P")
    times = {}
    reasons = {}
    sources = []
    if data.get("operating_system") not in ("AC", "AC3") or number(data, "poles") not in (3, 4):
        issue = "Utenfor trefaset AC"
    elif operating_voltage_conflict(data, context["voltage_v"]):
        issue = "Over vernets tillatte driftsspenning"
    elif not duty:
        issue = "Bryteevne ved denne spenningen og frekvensen mangler"
    elif duty < required_duty:
        issue = "Bryteevnen er lavere enn Ik3p maks ved vernet"
    else:
        issue = ""
        for label, _, arc in points:
            evidence = assess_fault(data, context, arc * 1000, "3P")
            if evidence.time_kind == "total_clearing" and evidence.upper_s and evidence.reference:
                times[label] = evidence.upper_s
                sources.append(evidence.reference)
            else:
                reasons.setdefault(evidence.reason, []).append(label)
    if issue:
        status = issue
    elif len(times) == len(points):
        status = "Dokumentert ved alle de undersøkte strømmene"
    elif times:
        status = "Delvis dokumentert"
    else:
        status = "Øvre total brytetid uavklart"
    detail = " ".join(", ".join(labels) + " · " + why for why, labels in reasons.items())
    basis, source = _catalogue_evidence(profile)
    return dict(manufacturer=profile["manufacturer"], article=profile["order_code"], model=profile["model"],
                poles=data.get("poles"), amps=data.get("rating"), mounted=mounted, settings=_settings(data),
                catalogue_basis=basis, catalogue_source=source,
                duty_ka=duty / 1000 if duty else None, times=times, status=status, reason=detail,
                timing_source=" | ".join(dict.fromkeys(sources)),
                curve_source=data.get("curve_ref") or data.get("trip_ref") or "",
                product_source=data.get("equipment_ref") or "")


def audit_site(project, node_id, *, rows=None):
    """Assess catalogue snapshots. Only the matching installed SKU inherits its actual dials."""
    if (project.get("settings", {}).get("arc_flash") or {}).get("enabled") is not True:
        raise ValueError("Aktiver lysbuestudiet i prosjektet.")
    node = next((n for n in project["nodes"] if n["id"] == node_id), None)
    if not node:
        raise ValueError("Arbeidsstedet finnes ikke i prosjektet.")
    config = config_for_scenario(project, node_id)
    site, device, _ = _location(node, config, _network(project, evaluate(project) if rows is None else rows))
    duty = site.get("device_ik_max_a")
    if not duty or not device or not site["ik_min_ka"] or not site["ik_max_ka"]:
        raise ValueError(site["reason"] or "Kontrollen trenger Ik3p min og maks ved arbeidsstedet og Ik3p maks ved vernet.")
    points = []
    bounds = [("Min", site["ik_min_ka"]), ("Maks", site["ik_max_ka"])]
    if config.get("extra_bolted_ka") not in ("", None):
        extra = number(config, "extra_bolted_ka")
        if extra is None or not site["ik_min_ka"] <= extra <= site["ik_max_ka"]:
            raise ValueError("Mellomliggende Ik3p må ligge mellom Ik3p min og maks.")
        bounds.append(("Ekstra", extra))
    for bound, bolted in bounds:
        full, reduced = arcing_currents(voltage_v=site["voltage_v"], gap_mm=config.get("gap_mm"),
                                        electrode=config.get("electrode"), bolted_ka=bolted)
        points.extend(((bound + " normal", bolted, full), (bound + " redusert", bolted, reduced)))
    context = _device_context(site)
    rows = [_one(p, device["data"], context, duty, points) for p in supplied_profiles()
            if p["kind"] in ("breaker", "motor_protection") and not p["data"].get("reference_family")
            and not p["data"].get("dc_trip_points")]
    rows.sort(key=lambda r: (r["manufacturer"], r["article"]))
    return Audit(site["name"], _label(project), site["voltage_v"], site["frequency_hz"],
                 device["id"], duty, context["board_temperature_c"], points, rows)


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, float):
        return format(value, ".12g").replace(".", ",")
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_csv(output, audit):
    """One row per SKU; headings include the exact study point for each time column."""
    with Path(output).open("w", encoding="utf-8-sig", newline="") as file:
        table = csv.writer(file, delimiter=";", lineterminator="\n")
        headings = [f"{label} (Ik3p {_cell(ik)} kA, lysbuestrøm {_cell(arc)} kA) · total brytetid maks [s]"
                    for label, ik, arc in audit.points]
        table.writerow(["Arbeidssted", "Driftsbilde", "Nettspenning [V]", "Frekvens [Hz]", "Oppstrøms vern",
                        "Ik3p maks ved vernet [kA]", "Temperatur i vernets fordeling [°C]", "Fabrikat", "Artikkelnummer", "Vern", "Poler", "In [A]",
                        "Tidsgrunnlag i katalogen", "Kilde til tidsgrunnlag i katalogen",
                        "Innstillingsgrunnlag", "Registrerte innstillinger", "Dokumentert bryteevne [kA]",
                        *headings, "Resultat", "Merknad", "Kilde til anvendt brytetid", "Kurvekilde", "Produktkilde"])
        for r in audit.rows:
            values = [audit.site, audit.scenario, audit.voltage, audit.frequency, audit.device, audit.terminal_amps / 1000,
                      audit.board_temperature, r["manufacturer"], r["article"], r["model"], r["poles"], r["amps"],
                      r["catalogue_basis"],
                      r["catalogue_source"], "Montert i dette feltet" if r["mounted"] else "Katalogdata", r["settings"], r["duty_ka"],
                      *(r["times"].get(label) for label, _, _ in audit.points), r["status"], r["reason"],
                      r["timing_source"], r["curve_source"], r["product_source"]]
            table.writerow([_cell(v) for v in values])


if __name__ == "__main__":
    from project import load_project

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prosjekt", type=Path)
    parser.add_argument("arbeidssted", help="Objekt-ID i prosjektet")
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    write_csv(args.csv, audit_site(load_project(args.prosjekt), args.arbeidssted))
