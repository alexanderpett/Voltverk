"""Conventional equipment symbols for one-line diagrams.

Coordinates are drawing units with the incoming terminal at the top. NEK 144:2017
references below identify the graphical meaning, independent of the output medium.
"""

from dataclasses import dataclass
from math import cos, pi, sin
from typing import NamedTuple

from equipment_types import gear_type, source_kind
from phase_loads import LINE_PAIRS, PHASES


class Label(NamedTuple):
    y: float
    size: float
    text: str
    x: float = 0


@dataclass(frozen=True)
class Symbol:
    reference: str
    strokes: tuple
    circles: tuple
    labels: tuple


def rotate_point(x, y, degrees):
    """Clockwise screen rotation with exact terminal positions at quarter turns."""
    angle = degrees % 360
    if angle == 0:
        return x, y
    if angle == 90:
        return -y, x
    if angle == 180:
        return -x, -y
    if angle == 270:
        return y, -x
    radians = angle * pi / 180
    return x * cos(radians) - y * sin(radians), x * sin(radians) + y * cos(radians)


def rotate_symbol(symbol, degrees):
    if not degrees % 360:
        return symbol
    strokes = tuple(tuple(rotate_point(x, y, degrees) for x, y in path) for path in symbol.strokes)
    circles = tuple((*rotate_point(x, y, degrees), radius, solid) for x, y, radius, solid in symbol.circles)
    # Keep central text such as the motor's M and its phase count upright.
    labels = []
    for label in symbol.labels:
        if label.x:
            x, y = rotate_point(label.x, label.y, degrees)
            label = label._replace(x=x, y=y)
        labels.append(label)
    return Symbol(symbol.reference, strokes, circles, tuple(labels))


REFERENCES = {"socket": "S00457", "lamp": "S00484", "motor": "S00819"}
SWITCH_KINDS = {"rcd", "switch", "bus_tie", "contactor", "breaker", "motor_protection"}
SYMBOL_KINDS = set(REFERENCES) | SWITCH_KINDS | {"source"}
BREAKER_CLASSES = {
    "automatsikring",
    "automatsikring dc",
    "effektbryter",
    "jordfeilautomat",
    "motorvernbryter",
    "mcb",
    "mccb",
    "rcbo",
    "acb",
}
FUSE_CLASSES = {"smeltesikring", "sikring", "fuse"}

# Upper half of the socket contact, open on the side away from its supply.
SOCKET_CONTACT = tuple(
    (round(-10 * cos(pi * i / 24), 4), round(8 - 10 * sin(pi * i / 24), 4))
    for i in range(25)
)


def motor_supply_mark(data):
    system = data.get("system")
    phase = data.get("phase")
    if phase == "ABC":
        return "3~" if system in (None, "", "AC3") else ""
    if phase in ("LN", "LL", *PHASES, *LINE_PAIRS):
        return "1~" if system in (None, "", "AC1", "AC3") else ""
    return {"AC1": "1~", "AC3": "3~", "DC": "DC"}.get(system, "")


def consumer_symbol(kind, data=None, *, onward=False, pin=24):
    """One connected consumer. A through-wired terminal branches at the supply."""
    if kind == "motor":
        mark = motor_supply_mark(data or {})
        labels = (
            (Label(-4, 11, "M"), Label(5, 8, mark)) if mark else (Label(0, 13, "M"),)
        )
        return Symbol(
            REFERENCES[kind], (((0, -pin), (0, -12)),), ((0, 0, 12, False),), labels
        )

    if kind == "socket":
        strokes = [((0, -pin), (0, -2)), SOCKET_CONTACT]
    elif kind == "lamp":
        strokes = [
            ((0, -pin), (0, 0)),
            ((-13, 0), (13, 0)),
            ((-13, -3), (-13, 3)),
            ((13, -3), (13, 3)),
        ]
    else:
        raise ValueError(f"Ukjent forbrukersymbol: {kind}")
    circles = ()
    if onward:
        strokes.append(((0, -13), (-18, -13), (-18, 15), (0, 15), (0, pin)))
        circles = ((0, -13, 2, True),)
    return Symbol(REFERENCES[kind], tuple(strokes), circles, ())


def _protection_reference(data):
    device = str(data.get("device_class") or "").strip().casefold()
    if device in BREAKER_CLASSES:
        return "S00287"
    if device in FUSE_CLASSES:
        return "S00362"
    if not device:
        standards = " ".join(
            str(data.get(key) or "")
            for key in ("product_standard", "icn_standard", "icu_standard")
        )
        if any(code in standards for code in ("60898-", "60947-2", "61009-")):
            return "S00287"
    return "S00059"


def _release_marks(variant, data):
    """Identify physical releases separately from instantaneous electronic tripping."""
    if variant == "breaker":
        standards = " ".join(str(data.get(k) or "") for k in ("product_standard", "icn_standard"))
        if "61009-" in standards:
            variant = "rcbo"
        elif "60898-" in standards:
            variant = "mcb"
    trip = str(data.get("trip_class") or "").casefold()
    if not trip:
        imported = data.get("febdok_equipment")
        if isinstance(imported, dict) and imported.get("status") == "source":
            product = imported.get("selected_product") or imported.get("product")
            if isinstance(product, dict):
                trip = str(product.get("TrippingClass") or "").casefold()
    residual = variant in ("rcbo", "rcd")
    if variant == "rcd" or trip.startswith(("elektron", "electron")):
        return False, False, residual
    if trip in ("magnetisk", "magnetic", "thermalmagneticshortcircuit"):
        return False, True, residual
    if trip in ("termisk", "thermal", "bimetal"):
        return True, False, residual
    if variant in ("mcb", "rcbo") or trip in ("termomagnetisk", "thermalmagneticstandard"):
        return True, True, residual
    magnetic = bool(data.get("magnetic_setting_a") or data.get("magnetic_setting_range_a"))
    thermal = variant == "motor_protection" or magnetic and bool(data.get("thermal_setting_range_a"))
    return thermal, magnetic, residual


def _protected_contact(ref, variant, data, state, pin):
    """Compose the contact and the functional marks of NEK 144:2017 figs. 5–10."""
    thermal, magnetic, residual = _release_marks(variant, data)
    blade_x = -8 if state == "open" else 0
    # Unknown switch position is shown as a gap with a question mark.
    tip_y = -3 if state not in ("open", "closed") else -9
    strokes = [((0, -pin), (0, -9)), ((blade_x, tip_y), (0, 9), (0, pin))]
    if ref == "S00287":
        strokes.extend([((-3, -12), (3, -6)), ((3, -12), (-3, -6))])
    # A stepped strip indicates thermal action (S00120), a half-loop magnetic
    # action (S00121). Each qualifier touches the moving contact in either state.
    if thermal:
        strokes.append(((-16, -1), (-14, -1), (-14, -5), (-9, -5), (-9, -1),
                        (blade_x * 10 / 18, -1)))
    if magnetic:
        arc = tuple((-11.5 - 3 * cos(pi * i / 12), 5 - 3 * sin(pi * i / 12)) for i in range(13))
        strokes.append(((-16, 5), *arc, (blade_x * 4 / 18, 5)))
    if residual:
        # IΔ is the differential-current qualifier, drawn as strokes so that it
        # stays legible even in the small palette and the horizontal circuit strip.
        y = 9 if thermal or magnetic else 0
        strokes.extend([
            ((-16, y), (-12, y)), ((-14, y), (-14, y + 6)), ((-16, y + 6), (-12, y + 6)),
            ((-10, y + 6), (-7, y + 1), (-4, y + 6), (-10, y + 6)),
        ])
    labels = () if state in ("open", "closed") else (Label(-5, 9, "?", 7),)
    return Symbol(ref, tuple(strokes), (), labels)


def equipment_symbol(kind, data=None, *, state="open", onward=False, pin=24, horizontal=False, rotation=0):
    symbol = _equipment_symbol(kind, data, state, onward, pin, horizontal)
    return rotate_symbol(symbol, rotation)


def _equipment_symbol(kind, data, state, onward, pin, horizontal):
    data = data or {}
    if kind == "source":
        # The symbol describes the origin of the supplied network data. A DC
        # equivalent is not necessarily a battery; only the current form is shown.
        lead = ((13, 0), (pin, 0)) if horizontal else ((0, 13), (0, pin))
        mode = source_kind(data)
        if mode == "generator":
            return Symbol("S00819", (lead,), ((0, 0, 13, False),), (Label(0, 14, "G"),))
        if mode == "dc":
            bars = (((-7, -2), (7, -2)), ((-7, 3), (-4, 3)), ((-1, 3), (2, 3)), ((5, 3), (7, 3)))
            return Symbol("dc-source", (lead, *bars), ((0, 0, 13, False),), ())
        # Crosshatched external grid equivalent, as distinct from a rotating source.
        box = ((-12, -13), (13, -13), (13, 13), (-12, 13), (-12, -13))
        hatch = (((-12, -1), (0, -13)), ((-12, 11), (12, -13)), ((-2, 13), (13, -2)),
                 ((-12, -11), (12, 13)), ((-12, 1), (0, 13)), ((0, -13), (13, 0)))
        return Symbol("external-grid", (lead, box, *hatch), (), ())
    if kind in REFERENCES:
        symbol = consumer_symbol(kind, data, onward=onward, pin=pin)
    elif kind in SWITCH_KINDS:
        variant = gear_type(kind, data)
        if variant == "rcd":
            ref = "rccb"
        elif variant == "switch_disconnector":
            ref = "switch-disconnector"
        elif kind in ("breaker", "motor_protection"):
            ref = _protection_reference(data)
        else:
            ref = "S00284" if kind == "contactor" else "S00227"
        # A class-specific contact position is only meaningful for a known scenario state.
        if kind == "motor_protection" and ref == "S00059":
            ref = "motor-protection"
        if ref in ("S00287", "rccb", "motor-protection"):
            symbol = _protected_contact(ref, variant, data, state, pin)
            return rotate_symbol(symbol, -90) if horizontal else symbol
        if state not in ("closed", "open"):
            ref = "S00059"
        labels = ()
        if ref == "S00059":
            description = {"motor_protection": "Motorvern", "breaker": "Vern",
                           "rcd": "JFB"}.get(kind, "Bryter")
            status = {"closed": "", "open": "Åpen"}.get(state, "?")
            labels = (
                (Label(-4, 8, description), Label(5, 7, status))
                if status
                else (Label(0, 9, description),)
            )
            strokes = [
                ((0, -pin), (0, -11)),
                ((-12, -11), (12, -11), (12, 11), (-12, 11), (-12, -11)),
                ((0, 11), (0, pin)),
            ]
        elif ref == "S00362":
            strokes = [((-4, -11), (4, -11), (4, 11), (-4, 11), (-4, -11))]
            if state == "closed":
                strokes.append(((0, -pin), (0, pin)))
            else:
                strokes.extend([((0, -pin), (0, -3)), ((0, 3), (0, pin))])
        else:
            # The moving contact pivots at the outgoing (lower) terminal in both
            # states. Separate straight terminals keep the blade clear of the leads.
            seat, hinge = (-4, -8), (0, 8)
            tip = seat if state == "closed" else (-11, -5)
            strokes = [((0, -pin), (0, -8), seat), (tip, hinge, (0, pin))]
            if ref == "S00284":
                strokes.append(tuple((-4 - 4 * sin(pi * i / 12), -12 + 4 * cos(pi * i / 12))
                                     for i in range(13)))
            elif variant == "switch_disconnector":
                strokes.append(((-8, -8), (0, -8)))
        contacts = ((0, 8, 1.9, False),) if ref not in ("S00362", "S00059") else ()
        if ref == "S00227":
            contacts += ((-4, -8, 1.9, False),)
        symbol = Symbol(ref, tuple(strokes), contacts, labels)
    else:
        raise ValueError(f"Ukjent symboltype: {kind}")
    return rotate_symbol(symbol, -90) if horizontal else symbol


def draw_symbol_tk(canvas, symbol, x, y, scale, ink, paper, *, tags=()):
    prefix = "nek-" if symbol.reference.startswith("S") else "voltverk-"
    tags = (*tags, prefix + symbol.reference)

    def position(u, v):
        return x + u * scale, y + v * scale

    width = max(1.1, 1.7 * scale)
    items = []
    for path in symbol.strokes:
        coords = [value for point in path for value in position(*point)]
        busbar = symbol.reference == "board" and path == symbol.strokes[-1]
        items.append(
            canvas.create_line(
                *coords,
                fill=ink,
                width=max(1.1, 4.4 * scale) if busbar else width,
                joinstyle="round",
                capstyle="round",
                tags=tags,
            )
        )
    for index, (u, v, radius, solid) in enumerate(symbol.circles):
        cx, cy = position(u, v)
        r = radius * scale
        fill = ink if solid else paper
        if symbol.reference == "transformer" and index:
            fill = ""
        items.append(
            canvas.create_oval(
                cx - r,
                cy - r,
                cx + r,
                cy + r,
                outline=ink,
                fill=fill,
                width=width,
                tags=tags,
            )
        )
    for label in symbol.labels:
        items.append(
            canvas.create_text(
                x + label.x * scale,
                y + label.y * scale,
                text=label.text,
                fill=ink,
                font=("TkDefaultFont", -max(4, round(label.size * scale)), "bold"),
                tags=tags,
            )
        )
    return items


def symbol_svg(symbol):
    attribute = "data-nek144" if symbol.reference.startswith("S") else "data-voltverk"
    parts = [f'<g {attribute}="{symbol.reference}">']
    for path in symbol.strokes:
        points = " ".join(f"{u:g},{v:g}" for u, v in path)
        width = ' stroke-width="4.4"' if symbol.reference == "board" and path == symbol.strokes[-1] else ""
        parts.append(
            f'<polyline points="{points}" fill="none"{width} stroke-linejoin="round" stroke-linecap="round"/>'
        )
    for u, v, r, solid in symbol.circles:
        fill = "#243e49" if solid else "white"
        if symbol.reference == "transformer":
            fill = "none"
        parts.append(f'<circle cx="{u:g}" cy="{v:g}" r="{r:g}" fill="{fill}"/>')
    for label in symbol.labels:
        baseline = label.y + label.size * 0.34
        parts.append(
            f'<text x="{label.x:g}" y="{baseline:g}" text-anchor="middle" font-size="{label.size:g}" '
            f'font-weight="bold" fill="#243e49" stroke="none">{label.text}</text>'
        )
    return "".join(parts) + "</g>"


def draw_symbol_pdf(drawing, symbol, x, y, scale, ink, paper):
    from reportlab.graphics.shapes import Circle, PolyLine, String

    width = max(0.3, 1.5 * scale)
    for path in symbol.strokes:
        coords = [value for u, v in path for value in (x + u * scale, y - v * scale)]
        busbar = symbol.reference == "board" and path == symbol.strokes[-1]
        drawing.add(
            PolyLine(coords, fillColor=None, strokeColor=ink, strokeWidth=4.4 * scale if busbar else width)
        )
    for u, v, r, solid in symbol.circles:
        drawing.add(
            Circle(
                x + u * scale,
                y - v * scale,
                r * scale,
                fillColor=None if symbol.reference == "transformer" else ink if solid else paper,
                strokeColor=ink,
                strokeWidth=width,
            )
        )
    for label in symbol.labels:
        drawing.add(
            String(
                x + label.x * scale,
                y - (label.y + label.size * 0.34) * scale,
                label.text,
                textAnchor="middle",
                fontName="VoltBold",
                fontSize=label.size * scale,
                fillColor=ink,
            )
        )
