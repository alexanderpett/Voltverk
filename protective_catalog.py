"""Source-attributed device records. Published settings and curve samples are metadata."""

from coordination_tables import eu_faz_profiles
from manufacturer_curves import SCHNEIDER_CURVES, SCHNEIDER_THERMAL

EATON = (
    "https://www.eaton.com/content/dam/eaton/products/"
    "low-voltage-power-distribution-controls-systems/"
    "Eaton%20EA%20Low%20Voltage%20Final%20Distribution%20Catalogue.pdf"
)
TESYS = "https://download.se.com/files?filename=Catalog&p_Doc_Ref=MKTED210011EN"
SIEMENS = "https://cache.industry.siemens.com/dl/files/"
LV10 = (
    SIEMENS
    + "637/109750637/att_959094/v1/LV10_042018_Chap02_EN_web_201808061237372074.pdf"
)
RCBO = (
    SIEMENS
    + "639/109750639/att_1144045/v1/04_ResidualCurrentProtectiveDevices_LV10_042023_EN_202306011610411215.pdf"
)
VL250 = "https://sieportal.siemens.com/en-sa/products-services/detail/3VL37201AE360AA0"
VL160_OLD = (
    "https://www.paratrasnet.ro/pdf/aparataj-joasa-tensiune/"
    "INTRERUPATOARE%20DE%20PUTERE%20COMPACTE%203VL.pdf"
)
VL160_ES = (
    "https://www.acomee.com.mx/catalogos/catalogoss/"
    "SIEMENS%20INTERRUPTORES%20AUTOMATICOS%20PARA%20CORRIENTE%20ALTERNA.pdf"
)
IEC_BREAKER = "IEC 60947-2"
# ABB SACE Tmax XT1N 3P TMD, trip-unit In and fixed magnetic pickup I3 (A).
ABB_XT1_TRIPS = {
    "1SDA067411R1": (32, 450), "1SDA067412R1": (40, 450),
    "1SDA067413R1": (50, 500), "1SDA067414R1": (63, 630),
    "1SDA067415R1": (80, 800), "1SDA067416R1": (100, 1000),
    "1SDA067417R1": (125, 1250), "1SDA067418R1": (160, 1600),
}


def _profile(make, model, sku, kind, device_class, reference, **fields):
    return dict(
        id=f"{make}-{sku}",
        kind=kind,
        name=model,
        data=dict(
            manufacturer=make,
            model=model,
            order_code=sku,
            device_class=device_class,
            equipment_ref=reference,
            **fields,
        ),
    )


def _thermal_samples(amps, points):
    return [
        [round(multiple * amps, 3), lower, upper] for multiple, lower, upper in points
    ]


def _schneider_ic60n_2p():
    catalog = ("https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017"
               "&p_File_Ext=.pdf")
    certificate = ("https://download.se.com/files?p_Doc_Ref=C_Licence_VDE_iC60NH_Ales"
                   "&p_File_name=VDE_CERTIFICATE_0040029044_60898-1-Ales.pdf")
    # The 2P B and C columns in Schneider's catalogue, not its 1P+N variant.
    articles = (
        (6,  "A9F73206", "A9F74206"), (10, "A9F73210", "A9F74210"),
        (13, "A9F73213", "A9F74213"), (16, "A9F73216", "A9F74216"),
        (20, "A9F73220", "A9F74220"), (25, "A9F73225", "A9F74225"),
        (32, "A9F73232", "A9F74232"),
    )
    for amps, b_code, c_code in articles:
        for letter, sku, threshold, page in (("B", b_code, (3, 5), 8), ("C", c_code, (5, 10), 10)):
            yield _profile(
                "Schneider Electric", f"Acti9 iC60N 2P {letter}{amps}", sku, "breaker",
                "Automatsikring", certificate + f"#page={page}",
                poles=2, rating=amps, characteristic=letter, operating_system="AC",
                product_standard="EN 60898-1:2019", icn_standard="IEC/EN 60898-1",
                icn_ka=6, icn_voltage="400 V AC, 50/60 Hz", icn_ref=catalog + "#page=8",
                icn1_ka=6, icn1_voltage="230 V AC, 50/60 Hz", icn1_ref=catalog + "#page=9",
                curve_ref="Schneider Electric CA908024E v4.1, s. 2–3. " + SCHNEIDER_CURVES,
                curve_conditions="iC60N 6–63 A, IEC/EN 60898-1, 30 °C, 50/60 Hz AC. "
                                 "Grafisk avlest total brytetid i det termiske området. "
                                 "Magnetområdet viser utløsestrøm.",
                curve_time_kind="clearing", curve_points=_thermal_samples(amps, SCHNEIDER_THERMAL),
                instantaneous_a=[amps * multiple for multiple in threshold],
                description="To beskyttede poler. Icn ved 400 V fase–fase. "
                            "Bryteevne for én pol (Icn1) ved 230 V fase–nøytral.",
            )


def _abb_tmax_xt1():
    catalogue = ("https://library.e.abb.com/public/946efedf6071472681c39488ef6b2f12/"
                 "1SDC210100D0206_Tmax%20XT_IEC_EN_08_2024.pdf")
    curve = ("https://library.e.abb.com/public/3690268915324a179858bc85b3a3e9af/"
             "Tmax%20XT_IEC_TECHNICAL%20CHARACTERISTICS_2020_1SDC210099D0205.pdf#page=28")
    # Blue (cold) trip bands on the two XT1 panels of print p.1/24. Log-axis
    # readings, rounded to two significant figures. Axes and initial state are
    # defined on p.1/21. End below the magnetic region, even at the lowest I3.
    low_range = ((1.5, 100, 470), (2, 34, 130), (2.5, 19, 71),
                 (3, 14, 48), (4, 7.8, 27), (6, 3.9, 13))
    high_range = ((1.5, 130, 710), (2, 35, 150), (2.5, 17, 66),
                  (3, 9.8, 37), (4, 4.2, 15), (6, 1.3, 4.6))
    # Catalogue 3/20 gives I1 and fixed I3. These are ABB's thermal and
    # magnetic trip settings. Neither is an IEC 60898-1 type-test result.
    for sku, (amps, i3) in ABB_XT1_TRIPS.items():
        yield _profile(
            "ABB", f"SACE Tmax XT1N 160 TMD {amps}-{i3} 3P F F", sku,
            "breaker", "Effektbryter", f"https://empower.abb.com/ecatalog/ec/EN_NA/p/{sku}",
            rating=amps, poles=3, operating_system="AC3", product_standard=IEC_BREAKER,
            frame_iu_a=160, trip_unit="TMD", trip_class="Termomagnetisk", breaking_designation="N",
            adjustable_ir=True, thermal_setting_range_a=[round(.7 * amps, 2), amps],
            magnetic_setting_a=i3, curve_setting_a=amps, curve_time_kind="trip",
            curve_points=_thermal_samples(amps, low_range if amps <= 63 else high_range),
            curve_ref=curve, curve_conditions="ABB 1SDC210099D0205, s. 1/21 og 1/24. Kaldt vern, "
            "40 °C, symmetrisk trefaseoverlast. Termiske tider er avlest ved Ir = In. "
            "Magnetisk brytetid og terskeltoleranse er ikke registrert.",
            icu_ka=36, icu_voltage="380–415 V AC, 50/60 Hz", icu_standard=IEC_BREAKER,
            icu_ref=catalogue + "#page=24", icu_frequencies_hz=[50, 60],
            icu_ratings=[{"min_v": v1, "max_v": v2, "ka": ka} for v1, v2, ka in
                         ((220, 240, 65), (380, 415, 36), (440, 440, 36), (500, 500, 30),
                          (525, 525, 22), (690, 690, 6))],
            description=f"ABBs I1 er termisk innstilling Ir, med merkene {amps * .7:g}, "
                        f"{amps * .85:g} og {amps} A. I3 er fast magnetisk innstilling {i3} A. "
                        f"Typeprøvene I1–I5 gjelder automatsikringer. ABB-katalog s. 3/20. {catalogue}#page=58",
        )


def _eaton_ac():
    # Article numbers in the Asia/Pacific catalogue, print page 5.
    ratings = (1, 2, 3, 4, 6, 10, 13, 16, 20, 25, 32, 40, 50, 63)
    articles = {
        2: (
            182317,
            182320,
            182322,
            182324,
            182326,
            182329,
            182331,
            182333,
            182334,
            182335,
            182337,
            182338,
            182339,
            182340,
        ),
        3: (
            182165,
            182168,
            182170,
            182172,
            182174,
            181653,
            181655,
            181657,
            181658,
            181659,
            181661,
            181662,
            181663,
            181664,
        ),
        4: (
            181695,
            181698,
            181700,
            181702,
            181704,
            181707,
            181709,
            181711,
            181712,
            181713,
            181714,
            181715,
            181716,
            181717,
        ),
    }
    # Rounded samples from the shared thermal portion of the B/C/D graph on p. 49.
    thermal = [
        (1.6, 79, 360),
        (1.8, 40, 160),
        (2, 24, 90),
        (2.5, 9.6, 36),
        (3, 5.3, 20),
        (4, 2.5, 9.5),
    ]
    for poles, codes in articles.items():
        for amps, code in zip(ratings, codes):
            yield _profile(
                "Eaton",
                f"FAZ-C{amps}/{poles}",
                str(code),
                "breaker",
                "Automatsikring",
                EATON + "#page=7",
                rating=amps,
                poles=poles,
                operating_system="AC",
                characteristic="C",
                icu_ka=15,
                icu_voltage="415 V AC",
                icu_standard=IEC_BREAKER,
                icu_ref=EATON + "#page=7",
                curve_ref=EATON + "#page=51",
                curve_conditions="AC, IEC/EN 60898-1. Termisk bånd avlest fra figur på s. 49, "
                "magnetisk terskel 5–10 × In.",
                instantaneous_a=[5 * amps, 10 * amps],
                curve_points=_thermal_samples(amps, thermal),
                description=f"FAZ · {poles}P · C{amps} · artikkelnummer fra Eatons EA-katalog.",
            )


def _eaton_dc():
    # Product/voltage matrix p. 25, technical details p. 65 and curves/polarity p. 66.
    ratings = (2, 3, 4, 6, 10, 13, 16, 20, 25, 32, 40, 50)
    thermal = [
        (1.6, 79, 360),
        (1.8, 40, 160),
        (2, 24, 90),
        (2.5, 9.6, 36),
        (3, 5.3, 20),
        (4, 2.5, 9.5),
        (5, 1.6, 6.1),
        (6, 1.2, 4.5),
    ]
    for poles, first_article in ((1, 279122), (2, 279134)):
        for index, amps in enumerate(ratings):
            volts = (220 if amps == 2 else 250) * poles
            yield _profile(
                "Eaton",
                f"FAZ-C{amps}/{poles}-DC",
                str(first_article + index),
                "breaker",
                "Automatsikring DC",
                EATON + "#page=27",
                rating=amps,
                poles=poles,
                operating_system="DC",
                characteristic="C (DC)",
                icu_ka=10,
                icu_voltage=f"{volts} V DC, kobling iht. s. 66",
                icu_ref=EATON + "#page=67",
                icu_standard=IEC_BREAKER,
                instantaneous_a=[7 * amps, 15 * amps],
                curve_points=_thermal_samples(amps, thermal),
                curve_ref=EATON + "#page=68",
                curve_conditions="DC, 30 °C, IEC/EN 60947-2. Termisk bånd avlest på s. 66. "
                "Magnetisk terskel 7–15 × In iht. s. 65. Avlesning viser utløsetid.",
                description=f"Polaritetsavhengig DC-vern · {poles}P · {volts} V DC. "
                "Følg koblingsskjema s. 66. Ikke for PV-strenger.",
            )


def _eaton_mccb():
    sku = "259077"
    product = "https://www.eaton.com/gr/en-gb/skuPage.259077.html"
    curve = (
        "https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/"
        "circuit-breakers/molded-case-circuit-breakers/"
        "eaton-circuit-breaker-nzm-mccb-characteristic-curve-051.eps"
    )
    thermal = [
        (1.61, 78, 1050),
        (1.83, 46, 450),
        (2.17, 28, 210),
        (2.64, 17, 110),
        (3.43, 9.5, 55),
        (4.40, 5.6, 31),
        (5.35, 3.8, 19),
    ]
    yield _profile(
        "Eaton",
        "NZMB1-A63",
        sku,
        "breaker",
        "Effektbryter",
        product,
        rating=63,
        poles=3,
        operating_system="AC",
        adjustable_ir=True,
        thermal_setting_range_a=[50, 63],
        curve_setting_a=63,
        curve_ref=curve,
        curve_conditions="Eaton kurve 051, NZM1(-4)-A. Avleste tider fra termisk "
        "toleransebånd ved referanseinnstilling Ir = 63 A. Vernets Ii velges separat.",
        curve_points=_thermal_samples(63, thermal),
        icu_ka=25,
        icu_standard=IEC_BREAKER,
        icu_voltage="400/415 V AC, 50/60 Hz",
        icu_ref=product,
        magnetic_setting_range_a=[378, 630],
        description="NZM1 termomagnetisk · Ir 50–63 A · justerbar Ii 378–630 A. "
        "Tidskurven gjelder Ir = 63 A. Kontroller den installerte innstillingen.",
    )


def _siemens_rcbo():
    # Only the ranges/columns printed in LV 10 04/2023, pp. 4/44–4/45.
    for poles, ka, volts, prefix in (
        (2, 6, 230, "5SU1326"),
        (2, 10, 230, "5SU1324"),
        (3, 6, 400, "5SU1336"),
        (4, 6, 400, "5SU1346"),
    ):
        for letter, code in (("B", 6), ("C", 7)):
            for amps in (6, 10, 13, 16, 20, 25, 32):
                sku = f"{prefix}-{code}FP{amps:02d}"
                yield _profile(
                    "Siemens",
                    f"5SU1 {poles}P {letter}{amps} {ka} kA · {sku}",
                    sku,
                    "breaker",
                    "Jordfeilautomat",
                    RCBO,
                    rating=amps,
                    poles=poles,
                    operating_system="AC",
                    characteristic=letter,
                    residual_ma=30,
                    rcd_type="A",
                    product_standard="IEC/EN 61009-1, IEC/EN 61009-2-1",
                    icn_ka=ka,
                    icn_voltage=f"{volts} V AC",
                    icn_standard="IEC/EN 61009-1",
                    icn_ref=RCBO,
                    description=f"SENTRON 5SU1 · {poles}P · {letter}{amps} · "
                    f"type A, 30 mA · {volts} V AC · LV 10, s. 4/44–45.",
                )


def _siemens_mccb():
    ratings = (
        (16, "96", 320),
        (20, "20", 320),
        (25, "25", 320),
        (32, "32", 320),
        (40, "40", 400),
        (50, "50", 500),
        (63, "63", 630),
        (80, "80", 800),
        (100, "10", 1000),
        (125, "12", 1250),
        (160, "16", 1600),
    )
    for amps, symbol, ii in ratings:
        for capacity_code, ka in (("4", 36), ("5", 55), ("6", 70)):
            sku = f"3VA11{symbol}-{capacity_code}ED36-0AA0"
            yield _profile(
                "Siemens",
                f"3VA1 TM210 {amps} A · {sku}",
                sku,
                "breaker",
                "Effektbryter",
                LV10,
                rating=amps,
                poles=3,
                operating_system="AC",
                product_standard=IEC_BREAKER,
                icu_ka=ka,
                icu_voltage="380–415 V AC, 50/60 Hz",
                icu_standard=IEC_BREAKER,
                icu_ref=LV10,
                magnetic_setting_a=ii,
                description=f"TM210 FTFM, fast Ir = {amps} A, nominell Ii = {ii} A. "
                "LV 10 04/2018 s. 2/6–7 og 2/26–27.",
            )

    sku = "3VL3720-1AE36-0AA0"
    yield _profile(
        "Siemens",
        "3VL250N ETU20 · " + sku,
        sku,
        "breaker",
        "Effektbryter",
        VL250,
        rating=200,
        poles=3,
        operating_system="AC",
        product_standard=IEC_BREAKER,
        adjustable_ir=True,
        thermal_setting_range_a=[80, 200],
        magnetic_setting_a=2200,
        short_pickup_ir_range=[1.5, 10],
        icu_ka=55,
        icu_voltage="415 V AC",
        icu_standard=IEC_BREAKER,
        icu_ref=VL250,
        description="VL250N · ETU20 LSI · Ir 80–200 A, Isd 1,5–10 × Ir, Ii 11 × In. "
        "Utgått modell. Kontroller innstillinger på installert vern.",
    )

    # These order-code suffixes changed on later generations. Use the original
    # Siemens selection tables, including the exact 4th-pole release variant.
    sku = "3VL2706-1BA43-0AA0"
    yield _profile(
        "Siemens",
        "VL160N ETU10 LIN · " + sku,
        sku,
        "breaker",
        "Effektbryter",
        VL160_OLD + "#page=30",
        rating=63,
        poles=4,
        operating_system="AC",
        product_standard=IEC_BREAKER,
        adjustable_ir=True,
        thermal_setting_range_a=[25, 63],
        magnetic_setting_range_a=[78.75, 693],
        description="Siemens LV 1 2008, s. 16/7 og 16/30. 4P med vern i N. "
        "Ir 25–63 A, justerbar Ii 1,25–11 × In. "
        "Bekreft bryteevnen for montert utgave og driftsspenning.",
    )

    sku = "3VL2706-1BE43-0AA0"
    yield _profile(
        "Siemens",
        "VL160N ETU20 LSI · " + sku,
        sku,
        "breaker",
        "Effektbryter",
        VL160_ES + "#page=33",
        rating=63,
        poles=4,
        operating_system="AC",
        product_standard=IEC_BREAKER,
        adjustable_ir=True,
        thermal_setting_range_a=[25.2, 63],
        magnetic_setting_a=693,
        short_pickup_ir_range=[1.5, 10],
        short_delay_range_s=[0, 0.5],
        description="Siemens Control y Distribución 2002, s. 11/33. 4P med ubeskyttet N. "
        "Ir 0,4–1 × In, Isd 1,5–10 × Ir, tsd 0–0,5 s, Ii 11 × In. "
        "Bekreft bryteevnen for montert utgave og driftsspenning.",
    )


def _nsx630n():
    import nsx630_characteristic as nsx

    return _profile("Schneider Electric", "ComPacT NSX630N · MicroLogic 2.3", nsx.SKU,
                    "breaker", "Effektbryter", nsx.PRODUCT,
                    rating=630, poles=3, operating_system="AC", product_standard=IEC_BREAKER,
                    frame_iu_a=630, trip_unit="MicroLogic 2.3", trip_class="Elektronisk · LSoI",
                    adjustable_ir=True, thermal_setting_range_a=[225, 630], short_pickup_ir_range=[1.5, 10],
                    tr_s=16, ii_a=6930, protection_model=nsx.MODEL, breaking_designation="N",
                    icu_ka=50, icu_voltage="380–415 V AC, 50/60 Hz", icu_standard=IEC_BREAKER,
                    icu_ratings=[{"min_v": lo, "max_v": hi, "ka": ka}
                                 for lo, hi, ka in ((220, 240, 85), (380, 415, 50), (440, 440, 42),
                                                    (500, 500, 30), (525, 525, 22), (660, 690, 10))],
                    icu_frequencies_hz=[50, 60], icu_ref="https://www.proface.com/en/product/spec/C63N32D630",
                    curve_ref=nsx.PLOT, curve_conditions="NSX630N 3P3D, 50/60 Hz AC. "
                    "Fast Ii og tidsforsinkelse. Still Ir og Isd etter merkingen på vernet.",
                    description="Ir = Io × fininnstilling. Stillinger på utløseren finnes i " + nsx.DIALS)


def _schneider_micrologic():
    from protection_characteristics import GUIDE, MODEL, PRODUCTS

    for sku, (frame, rating) in PRODUCTS.items():
        product = f"https://www.se.com/ww/en/product/{sku}/"
        yield _profile(
            "Schneider Electric", f"ComPacT {frame} · MicroLogic 5.0", sku,
            "breaker", "Effektbryter", product,
            rating=rating, poles=3, operating_system="AC", product_standard=IEC_BREAKER,
            frame_iu_a=rating, trip_unit="MicroLogic 5.0", trip_class="Elektronisk · LSI",
            adjustable_ir=True, thermal_setting_range_a=[.4 * rating, rating],
            short_pickup_ir_range=[1.5, 10], short_delay_range_s=[0, .4],
            protection_model=MODEL, rating_plug="C33542", breaking_designation="N",
            icu_ratings=[
                {"min_v": lo, "max_v": hi, "ka": ka}
                for lo, hi, ka in ((380, 415, 50), (440, 440, 50),
                                   (500, 525, 40), (660, 690, 30))
            ],
            icu_frequencies_hz=[50, 60],
            icu_ka=50, icu_voltage="380–415 V AC, 50/60 Hz", icu_standard=IEC_BREAKER,
            icu_ref=product, curve_ref=f"Schneider Electric DOCA0217EN-00 s. 16–21. {GUIDE}",
            curve_conditions="Kald 50/60 Hz AC. Standard langtidsplugg C33542. "
                             "Velg Ir, tr, Isd, I²t, tsd og Ii fra vernets front.",
            description=f"Fast 3P effektbryter med elektronisk LSI. Sensor In = {rating} A.",
        )


def _tesys_motors():
    # TeSys 2026, August edition, B6/14: do not merge with older product tables.
    # None denotes a blank tabular entry or a "greater than" figure, not an exact Icu.
    records = (
        ("01", 0.1, 0.16, 1.93, None),
        ("02", 0.16, 0.25, 3.08, None),
        ("03", 0.25, 0.4, 5.8, None),
        ("04", 0.4, 0.63, 9.3, None),
        ("05", 0.63, 1, 15.1, None),
        ("06", 1, 1.6, 26.2, None),
        ("07", 1.6, 2.5, 39, None),
        ("08", 2.5, 4, 74, None),
        ("10", 4, 6.3, 91, None),
        ("14", 6, 10, 149, None),
        ("16", 9, 14, 253.4, 15),
        ("20", 13, 18, 341, 15),
        ("21", 17, 23, 341, 15),
        ("22", 20, 25, 388.3, 15),
        ("32", 24, 32, 537.6, 10),
    )
    for suffix, low, high, ii, icu in records:
        sku = "GV2ME" + suffix
        capacity = (
            dict(
                icu_ka=icu,
                icu_voltage="400/415 V AC, 50/60 Hz",
                icu_standard=IEC_BREAKER,
                icu_ref=TESYS,
            )
            if icu is not None
            else {}
        )
        yield _profile(
            "Schneider Electric",
            f"TeSys GV2 {sku} · 08/2026",
            sku,
            "motor_protection",
            "Motorvernbryter",
            TESYS,
            rating=high,
            poles=3,
            operating_system="AC",
            adjustable_ir=True,
            thermal_setting_range_a=[low, high],
            instantaneous_ir_independent=True,
            trip_class="10",
            trip_class_ref="https://www.se.com/uk/en/faqs/FA22878/",
            magnetic_setting_a=ii,
            instantaneous_a=[round(ii * 0.8, 4), round(ii * 1.2, 4)],
            curve_ref=TESYS + "#page=452",
            curve_conditions="TeSys-katalog august 2026, s. B6/14. Fast magnetisk terskel "
            "Ii ±20 %. Eldre utførelser kan ha annen magnetutløser.",
            description=f"TeSys GV2 · skruetilkobling · Ir {low:g}–{high:g} A · "
            f"Ii {ii:g} A ±20 %. B6/83 viser midlere tider ved 20 °C "
            "for egne starttilstander. Kontroller montert utgave.",
            **capacity,
        )


def additional_profiles():
    """Independent records suitable for installation-free use and local SQLite selection."""
    return [
        *_abb_tmax_xt1(),
        *_eaton_ac(),
        *eu_faz_profiles(),
        *_eaton_dc(),
        *_eaton_mccb(),
        *_siemens_rcbo(),
        *_siemens_mccb(),
        *_schneider_ic60n_2p(),
        *_schneider_micrologic(),
        _nsx630n(),
        *_tesys_motors(),
    ]
