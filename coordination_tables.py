"""Original catalogue records for a small set of exact Eaton combinations.

Source page numbers below are the printed numbers. No source documents are included.
"""

EATON_FAZ = (
    "https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/"
    "circuit-breakers/faz-xeffect-miniature-circuit-breaker/"
    "eaton-xeffect-faz-mcb-catalog-ca003028de-de-de.pdf"
)
PAIR_REFERENCE = "Eaton CA003028DE, s. 30 og 33 · FAZ-C / NZM 1-A. " + EATON_FAZ + "#page=34"
PAIR_CONDITIONS = (
    "Trefase 400 V AC, 50/60 Hz. FAZ-C, tre poler, Icu 15 kA. "
    "NZMB1-A63 med overlast- og kortslutningsutløser på maksimum "
    "(Ir 63 A, Ii 630 A). Gjelder kortslutningsselektivitet under Is."
)

# Rated A, European 3P order code (p. 6), selectivity limit A (p. 33, 63 A column).
FAZ_C_3P = (
    (6, "278867", 2500), (10, "278869", 2000), (16, "278873", 1500),
    (20, "278874", 1500), (25, "278875", 1500), (32, "278876", 1000),
)

# CA003028DE, printed p. 20, top left, common thermal band for FAZ B/C/D.
# Multiple of In, lower and upper tripping times in seconds, rounded outwards.
FAZ_THERMAL = (
    (1.5, 120, 670), (1.6, 78, 365), (1.75, 46, 190), (2, 23, 91),
    (2.25, 14, 54), (2.55, 8.9, 34), (3, 5.2, 20), (3.5, 3.4, 13.1),
    (4, 2.4, 9.5),
)


def eu_faz_profiles():
    for rating, code, _ in FAZ_C_3P:
        model = f"FAZ-C{rating}/3"
        yield {
            "id": "Eaton-" + code, "kind": "breaker", "name": f"{model} · {code}",
            "data": {
                "manufacturer": "Eaton", "model": model, "order_code": code,
                "rating": rating, "poles": 3, "characteristic": "C", "device_class": "Automatsikring",
                "operating_system": "AC", "product_standard": "IEC/EN 60947-2",
                "equipment_ref": "Eaton CA003028DE, s. 6. " + EATON_FAZ + "#page=7",
                "icu_ka": 15, "icu_voltage": "400 V AC, 50/60 Hz", "icu_standard": "IEC/EN 60947-2",
                "icu_ref": EATON_FAZ + "#page=7", "instantaneous_a": [5 * rating, 10 * rating],
                "curve_time_kind": "trip",
                "curve_points": [[round(m * rating, 3), lo, hi] for m, lo, hi in FAZ_THERMAL],
                "curve_conditions": "AC. Termisk utløsetid avlest ved 1,5–4 × In på FAZ-diagrammet "
                                    "for B/C/D. Magnetisk terskel for C er 5–10 × In.",
                "curve_ref": "Eaton CA003028DE, s. 17 (terskel) og 20 (tidsbånd). " + EATON_FAZ + "#page=21",
            },
        }


def known_pairs():
    """Conservative subset for three-phase 400 V installations and fixed EU SKUs."""
    return tuple(
        {
            "upstream": {"manufacturer": "Eaton", "order_code": "259077", "model": "NZMB1-A63",
                         "rating": 63, "poles": 3},
            "downstream": {"manufacturer": "Eaton", "order_code": code, "model": f"FAZ-C{rating}/3",
                           "rating": rating, "poles": 3, "characteristic": "C"},
            "upstream_settings": {"ir_a": 63, "magnetic_setting_a": 630}, "downstream_settings": {},
            "systems": ["AC3"], "voltage_v": [400], "frequency_hz": [50, 60], "inclusive": False,
            "limit_a": limit, "reference": PAIR_REFERENCE, "conditions": PAIR_CONDITIONS,
        }
        for rating, code, limit in FAZ_C_3P
    )
