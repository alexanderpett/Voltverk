"""Documented NSX630N / MicroLogic 2.3 (C63N32D630), 3P distribution release.

Graph readings are for the illustration only. Fixed maximum trip-unit times and
a non-trip/clearing interval are represented separately from those readings.
"""
from math import exp, log, nextafter

from engine import number

MODEL = "nsx630n_micrologic_2_3"
SKU = "C63N32D630"
PRODUCT = "https://www.se.com/ww/en/product/C63N32D630/"
GUIDE = "https://productinfo.se.com/compactnsxuserguide/doca0187-compact-nsx-user-guide/English/DOCA0187EN-04.pdf"
DIALS = "https://www.se.com/ww/en/download/document/NNZ4765307/"
PLOT = GUIDE + "#page=243"
MANUAL = GUIDE + "#page=180"
PRESETS = (250, 280, 320, 350, 400, 450, 500, 570, 630)
FINE = (.90, .92, .93, .94, .95, .96, .97, .98, 1)
IR = tuple(sorted({round(io * dial, 2) for io in PRESETS for dial in FINE}))
ISD = (1.5, 2, 3, 4, 5, 6, 7, 8, 10)
II = 6930
# Sparse readings of the two long-time traces on the 630 A panel of p.243.
# For each time in seconds, the two currents are expressed in multiples of Ir.
# 8,000 s is the upper limit of these readings. No asymptote is extrapolated.
THERMAL = ((8000, 1.04, 1.18), (3000, 1.05, 1.19), (1000, 1.09, 1.25),
           (600, 1.18, 1.35), (400, 1.31, 1.49), (200, 1.66, 1.90),
           (100, 2.23, 2.53), (40, 3.38, 3.81), (16, 5.22, 5.90),
           (8, 7.33, 8.29), (6, 8.45, 9.58))


def supported(data):
    return (data.get("protection_model") == MODEL and data.get("order_code") == SKU
            and data.get("manufacturer") == "Schneider Electric" and data.get("trip_unit") == "MicroLogic 2.3"
            and number(data, "poles") == 3 and number(data, "rating") == 630
            and data.get("operating_system") == "AC")


def options(data):
    ir = number(data, "ir_a")
    return {"ir_a": IR, "isd_a": tuple(round(ir * m, 3) for m in ISD) if ir in IR else ()}


def _graph_time(x, column):
    """Read one edge of the L band on log axes, clipped to the drawing window."""
    if x <= THERMAL[0][column]:
        return THERMAL[0][0]
    for a, b in zip(THERMAL, THERMAL[1:]):
        if x <= b[column]:
            f = log(x / a[column]) / log(b[column] / a[column])
            return a[0] * exp(f * log(b[0] / a[0]))
    return None


def characteristic(data, system):
    note = "DOCA0187EN-04 s. 243. Avlest grafikk ved strøm i en fase, I/Ir. Avlesningene er omtrentlige."
    result = {"reference": MANUAL, "bands": [], "limits": [], "thresholds": [], "transitions": [],
              "conditions": note, "warnings": [], "status": "missing"}
    if system not in (None, "", "AC", "AC1", "AC3") or (
            data.get("frequency") not in (None, "") and number(data, "frequency") not in (50, 60)):
        result["warnings"].append("NSX630N har dokumentert 50/60 Hz AC-grunnlag.")
        return result
    ir, isd = number(data, "ir_a"), number(data, "isd_a")
    if ir not in IR or isd not in options(data)["isd_a"]:
        result["warnings"].append("Velg faktisk Ir og Isd. Fast tr er 16 s ved 6 × Ir. Fast Ii er 6930 A.")
        return result
    if (("ii_a" in data and number(data, "ii_a") != II)
        or ("tr_s" in data and number(data, "tr_s") != 16)
        or data.get("short_delay_s") not in (None, "") or data.get("short_i2t") not in (None, "")):
        result["warnings"].append("Innstillingene avviker fra den faste 2.3-utløseren. Kontroller verndata.")
        return result
    small, large = .85 * isd, 1.15 * isd
    instant_lo, instant_hi = .85 * II, 1.15 * II
    result["thresholds"] = [{"name": name, "lo_a": lo, "hi_a": hi, "reference": MANUAL}
                            for name, lo, hi in (("Isd", small, large), ("Ii", instant_lo, instant_hi))]

    def visual(name, points, ref, kind="transition"):
        result["transitions"].append({"name": name, "points": points, "conditions": note, "reference": ref, "kind": kind})

    # Only plot thermal shape within the part of the envelope read from the guide.
    end = min(small, instant_lo, THERMAL[-1][1] * ir)
    multipliers = sorted({v for row in THERMAL for v in row[1:] if v * ir < end} | {end / ir})
    thermal = [(m * ir, _graph_time(m, 1), _graph_time(m, 2)) for m in multipliers
               if THERMAL[0][1] <= m <= THERMAL[-1][1]]
    if len(thermal) > 1:
        visual("L · grafisk avlest fra produktkurve", thermal, PLOT, "graphic")
    if large < instant_lo:
        result["bands"].append({"name": "S · ikke-utløsning til maksimal brytetid", "kind": "trip_to_clearing",
                                "points": [(nextafter(large, float("inf")), .020, .080),
                                           (nextafter(instant_lo, 0), .020, .080)],
                                "reference": MANUAL, "conditions": "Isd ±15 %. Fast korttidsforsinkelse."})
        if thermal and abs(thermal[-1][0] - small) < 1e-6:
            # Variation in pickup admits both the slow and fast operating regions.
            # This visual area supplies no time evidence for a current within it.
            visual("Isd · overgang ±15 %", [(small, .020, thermal[-1][2]),
                   (large, .020, min(thermal[-1][2], _graph_time(large / ir, 2) or thermal[-1][2]))], MANUAL)
    # Upper clearing time for I, only up to the maximum current supported at
    # every recorded operating voltage and before the reflex region in fig.243.
    result["limits"].append({"name": "I · maksimal brytetid", "low_a": nextafter(instant_hi, float("inf")),
                             "high_a": 10000, "max_s": .050, "reference": GUIDE + "#page=181"})
    if ir == 630 and large < instant_lo:
        # The guide's instantaneous graphic is shown for In = Ir. The fixed
        # pickup in primary amperes is authoritative with any permitted Ir.
        visual("Ii · kurveavlesning ved Ir = 630 A",
               [(instant_lo, .020, .080), (instant_hi, .012, .080)], PLOT, "graphic")
    result["warnings"].append("L og terskeloverganger er grafiske avlesninger. "
                              "Fast tr = 16 s ved 6 × Ir. Ii = 6930 A. Under 0,1 s kan strømbegrensning få betydning.")
    result["status"] = "available"
    return result
