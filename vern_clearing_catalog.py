"""Additional fixed Acti9 AC breakers with a published short-circuit time bound.

Only the ordering tables in the cited edition are used, not possible SKUs built
by freely combining digits. Time/current samples are display data. The separate
manufacturer_clearing module checks the installed duty and the numerical limit.
"""

from manufacturer_curves import RATINGS, SCHNEIDER_CURVES, SCHNEIDER_THERMAL, _mcb
from vern_schneider_catalog import CATALOGUE, VDE

# CA908024E v4.1, printed p. 3. Vector intersections at multiples of In.
# Widening is outward by >= 7% at each anchor, as in docs/kurveavlesning.md.
IC60_SMALL = (  # DB124180, upper left, NOT the 6–63 A figure.
    (1.5, 44, 880), (1.6, 31, 330), (1.75, 20, 160), (2, 12, 78),
    (2.25, 9.1, 51), (2.55, 6.7, 35), (2.8, 5.4, 28), (3, 4.8, 24),
)
C120_THERMAL = (  # DB124207, lower left, C120N/H.
    (1.5, 94, 2000), (1.6, 50, 1100), (1.75, 26, 510), (2, 12, 220),
    (2.25, 6.9, 120), (2.55, 4, 68), (2.8, 2.8, 48), (3, 2.2, 38),
)
CURVE_REF = "Schneider Electric CA908024E v4.1, s. 2–3. " + SCHNEIDER_CURVES
TEST_THRESHOLD = {"B": (3, 5), "C": (5, 10), "D": (10, 14)}
# Acti9 catalogue PDF pp. 9 and 11, 4, 8 or 12 × In with ±20% tolerance.
IC60_NH_MAGNETIC = {"B": (3.2, 4.8), "C": (6.4, 9.6), "D": (9.6, 14.4)}
# The old 94 profiles retain their IDs, display names and installed references.
LEGACY_IC60 = {
    **{prefix: RATINGS for prefix in ("741", "743", "832", "833", "834", "842", "843", "844")},
    **{prefix: RATINGS[:7] for prefix in ("732", "742")},
}
# Intersect the Singapore Acti9 order table with VDE 40029044, annex 100A.
# Several catalogue codes are absent from the certificate's SKU list.
ABSENT_FROM_VDE = {"A9F74470", "A9F84270", "A9F84402", "A9F84403", "A9F84404"}
IC60_FAMILIES = (
    # family, code digit, order page, Icn page, Icn (kA), annex pages
    ("iC60N", "7", 8, 8, 6, "7–12"),
    ("iC60H", "8", 11, 10, 10, "13–18"),
    ("iC60L", "9", 12, 12, 15, "18–21"),
)


def _ic60_additions():
    for family, digit, order_page, duty_page, ka, annex in IC60_FAMILIES:
        for letter, curve_digit in (("B", "3"), ("C", "4"), ("D", "5")):
            if family == "iC60L" and letter == "D":
                continue  # In the L table, digit 5 denotes K.
            for poles in (1, 2, 3, 4):
                prefix = digit + curve_digit + str(poles)
                for amps in (.5, 1, 2, 3, 4, *RATINGS):
                    if amps in LEGACY_IC60.get(prefix, ()):
                        continue
                    if letter == "D" and amps > 40:
                        continue  # 50 and 63 A absent from the annex order list.
                    if family == "iC60L" and (amps == 13 or amps > 40):
                        continue
                    code = "A9F" + prefix + ("70" if amps == .5 else f"{amps:02d}")
                    if code in ABSENT_FROM_VDE:
                        continue
                    scope = "0,5–4 A" if amps <= 4 else "6–63 A"
                    model = f"Acti9 {family} {poles}P {letter}{amps:g}".replace(".", ",")
                    magnetic = TEST_THRESHOLD if family == "iC60L" else IC60_NH_MAGNETIC
                    row = _mcb(
                        "Schneider Electric-" + code, "Schneider Electric", model, code, amps, poles,
                        letter, IC60_SMALL if amps <= 4 else SCHNEIDER_THERMAL, magnetic[letter],
                        CATALOGUE + f"#page={order_page}", CATALOGUE + f"#page={duty_page}", CURVE_REF,
                        f"{scope}, 30 °C, 50/60 Hz AC. Grafisk avlest termisk bånd. "
                        "Øvre total brytetid 10 ms kun i dokumentert magnetområde.",
                        voltage="230" if poles == 1 else "400", time_kind="clearing", breaking_ka=ka,
                    )
                    data = row["data"]
                    data.update(product_standard="EN 60898-1:2019",
                                description=f"VDE 40029044, bestillingsliste s. {annex}. {VDE}#page=3")
                    if family == "iC60L":
                        data["curve_conditions"] += " Bruk av tidsgrensen krever 30 °C ved vernet."
                    elif poles > 1:
                        data.update(icn1_ka=ka, icn1_voltage="230 V AC, 50/60 Hz",
                                    icn1_ref=CATALOGUE + ("#page=9" if family == "iC60N" else "#page=11"))
                    yield row


# Columns for 63, 80, 100, 125 A. C120N 3P and 4P C skip specific codes.
# Optional French 4P variants excluded. Pages 18–20, Acti9 ordering tables.
C120_ORDER = {
    "C120N": {
        1: ((18340, 18341, 18342, 18343), (18356, 18357, 18358, 18359), (18378, 18379, 18380, 18381)),
        2: ((18344, 18345, 18346, 18347), (18360, 18361, 18362, 18363), (18382, 18383, 18384, 18385)),
        3: ((18348, 18349, 18350, 18351), (18364, 18365, 18367, 18369), (18386, 18387, 18388, 18389)),
        4: ((18352, 18353, 18354, 18355), (18371, 18372, 18374, 18376), (18390, 18391, 18392, 18393)),
    },
    "C120H": {
        1: ((18401, 18402, 18403, 18404), (18445, 18446, 18447, 18448), (18489, 18490, 18491, 18492)),
        2: ((18412, 18413, 18414, 18415), (18456, 18457, 18458, 18459), (18500, 18501, 18502, 18503)),
        3: ((18423, 18424, 18425, 18426), (18467, 18468, 18469, 18470), (18511, 18512, 18513, 18514)),
        4: ((18434, 18435, 18436, 18437), (18478, 18479, 18480, 18481), (18522, 18523, 18524, 18525)),
    },
}


def _c120():
    for family, ordering in C120_ORDER.items():
        duty_page, ka = (18, 10) if family == "C120N" else (20, 15)
        for poles, groups in ordering.items():
            order_page = 19 if family == "C120N" and poles > 2 else duty_page
            for letter, codes in zip("BCD", groups):
                for amps, suffix in zip((63, 80, 100, 125), codes):
                    code = "A9N" + str(suffix)
                    model = f"Acti9 {family} {poles}P {letter}{amps}"
                    yield _mcb(
                        "Schneider Electric-" + code, "Schneider Electric", model, code, amps, poles,
                        letter, C120_THERMAL, TEST_THRESHOLD[letter], CATALOGUE + f"#page={order_page}",
                        CATALOGUE + f"#page={duty_page}", CURVE_REF,
                        "C120N/H, 30 °C, 50/60 Hz AC. Grafisk avlest termisk bånd. "
                        "Øvre total brytetid 10 ms kun i dokumentert magnetområde.",
                        voltage="230" if poles == 1 else "230–400", time_kind="clearing", breaking_ka=ka,
                    )


def clearing_profiles():
    yield from _ic60_additions()
    yield from _c120()
