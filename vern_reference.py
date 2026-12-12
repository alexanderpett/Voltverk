"""IEC comparison profiles and display-only current windows.

A range between test gates is never a manufacturer curve. No graph samples,
trip settings, breaking capacities or arc-flash evidence are emitted here.
"""
from dataclasses import replace

from mcb_characteristic import IEC, SIEMENS, MCBTest, MAGNETIC, test_points, _number

MCB = "IEC 60898-1"
FUSE = "IEC 60269-1"
FUSE_REF = ("Schneider Electric CA908036E v3.2, s. 2, gG fuse-links, Asymptotes / Gates. "
            "https://tekdok.dk/flipbooks/CA908036E/CA908036E.pdf#page=2")
MCB_RATINGS = (2, 4, 6, 10, 13, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125)
# AC gG at preferred ratings. Absolute current gates, not multiples of In.
# (minimum at 10 s, maximum at 5 s, minimum and maximum at 0.1 s), in A.
GG = {
    16: (33, 65, 85, 150), 20: (42, 85, 110, 200), 25: (52, 110, 150, 260),
    32: (75, 150, 200, 350), 40: (95, 190, 260, 450), 50: (125, 250, 350, 610),
    63: (160, 320, 450, 820), 80: (215, 425, 610, 1100), 100: (290, 580, 820, 1450),
    125: (355, 715, 1100, 1910), 160: (460, 950, 1450, 2590), 200: (610, 1250, 1910, 3420),
    250: (750, 1650, 2590, 4500), 315: (1050, 2200, 3420, 6000),
    400: (1420, 2840, 4500, 8060), 500: (1780, 3800, 6000, 10600),
    630: (2200, 5100, 8060, 14140), 800: (3060, 7000, 10600, 19000),
    1000: (4000, 9500, 14140, 24000), 1250: (5000, 13000, 19000, 35000),
}
NOTICE = "Skravur viser en IEC-referanse mellom prøvegrenser. Total brytetid må dokumenteres for produktet."


def reference_profiles():
    """Keep the standard family separate from product declarations used by the engine."""
    for char in (*MAGNETIC, "gG"):
        fuse = char == "gG"
        family = FUSE if fuse else MCB
        for rating in GG if fuse else MCB_RATINGS:
            name = (f"gG {rating} A" if fuse else f"{char}{rating}") + " · IEC-referanse"
            data = dict(manufacturer="IEC", model=name, rating=rating, reference_family=family,
                        operating_system="AC", characteristic=char,
                        device_class="Smeltesikring" if fuse else "Automatsikring",
                        equipment_ref=FUSE_REF if fuse else IEC + "\n" + SIEMENS,
                        curve_conditions=f"{family} · 50/60 Hz AC. {NOTICE}",
                        description="Generisk referanse uten artikkelnummer eller oppgitt bryteevne.")
            uid = f"IEC-gG-{rating}" if fuse else f"IEC-MCB-{char}{rating}"
            yield dict(id=uid, name=name, kind="breaker", data=data)


def _fuse_points(data, system):
    rating = _number(data.get("rating"))
    if (rating not in GG or data.get("characteristic") != "gG"
            or data.get("device_class") != "Smeltesikring" or data.get("operating_system") != "AC"
            or system not in (None, "", "AC", "AC1", "AC3") or data.get("adjustable_ir") or data.get("ir_a")
            or any(_number(data[k]) not in (50, 60) for k in ("frequency", "frequency_hz")
                   if data.get(k) not in (None, ""))
            or (data.get("voltage_v") is not None and not 0 < (_number(data["voltage_v"]) or 0) <= 1000)):
        return ()
    hours = 1 if rating <= 63 else 2 if rating <= 160 else 3 if rating <= 400 else 4
    lo10, hi5, lo01, hi01 = GG[rating]
    status = "gG · standardisert prøvestrøm. Smeltetid og total brytetid er ulike størrelser."
    return (
        MCBTest("Inf", 1.25 * rating, hours * 3600, None, "Skal holde", status, FUSE_REF, True),
        MCBTest("If", 1.6 * rating, None, hours * 3600, "Skal løse ut", status, FUSE_REF, False, True),
        MCBTest("G1", lo10, 10, None, "Min. smeltetid", status, FUSE_REF, True),
        MCBTest("G2", hi5, None, 5, "Øvre utløsegrense", status, FUSE_REF, False, True),
        MCBTest("G3", lo01, .1, None, "Min. smeltetid", status, FUSE_REF, True),
        MCBTest("G4", hi01, None, .1, "Maks. smeltetid", status, FUSE_REF, False, True),
    )


def display_points(data, system=None):
    """Observations for the catalogue and time/current viewer only."""
    if data.get("_curve_warning") or data.get("curve_invalidated_by"):
        return ()
    if data.get("dc_trip_points"):
        from vern_electronic import display_points as dc_points

        return dc_points(data, system)
    family = data.get("reference_family")
    if family == FUSE:
        return _fuse_points(data, system)
    if not family:
        declared = test_points(data, system)
        if declared:
            return declared
        # Draw an explicitly hypothetical overlay for bare fixed AC MCBs only.
        if (data.get("product_standard") or data.get("icn_standard") or data.get("instantaneous_a")
                or data.get("curve_points") or data.get("curve_graphics") or data.get("i5_a")
                or data.get("operating_system") not in ("AC", "AC1", "AC3")):
            return ()
    elif family != MCB:
        return ()
    if data.get("device_class") != "Automatsikring" or str(data.get("characteristic")) not in MAGNETIC:
        return ()
    caption = "IEC-referanse." if family else "Antatt IEC-referanse. Produktsamsvar er ikke dokumentert."
    # Synthetic declaration exists only for the explicit reference drawing.
    # Do not propagate it to a breaker record or derive an overload setting.
    example = dict(data, product_standard=MCB, equipment_ref=caption)
    rating = _number(data.get("rating"))
    if data["characteristic"] == "D" and rating and family:
        example.update(i5_a=20 * rating, i5_ref="Standardutførelse D i referanseprofilen. " + SIEMENS)
        caption += " Standardutførelse D med øvre prøvestrøm 20 × In."
    return tuple(replace(p, condition=f"{caption} {p.condition}") for p in test_points(example, system))


def point_title(points, system=None):
    if not points:
        return ""
    if system == "DC":
        return "Strøm og tid · DC"
    if points[0].label == "Inf":
        return "IEC gG · prøvegrenser"
    if points[0].label == "I1":
        if points[0].condition.startswith("Antatt IEC"):
            return "Antatt IEC-referanse"
        return "Prøvestrømmer I1–" + points[-1].label
    return "Strøm og tid · DC"


def display_windows(points):
    """Open time slices bounded by neighboring current gates, assuming monotonicity.

    Never interpolate across the gates. Exclude the warm MCB I2 test entirely.
    For the span between two known times, take the weakest pair of horizontal
    bounds. At the exact gate the separate point marker takes precedence.
    """
    if not points:
        return ()
    if points[0].label == "Inf" and len(points) == 6:
        inf, _f, a, b, c, d = points
        return ((inf.current_a, b.current_a, 10, inf.lower_s),
                (a.current_a, b.current_a, 5, 10),
                (a.current_a, d.current_a, .1, 5))
    if points[0].label == "I1" and len(points) == 5:
        one, _warm, three, four, five = points
        return ((one.current_a, three.current_a, three.upper_s, one.lower_s),
                (one.current_a, five.current_a, three.lower_s, three.upper_s),
                (three.current_a, five.current_a, four.lower_s, three.lower_s))
    return ()
