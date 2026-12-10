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


def equipment_symbol(
    kind, data=None, *, state="open", onward=False, pin=24, horizontal=False
):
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
            if ref == "S00287":
                strokes.extend([((-7, -11), (-1, -5)), ((-1, -11), (-7, -5))])
            elif ref == "S00284":
                strokes.append(tuple((-4 - 4 * sin(pi * i / 12), -12 + 4 * cos(pi * i / 12))
                                     for i in range(13)))
            elif variant == "switch_disconnector":
                strokes.append(((-8, -8), (0, -8)))
            # A type designation also distinguishes devices sharing the same
            # basic IEC contact. It does not declare an installed trip setting.
            breaker_class = str(data.get("device_class") or "").upper()
            cb_label = breaker_class if breaker_class in ("MCCB", "ACB") else "CB"
            mark = {"mcb": "MCB", "mccb": cb_label, "rcbo": "IΔ", "rcd": "IΔ",
                    "motor_protection": "M"}.get(variant)
            if mark:
                labels = (Label(2, 7, mark, -14),)
        contacts = ((0, 8, 1.9, False),) if ref not in ("S00362", "S00059") else ()
        if ref == "S00227":
            contacts += ((-4, -8, 1.9, False),)
        symbol = Symbol(ref, tuple(strokes), contacts, labels)
    else:
        raise ValueError(f"Ukjent symboltype: {kind}")
    if not horizontal:
        return symbol
    # Standard marks stay upright when the current path goes from left to right.
    paths = tuple(tuple((v, -u) for u, v in path) for path in symbol.strokes)
    circles = tuple((v, -u, r, solid) for u, v, r, solid in symbol.circles)
    labels = tuple(Label(-label.x, label.size, label.text, label.y) if label.x else label
                   for label in symbol.labels)
    return Symbol(symbol.reference, paths, circles, labels)


def draw_symbol_tk(canvas, symbol, x, y, scale, ink, paper, *, tags=()):
    prefix = "nek-" if symbol.reference.startswith("S") else "voltverk-"
    tags = (*tags, prefix + symbol.reference)

    def position(u, v):
        return x + u * scale, y + v * scale

    width = max(1.1, 1.7 * scale)
    items = []
    for path in symbol.strokes:
        coords = [value for point in path for value in position(*point)]
        items.append(
            canvas.create_line(
                *coords,
                fill=ink,
                width=width,
                joinstyle="round",
                capstyle="round",
                tags=tags,
            )
        )
    for u, v, radius, solid in symbol.circles:
        cx, cy = position(u, v)
        r = radius * scale
        items.append(
            canvas.create_oval(
                cx - r,
                cy - r,
                cx + r,
                cy + r,
                outline=ink,
                fill=ink if solid else paper,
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
        parts.append(
            f'<polyline points="{points}" fill="none" stroke-linejoin="round"/>'
        )
    for u, v, r, solid in symbol.circles:
        fill = "#243e49" if solid else "white"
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
        drawing.add(
            PolyLine(coords, fillColor=None, strokeColor=ink, strokeWidth=width)
        )
    for u, v, r, solid in symbol.circles:
        drawing.add(
            Circle(
                x + u * scale,
                y - v * scale,
                r * scale,
                fillColor=ink if solid else paper,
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
