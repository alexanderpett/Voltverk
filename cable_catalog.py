"""Locally bundled cable variants, documented installation factors and company catalogue."""

import csv
import json
import math
import os
import re
from functools import lru_cache
from pathlib import Path
import tempfile

DRAKA = "https://www.powerandcables.com/wp-content/uploads/2017/02/Prysmian-Draka-Cables-NEK-606-BFOU-RFOU.pdf"
NEXANS = "https://www.nexans.no/dam/jcr%3Af0bfba7c-9227-4c47-bb0f-147bf5887952/2022_2023_Installasjonskabelkatalogen.pdf"
DNV = "https://www.dnv.com/news/2022/calculating-the-correct-current-rating-to-prevent-cable-overheating-218388/"
TEMPERATURES = dict(
    zip(range(35, 81, 5), (1.10, 1.05, 1, 0.94, 0.88, 0.82, 0.74, 0.67, 0.58, 0.47))
)
GENERAL = "Generell fast installasjon · IEC 60092-352:2005 B.4"
CUSTOM = "Egen dokumentert forlegning"
SINGLE = "Én kabel / én strømkrets"
NORMAL = "Inntil seks kabler · generell installasjon"
BUNCHED = "Over seks flerlederkabler · faktor 0,85"
GROUPS = (SINGLE, NORMAL, BUNCHED)


WIRE_A1 = "A1 · enkeltledere i rør i isolert vegg · 3 belastede"
WIRE_B1 = "B1 · enkeltledere i rør på vegg · 3 belastede"
WIRE_TEMPS = {
    25: 1.06,
    30: 1.0,
    35: 0.94,
    40: 0.87,
    45: 0.79,
    50: 0.71,
    55: 0.61,
    60: 0.50,
}
WIRE_GROUPS = {
    "Én strømkrets": 1.0,
    "2 like belastede kretser i bunt": 0.8,
    "3 like belastede kretser i bunt": 0.7,
    "4 like belastede kretser i bunt": 0.65,
}
WIRE_RATINGS = {
    1.5: (13.5, 15.5),
    2.5: (18, 21),
    4: (24, 28),
    6: (31, 36),
    10: (42, 50),
    16: (56, 68),
    25: (73, 89),
    35: (89, 110),
    50: (108, 134),
}
SCHNEIDER = "https://www.electrical-installation.org/enw/index.php?title=General_method_for_cable_sizing&oldid=29541"
# Product chapters in the bundled Draka and Nexans catalogue editions.
# ToughCat's operating range does not identify a conductor rating.
CATALOG_CONDUCTOR_LIMITS = {"BFOU": 90, "RFOU": 90, "PN": 70, "RK": 70, "RK 90": 90, "RKK": 70}


def standard_rows():
    result = []
    with (
        Path(__file__)
        .with_name("cable_catalog_data.csv")
        .open(encoding="utf-8", newline="") as f
    ):
        for record in csv.DictReader(f):
            row = {k: v for k, v in record.items() if v}
            nexans = row["family"] in ("PN", "RK", "RK 90", "RKK")
            row["reference"] = (
                f"Nexans Installasjonskabelkatalogen 2022–2023, s. {row.pop('page')}. {NEXANS}"
                if nexans
                else f"Draka Oil & Gas 2016, s. {row.pop('page')}. {DRAKA}"
            )
            if row["family"] in CATALOG_CONDUCTOR_LIMITS:
                row["conductor_limit"] = CATALOG_CONDUCTOR_LIMITS[row["family"]]
            row["material"] = (
                "Cu" if nexans or row["usage"] == "data" else "Fortinnet Cu"
            )
            for key in (
                "area",
                "ampacity",
                "r20",
                "r90",
                "x50",
                "x60",
                "cores",
                "ampacity_dc",
            ):
                if key in row:
                    row[key] = float(row[key])
            # For these Draka multicore constructions the slash denotes the screen.
            # G counts the protective core. Only the other equal cores may carry N.
            if row.get("method") == "B4" and row["usage"] == "power":
                geometry = re.search(r"\b(\d+)([Gx])(\d+(?:[.,]\d+)?)(?:/[\d.,]+)?\s+[\d.,]+/[\d.,]+ kV$", row["name"])
                if geometry and int(geometry[1]) == row.get("cores") and float(geometry[3].replace(",", ".")) == row.get("area"):
                    row["equal_working_cores"] = int(geometry[1]) - (geometry[2] == "G")
            if row["usage"] == "power":
                row.update(
                    conditions="Fast installasjon, 45 °C omgivelse og 90 °C leder. Basis B.4.",
                    factor=1.0,
                )
            elif row["usage"] in ("instrument", "data"):
                row["conditions"] = (
                    "Instrument-/datakabel. Ingen strømføringsevne for kraftlast."
                )
            else:
                row["conditions"] = (
                    "Produktgeometri. Angi separat dokumentert strømføringsevne for valgt installasjon."
                )
            if row["family"] in ("PN", "RK") and row.get("area") in WIRE_RATINGS:
                row.update(
                    method="PVC70",
                    conditions="Velg A1 eller B1, tre belastede kobberledere ved 70 °C.",
                )
            result.append(row)
    return result


def _rated_configuration(
    row,
    *,
    installation=GENERAL,
    temperature=45,
    grouping=SINGLE,
    hz=50,
    manual_factor=None,
    manual_ref="",
):
    row = dict(row)
    if row.get("method") == "PVC70":
        if (
            installation not in (WIRE_A1, WIRE_B1)
            or grouping not in WIRE_GROUPS
            or temperature not in WIRE_TEMPS
        ):
            raise ValueError(
                "Velg dokumentert rørforlegning, gruppering og temperatur for PVC-ledere."
            )
        amps = WIRE_RATINGS.get(row.get("area"))
        if amps is None:
            raise ValueError("Tverrsnittet er utenfor ledningstabellen.")
        if hz == 0:
            raise ValueError("Rørforlegningstabellen gjelder tre belastede AC-ledere.")
        row.update(
            usage="power",
            ampacity=amps[installation == WIRE_B1],
            factor=WIRE_TEMPS[temperature] * WIRE_GROUPS[grouping],
            installation=installation,
            temperature=temperature,
            grouping=grouping,
            frequency=f"{hz} Hz",
            conditions=f"{installation}. Cu/PVC 70 °C. {temperature} °C luft, {grouping}. "
            f"kt {WIRE_TEMPS[temperature]:g} × kg {WIRE_GROUPS[grouping]:g}. Schneider Electric G12/G16/G20 "
            f"(IEC 60364-5-52). {SCHNEIDER}. Verifiser at valgt forlegning gjelder prosjektet.",
        )
        return row
    if row.get("method") != "B4":
        return row
    if installation == CUSTOM:
        try:
            factor = float(str(manual_factor).replace(",", "."))
        except ValueError:
            raise ValueError("Angi en positiv samlet faktor.") from None
        if not math.isfinite(factor) or factor <= 0 or not manual_ref.strip():
            raise ValueError(
                "Egen forlegning krever positiv samlet faktor og dokumentreferanse."
            )
        notes = f"Overstyrt totalfaktor {factor:g} · {manual_ref.strip()}"
    elif installation == GENERAL:
        if temperature not in TEMPERATURES or grouping not in GROUPS:
            raise ValueError("Velg dokumentert temperatur og gruppering.")
        if grouping == BUNCHED and row["cores"] == 1:
            raise ValueError(
                "Flere enn seks enlederkabler uten fri luft krever eget grunnlag fra Annex A."
            )
        if grouping == BUNCHED and row["cores"] < 2:
            raise ValueError("Grupperingsfaktoren gjelder flerlederkabler.")
        thermal = TEMPERATURES[temperature]
        group = 0.85 if grouping == BUNCHED else 1.0
        factor = thermal * group
        notes = (
            f"{temperature} °C luft, 90 °C leder · {grouping}. kt {thermal:g} × kg {group:g}. "
            f"Draka 2016 s. 206–207. DNV 10.02.2022: {DNV}. "
            "Ved tett bunt med samtidig full kontinuerlig belastning kreves separat Annex A-vurdering."
        )
    else:
        raise ValueError("Ukjent forlegning.")
    if not hz and "ampacity_dc" in row:
        row["ampacity"] = row["ampacity_dc"]
    if hz not in (50, 60, 0):
        raise ValueError("Velg 50 Hz, 60 Hz eller likestrøm.")
    row.update(
        installation=installation,
        temperature=temperature,
        grouping=grouping,
        conditions=f"{installation}. {notes}",
        factor=factor,
        frequency="DC" if not hz else f"{hz} Hz",
    )
    row.pop("x_ohm_km", None)
    return apply_operating_impedance(row, hz)


def apply_operating_impedance(row, hz):
    """Use catalogued R90 for operating drop and X at the active frequency."""
    if row.get("r90") and row.get("area"):
        row["rho"] = row["r90"] * row["area"] / 1000
        row["conditions"] += (
            " Resistivt spenningsfall bruker tabellens R90; AC-tillegg må vurderes."
        )
    if hz and row.get(f"x{hz}") is not None:
        row["x_ohm_km"] = row[f"x{hz}"]
    return row


def temperature_value(value, label):
    try:
        result = float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{label} må oppgis i °C.") from None
    if not math.isfinite(result) or result <= -273.15:
        raise ValueError(f"{label} må være et endelig tall over absolutt null.")
    return result


def ambient_value(value):
    return temperature_value(value, "Omgivelsestemperaturen")


def _catalog_product_key(row):
    return row.get("name"), row.get("family"), row.get("area"), row.get("reference")


@lru_cache(maxsize=1)
def _catalog_conductor_limits():
    return {_catalog_product_key(row): row["conductor_limit"]
            for row in standard_rows() if "conductor_limit" in row}


def conductor_limit(row):
    """Continuous rating from the selected product, including older project snapshots."""
    limit = row.get("conductor_limit")
    if limit not in (None, ""):
        return temperature_value(limit, "Maksimal ledertemperatur")
    if row.get("name") and row.get("reference"):
        return _catalog_conductor_limits().get(_catalog_product_key(row))
    return None


def _thermal_issue(row, ambient):
    limit = conductor_limit(row)
    table = {"B4": 90, "PVC70": 70}.get(row.get("method"))
    if limit is not None and ambient >= limit:
        return "no_margin", (
            f"Omgivelse {ambient:g} °C, tillatt kontinuerlig ledertemperatur {limit:g} °C. "
            "Ingen termisk margin for kontinuerlig belastning."
        )
    if table is not None and limit is not None and table > limit:
        return "no_table", f"Tabellen forutsetter {table:g} °C leder. Kabelens tillatte ledertemperatur er {limit:g} °C."
    if table is not None and ambient >= table:
        return "no_table", f"Omgivelse {ambient:g} °C gir ingen termisk margin ved tabellens ledertemperatur på {table:g} °C."
    if ambient >= 90 and limit is None and row.get("ampacity") is not None:
        return "no_table", "Dokumentert kontinuerlig ledertemperatur mangler for denne høytemperaturbruken."
    return "", ""


def rating_issue(data):
    """Check the stored rating against the actual, possibly inherited, ambient."""
    row = data.get("cable_basis") or {}
    if not row or row.get("usage") in ("data", "instrument"):
        return "", ""
    raw = data.get("ambient_temp")
    temp = row.get("temperature") if raw in (None, "") else raw
    if temp not in (None, ""):
        try:
            actual = ambient_value(temp)
            issue = _thermal_issue(row, actual)
            rated_at = row.get("temperature")
            if issue[0]:
                return issue
            if rated_at not in (None, "") and actual != ambient_value(rated_at):
                return "no_table", (
                    f"Omgivelse {actual:g} °C. Lagret strømføringsevne gjelder {float(rated_at):g} °C. "
                    "Velg grunnlag for den faktiske temperaturen."
                )
        except (TypeError, ValueError):
            return "no_table", "Ugyldig omgivelsestemperatur eller temperaturgrunnlag."
    installation = data.get("installation")
    if installation and row.get("installation") and row["installation"] != installation:
        return "no_table", "Den lagrede strømføringsevnen gjelder en annen forlegningsmåte enn den aktuelle."
    frequency = row.get("frequency")
    if frequency and data.get("system") == "DC" and frequency != "DC":
        return "no_table", "Kabelens lagrede strømføringsevne gjelder vekselstrøm."
    if frequency and data.get("system") in ("AC1", "AC3"):
        if frequency == "DC":
            return "no_table", "Kabelens lagrede strømføringsevne gjelder likestrøm."
        if data.get("frequency") not in ("", None):
            try:
                f_hz = float(str(data["frequency"]).replace(",", "."))
                rated_hz = float(str(frequency).removesuffix(" Hz").replace(",", "."))
            except ValueError:
                return "no_table", "Kabelens frekvensgrunnlag er uavklart."
            if f_hz != rated_hz:
                return "no_table", "Kabelens lagrede grunnlag gjelder en annen frekvens enn mateveien."
    return row.get("rating_status", ""), row.get("rating_reason", "")


def unrated_usage(row):
    """A missing current rating must not turn a signal link into a power path."""
    usage = row.get("usage")
    return usage if usage in ("data", "instrument") else "unrated"


def configure(row, *, installation=GENERAL, temperature=45, grouping=SINGLE, hz=50,
              manual_factor=None, manual_ref=""):
    """Keep geometry, impedance and ambient even when Iz cannot be determined."""
    row = dict(row)
    method = row.get("method")
    t = None if temperature in ("", None) else ambient_value(temperature)
    status, reason = "", ""
    if t is None:
        if method not in ("B4", "PVC70") and row.get("ampacity") is None:
            return row
        status, reason = "no_table", "Oppgi faktisk omgivelsestemperatur for å bestemme strømføringsevnen."
    elif (thermal := _thermal_issue(row, t))[0]:
        status, reason = thermal
    elif method == "B4" and installation == GENERAL and t not in TEMPERATURES:
        status, reason = "no_table", f"B.4-katalogen har ingen dokumentert temperaturfaktor ved {t:g} °C."
    elif method == "PVC70" and t not in WIRE_TEMPS:
        status, reason = "no_table", f"PVC-tabellen har ingen dokumentert temperaturfaktor ved {t:g} °C."
    elif row.get("rating_status") and not row.get("ampacity"):
        status, reason = "no_table", f"Prosjektraden mangler en brukbar tabellverdi ved {t:g} °C. Velg den opprinnelige katalograden."
    elif method not in ("B4", "PVC70") and row.get("ampacity") is not None:
        if row.get("temperature") in (None, "") or ambient_value(row["temperature"]) != t:
            status, reason = "no_table", f"Raden mangler en strømverdi dokumentert ved {t:g} °C."
    if not status:
        configured = _rated_configuration(row, installation=installation, temperature=t,
            grouping=grouping, hz=hz, manual_factor=manual_factor, manual_ref=manual_ref)
        configured["temperature"] = t
        if installation == CUSTOM and method == "B4":
            configured["manual_ref"] = manual_ref.strip()
        return configured

    # No lookup beyond a published table. Electrical properties are independent
    # of the missing thermal factor; the conductor model is labelled at 90 °C.
    row.pop("ampacity", None)
    row.pop("factor", None)
    row.update(usage=unrated_usage(row), temperature=t, rating_status=status, rating_reason=reason,
               conditions=reason, installation=installation, grouping=grouping,
               frequency=f"{hz:g} Hz" if hz else "DC")
    return apply_operating_impedance(row, hz)


def company_file():
    base = Path(
        os.environ.get("APPDATA")
        or os.environ.get("XDG_CONFIG_HOME")
        or Path.home() / ".config"
    )
    return base / "Voltverk" / "kabelbibliotek.json"


def read_company(path=None):
    path = path or company_file()
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Det lokale kabelbiblioteket har ugyldig format.")
    return data


def save_company(rows, original, path=None):
    """Serialize concurrent writes. Refresh the manager if another editor saved first."""
    path = path or company_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as f:
        temp = Path(f.name)
    lock = path.with_suffix(".lock")
    try:
        with lock.open("x") as handle:
            handle.write(str(os.getpid()))
        try:
            if read_company(path) != original:
                raise ValueError(
                    "Katalogen er endret i et annet vindu. Åpne katalogen på nytt."
                )
            temp.write_text(
                json.dumps(rows, ensure_ascii=False, indent=1, allow_nan=False),
                encoding="utf-8",
            )
            os.replace(temp, path)
        finally:
            lock.unlink(missing_ok=True)
    except FileExistsError:
        raise ValueError(
            f"Biblioteket er opptatt. Ved avbrutt lagring, kontroller låsfilen {lock}."
        ) from None
    finally:
        temp.unlink(missing_ok=True)
