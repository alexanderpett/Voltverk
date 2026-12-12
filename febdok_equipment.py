"""Resolve installed FDWB products without adding customer records to shared catalogs."""
from collections import defaultdict
from dataclasses import dataclass, field
import hashlib
import json
import math
import re

from cable_catalog import read_company, standard_rows
from cable_method_e import LADDER, PERFORATED
from cable_table import cable_manufacturer, select_installed_cable
from equipment_library import apply_equipment, available_profiles
from equipment_types import gear_type, stored_gear_kind
from protection_characteristics import SETTING_KEYS

KINDS = {"CircuitCable", "CircuitProtectiveDevice", "CircuitRCD"}
DEVICE_CLASSES = {"MCB": "Automatsikring", "MCCB": "Effektbryter", "ACB": "Effektbryter",
                  "Fuse": "Smeltesikring", "MotorProtection": "Motorvernbryter"}
POLES = {"Pole_1p": 1, "Pole_2p": 2, "Pole_3p": 3, "Pole_4p": 4}
POLE_LABELS = {**{pole: f"{count}P" for pole, count in POLES.items()}, "Pole_1pN": "1P+N", "Pole_3pN": "3P+N"}
SOURCE_LABELS = {
    "Manufacturer": "Fabrikat", "CableId": "Kabelbetegnelse", "CableType": "Kabeltype",
    "ArticleNumber": "Artikkelnummer", "LineConductorCsa": "Fasetverrsnitt (mm²)",
    "PEConductorCsa": "PE-tverrsnitt (mm²)", "MaxOperationalTemperature": "Maks. ledertemperatur (°C)",
    "Length": "Lengde (m)", "NoOfParallelFeeders": "Parallelle kabler",
    "LayingConfiguration/AmbientTemperature": "Omgivelsestemperatur (°C)",
    "CurrentCarryingCapacity": "Iz i eksporten (A)", "ActualConductorTemperature": "Ledertemperatur i eksporten (°C)",
    "BreakerUnit/Type": "Bryterenhet", "TrippingUnit/Type": "Utløserenhet",
    "RatedInProtection": "Merkestrøm (A)", "InRCD": "IΔn fra produkt (mA)",
    "RcdType": "Jordfeilvernets type", "RatedResidualReleaseCurrent": "Merkeutløsestrøm (mA)",
    "TrippingCurveDesignation": "Karakteristikk", "ProtectiveDeviceFunction": "Vernfunksjon",
    "PoleUsage": "Polbruk", "OperationalVoltage": "Driftsspenning (V)",
    "Guid": "Produkt-ID", "LastModified": "Produktversjon",
}


def _number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (ValueError, TypeError, OverflowError):
        return None


def _put_numbers(data, source, mapping, *, positive=True):
    for source_key, key in mapping.items():
        n = _number(source.get(source_key))
        if n is not None and (n > 0 or not positive):
            data[key] = n


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def equipment_kind(component):
    if component["type"] == "CircuitCable":
        return "cable"
    if component["type"] == "CircuitRCD":
        return "rcd"
    if component["product"].get("BreakerClass") == "MotorProtection":
        return "motor_protection"
    return "breaker"


def _class(product):
    if product.get("TrippingClass") == "RCBO":
        return "Jordfeilautomat"
    return DEVICE_CLASSES.get(product.get("BreakerClass"), "")


def _codes(component):
    p, f = component["product"], component["fields"]
    if component["type"] == "CircuitCable":
        return p.get("ArticleNumber"), None
    pole = f.get("PoleUsage", "").removeprefix("Pole_")
    order = f.get("ManufacturerArticleNumber") or p.get("ArtNo" + pole)
    gtin = f.get("GtinNumber") or p.get("EanNo" + pole)
    return order, gtin


def _identity(component):
    p, f = component["product"], component["fields"]
    if component["type"] == "CircuitCable":
        return " · ".join(filter(None, (p.get("Manufacturer"), p.get("CableId") or p.get("CableType"))))
    if component["type"] == "CircuitRCD":
        return " · ".join(filter(None, ("Jordfeilbryter", f.get("RcdType"),
                                        _unit(f.get("RatedResidualReleaseCurrent"), "mA"))))
    pole = f.get("PoleUsage", "")
    if not p and pole in ("", "Unknown") and not _codes(component)[0]:
        return ""
    return " · ".join(dict.fromkeys(filter(None, (p.get("Manufacturer"), p.get("BreakerUnit/Type"),
            p.get("TrippingUnit/Type"), _unit(p.get("RatedInProtection"), "A"),
            POLE_LABELS.get(pole), _codes(component)[0]))))


def _unit(value, unit):
    return (str(value) + " " + unit) if value else ""


def _maker(value):
    value = str(value or "").casefold().strip()
    return "schneider electric" if value == "schneider" else value


def _token(value):
    return str(value or "").strip().casefold()


@dataclass
class EquipmentReview:
    items: list = field(default_factory=list)
    by_guid: dict = field(default_factory=dict)
    catalog: dict = field(default_factory=dict)
    index: dict = field(default_factory=lambda: defaultdict(set))
    options: dict = field(default_factory=lambda: defaultdict(list))

    def choices(self, kind):
        return self.options.get(kind, ())

    def add_choice(self, key, kind, origin, label, record):
        if key in self.catalog:
            return
        self.catalog[key] = (kind, origin, record)
        self.options[kind].append((key, label))

    def index_choice(self, key, kind, maker, order, gtin):
        if not maker or _maker(maker) == "standard":
            return
        for category, value in (("sku", order), ("gtin", gtin)):
            if _token(value):
                self.index[kind, _maker(maker), category, _token(value)].add(key)


def _catalogs(review, project):
    for origin, rows in (("Voltverk", standard_rows()), ("Firma", read_company()),
                         ("Anlegg", (project or {}).get("settings", {}).get("cable_table", []))):
        for row in rows:
            maker = cable_manufacturer(row)
            key = "cable:" + _digest(row)
            label = " · ".join(filter(None, (origin, maker, row.get("name"))))
            review.add_choice(key, "cable", "local", label, row)
            review.index_choice(key, "cable", maker, row.get("order_code") or row.get("article_number"), row.get("gtin"))
    for row in available_profiles():
        data = row["data"]
        if data.get("reference_family"):
            continue
        kind = stored_gear_kind(row["kind"], data)
        if kind not in ("breaker", "motor_protection", "rcd"):
            continue
        key = "device:" + row["id"]
        label = " · ".join(filter(None, ("Voltverk", data.get("manufacturer"), row["name"], data.get("order_code"))))
        review.add_choice(key, kind, "local", label, row)
        if data.get("dc_channels", 1) > 1:
            continue  # A shared SKU does not identify the active channel setting.
        review.index_choice(key, kind, data.get("manufacturer"), data.get("order_code"), data.get("gtin"))


def _match(review, c, kind):
    p, f = c["product"], c["fields"]
    maker = _maker(p.get("Manufacturer"))
    order, gtin = _codes(c)
    # A contradictory instance part number and product revision need human review.
    pole = f.get("PoleUsage", "").removeprefix("Pole_")
    for source_key, catalog_key in (("ManufacturerArticleNumber", "ArtNo"), ("GtinNumber", "EanNo")):
        if f.get(source_key) and p.get(catalog_key + pole) and _token(f[source_key]) != _token(p[catalog_key + pole]):
            return ""
    hits = [review.index.get((kind, maker, category, _token(value)), set())
            for category, value in (("sku", order), ("gtin", gtin)) if value]
    if not hits or not all(hits):
        return ""
    keys = set.intersection(*hits)
    if len(keys) != 1:
        return ""
    key = next(iter(keys))
    row = review.catalog[key][2]
    if kind == "cable":
        if _number(p.get("LineConductorCsa")) != _number(row.get("area")):
            return ""
    else:
        data = row["data"]
        device_class = _class(p)
        if device_class and gear_type(kind, {"device_class": device_class}) != gear_type(kind, data):
            return ""
        # Both the export and the catalog specify residual current in mA.
        if "InRCD" in p:
            residual = _number(p["InRCD"])
            catalog_ma = {_number(data[key]) for key in ("residual_ma", "rcd_ma") if key in data}
            if residual is None or (catalog_ma or {0}) != {residual}:
                return ""
        if _number(p.get("RatedInProtection")) != _number(data.get("rating")):
            return ""
        if f.get("PoleUsage") in ("Pole_1pN", "Pole_3pN"):
            # The pole count alone cannot distinguish switched N from a protected phase.
            if _token(data.get("pole_configuration")) != _token(f["PoleUsage"][5:].replace("N", "+N")):
                return ""
        if f.get("PoleUsage") in POLES and POLES[f["PoleUsage"]] != _number(data.get("poles")):
            return ""
        if data.get("characteristic") and p.get("TrippingCurveDesignation") and (
                _token(data["characteristic"]) != _token(p["TrippingCurveDesignation"])):
            return ""
        # An adjustable setting supplied by a catalog is not an installed setting.
        if data.get("adjustable_ir") or data.get("protection_model"):
            return ""
    return key


def _notes(c):
    f = c["fields"]
    notes = []
    if c["type"] == "CircuitCable":
        if (_number(f.get("Length")) or 0) <= 0:
            notes.append("Kabellengden må avklares.")
        if not c["product"] and _number(f.get("CurrentCarryingCapacity")) == 0:
            notes.append("Iz er lagret som 0 i eksporten. Strømføringsevnen er uavklart.")
        if (_number(f.get("NoOfParallelFeeders")) or 0) > 1:
            notes.append("Parallelle kabler er registrert. Kontroller fordeling av strøm og impedans.")
    elif c["type"] == "CircuitProtectiveDevice":
        if f.get("PoleUsage") in ("Unknown", "", None):
            notes.append("Polbruk er uavklart.")
        if c["product"].get("BreakerClass") in ("MotorProtection", "MCCB", "ACB"):
            notes.append("Kontroller installerte verninnstillinger mot utløserenheten.")
    return notes


def inspect_equipment(study, project=None):
    review = EquipmentReview()
    _catalogs(review, project)
    root = study["root"]
    owner_names = {root["guid"]: root["reference"] or "Startfordeling"}
    for circuit in study["circuits"]:
        owner = owner_names.get(circuit["owner_guid"], circuit["owner_guid"])
        location = f"{owner} / kurs {circuit['reference'] or '#' + str(circuit['index'] + 1)}"
        for index, c in enumerate(circuit["elements"]):
            if c["type"] in ("DistributionBoard", "JunctionBox", "GroupNode"):
                branch = c["reference"] or f"punkt {index + 1}"
                owner_names[c["guid"]] = branch if c["type"] == "DistributionBoard" else location + " / " + branch
            if c["type"] not in KINDS:
                continue
            p, f = c["product"], c["fields"]
            kind = equipment_kind(c)
            auto = _match(review, c, kind) if p else ""
            status = "catalog" if auto else "source" if p else "missing"
            reason = {
                "catalog": "Entydig produktnummer i Voltverks katalog.",
                "source": "Identifisert med produkt-ID og versjon i filen.",
                "missing": "Produktreferansen mangler eller finnes ikke med denne versjonen i filen.",
            }[status]
            if c["type"] == "CircuitRCD" and not p:
                reason = "Separat jordfeilbryter. Fabrikat og modell mangler i eksporten."
            group = ""
            if p:
                group = "source:" + _digest((kind, p.get("Guid"), p.get("LastModified"),
                                             f.get("PoleUsage"), *_codes(c)))
                label = _identity(c) or "Produkt fra fil"
                review.add_choice(group, kind, "source", "Fra fil · " + label + " · " + p.get("LastModified", ""), c)
            merged = {**p, **f}
            fields = {label: merged[k] for k, label in SOURCE_LABELS.items() if merged.get(k)}
            if f.get("PoleUsage"):
                fields["Polbruk"] = POLE_LABELS.get(f["PoleUsage"], f["PoleUsage"] if f["PoleUsage"] != "Unknown" else "Ukjent")
            if c["reference"]:
                fields["Identifikasjon"] = c["reference"]
            end = circuit["elements"][-1]
            if end["guid"] != c["guid"]:
                fields["Mottaker"] = " · ".join(filter(None, (end["reference"], end["description"]))) or {
                    "CircuitFixedLoad": "Fast last", "CircuitSpareCircuit": "Reserve",
                    "CircuitMotorLoad": "Motor", "DistributionBoard": "Fordeling",
                }.get(end["type"], end["type"])
            if f.get("CableApplied") or f.get("ProtectiveDeviceUsed"):
                fields["Produktreferanse i kursen"] = f.get("CableApplied") or f["ProtectiveDeviceUsed"]
            order, gtin = _codes(c)
            if order:
                fields["Artikkelnummer"] = order
            if gtin:
                fields["GTIN"] = gtin
            item = dict(guid=c["guid"], kind=kind, location=location, catalog_id=auto,
                        source_label=_identity(c) or c["reference"] or "Uidentifisert utstyr",
                        status=status, reason=reason, group=group, source_fields=fields, notes=_notes(c))
            review.items.append(item)
            review.by_guid[c["guid"]] = item
    for options in review.options.values():
        options.sort(key=lambda option: option[1].casefold())
    return review


def _source_cable(p):
    if not p:
        return {}
    row = dict(name=p.get("CableId") or p.get("CableType") or "Kabel fra Febdok",
               manufacturer=p.get("Manufacturer", ""), family=p.get("CableType", ""),
               reference=f"Febdok · {p.get('Guid', '')} · {p.get('LastModified', '')}",
               usage="unrated", conditions="Produktdata fra eksporten. Iz må kontrolleres for forlegningen.")
    _put_numbers(row, p, {"LineConductorCsa": "area", "MaxOperationalTemperature": "conductor_limit"})
    if p.get("LineConductorMaterial"):
        row["material"] = p["LineConductorMaterial"]
    data = {"cable_basis": row}
    _put_numbers(data, p, {"LineConductorCsa": "area", "PEConductorCsa": "pe_area", "NConductorCsa": "neutral_area"})
    return data


def _route(f):
    data = {"kind": "cable"}
    _put_numbers(data, f, {"Length": "length", "LayingConfiguration/UserCorrectionFactor": "cable_extra_factor"})
    _put_numbers(data, f, {"LayingConfiguration/AmbientTemperature": "ambient_temp"}, positive=False)
    method = f.get("LayingConfiguration/WiringCode1")
    if method:
        data["installation"] = method
    if method == "E":
        if f.get("LayingConfiguration/WiringCode2") == "NoParallelCircuits":
            data["cable_e_circuits"] = 1
        support = {"HorisontalPerforated": PERFORATED, "Ladder": LADDER}.get(f.get("LayingConfiguration/WiringCode4"))
        if support:
            data["cable_e_support"] = support
        trays = re.fullmatch("TraysNo_([1-9][0-9]?)", f.get("LayingConfiguration/WiringCode5", ""))
        if trays:
            data["cable_e_trays"] = int(trays[1])
    data["local_only_settings"] = [k for k in ("ambient_temp", "installation") if k in data]
    return data


def _source_device(c):
    p, f = c["product"], c["fields"]
    data = {}
    for source, key in (("Manufacturer","manufacturer"), ("BreakerUnit/Type","model"),
                        ("TrippingUnit/Type","trip_unit"), ("TrippingCurveDesignation","characteristic")):
        if p.get(source):
            data[key] = p[source]
    if p:
        data["equipment_ref"] = f"Febdok · {p.get('Guid', '')} · {p.get('LastModified', '')}"
    if p.get("BreakerClass") in ("MotorProtection", "MCCB", "ACB") or (
            f.get("NormalSettings/ThermalSettingStatus") not in ("", None, "NotRelevant")):
        # The unit/interpretation of ThermalSetValue depends on the release.
        # Do not use In as the installed continuous setting before confirmation.
        data["adjustable_ir"] = True
    if _class(p):
        data["device_class"] = _class(p)
    if _codes(c)[0]:
        data["order_code"] = _codes(c)[0]
    _put_numbers(data, p, {"RatedInProtection": "rating"})
    if p.get("TrippingClass") == "RCBO":
        _put_numbers(data, p, {"InRCD": "residual_ma"})
    if f.get("PoleUsage") in POLE_LABELS:
        data["pole_configuration"] = POLE_LABELS[f["PoleUsage"]]
    if f.get("PoleUsage") in POLES:
        data["poles"] = POLES[f["PoleUsage"]]
    return data


def equipment_data(component, resolutions, review):
    item = review.by_guid[component["guid"]]
    selected = resolutions.get(component["guid"]) or item["catalog_id"]
    kind = item["kind"]
    f, p = component["fields"], component["product"]
    data = _route(f) if kind == "cable" else {"state": "unknown"}
    archive = dict(status=item["status"], fields=dict(f), product=dict(p))
    data["febdok_equipment"] = archive
    if kind == "rcd":
        _put_numbers(data, f, {"RatedResidualReleaseCurrent":"residual_ma"})
        if f.get("RcdType"):
            data["rcd_type"] = f["RcdType"].removeprefix("Type")
    if isinstance(selected, dict):
        manual = {}
        for key in ("manufacturer", "model", "reference"):
            value = selected.get(key)
            if not isinstance(value, str) or not value.strip() or len(value) > 2000:
                raise ValueError("Manuell identifikasjon krever fabrikat, type og dokumentreferanse.")
            manual[key] = value.strip()
        archive.update(status="manual", selection=manual)
        if kind == "cable":
            data["cable_basis"] = dict(manufacturer=manual["manufacturer"], name=manual["model"], reference=manual["reference"],
                                       usage="unrated", conditions="Manuelt identifisert ved import.")
        else:
            data.update(manufacturer=manual["manufacturer"], model=manual["model"], equipment_ref=manual["reference"])
        return data
    if selected:
        choice = review.catalog.get(selected)
        if not choice or choice[0] != kind:
            raise ValueError("Utstyret som er valgt for denne forekomsten finnes ikke i riktig katalog.")
        _, origin, row = choice
        archive.update(status="catalog" if origin == "local" else "source", selection=selected)
        if origin == "local":
            if kind == "cable":
                # Initialize the usual installed row; the engine then re-rates it on the actual supply.
                data = select_installed_cable(data, row, {})
            else:
                data = apply_equipment({"kind": kind, "data": data}, row)
                data["state"] = "unknown"
                if data.get("adjustable_ir") or data.get("protection_model"):
                    data["adjustable_ir"] = True
                    for k in (*SETTING_KEYS, "magnetic_setting_a"):
                        data.pop(k, None)
            return data
        p = row["product"]
        # Copy product facts. Do not transplant the donor's actual pole use, part number or settings.
        installed = dict(f)
        if row["guid"] != component["guid"]:
            donor_pole = row["fields"].get("PoleUsage")
            installed_pole = f.get("PoleUsage")
            if donor_pole not in (None, "", "Unknown") and installed_pole not in (None, "", "Unknown") and donor_pole != installed_pole:
                raise ValueError(f"Valgt produktvariant har annen polbruk enn eksporten for {item['location']}.")
            for key in ("ManufacturerArticleNumber", "GtinNumber"):
                installed.pop(key, None)
        component = dict(component, product=p, fields=installed)
        archive["selected_product"] = dict(p)
    if kind == "cable":
        data.update(_source_cable(p))
    elif kind != "rcd":
        data.update(_source_device(component))
    return data
