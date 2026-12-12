"""DC source data. One equivalent per supply bus, including parallel PSUs."""

DC_SCHEMES = ("IT", "TN", "TT", "TN-S", "TN-C", "TN-C-S")
DC_GROUND = {
    "isolated": "Isolert fra jord",
    "impedance": "Jordet gjennom impedans",
    "positive": "L+ til jord · DC ground (telekom)",
    "negative": "L− til jord",
    "mid": "Midtpunkt til jord",
    "pole": "Jordet pol · polaritet ukjent",
}
MID_CONDUCTOR = {
    "none": "Ingen fremført midtleder",
    "M": "M · separat midtleder",
    "PEM": "PEM · kombinert PE og M",
}
DC_POWER_KEYS = ("dc_set_voltage", "dc_psu_count", "dc_bank_current_a", "dc_bank_ref")


def source_voltage(data, nominal):
    """A missing setting follows Un. Never replace an invalid explicit value by Un."""
    from engine import number
    return nominal if data.get("dc_set_voltage") in (None, "") else number(data, "dc_set_voltage")


def psu_count(data):
    from engine import number
    if data.get("dc_psu_count") in (None, ""):
        return 1
    count = number(data, "dc_psu_count")
    return int(count) if count and count.is_integer() else None


def _return_path(data):
    """Two available equal cores alone do not identify the installed return path."""
    from engine import number
    if data.get("dc_return_path") == "other":
        return False
    section = number(data, "area")
    if not section:
        return None
    product = data.get("cable_product") or data.get("cable_basis")
    if isinstance(product, dict) and product.get("usage") in ("data", "signal", "instrument"):
        return False
    return True if data.get("dc_return_path") == "equal" else None


def cumulative_return(data, previous):
    """False means the path contradicts the model. None means still unconfirmed."""
    if data.get("kind") == "wire":
        return previous
    local = _return_path(data)
    return False if False in (previous, local) else (True if previous and local else None)


def wiring_error(data):
    """Report contradictions. Missing fields may be saved while drafting a network."""
    scheme = data.get("earthing")
    ground = data.get("network_ground")
    mid = data.get("dc_mid_conductor")
    if ground and (not isinstance(ground, str) or ground not in DC_GROUND):
        return "Velg en gyldig systemjording for DC."
    if mid and (not isinstance(mid, str) or mid not in MID_CONDUCTOR):
        return "Velg M, PEM eller ingen fremført midtleder."
    if ground and scheme:
        if scheme in ("IT", "DC isolert", "Impedansjordet") and ground not in ("isolated", "impedance"):
            return "Et IT-nett har ingen direkte jordet pol eller direkte jordet midtpunkt."
        if scheme in ("TN", "TN-S", "TN-C", "TN-C-S", "TT") and ground in ("isolated", "impedance"):
            return "Ved TN eller TT skal en pol eller midtpunktet være direkte jordet."
    if mid == "PEM" and ((scheme and scheme not in ("TN", "TN-C", "TN-C-S")) or (ground and ground != "mid")):
        return "PEM krever et jordet midtpunkt i en TN-del med kombinert beskyttelses- og midtleder."
    if scheme == "TN-C" and mid == "M":
        return "TN-C har kombinert leder. Kontroller systemtype og lederføring."
    return ""


def supply_check(data, nominal, current):
    """Check the available continuous current for the documented assembled supply."""
    from engine import fmt, number, ref
    count = psu_count(data)
    setting = source_voltage(data, nominal)
    capacity = number(data, "dc_bank_current_a")
    reference = ref(data, "dc_bank_ref")
    missing = []
    if not count:
        missing.append("helt antall strømforsyninger")
    if not setting:
        missing.append("gyldig innstilt spenning")
    if ref(data, "earthing") not in DC_SCHEMES:
        missing.append("fordelingssystem (IT, TN eller TT)")
    ground = ref(data, "network_ground")
    if ground not in DC_GROUND or ground == "pole":
        missing.append("systemjording med eventuell polaritet")
    mid = ref(data, "dc_mid_conductor")
    if mid not in MID_CONDUCTOR:
        missing.append("valg av midtleder")
    if current is None:
        missing.append("samlet last")
    if capacity is None:
        missing.append("tilgjengelig kontinuerlig strøm for hele forsyningen")
    if not reference:
        missing.append("dokumentasjon av kapasitet og lastdeling" if count and count > 1 else "dokumentasjon av kapasitet")
    invalid = wiring_error(data)
    overloaded = current is not None and capacity is not None and current > capacity
    status = "fail" if overloaded or invalid else "pending" if missing else "pass"
    notes = [f"Un {fmt(nominal)} V."]
    if setting:
        mode = "Uinn" if data.get("dc_set_voltage") not in (None, "") else "Uinn følger Un"
        notes.append(f"{mode} {fmt(setting)} V.")
    if count:
        notes.append("Én strømforsyning." if count == 1 else f"{count} parallelle PSU-er.")
    if current is not None:
        notes.append(f"Ib ved Un {fmt(current)} A.")
    if capacity:
        notes.append(f"Tilgjengelig totalt {fmt(capacity)} A.")
    if overloaded:
        notes.append("Lasten overstiger tilgjengelig strøm.")
    if reference:
        notes.append(reference)
    if invalid:
        notes.append(invalid)
    if missing:
        notes.append("Mangler " + ", ".join(missing) + ".")
    return status, " ".join(notes), dict(nominal_voltage=nominal, source_voltage_v=setting,
                                       psu_count=count, actual=current, limit=capacity, unit="A",
                                       missing_inputs=missing)
