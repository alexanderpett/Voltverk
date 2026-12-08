"""ABB XT4V 160 fixed 3P, front terminals, with the specified Ekip Dip LSI release."""

from math import inf, nextafter, sqrt

from engine import number

CATALOGUE = (
    "https://library.e.abb.com/public/946efedf6071472681c39488ef6b2f12/"
    "1SDC210100D0206_Tmax%20XT_IEC_EN_08_2024.pdf"
)
MODEL = "abb_xt4v_160_3p_ekip_dip_lsi"
BODY = "1SDA100261R1"
TRIP_UNITS = {40: "1SDA100269R1", 63: "1SDA100270R1", 100: "1SDA100271R1", 160: "1SDA100272R1"}
PICKUPS = (1, 1.5, 2, 2.5, 3, 3.5, 4.5, 5.5, 6.5, 7, 7.5, 8, 8.5, 9, 10)
CONDITIONS = (
    "XT4V 160, 3P, Ekip Dip LSI, 50/60 Hz AC. Kald utløser med tilbakestilt termisk minne. "
    "ABBs toleranser gjelder ved full egenforsyning fra to eller tre faser. "
    "t1 gjelder ved 3 × I1. Kortslutningstersklene I2 og I3 er multipler av utløserens In. "
    "ABB oppgir I-trinnets utløsertid til høyst 40 ms. Total brytetid må dokumenteres separat."
)


def industrial_profiles():
    for amps, unit in TRIP_UNITS.items():
        name = f"Tmax XT4V 160 · Ekip Dip LSI {amps} A 3P"
        yield {
            "id": f"ABB-{BODY}+{unit}", "kind": "breaker", "name": name,
            "data": {
                "manufacturer": "ABB", "model": name, "order_code": f"{BODY} + {unit}",
                "device_class": "Effektbryter", "poles": 3, "rating": amps, "frame_iu_a": 160,
                "operating_system": "AC3", "product_standard": "IEC 60947-2",
                "trip_unit": "Ekip Dip LSI", "trip_class": "Elektronisk · LSI",
                "protection_model": MODEL, "breaking_designation": "V",
                "adjustable_ir": True, "thermal_setting_range_a": [round(.4 * amps, 2), amps],
                "equipment_ref": f"ABB 1SDC210100D0206, s. 8/40, 8/45–46. {CATALOGUE}#page=277",
                "max_operating_ac_v": 690, "max_operating_ac_ref": CATALOGUE + "#page=25",
                "icu_standard": "IEC 60947-2", "icu_frequencies_hz": [50, 60],
                "icu_ka": 50, "icu_voltage": "690 V AC, 50/60 Hz",
                "icu_ratings": [
                    {"min_v": lo, "max_v": hi, "ka": ka}
                    for lo, hi, ka in ((220, 240, 200), (380, 415, 150), (440, 440, 150),
                                       (500, 500, 85), (525, 525, 70), (690, 690, 50))
                ],
                "icu_ref": CATALOGUE + "#page=25",
                "curve_ref": f"ABB 1SDC210100D0206, s. 3/25 og 3/27. {CATALOGUE}#page=63",
                "curve_conditions": CONDITIONS,
                "description": (f"Bryterdel {BODY} med frontklemmer og separat utløser {unit}. "
                                f"In = {amps} A. Icu og Ics ved 690 V AC er 50 kA for denne kombinasjonen. "
                                f"ABB s. 2/2–3, fotnote 2 og 3. {CATALOGUE}#page=24"),
            },
        }


def supported(data):
    unit = TRIP_UNITS.get(number(data, "rating"))
    return (unit is not None and data.get("order_code") == f"{BODY} + {unit}"
            and data.get("protection_model") == MODEL and number(data, "poles") == 3
            and data.get("manufacturer") == "ABB" and data.get("trip_unit") == "Ekip Dip LSI"
            and data.get("operating_system") == "AC3" and number(data, "frame_iu_a") == 160)


def options(data):
    amps = number(data, "rating")
    thresholds = tuple(round(amps * x, 3) for x in PICKUPS) + ("off",)
    return {
        "ir_a": tuple(round(amps * percent / 100, 3) for percent in range(40, 101, 2)),
        "tr_s": (3, 12, 36, 60), "isd_a": thresholds, "short_i2t": ("off", "on"),
        "short_delay_s": (.05, .1, .2, .4), "ii_a": thresholds,
    }


def characteristic(data, system):
    result = {"bands": [], "thresholds": [], "transitions": [], "warnings": [], "status": "missing",
              "reference": CATALOGUE + "#page=63", "conditions": CONDITIONS}
    if (system not in (None, "", "AC", "AC3") or
            data.get("frequency") not in (None, "") and number(data, "frequency") not in (50, 60)):
        result["warnings"].append("XT4V-karakteristikken gjelder trefase 50/60 Hz AC.")
        return result

    choices = options(data)
    dials = {k: data[k] if data.get(k) in ("off", "on") else number(data, k) for k in choices}
    tolerance_ref = CATALOGUE + "#page=65"
    for key, name, low, high in (("ir_a", "Ir", 1.05, 1.30), ("isd_a", "Isd", .9, 1.1), ("ii_a", "Ii", .9, 1.1)):
        value = dials[key]
        if value in choices[key] and value != "off":
            result["thresholds"].append({"name": name, "lo_a": low * value, "hi_a": high * value,
                                         "reference": tolerance_ref})
    required = ["ir_a", "tr_s", "isd_a", "ii_a"]
    if dials["isd_a"] != "off":
        required.extend(("short_i2t", "short_delay_s"))
    if any(dials[k] not in choices[k] for k in required):
        result["warnings"].append("Velg de faktiske innstillingene for aktive L-, S- og I-trinn.")
        return result

    amps = number(data, "rating")
    ir, tr = dials["ir_a"], dials["tr_s"]
    isd = inf if dials["isd_a"] == "off" else dials["isd_a"]
    ii = inf if dials["ii_a"] == "off" else dials["ii_a"]
    # The lower-current tolerance is valid below 4 In. Stop before any faster
    # stage can operate, including the uncertainty interval at its pickup.
    end = nextafter(min(4 * amps, .9 * isd, .9 * ii), 0)
    if 2 * ir < end:
        reference_current = 3 * ir
        currents = sorted({2 * ir, end} | ({reference_current} if reference_current <= end else set()))
        points = []
        for current in currents:
            time = tr * (reference_current / current) ** 2
            points.append((current, .9 * time, 1.1 * time))
        result["bands"].append({
            "name": "L · kald utløsertid", "kind": "trip", "points": points,
            "anchor_currents_a": [reference_current] if reference_current <= end else [],
            "reference": f"ABB 3/25, t=k/I², og 3/27, tidstoleranse. {tolerance_ref}",
        })
    if isd != inf and dials["short_i2t"] == "off":
        delay = dials["short_delay_s"]
        # Where cold L can operate before S, omit the interval. S is certain
        # only above its highest pickup and below the earliest I pickup.
        crossover = 3 * ir * sqrt(.9 * tr / (1.1 * delay))
        start = nextafter(1.1 * isd, inf)
        stop = nextafter(min(4 * amps, .9 * ii, crossover), 0)
        if start < stop:
            result["bands"].append({
                "name": "S · fast utløserforsinkelse", "kind": "trip",
                "points": [(a, .9 * delay, 1.1 * delay) for a in (start, stop)],
                "reference": f"ABB 3/25, t=k, og 3/27, tidstoleranse. {tolerance_ref}",
            })
    result["warnings"].append("L vises fra 2 × I1. Tidsbåndene slutter før 4 × In og ved mulige trinnskifter. "
                              "For invers S og momentanutløser I vises innstilte terskler.")
    result["status"] = "available"
    return result
