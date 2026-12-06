"""Graphical readings from named manufacturers' figures. Times in seconds.

Rows are (multiples of rated current, lower visible time, upper visible time).
Only the interval common to both readable edges is represented. Time bounds
for quantitative bands were widened by at least 7% at each anchor as described in docs/kurveavlesning.md.
No graph reading is a certified time bound or selectivity limit.
"""

RATINGS = (6, 10, 13, 16, 20, 25, 32, 40, 50, 63)
SIEMENS_MANUAL = (
    "https://cache.industry.siemens.com/dl/files/792/45302792/att_1130773/v1/"
    "MAN_L1V30914799-01_en_en-US.pdf"
)
SIEMENS_CATALOG = (
    "https://cache.industry.siemens.com/dl/files/638/109750638/att_1102893/v1/"
    "03_Leitungsschutzschalter_LV10_042022_DE_202204291518002943.pdf#page=16"
)
ABB_PRODUCTS = (
    "https://library.e.abb.com/public/e1feaf53e4b99c8ac1257e36003719a4/"
    "Modular%20DIN%20Comps%20MCB%20RCB%20Meters%20Surge%209AKK106354A1400.pdf"
)
ABB_CURVES = (
    "https://library.e.abb.com/public/c874b174d67c4892b7d28f5b94aa48b9/"
    "B_ELSB_Cat_2022_01_MCBs.pdf"
)
ABB_CERTIFICATE = (
    "https://library.e.abb.com/public/e2e2eb42763647a6bdfb893b0a5472d8/"
    "Certificate%20AENOR_S200_B-C-D_UNE-EN%2060898_030-002431_G.pdf"
)
SCHNEIDER_CATALOG = (
    "https://ckm-content.se.com/ckmContent/sfc/servlet.shepherd/document/download/0698V00000p02ACQAY"
)
SCHNEIDER_CURVES = (
    "https://ckm-content.se.com/ckmContent/sfc/servlet.shepherd/document/download/0691H00000F9sX6QAJ#page=2"
)

# Siemens L1V30914799-01 (11/2022), pp. 67/68, B and C shaded figures.
SIEMENS_THERMAL = {
    "B": ((1.5, 52, 660), (1.6, 36, 370), (1.75, 23, 200), (2, 14, 105),
          (2.25, 9, 69), (2.55, 6.3, 46), (2.8, 4.4, 35), (2.9, 3.5, 31)),
    "C": ((1.5, 58, 1200), (1.6, 40, 540), (1.75, 25, 240), (2, 15, 110),
          (2.25, 10, 68), (2.55, 7.2, 49), (3, 4.8, 32), (3.5, 3.2, 21),
          (4, 2.4, 16), (4.5, 1.8, 13), (4.8, 1.5, 10.5)),
}
# Display-only adjoining parts of the two original Siemens figures. Their drawn
# upper and lower edges are clipped at 3600 s and 0.01 s. The very close x
# values retain the nearly vertical pickup edges at the source resolution.
SIEMENS_GRAPHICS = {
    "B": (
        ((1.13, 880, 3600), (1.15, 670, 3600), (1.20, 360, 3600), (1.25, 215, 3600),
         (1.33, 130, 3600), (1.34, 126, 3440), (1.37, 102, 2080), (1.4, 91, 1450),
         (1.45, 71, 850), (1.5, 52, 660)),
        ((2.9, 3.5, 31), (2.916, 3.4, 27), (2.93, .017, 27), (3, .014, 25),
         (3.2, .0113, 21), (3.5, .01, 16), (4, .01, 12.3), (4.9, .01, 8.1),
         (5.13, .01, 7), (5.15, .01, .018), (5.20, .01, .0159), (5.5, .01, .0117),
         (5.96, .01, .0106)),
    ),
    "C": (
        ((1.13, 2140, 3600), (1.15, 1210, 3600), (1.19, 620, 3600), (1.25, 300, 3600),
         (1.33, 165, 3600), (1.36, 140, 3600), (1.39, 117, 3100),
         (1.416, 98, 2300), (1.447, 85, 1640), (1.5, 58, 1200)),
        ((4.8, 1.5, 10.5), (4.99, 1.40, 8.8), (5.01, 1.36, 8.8),
         (5.03, .0173, 8.8), (5.19, .0134, 8.2), (5.41, .012, 7.5),
         (5.8, .0109, 6.6), (6.1, .01, 6), (7, .01, 4.7), (8, .01, 3.7),
         (9, .01, 2.77), (9.90, .01, 2.2), (9.95, .01, .017),
         (10.19, .01, .0146), (10.8, .01, .012), (11.5, .01, .0112),
         (12.12, .01, .0106)),
    ),
}
# Read from ABB's 2022 family curves, PDF p. 7 / printed p. 1/7.
# Trip time (cold-state), NOT total clearing time. These sparse visual samples
# are intentionally kept separate from any numerical verification input.
ABB_SAMPLES = {
    "B": [(1.88, 8, 550), (2.19, 4.7, 230), (2.55, 3.2, 120), (2.88, 2.3, 80)],
    "C": [
        (1.88, 6.2, 340),
        (2.19, 4.1, 170),
        (2.55, 2.8, 94),
        (2.88, 2.2, 63),
        (3.3, 1.6, 41),
        (3.8, 1.2, 30),
        (4.5, 0.86, 21),
    ],
}


# ABB S200 (2022), printed 1/7, upper right D figure. Solid AC curves.
ABB_D_THERMAL = (
    (1.6, 11, 1100), (1.75, 8.4, 650), (2, 5.3, 300), (2.25, 3.7, 170),
    (2.55, 2.5, 99), (3, 1.6, 56), (4, .9, 26), (5, .63, 14),
    (6, .46, 9.2), (8, .26, 4.6), (9, .22, 3.8), (9.5, .20, 3.5),
)
# Schneider CA908024E v4.1, printed p.3, upper right (6 to 63 A).
# The three letters share the clearly drawn thermal part up to 3 x In.
SCHNEIDER_THERMAL = (
    (1.5, 39, 1900), (1.6, 23, 820), (1.75, 12, 340), (2, 6.2, 140),
    (2.25, 3.7, 72), (2.55, 2.3, 42), (2.8, 1.7, 30), (3, 1.4, 23),
)


def _mcb(uid, make, model, sku, amps, poles, letter, samples, threshold, catalog,
         breaking_ref, curve_ref, conditions, *, voltage=None, time_kind="trip"):
    voltage = voltage or ("230/400" if poles == 1 else "400")
    return {
        "id": uid, "name": model, "kind": "breaker",
        "data": {
            "manufacturer": make, "model": model, "order_code": sku, "device_class": "Automatsikring",
            "rating": amps, "poles": poles, "characteristic": letter, "operating_system": "AC",
            "product_standard": "IEC/EN 60898-1", "icn_standard": "IEC/EN 60898-1",
            "icn_ka": 6, "icn_voltage": voltage + " V AC, 50/60 Hz",
            "equipment_ref": catalog, "icn_ref": breaking_ref,
            "curve_ref": curve_ref, "curve_conditions": conditions, "curve_time_kind": time_kind,
            "curve_points": [[round(x * amps, 4), lo, hi] for x, lo, hi in samples],
            "instantaneous_a": [round(x * amps, 4) for x in threshold],
        },
    }


# LV10, 04/2022, 5SL6, 2P ordering column (PDF p.16). The adjacent
# 1P+N column describes a different product, including at the same current.
SIEMENS_2P_ARTICLES = (
    (.3,  None,        "5SL6214-7"),
    (.5,  None,        "5SL6205-7"),
    (1,   None,        "5SL6201-7"),
    (1.6, None,        "5SL6215-7"),
    (2,   None,        "5SL6202-7"),
    (3,   None,        "5SL6203-7"),
    (4,   None,        "5SL6204-7"),
    (6,   "5SL6206-6", "5SL6206-7"),
    (8,   None,        "5SL6208-7"),
    (10,  "5SL6210-6", "5SL6210-7"),
    (13,  "5SL6213-6", "5SL6213-7"),
    (16,  "5SL6216-6", "5SL6216-7"),
    (20,  "5SL6220-6", "5SL6220-7"),
    (25,  "5SL6225-6", "5SL6225-7"),
    (32,  "5SL6232-6", "5SL6232-7"),
    (40,  "5SL6240-6", "5SL6240-7"),
    (50,  "5SL6250-6", "5SL6250-7"),
    (63,  "5SL6263-6", "5SL6263-7"),
)


def _siemens_mcb(poles, amps, letter, sku):
    threshold, page = ((3, 5), 69) if letter == "B" else ((5, 10), 70)
    ref = f"Siemens L1V30914799-01, s. {page-2}. {SIEMENS_MANUAL}#page={page}"
    item = _mcb(
        "Siemens-" + sku, "Siemens", f"5SL6 {poles}P {letter}{amps} · {sku}", sku,
        amps, poles, letter, SIEMENS_THERMAL[letter], threshold, SIEMENS_CATALOG,
        SIEMENS_CATALOG, ref,
        "Siemens' termiske utløsebånd ved 30 °C, 50/60 Hz AC. Grafisk avlesning. "
        "Magnetområdet viser terskler, uten oppgitt total brytetid.",
    )

    names = ("Termisk område · opptil 60 min", "Magnetisk utløseområde")
    item["data"]["curve_graphics"] = [
        {"name": name, "points": [[round(x * amps, 4), lo, hi] for x, lo, hi in rows],
         "conditions": "Avlest grafikk ved 30 °C, 50/60 Hz AC. Figuren er avgrenset "
                       "ved 60 min og 10 ms. Hjørnene er omtrentlige."}
        for name, rows in zip(names, SIEMENS_GRAPHICS[letter])
    ]
    return item


def graphical_mcb_profiles():
    """Only verified articles and documented graphical domains."""
    for amps, b_code, c_code in SIEMENS_2P_ARTICLES:
        if b_code:
            yield _siemens_mcb(2, amps, "B", b_code)
        yield _siemens_mcb(2, amps, "C", c_code)
    for poles in (1, 3):
        for amps in RATINGS:
            for letter, suffix in (("B", 6), ("C", 7)):
                yield _siemens_mcb(poles, amps, letter, f"5SL6{poles}{amps:02d}-{suffix}")

            model = f"S20{poles}-D{amps}"
            sku = f"2CDS25{poles}001R{amps:03d}1"
            yield _mcb(
                "ABB-" + model, "ABB", model, sku, amps, poles, "D", ABB_D_THERMAL, (10, 20),
                ABB_PRODUCTS + "#page=16", ABB_CERTIFICATE + ("#page=3" if poles == 1 else "#page=9"),
                "ABB MCBs technical details, s. 1/7, D. " + ABB_CURVES + "#page=7",
                "S200, D, 30 °C, kaldt vern. Felleskurve for flere merkestrømmer. Avlest fra heltrukne AC-kurver. "
                "Magnetområdet angir utløsestrøm.",
            )

            sku = f"A9F74{poles}{amps:02d}"
            catalog = SCHNEIDER_CATALOG + ("#page=1" if poles == 1 else "#page=2")
            item = _mcb(
                "SE-" + sku, "Schneider Electric", sku, sku, amps, poles, "C", SCHNEIDER_THERMAL,
                (6.4, 9.6), catalog, SCHNEIDER_CATALOG + "#page=1",
                "Schneider Electric CA908024E v4.1, s. 3. " + SCHNEIDER_CURVES,
                "Acti9 iC60N 6–63 A. 30 °C, 50/60 Hz AC. Grafisk avlest brytetidsbånd i "
                "termisk område. Magnetutløser 8 × In ±20 % iht. produktkatalogen s. 3.",
                voltage="230" if poles == 1 else "400", time_kind="clearing",
            )
            item["name"] = f"Acti9 iC60N {poles}P C{amps} · {sku}"
            item["data"]["description"] = f"Acti9 iC60N · {poles}P · C{amps}"
            yield item


ABB_PRICE_2026 = (
    "https://library.e.abb.com/public/c9c80efae9d545f19a5c64653076699d/"
    "ABB%20Bruttopreisliste%202026_PDF.pdf#page=213"
)

# Intersection of ABB's 2026 order list (PDF p.213) and AENOR certificate
# 030/002431 (PDF pp.6–8). These are printed order codes, including the
# non-numeric current encoding used for 0.5 and 1.6 A.
S202_ARTICLES = (
    # In,  B,                  C,                  D
    (.5,  None,               "2CDS252001R0984", "2CDS252001R0981"),
    (1,   None,               "2CDS252001R0014", "2CDS252001R0011"),
    (1.6, None,               "2CDS252001R0974", "2CDS252001R0971"),
    (2,   None,               "2CDS252001R0024", "2CDS252001R0021"),
    (3,   None,               "2CDS252001R0034", "2CDS252001R0031"),
    (4,   "2CDS252001R0045", "2CDS252001R0044", "2CDS252001R0041"),
    (6,   "2CDS252001R0065", "2CDS252001R0064", "2CDS252001R0061"),
    (8,   None,               "2CDS252001R0084", "2CDS252001R0081"),
    (10,  "2CDS252001R0105", "2CDS252001R0104", "2CDS252001R0101"),
    (13,  "2CDS252001R0135", "2CDS252001R0134", "2CDS252001R0131"),
    (16,  "2CDS252001R0165", "2CDS252001R0164", "2CDS252001R0161"),
    (20,  "2CDS252001R0205", "2CDS252001R0204", "2CDS252001R0201"),
    (25,  "2CDS252001R0255", "2CDS252001R0254", "2CDS252001R0251"),
    (32,  "2CDS252001R0325", "2CDS252001R0324", "2CDS252001R0321"),
    (40,  "2CDS252001R0405", "2CDS252001R0404", "2CDS252001R0401"),
    (50,  "2CDS252001R0505", "2CDS252001R0504", "2CDS252001R0501"),
    (63,  "2CDS252001R0635", "2CDS252001R0634", "2CDS252001R0631"),
)



ABB_S202_C_VOLTAGE_REF = (
    "https://library.e.abb.com/public/f99e5a323ad14a50baf08c4fd680f1ba/"
    "Minikatalog_ABB_2020.pdf#page=7"
)
ABB_S202_C_MODELS = {f"S202-C{amps:g}": code for amps, _, code, _ in S202_ARTICLES if code}


def abb_s202_operating_limit(data):
    """ABB S200 catalogue, 2P C orders, maximum AC operating voltage."""
    code = data.get("order_code")
    model = str(data.get("model") or "")
    if data.get("manufacturer") == "ABB" and code and ABB_S202_C_MODELS.get(model) == code:
        return 440, ABB_S202_C_VOLTAGE_REF
    return None, ""


def abb_s202_profiles():
    for amps, *codes in S202_ARTICLES:
        for char, sku in zip("BCD", codes):
            if not sku:
                continue
            model = f"S202-{char}{amps:g}"
            # The certificate spans page breaks in C and D. Rows are ordered
            # lexicographically (e.g. D10 and D13 before D2).
            page = {"B": 6, "C": 6 if amps in (.5, 1) else 7,
                    "D": 8 if amps in (6, 8, 40, 50, 63) else 7}[char]
            cert = f"{ABB_CERTIFICATE}#page={page}"
            samples = ABB_D_THERMAL if char == "D" else ABB_SAMPLES[char]
            limits = {"B": (3, 5), "C": (5, 10), "D": (10, 20)}[char]
            if char == "B" and amps < 6:
                # The ABB B family graph covers 6–63 A; the B4 is still a
                # certified B device and has the standard discrete type tests.
                samples = ()
            item = _mcb("ABB-" + model, "ABB", model, sku, amps, 2, char, samples,
                        limits, ABB_PRICE_2026, cert,
                        ("ABB, S200, s. 1/7. " + ABB_CURVES + "#page=7") if samples else cert,
                        "S200, 2 beskyttede poler, 50/60 Hz AC. Termisk familiekurve ved kaldt vern, 30 °C."
                        if samples else "AENOR, dokumentert B-karakteristikk. ABBs avleste B-kurve dekker 6–63 A.")
            item["data"].update(description=f"S200 · 2P · {char} · to beskyttede poler",
                                icn1_ka=6, icn1_voltage="230 V AC, 50/60 Hz", icn1_ref=cert,
                                icn_standard="EN 60898-1:2003", product_standard="EN 60898-1:2003")
            limit, reference = abb_s202_operating_limit(item["data"])
            if limit:
                item["data"].update(max_operating_ac_v=limit, max_operating_ac_ref=reference)
            yield item
