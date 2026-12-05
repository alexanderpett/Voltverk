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


def graphical_mcb_profiles():
    """Only the explicit 1P and 3P columns and ratings checked against each catalogue."""
    for poles in (1, 3):
        for amps in RATINGS:
            for letter, suffix, threshold, page in (("B", 6, (3, 5), 69), ("C", 7, (5, 10), 70)):
                sku = f"5SL6{poles}{amps:02d}-{suffix}"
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
                yield item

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
