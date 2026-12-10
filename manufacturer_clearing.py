"""Upper bounds expressly stated for completed interruption by the manufacturer."""

from dataclasses import dataclass
from functools import lru_cache
from itertools import chain
from math import inf, nextafter

from cable_catalog import temperature_value
from engine import number, ref
from manufacturer_curves import SCHNEIDER_CURVES, graphical_mcb_profiles

IC60_REF = ("Schneider Electric CA908024E v4.1, s. 2–3, total brytetid i magnetområdet. "
            + SCHNEIDER_CURVES.split("#")[0] + "#page=1")


@dataclass(frozen=True)
class ClearingDomain:
    low_a: float   # Inclusive sustained RMS current through the device.
    high_a: float  # Inclusive.
    upper_s: float
    reference: str
    stage: str
    pickup_a: float


@lru_cache(maxsize=1)
def _ic60_articles():
    # Use the approved order lists, including distinct 2P, 3P and 4P orders.
    from protective_catalog import _schneider_ic60n_2p
    from vern_schneider_catalog import schneider_profiles

    rows = chain(graphical_mcb_profiles(), _schneider_ic60n_2p(), schneider_profiles())
    articles = {}
    for row in rows:
        data = row["data"]
        if (data["manufacturer"] == "Schneider Electric" and data["characteristic"] in ("B", "C")
                and 6 <= data["rating"] <= 63 and data["curve_ref"].endswith(SCHNEIDER_CURVES)
                and ("iC60N" in row["name"] or "iC60H" in row["name"])):
            articles[data["order_code"]] = data
    return articles


def _ic60(data):
    original = _ic60_articles().get(ref(data, "order_code"))
    if original is None or any(data.get(key) != original[key] for key in
                               ("manufacturer", "model", "characteristic", "device_class", "operating_system")):
        return None
    incompatible_settings = ("isd_a", "ii_a", "magnetic_setting_a", "tr_s", "short_delay_s",
                             "trip_unit", "rating_plug")
    if (number(data, "rating") != original["rating"] or number(data, "poles") != original["poles"]
            or data.get("adjustable_ir") or data.get("protection_model")
            or data.get("ir_a") not in (None, "") and number(data, "ir_a") != original["rating"]
            or any(data.get(k) not in ("", None) for k in incompatible_settings)
            or data.get("short_i2t")
            or data.get("instantaneous_a", original["instantaneous_a"]) != original["instantaneous_a"]
            or data.get("_curve_warning") or data.get("curve_invalidated_by")):
        return None
    return original


def clearing_source(data):
    """Return the manufacturer document for a recognised fixed device."""
    return IC60_REF if _ic60(data) is not None else ""


def operating_temperature_conflict(data, context):
    """Explain a known departure from the breaker's rated ambient conditions."""
    temperatures = (context.get("board_temperature_c"), data.get("board_temperature_c"))
    if all(v in (None, "") for v in temperatures) or _ic60(data) is None:
        return ""
    low, high = -35, 70  # Acti9 catalogue 2017, iC60N/H, PDF pp. 9 and 11.
    for raw in temperatures:
        if raw in (None, ""):
            continue
        try:
            temperature = temperature_value(raw, "Temperaturen ved vernet")
        except ValueError as error:
            return str(error)
        if not low <= temperature <= high:
            return (f"Temperaturen ved vernet er {temperature:g} °C. "
                    f"Dokumentert driftsområde for iC60 er {low} til +{high} °C.")
    return ""


def clearing_domains(data, context, fault_type="3P"):
    """Published total-clearing bounds for the specified installed AC duty."""
    from fault_trip_evidence import _capacity, operating_voltage_conflict

    original = _ic60(data)
    if original is None:
        return ()
    system = context.get("system")
    hz, volts = number(context, "frequency_hz"), number(context, "voltage_v")
    if (system not in ("AC1", "AC3") or hz not in (50, 60) or not volts
            or fault_type not in ("3P", "LL", "LN", "LPE")
            or fault_type == "3P" and (system != "AC3" or original["poles"] < 3)
            or context.get("coupled") or context.get("active") is False
            or context.get("current_is_device_current") is False or context.get("sustained") is False):
        return ()
    if operating_temperature_conflict(data, context):
        return ()
    applied_voltage = number(context, "operating_voltage_v") if "operating_voltage_v" in context else volts
    if not applied_voltage or applied_voltage > (230 if original["poles"] == 1 else 400) or operating_voltage_conflict(data, applied_voltage):
        return ()
    duty = _capacity(original, volts, system, hz, True, fault_type, context.get("fault_voltage_v"))
    installed = _capacity(data, volts, system, hz, True, fault_type, context.get("fault_voltage_v"))
    if duty is None or installed is None:
        return ()
    prospective = number(context, "prospective_max_a")
    if "prospective_max_a" in context and (prospective is None or prospective > min(duty, installed)):
        return ()
    amps = original["rating"]
    # The manufacturer says 'exceeds'. Use the upper threshold in its IEC
    # diagram, and do not cross into the high-current limiting-curve method.
    pickup = (5 if original["characteristic"] == "B" else 10) * amps
    low = nextafter(pickup, inf)
    high = min(20 * amps, duty, installed)
    if low > high:
        return ()
    return (ClearingDomain(low, high, .010, IC60_REF, "Magnetutløser", pickup),)
