"""Offline contributor helper. Extract one explicit xChange 2.0 article as a non-importable draft.

Mappings verified against ETIM International's 10.0 and 11.0 metric class,
feature and value maps. Source packages and attribution in docs/vernformater.md.
No Voltverk runtime, network, document parsing or automatic publication.
"""

import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

MAX_BYTES = 16 * 1024 * 1024
MAX_PRODUCTS = 20000

# Code: (kind, class, class version in ETIM 10.0 and 11.0, total poles feature).
CLASSES = {
    "EC000042": ("breaker", "Automatsikring", (9, 10), "EF008618"),
    "EC000003": ("rcd", "Jordfeilbryter", (10, 11), "EF001391"),
    "EC000905": ("breaker", "Jordfeilautomat", (10, 11), "EF008618"),
    "EC000074": ("motor_protection", "Motorvernbryter", (10, 11), "EF001391"),
    "EC000228": ("breaker", "Effektbryter", (9, 10), "EF001391"),
    # Device circuit breakers can be electronic, thermal or thermomagnetic.
    # Neither a DC system nor a specific release follows from EC003538 alone.
    "EC003538": ("breaker", None, (2, 3), "EF001391"),
}
RELEASES = ("10.0", "11.0")
ICN = {"10.0": ("EF009556", "EF009555"), "11.0": ("EF027114", "EF027115")}
TRIP = {"EV000074": "B", "EV000084": "C", "EV000413": "D"}
SYSTEM = {"EV000460": "AC", "EV000461": "DC"}


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("Duplisert JSON-felt.")
        obj[key] = value
    return obj


def _invalid_number(_):
    raise ValueError("Ugyldig JSON-tall.")


def _text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or not value.isprintable():
        raise ValueError("Ugyldig katalog- eller produktidentitet.")
    return value


def _rows(parent, key, maximum):
    rows = parent.get(key, [])
    if not isinstance(rows, list) or len(rows) > maximum or any(not isinstance(r, dict) for r in rows):
        raise ValueError(f"Ugyldig liste i {key}.")
    return rows


def _match(catalogue, order_code, manufacturer, release):
    match = None
    count = 0
    for supplier in _rows(catalogue, "Supplier", 1024):
        for product in _rows(supplier, "Product", MAX_PRODUCTS):
            count += 1
            if count > MAX_PRODUCTS:
                raise ValueError("For mange produkter. Eksporter et mindre utvalg.")
            ident = product.get("ProductIdentification")
            if not isinstance(ident, dict) or ident.get("ManufacturerProductNumber") != order_code:
                continue
            if manufacturer is not None and ident.get("ManufacturerName") != manufacturer:
                continue
            for entry in _rows(product, "EtimClassification", 64):
                if release is not None and entry.get("EtimReleaseVersion") != release:
                    continue
                if match is not None:
                    raise ValueError("Flere treff. Velg produsent og ETIM-utgave eller eksporter én variant.")
                match = ident, entry
    if match is None:
        raise ValueError("Fant ingen klassifisert artikkel med valgt nummer, produsent og utgave.")
    return match


def _gtins(ident):
    ids = ident.get("ProductGtin", [])
    if not isinstance(ids, list) or len(ids) > 100:
        raise ValueError("Ugyldig GTIN-liste.")
    for item in ids:
        if not isinstance(item, str) or not re.fullmatch(r"(?:[0-9]{8}|[0-9]{12,14})", item):
            raise ValueError("Ugyldig GTIN.")
        if sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(reversed(item))) % 10:
            raise ValueError("Feil kontrollsiffer i GTIN.")
    return ids


def _prefill(entry, data, review):
    cls = data["etim_class"]
    release = data["etim_release"]
    kind, title, versions, pole_key = CLASSES[cls]
    version = entry.get("EtimClassVersion")
    if "EtimClassVersion" in entry and (type(version) is not int or version != versions[RELEASES.index(release)]):
        raise ValueError("Klasseversjonen stemmer ikke med ETIM-utgaven.")
    if title:
        data["device_class"] = title
    features = {}
    for row in _rows(entry, "EtimFeatures", 1024):
        code = _text(row.get("EtimFeatureCode"), 8)
        if code in features:
            raise ValueError("Duplisert ETIM-egenskap.")
        features[code] = row

    def value(code, key):
        row = features.get(code, {})
        choices = [k for k in row if k.startswith("EtimValue") and k != "EtimValueDetails"]
        if not choices:
            return None
        if choices != [key] or "ReasonNoValue" in row or not isinstance(row[key], str):
            raise ValueError(f"Ugyldig eller flertydig verdi for {code}.")
        return row[key]

    def number(code, field, dest, *, scale=1, poles=False):
        text = value(code, "EtimValueNumeric")
        if text is None:
            return
        if not re.fullmatch(r"[0-9]{1,12}(?:[.][0-9]{0,4})?", text):
            raise ValueError(f"Ugyldig tall for {code}.")
        x = Decimal(text) * scale
        if poles and (x != int(x) or x > 8):
            raise ValueError(f"Ugyldig poltall for {code}.")
        if x > 0:
            dest[field] = int(x) if x == int(x) else float(x)

    number(pole_key, "poles", data, poles=True)
    if cls in ("EC000042", "EC000905", "EC000003"):
        number("EF000227", "rating", data)
        system = value("EF000187", "EtimValueCode")
        if system in SYSTEM:
            data["operating_system"] = SYSTEM[system]
        elif system == "EV000509":
            review["voltage_type"] = "AC/DC"
    if cls in ("EC000042", "EC000905"):
        char = value("EF000889", "EtimValueCode")
        if char in TRIP:
            data["characteristic"] = TRIP[char]
        number("EF005548", "protected_poles", review, poles=True)
        if review.get("protected_poles", 0) > data.get("poles", 8):
            raise ValueError("Flere beskyttede poler enn totalt poltall.")
    if cls in ("EC000003", "EC000905"):
        number("EF002358", "residual_ma", data, scale=1000)
    if cls == "EC000042":
        for code, volts in zip(ICN[release], (230, 400)):
            number(code, f"icn_{volts}v_ka", review)
    if cls == "EC003538":
        number("EF000001", "rating", data)
        number("EF000111", "operating_v", review)
        number("EF011922", "current_limit_multiple", review)
        number("EF011925", "switch_off_ms", review)
    return kind


def draft(raw, order_code, *, manufacturer=None, release=None):
    if len(raw) > MAX_BYTES:
        raise ValueError("Katalogen er større enn 16 MiB. Eksporter et mindre utvalg.")
    try:
        catalogue = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique,
                               parse_constant=_invalid_number, parse_float=Decimal)
    except (ValueError, RecursionError, ArithmeticError) as exc:
        raise ValueError("Ugyldig JSON i xChange-katalogen.") from exc
    if (not isinstance(catalogue, dict) or catalogue.get("SchemaVersion") != "2.0"
            or catalogue.get("CatalogueType") != "FULL"):
        raise ValueError("Velg en fullstendig ETIM xChange 2.0-katalog (FULL).")
    ident, entry = _match(catalogue, _text(order_code, 35), manufacturer, release)
    cls = _text(entry.get("EtimClassCode"), 8)
    edition = entry.get("EtimReleaseVersion")
    if cls not in CLASSES or edition not in RELEASES:
        raise ValueError("ETIM-klassen eller utgaven støttes ikke.")
    data = dict(manufacturer=_text(ident.get("ManufacturerName"), 80), order_code=order_code,
                etim_class=cls, etim_release=edition)
    review = {}
    ids = _gtins(ident)
    if len(ids) == 1:
        data["gtin"] = ids[0]
    elif ids:
        review["gtins"] = ids
    kind = _prefill(entry, data, review)
    return dict(status="DRAFT", source=dict(format="ETIM xChange 2.0",
                catalogue_id=_text(catalogue.get("CatalogueId"), 20), sha256=sha256(raw).hexdigest()),
                profile=dict(kind=kind, data=data), review_only=review)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Lag ett lokalt, ufullstendig vernutkast fra ETIM xChange 2.0.")
    parser.add_argument("catalogue", type=Path)
    parser.add_argument("--order-code", required=True, help="Eksakt artikkelnummer med eventuelle innledende nuller")
    parser.add_argument("--manufacturer", help="Eksakt produsentnavn")
    parser.add_argument("--release", choices=RELEASES, help="ETIM-utgave")
    parser.add_argument("-o", "--output", type=Path, help="Ny fil utenfor devices/. Ellers vises utkastet på skjermen.")
    args = parser.parse_args(argv)
    try:
        if not args.catalogue.is_file():
            raise ValueError("Velg en lokal JSON-fil.")
        with args.catalogue.open("rb") as stream:
            row = draft(stream.read(MAX_BYTES + 1), args.order_code,
                        manufacturer=args.manufacturer, release=args.release)
        output = json.dumps(row, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            if any(p.casefold() == "devices" for p in args.output.resolve().parts):
                raise ValueError("Lagre utkastet utenfor devices/.")
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(output)
        else:
            sys.stdout.write(output)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
