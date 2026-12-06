"""Steady, metallic pole-to-pole DC fault at the cable end of one active supply."""
from math import isclose
import re

from endpoint_protection import endpoint_paths, endpoint_requirement
from engine import fmt, number, ref


def _return_path(data):
    """Two available equal cores alone do not identify the installed return path."""
    if data.get("dc_return_path") == "other":
        return False
    section = number(data, "area")
    if not section:
        return None
    product = data.get("cable_product") or data.get("cable_basis")
    if isinstance(product, dict) and product.get("usage") in ("data", "signal", "instrument"):
        return False
    return True if data.get("dc_return_path") == "equal" else None


def _breaking_voltage(data):
    """Read a documented DC voltage limit for this pole wiring."""
    spec = re.match(r"^\s*([0-9]+(?:[.,][0-9]+)?)\s*V\s*DC\b", ref(data, "icu_voltage"), re.I)
    return number({"v": spec[1]}, "v") if spec and ref(data, "icu_ref") else None


def _trip_basis(device, voltage):
    """Check both the installed connection and the voltage of the stated DC time guarantee."""
    d = device["data"] if device else {}
    if not device:
        return "Velg et seriekoblet DC-vern i denne spenningsdelen."
    if d.get("operating_system") != "DC":
        return "Det installerte vernet mangler verndata for likestrøm."
    if not ref(d, "dc_connection_ref"):
        return "Dokumenter DC-polkopling, polaritet og aktuell tidskonstant for det installerte vernet."
    study_v = number(d, "dc_trip_voltage")
    if not voltage or not study_v or not isclose(study_v, voltage):
        return "DC-kurvens dokumenterte kretsspenning må samsvare med kursens nominelle spenning."
    if d.get("curve_invalidated_by") or d.get("bound_invalidated_by"):
        return "Bekreft DC-vernets innstillinger etter endringen."
    return ""


def _magnetic_threshold(data):
    zone = data.get("instantaneous_a")
    if (data.get("operating_system") != "DC" or data.get("curve_invalidated_by")
            or not ref(data, "curve_ref") or not isinstance(zone, (tuple, list)) or len(zone) != 2):
        return None
    if data.get("adjustable_ir") and not data.get("instantaneous_ir_independent"):
        if not number(data, "ir_a") or number(data, "ir_a") != number(data, "curve_setting_a"):
            return None
    lo, hi = (number({"v": value}, "v") for value in zone)
    return hi if lo and hi and lo <= hi else None


def dc_endpoint_rows(project, model, rows, basis):
    """Add endpoint checks and qualify older, unscoped time checks in the supplied result list."""
    case = project.get("settings", {}).get("scenario") or "Normal"
    disabled = project.get("settings", {}).get("disabled_checks") or ()
    fault_rows = {r["id"]: r for r in rows if r["scope"] == "edge" and r["key"] == "fault"}
    time_rows = {}
    for row in rows:
        if row["scope"] == "edge" and row["key"] == "time":
            time_rows.setdefault(row["id"], []).append(row)
    endpoints = []
    returns = {}
    for edge, root, device, _phase in endpoint_paths(model):
        d = edge["data"]
        uid = edge["id"]
        if d.get("system") != "DC":
            continue
        known = returns.get(edge["source"], True)
        if d.get("kind") == "wire":
            returns[edge["target"]] = known
            continue
        local = _return_path(d)
        known = False if False in (known, local) else (True if known and local else None)
        returns[edge["target"]] = known
        raw = fault_rows.get(uid, {})
        src = ref(raw, "source_reference") or ref(root["data"], "dc_ref")
        modeled = number(raw, "actual") if raw.get("status") in ("calculated", "pass") else None
        excluded = "fault" in disabled or d.get("skip_fault") is True
        current = modeled if known and not excluded else None
        device_data = device["data"] if device else {}
        need, rule, rule_note = endpoint_requirement(d, "DC")
        assumed_point = number(device_data, "trip_a")
        seconds = number(device_data, "trip_s")
        trip_ref = ref(device_data, "trip_ref")
        has_point = (device_data.get("operating_system") == "DC" and assumed_point and trip_ref
                     and not device_data.get("curve_invalidated_by") and not device_data.get("bound_invalidated_by"))
        trip = assumed_point if has_point else _magnetic_threshold(device_data)
        reference = trip_ref if has_point else ref(device_data, "curve_ref") if trip else ""
        voltage = number(basis["edge", uid], "voltage")
        voltage_limit = _breaking_voltage(device_data)
        voltage_conflict = bool(voltage and voltage_limit and voltage > voltage_limit)
        issue = _trip_basis(device, voltage)
        if voltage_conflict:
            issue = "Kretsspenningen overskrider DC-spenningen dokumentert for denne vernkoplingen."
        messages = []
        model_assumptions = []
        if excluded:
            messages.append("DC-feilstrømsberegningen er utelatt i kontrollvalget.")
        elif known is not True:
            messages.append("Bekreft like varme tur- og returledere på hele feilveien. "
                            "Modellen gjelder metallisk feil mellom pluss og minus.")
            if known is False and raw.get("status") in ("calculated", "pass"):
                raw.update(status="pending", detail="Returveien avviker fra modellens to like DC-ledere.")
                for key in ("actual", "loop_r_ohm", "loop_x_ohm", "min_loop_voltage_v"):
                    raw.pop(key, None)
            elif known is None:
                model_assumptions.append("Beregningen forutsetter like varme tur- og returledere. Returveien er ikke bekreftet.")
        if modeled is None:
            messages.append("Minste kildespenning, største indre resistans og varm ledermotstand må være dokumentert.")
        bound_to_case = (ref(d, "time_case") == case and device is not None
                         and ref(d, "time_device_id") == device["id"])
        sustained = bool(ref(d, "time_source_ref") and bound_to_case
                         and ref(d, "time_fault_kind") in ("", "DC"))
        dynamic = (root["id"].startswith("@output:") or root["data"].get("source_type") in
                   ("converter", "rectifier", "inverter", "ups", "vfd", "dc_converter"))
        if dynamic and not sustained:
            current = None
            messages.append("Omformerens strømbegrensning og feilstrømsforløp må dokumenteres for driftsbildet.")
            model_assumptions.append("Strømverdien er resistiv. Omformerens strømbegrensning og strømvarighet er ikke bekreftet.")
        if modeled is not None and not excluded and known is not False and model_assumptions:
            raw["dc_model_assumptions"] = " ".join(model_assumptions)
            raw["detail"] += " " + raw["dc_model_assumptions"]
        if current:
            messages.append(f"Ik,min = {fmt(current, 4)} A ved metallisk topolet feil.")
        if issue:
            messages.append(issue)
        duty = number(device_data, "icu_ka") if ref(device_data, "icu_ref") else None
        above_duty = bool(current and duty and current > duty * 1000)
        qualified_duty_conflict = bool(above_duty and voltage and voltage_limit and not voltage_conflict)
        if qualified_duty_conflict or (above_duty and not issue):
            issue = "Feilstrømmen er større enn vernets oppgitte DC-bryteevne."
            messages.append(issue)
        if not issue and trip and current and not sustained:
            messages.append("Knytt tidsgrunnlaget til aktivt vern og driftsbilde. Dokumenter at feilstrømmen "
                            "når og holder terskelen gjennom brytetiden, også ved strømbegrensning.")
        pickup_status = time_status = "pending"
        upper = None
        if not issue and trip and current:
            if current < trip:
                messages.append(f"Minste modellerte strøm er under garantien fra {fmt(trip)} A. "
                                "Utkoblingstiden er uavklart.")
            elif sustained:
                pickup_status = "pass"
                if has_point and seconds:
                    top = number(device_data, "dc_trip_max_a")
                    interval = (device_data.get("dc_trip_max_a") not in ("", None))
                    covered = trip <= current <= top if interval and top else not interval and isclose(current, trip)
                    if covered:
                        upper = seconds
                        messages.append(f"Dokumentert øvre total brytetid ved {fmt(current)} A er {fmt(seconds, 4)} s.")
                    else:
                        messages.append("Strømterskelen nås, men tidsgrunnlaget dekker ikke strømmen ved kursenden.")
                else:
                    messages.append(f"Dokumentert øvre magnetisk innslagsterskel er {fmt(trip)} A.")
        external = bool(number(d, "time") or ref(d, "time_ref"))
        check_current = number(d, "time_fault_a")
        if (not issue and external and bound_to_case and current and check_current
                and ref(d, "time_fault_kind") == "DC" and isclose(current, check_current, rel_tol=1e-6)
                and ref(d, "time_ref") and number(d, "time")):
            # An external engineering study can also document operation in the
            # thermal region. Its device, fault type, point and operating case
            # must identify this endpoint; don't label it as a magnetic pickup.
            upper = number(d, "time")
            reference = ref(d, "time_ref")
            messages.append(f"Eksternt dokumentert øvre brytetid ved denne feilen er {fmt(upper, 4)} s.")
        if upper and need:
            if upper <= need:
                time_status = "pass"
            else:
                messages.append("Den dokumenterte øvre tidsgrensen er høyere enn tillatt tid.")
        if not (has_point and seconds) and not upper:
            messages.append("Oppgi dokumentert øvre brytetid ved kursendefeilen.")
        if rule_note:
            messages.append(rule_note)
        # Externally documented times have their own device/scenario/current validation.
        # The old automatic path only checked I >= threshold and could certify an AC unit on DC.
        for legacy in time_rows.get(uid, ()):
            conflict = (not external and (upper is None or ref(d, "time_fault_kind") != "DC")
                        or external and (device_data.get("operating_system") not in ("DC", "", None)
                            or voltage_conflict or qualified_duty_conflict or known is False
                            or ref(d, "time_fault_kind") == "DC" and (current is None or issue)))
            if conflict and legacy["status"] in ("pass", "fail"):
                legacy.update(status="pending", actual=None,
                              detail="DC-vern, feilstrøm, tidsgrunnlag eller feiltype er ikke bekreftet. "
                                     + " ".join(messages))
        endpoints.append(dict(scope="edge", id=uid, key="endpoint_protection",
                              title="Kortslutning ved kursenden · DC (+/−)", fault_type="DC",
                              status=time_status, device_id=device["id"] if device else None,
                              device_name=device_data.get("tag") or (device.get("name") if device else None),
                              source_node_id=root["id"], end_node_id=edge["target"], connection_confirmed=known is True,
                              ik_min_a=current, pickup_a=trip,
                              pickup_status=pickup_status, time_status=time_status,
                              upper_s=upper, lower_s=None, time_kind="total_clearing" if upper else None,
                              required_s=need, unit="A", actual=current, limit=trip,
                              source_reference=" · ".join(filter(None, (src, ref(d, "time_source_ref")))),
                              criterion_reference=rule,
                              protection_reference=" · ".join(filter(None, (reference, ref(device_data, "dc_connection_ref")))),
                              detail=" ".join(messages)))
    return endpoints
