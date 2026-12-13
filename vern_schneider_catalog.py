"""Schneider Electric iC60H AC miniature circuit breakers and their source ranges."""

from manufacturer_curves import RATINGS, SCHNEIDER_CURVES, SCHNEIDER_THERMAL, _mcb

CATALOGUE = (
    "https://download.se.com/files?p_Doc_Ref=Acti9_Catalogue_2017&p_File_Ext=.pdf"
)
VDE = (
    "https://download.se.com/files?p_Doc_Ref=C_Licence_VDE_iC60NH_Ales"
    "&p_File_name=VDE_CERTIFICATE_0040029044_60898-1-Ales.pdf"
)

# Each prefix and all ten rated currents below occur in the catalogue, PDF p. 11,
# and in the ordering tables of VDE 40029044, PDF pp. 13–16. All poles protected.
SERIES = (
    (2, "B", "A9F832"), (3, "B", "A9F833"), (4, "B", "A9F834"),
    (2, "C", "A9F842"), (3, "C", "A9F843"), (4, "C", "A9F844"),
)


def schneider_profiles():
    for poles, letter, prefix in SERIES:
        # Product magnetic setting, 4 or 8 x In ±20 %, catalogue PDF p. 11.
        magnetic = (3.2, 4.8) if letter == "B" else (6.4, 9.6)
        for amps in RATINGS:
            code = prefix + f"{amps:02d}"
            model = f"Acti9 iC60H {poles}P {letter}{amps}"
            profile = _mcb(
                "Schneider Electric-" + code, "Schneider Electric", model, code, amps, poles,
                letter, SCHNEIDER_THERMAL, magnetic, CATALOGUE + "#page=11", VDE + "#page=2",
                "Schneider Electric CA908024E v4.1, s. 2–3. " + SCHNEIDER_CURVES,
                "6–63 A, 30 °C, 50/60 Hz AC. Total brytetid avlest mellom 1,5 og 3 × In. "
                "Magnetutløserens terskel er oppgitt separat i produktkatalogen.",
                time_kind="clearing", breaking_ka=10,
            )
            profile["data"].update(
                product_standard="EN 60898-1:2019",
                icn1_ka=10, icn1_voltage="230 V AC, 50/60 Hz", icn1_ref=CATALOGUE + "#page=11",
                description=f"{poles} beskyttede poler. Icn 10 kA ved 400 V fase–fase. Icn1 10 kA ved 230 V fase–nøytral. "
                            f"VDE 40029044, s. 2–3. {VDE}#page=3",
            )
            yield profile
