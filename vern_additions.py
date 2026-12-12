"""Public RCBO/RCCB declarations. Residual response and overcurrent release are separate."""

ACTI9 = "https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf"
ABB = ("https://search.abb.com/library/Download.aspx?DocumentID=2CSC423030B0201"
       "&LanguageCode=en&DocumentPartId=&Action=Launch")


def _profile(make, sku, name, kind="breaker", **data):
    return dict(id=f"{make}-{sku}", kind=kind, name=name,
                data=dict(manufacturer=make, model=name, order_code=sku,
                          device_class="Jordfeilbryter" if kind == "rcd" else "Jordfeilautomat", **data))


def _residual(ma, selective=False):
    """Sinusoidal AC residual test points only (never use for L-L, L-N or arc faults)."""
    tests = [dict(current_ma=ma / 2, outcome="no_trip")]
    currents = [ma, 2 * ma, 5 * ma]
    if ma != 30:
        currents.append(500_000)  # Last row of the medium-sensitivity table is in A, not mA.
    for i, current in enumerate(currents):
        upper = (0.500, 0.200, 0.150, 0.150) if selective else (0.300, 0.150, 0.040, 0.040)
        item = dict(current_ma=current, outcome="trip", upper_s=upper[i])
        if selective:
            item["lower_s"] = (0.130, 0.060, 0.050, 0.040)[i]
        tests.append(item)
    page = 139 if ma == 30 else 140
    return dict(residual_ma=ma, residual_tests=tests,
                residual_ref=f"Schneider Electric Acti 9, versjon 2.0, mai 2017, s. {page+83}. {ACTI9}#page={page}",
                residual_conditions=("Selektiv S. " if selective else "Uten tilsiktet forsinkelse. ")
                + "Sinusformet jordfeilstrøm. Kun tabellpunkter. Gjelder ikke kortslutning eller lysbue.")


def _iid():
    # Acti 9, printed pages 52–55. Each row is a populated table column. No 10 mA
    # or 110/230 V variants. Do not convert conditional Inc or Im into Icn.
    for poles, category, ma, selective, articles in _IID:
        voltage = "230–240" if poles == 2 else "400–415"
        page = 35 if category == "SI" else 34
        for short in articles.split():
            amps = {91: 100}.get(int(short[-2:]), int(short[-2:]))
            name = f"Acti9 iID {poles}P {amps} A · {category}{' S' if selective else ''} {ma} mA"
            yield _profile("Schneider Electric", "A9R" + short, name, "rcd",
                           rating=amps, poles=poles, rcd_type=category, operating_system="AC1" if poles == 2 else "AC3",
                           product_standard="IEC/EN 61008-1", equipment_ref=f"{ACTI9}#page={page}",
                           description=f"{voltage} V AC 50/60 Hz. Krever separat overstrømsvern. "
                                       + ("Selektiv S." if selective else "Momentan jordfeilutløsning."),
                           **_residual(ma, selective))


_IID = (
    (2, "A", 30, False, "51225 51240 51263 21291"),
    (2, "A", 300, False, "54225 54240 54263 24291"),
    (2, "A", 300, True, "25240 25263 25291"),
    (4, "A", 30, False, "51425 51440 51463 21480 21491"),
    (4, "A", 100, False, "22440 22463"),
    (4, "A", 300, False, "54425 54440 54463 24480 24491"),
    (4, "A", 500, False, "26440 26463 26491"),
    (4, "A", 300, True, "25440 25463 25480 25491"),
    (2, "AC", 30, False, "71225 71240 71263 11280 11291"),
    (2, "AC", 100, False, "12240 12263 12280 12291"),
    (2, "AC", 300, False, "74225 74240 74263 14280 14291"),
    (2, "AC", 500, False, "16225 16240 16263"),
    (2, "AC", 300, True, "15263 15280 15291"),
    (4, "AC", 30, False, "71425 71440 71463 11480 11491"),
    (4, "AC", 100, False, "12440 12463 12480 12491"),
    (4, "AC", 300, False, "74425 74440 74463 14480 14491"),
    (4, "AC", 500, False, "16425 16440 16463 16480"),
    (4, "AC", 300, True, "15440 15463 15480 15491"),
    (4, "AC", 500, True, "17440 17463 17480"),
    (2, "SI", 30, False, "91225 91240 91263"),
    (2, "SI", 300, True, "35240 35263 35291"),
    (4, "SI", 30, False, "91425 91440 91463 31480 31491"),
    (4, "SI", 300, False, "34463 34491"),
    (4, "SI", 300, True, "35440 35463 35480 35491"),
    (4, "SI", 500, True, "37440 37463 37480"),
)


def _idpn():
    # Printed p. 65, 230–240 V 30 mA columns only. Printed p. 64 lists 110 V variants.
    for family, curve, category, prefix, ratings in (
        ("N", "B", "AC", "556", (4, 6, 10, 16, 20, 25, 32, 40)),
        ("N", "B", "A", "566", (4, 6, 10, 13, 16, 20, 25, 32, 40)),
        ("N", "C", "AC", "316", (6, 10, 16, 20, 25, 32, 40)),
        ("N", "C", "A", "326", (6, 10, 13, 16, 20, 25, 32, 40)),
        ("N", "C", "SI", "336", (6, 10, 13, 16, 20, 25, 32, 40)),
        ("H", "B", "A", "076", (6, 10, 16, 20, 25, 32)),
        ("H", "C", "A", "376", (6, 10, 16, 20, 25, 32)),
        ("H", "C", "SI", "386", (6, 10, 16, 20, 25, 32)),
    ):
        for amps in ratings:
            sku = f"A9D{prefix}{amps:02d}"
            yield _profile(
                "Schneider Electric", sku, f"Acti9 iDPN {family} Vigi 1P+N {curve}{amps} · {category} 30 mA",
                rating=amps, poles=2, pole_configuration="1P+N", rcd_type=category, operating_system="AC1",
                product_standard="IEC/EN 61009-1", equipment_ref=ACTI9+"#page=42",
                characteristic=curve, icn_standard="IEC/EN 61009-1", icn_ka=6 if family == "N" else 10,
                icn_voltage="230–240 V AC, 50 Hz · 1P+N", icn_ref=ACTI9+"#page=43",
                instantaneous_a=[amps*m for m in ((3, 5) if curve == "B" else (5, 10))],
                curve_ref="Schneider Electric Acti 9, mai 2017, s. 66. "+ACTI9+"#page=43",
                curve_conditions="230–240 V AC, 50 Hz. Magnetisk terskel. Termisk referansetemperatur 30 °C.",
                description="1P+N, én beskyttet fase og nøytral. Katalog 2017. Kontroller lokal leveringsstatus.",
                **_residual(30),
            )


# Logarithmic readings of the two solid lines in the cold tripping bands on
# p. 20 (2CSC423030B0201 Rev. B). Stop before the dashed magnetic transition.
_TRIP = {
    # IEC/EN 60947-2, cold at 20 °C. Keep the T1 test at 6 × In separate.
    "K": ((1.3, 24, 850), (1.5, 14, 500), (1.8, 7.7, 280), (2, 5.9, 200), (2.4, 4.1, 110), (3, 2.7, 59)),
    "B": ((1.5, 16, 1300), (1.8, 9, 520), (2, 6.8, 330), (2.4, 4.4, 160), (2.6, 3.6, 120), (2.8, 3.1, 95)),
    "C": ((1.5, 18, 1300), (1.8, 9.9, 510), (2, 7.3, 330), (2.4, 4.9, 160), (2.6, 4.1, 120),
          (2.8, 3.5, 91), (3, 3.1, 72), (3.5, 2.4, 48), (4, 1.9, 36), (4.5, 1.6, 27)),
}


def _ds203nc():
    # Each occupied ordering block checked against the ABB product table, pp. 12–17.
    for series, prefix, curve, category, sensitivities, page in (
        ("DS203NC L", "246040", "C", "AC", (30, 300), 12),
        ("DS203NC L", "246140", "C", "A", (30, 300), 12),
        ("DS203NC L", "246440", "C", "APR", (30,), 13),
        ("DS203NC", "256040", "B", "AC", (30, 100, 300), 13),
        ("DS203NC", "256040", "C", "AC", (30, 100, 300), 14),
        ("DS203NC", "256140", "B", "A", (30, 100, 300), 15),
        ("DS203NC", "256140", "C", "A", (30, 100, 300), 16),
        ("DS203NC", "256140", "K", "A", (30,), 16),
        ("DS203NC", "256440", "C", "APR", (30, 100, 300), 17),
        ("DS203NC", "256240", "C", "A S", (100, 300), 17),
    ):
        light = series.endswith(" L")
        suffix, multiples = {"B": (5, (3, 5)), "C": (4, (5, 10)), "K": (7, (10, 14))}[curve]
        if curve == "K":
            reference = "IEC/EN 60947-2, 20 °C"
            limits = ("Ved 1,05 × In over 1 t. Driftsvarm ved 1,2 × In under 1 t og 1,5 × In under 2 min. "
                      "T1 ved 6 × In over 2 s. Ved nedre magnetiske grense over 0,2 s, ved øvre under 0,2 s. ")
        else:
            reference = "IEC/EN 61009-1, 30 °C"
            limits = ("Termisk prøve ved 1,13 × In over 1 t og 1,45 × In under 1 t. "
                      "Ved nedre magnetiske prøvegrense over 0,1 s, ved øvre under 0,1 s. ")
        for ma in sensitivities:
            ratings = (16, 20, 25, 32) if category == "A S" else (6, 8, 10, 13, 16, 20, 25, 32)
            for amps in ratings:
                residual = {30: "1", 100: "2", 300: "3"}[ma]
                sku = f"2CSR{prefix}R{residual}{amps:02d}{suffix}"
                yield _profile(
                    "ABB", sku, f"{series} {curve}{amps} {category}{ma}",
                    rating=amps, poles=4, pole_configuration="3P+N", rcd_type=category, residual_ma=ma,
                    operating_system="AC3", product_standard="IEC/EN 61009-1, IEC/EN 61009-2-1",
                    equipment_ref=f"{ABB}#page={page}", characteristic=curve,
                    icn_standard="IEC/EN 61009-1", icn_ka=4.5 if light else 6,
                    icn_voltage="400–415 V AC, 50/60 Hz", icn_ref=ABB+"#page=10",
                    icu_standard="IEC/EN 60947-2", icu_ka=6 if light else 10,
                    icu_voltage="400–415 V AC, 50/60 Hz", icu_ref=ABB+"#page=10",
                    curve_ref="ABB 2CSC423030B0201 Rev. B, november 2024, s. 20. "+ABB+"#page=20",
                    curve_conditions=f"Grafisk avlest utløsetid ved kaldstart, {reference}. "
                                     "Magnetiske prøver gjelder 50 Hz ved merkefrekvens.",
                    curve_time_kind="trip", instantaneous_a=[amps*m for m in multiples],
                    curve_points=[[round(amps*x, 3), low, high] for x, low, high in _TRIP[curve]],
                    description=f"3P+N. {limits}"
                                "Tidene gjelder utløsning. Total brytetid må dokumenteres separat.",
                )


def additional_profiles():
    yield from _iid()
    yield from _idpn()
    yield from _ds203nc()
