"""Reference type tests for fixed B, C and D AC miniature circuit breakers.

Each point describes one specified laboratory test with an initial thermal
condition. These results cannot be joined into a curve or interpreted as total
clearing times. The project's separate product I2, I5 and manufacturer curves
retain their own provenance and meaning.
"""
from dataclasses import dataclass
from math import isfinite
import re


IEC = "IEC 60898-1:2015, tabell 7 og pkt. 9.10. https://webstore.iec.ch/en/publication/21972"
EN = ("EN 60898-1:2019, pkt. 8.6.1, tabell 7, prøve d og fotnote b. "
      "https://www.evs.ee/en/evs-en-60898-1-2019")
SIEMENS = ("Siemens SENTRON, Miniature Circuit Breakers – Technology, s. 22. "
           "https://cache.industry.siemens.com/dl/files/304/109482304/att_866617/v1/"
           "MiniatureCircuitBreakers_primer_EN_201601250852395217.pdf#page=22")
STANDARD = re.compile(r"\b(?P<family>(?:IEC\s*/\s*)?EN|IEC)\s*60898\s*[-‑–]\s*1(?!\d)"
                      r"(?:\s*:\s*(?P<year>\d{4}))?", re.I)
MAGNETIC = {"B": (3, 5), "C": (5, 10), "D": (10, 20)}
COLD = "Kaldt vern ved referansetemperatur (normalt 30 °C), uten forutgående belastning."


@dataclass(frozen=True)
class MCBTest:
    label: str
    current_a: float
    lower_s: float | None
    upper_s: float | None
    outcome: str
    condition: str
    reference: str
    # Bounds refer to the trip time t. A no-trip test through T means t > T.
    lower_inclusive: bool = False
    upper_inclusive: bool = False
    # Electronic device time steps may be defined strictly above a threshold.
    above_threshold: bool = False


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError, OverflowError):
        return None
    return number if isfinite(number) and number > 0 else None


def _declaration(data):
    """The date on a certificate/publication is not an edition of a standard."""
    refs = []
    en_2019 = False
    for key, citation in (("product_standard", "equipment_ref"), ("icn_standard", "icn_ref")):
        reference = str(data.get(citation) or "").strip()
        for item in STANDARD.finditer(str(data.get(key) or "")):
            if reference:
                refs.append(reference)
                if "EN" in item["family"].upper() and item["year"] == "2019":
                    en_2019 = True
    return en_2019, "; ".join(dict.fromkeys(refs))


def test_points(data, system=None):
    """Return applicable standard test currents; require a cited device declaration.

    An EN declaration without its edition gets the common no-trip criterion
    for test d. EN 2019's additional trip deadline requires that specific
    edition. IEC D special constructions require a product-specific I5.
    """
    family = str(data.get("operating_system") or "").upper()
    bus = str(system or "").upper()
    curve = str(data.get("characteristic") or "").strip().upper()
    amps = _number(data.get("rating"))
    device_class = str(data.get("device_class") or "").strip().casefold()
    frequency_ok = all(_number(data[key]) in (50, 60) for key in ("frequency", "frequency_hz")
                       if data.get(key) not in (None, ""))
    voltage = _number(data.get("voltage_v"))
    if (curve not in MAGNETIC or amps is None or amps > 125
            or data.get("adjustable_ir") or data.get("protection_model") or data.get("_curve_warning")
            or device_class in ("effektbryter", "jordfeilautomat", "motorvernbryter", "mccb", "rcbo")
            or (data.get("ir_a") not in (None, "") and _number(data["ir_a"]) != amps)
            or not frequency_ok or (voltage is not None and voltage > 440)
            or family not in ("", "AC", "AC1", "AC3") or bus not in ("", "AC", "AC1", "AC3")
            or {family, bus} == {"AC1", "AC3"}):
        return ()
    en_2019, device_ref = _declaration(data)
    if not device_ref:
        return ()
    standard_ref = f"{IEC}\n{EN}" if en_2019 else IEC
    ref = f"{standard_ref}\n{SIEMENS}\nProduktgrunnlag: {device_ref}"
    conventional_s = 3600 if amps <= 63 else 7200
    short_s = 60 if amps <= 32 else 120
    min_factor, max_factor = MAGNETIC[curve]
    tests = [
        MCBTest("I1", round(1.13 * amps, 9), conventional_s, None,
                "Skal holde i prøvetiden", COLD, ref),
        MCBTest("I2", round(1.45 * amps, 9), None, conventional_s, "Skal løse ut",
                "Varmt vern, umiddelbart etter I1. Strømmen økes jevnt til I2 innen 5 s.", ref),
        MCBTest("I3", round(2.55 * amps, 9), 1, short_s, "Skal løse ut", COLD, ref),
    ]
    if en_2019:
        # Common modifications to IEC, Table 7 test d. The exception for D
        # at or below 10 A permits the longer deadline, regardless of pole count.
        end = {"B": 45, "C": 15, "D": 4}[curve] * (1 if amps <= 32 else 2)
        condition = COLD
        if curve == "D" and amps <= 10:
            end = 8
            condition += " EN tillater t < 8 s ved In ≤ 10 A."
        tests.append(MCBTest("I4", min_factor * amps, .1, end, "Skal løse ut", condition,
                             f"{EN}\nProduktgrunnlag: {device_ref}"))
    else:
        tests.append(MCBTest("I4", min_factor * amps, .1, None, "Skal holde i 0,1 s", COLD, ref))
    condition = COLD
    if curve == "D" and not en_2019:
        # IEC table 7 allows special D variants with a higher test current.
        # Without an identified upper pickup, don't promise 0.1 s at 20 × In.
        i5 = _number(data.get("i5_a")) if str(data.get("i5_ref") or "").strip() else None
        zone = data.get("instantaneous_a")
        if i5 is None and isinstance(zone, (tuple, list)) and len(zone) == 2 and str(data.get("curve_ref") or "").strip():
            i5 = _number(zone[1])
        if i5 is None or data.get("curve_invalidated_by"):
            return tuple(tests)
        if i5 > max_factor * amps:
            if i5 != 50 * amps:
                return tuple(tests)
            max_factor = 50
            condition += " Særutførelse D, 50 × In ifølge dokumentert produktdata."
        ref += "\n" + str(data.get("i5_ref") or data.get("curve_ref"))
    tests.append(MCBTest("I5", max_factor * amps, None, .1, "Skal løse ut", condition, ref))
    return tuple(tests)
