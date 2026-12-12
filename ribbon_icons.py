"""DPI-aware vector icons for the ribbon, including the equipment palette.

Tk's canvas line primitives have hard pixel edges. Draw on a 24-unit grid and
sample coverage at the final screen resolution. Only the alpha channel changes
at edges, so the same icon works on normal, selected and hovered buttons.
"""

from functools import lru_cache
from math import ceil, cos, hypot, pi, sin, sqrt
from struct import pack
import tkinter as tk
import zlib

import diagram_symbols
from equipment_types import draw_component


def icon_size(widget):
    """18 pt, rounded to even pixels to keep centered strokes on the grid."""
    return max(24, min(96, 2 * round(widget.winfo_fpixels("9p"))))


class _Mask:
    """Scan convert round-ended strokes and circles on a supersampled grid."""

    samples = 8

    def __init__(self, size):
        self.dim = size * self.samples
        self.scale = self.dim / 24
        self.pixels = bytearray(self.dim ** 2)

    def _clip(self, value):
        return min(self.dim, max(0, ceil(value - .5)))

    def _span(self, y, left, right, ink=1):
        start, end = self._clip(left), self._clip(right)
        pos = y * self.dim
        self.pixels[pos + start:pos + end] = bytes([ink]) * (end - start)

    def _disc(self, x, y, radius, ink=1):
        for row in range(self._clip(y - radius), self._clip(y + radius)):
            dx = sqrt(max(0, radius ** 2 - (row + .5 - y) ** 2))
            self._span(row, x - dx, x + dx, ink)

    def circle(self, x, y, r, width, solid):
        x, y, r, half = (v * self.scale for v in (x, y, r, width / 2))
        self._disc(x, y, r + half)
        if not solid and r > half:
            self._disc(x, y, r - half, 0)

    def _segment(self, x, y, u, v, radius):
        # The square-ended body between the two round caps.
        length = hypot(u - x, v - y)
        if not length:
            return
        dx, dy = (v - y) * radius / length, (x - u) * radius / length
        a, b, c, d = (x + dx, y + dy), (u + dx, v + dy), (u - dx, v - dy), (x - dx, y - dy)
        edges = []
        for (x1, y1), (x2, y2) in ((a, b), (b, c), (c, d), (d, a)):
            if y1 != y2:
                edges.append((min(y1, y2), max(y1, y2), x1, y1, (x2 - x1) / (y2 - y1)))
        for row in range(self._clip(min(y, v) - abs(dy)), self._clip(max(y, v) + abs(dy))):
            mid = row + .5
            ends = [px + (mid - py) * slope for lo, hi, px, py, slope in edges if lo <= mid < hi]
            if ends:
                self._span(row, min(ends), max(ends))

    def line(self, coords, width):
        radius = width * self.scale / 2
        values = iter(v * self.scale for v in coords)
        previous = None
        for x, y in zip(values, values):
            self._disc(x, y, radius)
            if previous:
                self._segment(*previous, x, y, radius)
            previous = x, y

    def rgba(self, rgb):
        # PNG scanlines, each prefixed with the "no filter" byte.
        n = self.samples
        colors = [rgb + bytes([round(255 * i / n ** 2)]) for i in range(n ** 2 + 1)]
        result = bytearray()
        for y in range(0, self.dim, n):
            result.append(0)
            rows = [self.pixels[i * self.dim:(i + 1) * self.dim] for i in range(y, y + n)]
            for x in range(0, self.dim, n):
                result.extend(colors[sum(sum(row[x:x + n]) for row in rows)])
        return result


def _chunk(kind, data):
    return pack(">I", len(data)) + kind + data + pack(">I", zlib.crc32(kind + data))


@lru_cache(maxsize=256)
def _png(size, rgb, shapes):
    # Cache bytes, never PhotoImages, which are owned by a single Tcl interpreter.
    mask = _Mask(size)
    for shape, *args in shapes:
        if shape == "line":
            mask.line(*args)
        else:
            mask.circle(*args)
    return (b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(mask.rgba(rgb)))
            + _chunk(b"IEND", b""))


class _Icon:
    def __init__(self):
        self.shapes = []
        self.tags = ()

    def stroke(self, *points, width=1.8):
        self.shapes.append(("line", points, width))

    def box(self, x, y, u, v):
        self.stroke(x, y, u, y, u, v, x, v, x, y)

    def circle(self, x, y, radius, width=1.8, solid=False):
        self.shapes.append(("circle", x, y, radius, width, solid))

    def arc(self, x, y, r, start, end, width=1.8):
        angles = [(start + (end - start) * i / 40) * pi / 180 for i in range(41)]
        self.stroke(*(v for a in angles for v in (x + r * cos(a), y + r * sin(a))), width=width)

    # Accept the same geometry and NEK tags as the one-line drawing. Tiny
    # qualifiers and contact rings need lighter strokes than the large tools.
    def create_line(self, *points, tags, width, **kw):
        self.tags = tags
        self.stroke(*points, width=max(1.35, width))

    def create_oval(self, x, y, u, v, fill, outline, **kw):
        # Keep a visible gap in the hollow ring of each switch contact.
        radius = max(1.65, (u - x) / 2)
        self.circle((x + u) / 2, (y + v) / 2, radius, width=1.35, solid=fill == outline)

    def create_text(self, x, y, text, **kw):
        # Vector lettering keeps the small labels independent of UI fonts.
        if text == "M":
            self.stroke(x-3, y+3, x-3, y-3, x, y+1, x+3, y-3, x+3, y+3, width=1.6)
        elif text == "G":
            self.arc(x, y, 3.7, 40, 320, width=1.6)
            self.stroke(x+.5, y, x+3.6, y, x+3.6, y+2.5, width=1.6)
        elif text == "Vern":
            if self.key == "electronic_dc":
                self.stroke(x-4, y-2, x+4, y-2, width=1.5)
                for dx in (-4, -.5, 3):
                    self.stroke(x+dx, y+2, x+dx+1, y+2, width=1.5)
            else:
                # Overcurrent, without suggesting a specific release mechanism.
                self.stroke(x-3, y-3, x-3, y+3, width=1.5)
                self.stroke(x, y-2.5, x+3.5, y, x, y+2.5, width=1.5)

    def apparatus(self, key, kind, data):
        self.key = key
        tie = kind == "bus_tie"
        symbol = diagram_symbols.equipment_symbol(kind, data, pin=18, state="open" if tie else "closed",
                                                   horizontal=tie)
        x = {"mcb": 16, "rcbo": 16, "rcd": 16, "motor_protection": 16,
             "switch": 13, "switch_disconnector": 14, "contactor": 14}.get(key, 12)
        y = {"motor": 14, "source": 10.5, "lamp": 16, "socket": 15}.get(kind, 12)
        scale = .65 if kind in ("motor", "source", "lamp", "socket") else .57
        diagram_symbols.draw_symbol_tk(self, symbol, x, y, scale, "ink", "paper")


def _glyph(key):
    pen = _Icon()
    kind, data = draw_component(key)
    if kind in diagram_symbols.SYMBOL_KINDS:
        pen.apparatus(key, kind, data)
    else:
        _tool(pen, key)
    return pen


def icon(canvas, kind, color):
    """Keep the image alive exactly as long as its button's canvas."""
    pen = _glyph(kind)
    if pen.shapes:
        rgb = bytes(v // 257 for v in canvas.winfo_rgb(color))
        png = _png(icon_size(canvas), rgb, tuple(pen.shapes))
        canvas._ribbon_icon = tk.PhotoImage(master=canvas, data=png, format="png")
        canvas.create_image(0, 0, anchor="nw", image=canvas._ribbon_icon, tags=pen.tags)


def _tool(pen, key):
    stroke, box, circle = pen.stroke, pen.box, pen.circle
    if key == "select":
        stroke(4, 2, 4, 19, 9, 14, 13.5, 22, 17.5, 19.75, 13, 12, 21, 12, 4, 2)
    elif key == "connect":
        stroke(5, 7, 5, 12, 19, 12, 19, 17)
        box(3, 3, 7, 7)
        box(17, 17, 21, 21)
    elif key == "pan":
        stroke(12, 2, 12, 22)
        stroke(2, 12, 22, 12)
        for v, offset in ((2, 3), (22, -3)):
            stroke(9, v+offset, 12, v, 15, v+offset)
            stroke(v+offset, 9, v, 12, v+offset, 15)
    elif key == "board":
        stroke(3, 10, 21, 10, width=3)
        stroke(12, 3, 12, 9)
        for x in (5, 19):
            stroke(x, 11, x, 20)
    elif key == "load":
        stroke(12, 2, 12, 6)
        box(5, 6, 19, 20)
        stroke(5, 20, 19, 6)
    elif key in ("junction", "junction_box"):
        stroke(10, 2, 10, 22)
        stroke(10, 12, 21, 12)
        circle(10, 12, 1.7, solid=True)
        if key == "junction_box":
            box(3, 5, 17, 19)
    elif key == "transformer":
        stroke(12, 2, 12, 3)
        stroke(12, 21, 12, 22)
        for y in (9, 15):
            pen.arc(12, y, 6, 0, 360)
    elif key in ("inverter", "vfd", "ups"):
        if key == "ups":
            box(2, 4, 22, 20)
            stroke(5, 9, 5, 15, 8, 15, 8, 9, width=1.35)
            stroke(10.5, 15, 10.5, 9, 13.5, 9, 13.5, 12, 10.5, 12, width=1.35)
            stroke(19, 9, 16, 9, 16, 12, 19, 12, 19, 15, 16, 15, width=1.35)
        else:
            box(3, 3, 21, 21)
            stroke(3, 21, 21, 3)
            for x, y in ((8, 8), (16, 16)):
                if key == "inverter" and x == 8:
                    stroke(5.8, 7, 11, 7, width=1.3)
                    stroke(5.8, 9.5, 9, 9.5, width=1.3)
                else:
                    stroke(x-2.5, y, x-1.3, y-1.3, x+1.3, y+1.3, x+2.5, y, width=1.4)
    elif key == "fit":
        for x, y, sx, sy in ((3, 3, 1, 1), (21, 3, -1, 1), (3, 21, 1, -1), (21, 21, -1, -1)):
            stroke(x + 5 * sx, y, x, y, x, y + 5 * sy)
    elif key in ("check", "run_checks"):
        stroke(3, 12, 9, 18, 21, 5, width=2.4)
    elif key == "save":
        stroke(3, 3, 17, 3, 21, 7, 21, 21, 3, 21, 3, 3)
        stroke(7, 3, 7, 9, 16, 9, 16, 3)
        stroke(7, 21, 7, 13, 17, 13, 17, 21)
    elif key in ("undo", "redo"):
        sign = 1 if key == "undo" else -1
        x = 12 - sign * 9
        stroke(x + sign * 5, 4, x, 9, x + sign * 5, 14)
        stroke(x, 9, 12 + sign * 3, 9)
        pen.arc(12 + sign * 3, 15, 6, -90, -90 + sign * 125)
    elif key == "rotate_selection":
        pen.arc(12, 12, 8.5, 70, 350)
        stroke(15, 9, 20.4, 11, 22, 5.5)
    elif key == "editor_select_all":
        box(7, 7, 17, 17)
        for v in (3, 21):
            for a in (3, 10, 17):
                stroke(v, a, v, a+4)
                stroke(a, v, a+4, v)
    elif key == "open_arc_study":
        stroke(14, 2, 4, 14, 11, 14, 9, 22, 20, 9, 13, 9, 14, 2)
    elif key == "arc_limit":
        pen.arc(12, 14, 9, 150, 390)
        stroke(12, 14, 16, 8)
        circle(12, 14, 1, solid=True)
        stroke(6, 21, 18, 21)
    elif key == "arc_site":
        circle(12, 12, 7.5)
        circle(12, 12, 1.7, solid=True)
        for v in (2, 18):
            stroke(v, 12, v+4, 12)
            stroke(12, v, 12, v+4)
    elif key == "arc_all":
        for x, y in ((3, 3), (14, 3), (3, 14)):
            box(x, y, x+7, y+7)
        stroke(13, 18, 16, 21, 22, 14)
    elif key == "arc_export":
        stroke(12, 2, 12, 16)
        stroke(6, 10, 12, 16, 18, 10)
        stroke(3, 15, 3, 21, 21, 21, 21, 15)
    elif key == "show_diagram":
        box(9, 2, 15, 7)
        stroke(12, 7, 12, 11)
        stroke(6, 15, 6, 11, 18, 11, 18, 15)
        for x in (3, 15):
            box(x, 15, x+6, 21)
    elif key == "equipment":
        stroke(12, 2, 20, 5, 20, 12, 18, 17, 12, 22, 6, 17, 4, 12, 4, 5, 12, 2)
        stroke(8, 11, 11, 14, 16, 8)
    elif key == "motor_starter":
        circle(10, 10, 7.5)
        stroke(7, 13, 7, 7, 10, 11, 13, 7, 13, 13, width=1.6)
        stroke(16, 14, 22, 18, 16, 22, 16, 14)
    elif key == "upstream":
        stroke(3, 21, 8, 8, 12, 3, 16, 8, 21, 21)
        stroke(4, 8, 20, 8)
        stroke(2, 13, 22, 13)
        stroke(6, 20, 17, 13)
        stroke(18, 20, 7, 13)
    elif key == "agent_config":
        box(3, 3, 21, 10)
        box(3, 14, 21, 21)
        for y in (6.5, 17.5):
            stroke(6, y, 6.2, y)
            stroke(12, y, 17, y, width=1.5)
    elif key == "find":
        circle(9, 9, 6)
        stroke(13, 13, 21, 21)
    elif key in ("editor_copy", "duplicate"):
        stroke(5, 16, 2, 16, 2, 2, 14, 2, 14, 5)
        box(6, 6, 19, 21)
        if key == "duplicate":
            stroke(9, 13, 16, 13)
            stroke(12.5, 9, 12.5, 17)
    elif key == "editor_cut":
        circle(5, 17, 3)
        circle(17, 17, 3)
        stroke(7, 15, 19, 2)
        stroke(15, 15, 3, 2)
    elif key == "editor_paste":
        stroke(8, 4, 4, 4, 4, 21, 20, 21, 20, 4, 16, 4)
        box(8, 2, 16, 6)
        for y in (10, 14, 18):
            stroke(8, y, 16, y, width=1.5)
    elif key == "delete":
        stroke(2, 5, 20, 5)
        stroke(8, 4, 8, 2, 14, 2, 14, 4)
        stroke(5, 6, 6, 20, 16, 20, 17, 6)
        for x in (9, 13):
            stroke(x, 9, x, 17)
    elif key in ("straighten_route", "reset_route"):
        if key == "reset_route":
            stroke(7, 5, 14, 5, 14, 12, 10, 12, 10, 19, 17, 19)
        else:
            stroke(7, 7, 17, 17)
        box(3, 3, 7, 7)
        box(17, 17, 21, 21)
    elif key == "library":
        box(2, 4, 11, 20)
        stroke(6.5, 4, 6.5, 20, width=1.4)
        stroke(13, 5, 17, 4, 21, 19, 17, 20, 13, 5)
        stroke(2, 8, 11, 8)
    elif key == "cable_library":
        circle(11, 11, 8.5)
        circle(11, 11, 5)
        circle(11, 11, .8, solid=True)
        stroke(11, 19.5, 21, 19.5)
    elif key == "cable_table":
        stroke(2, 12, 22, 12)
        for x in (6, 10, 14):
            stroke(x, 17, x+4, 7)
    elif key == "connect_spare":
        stroke(3, 5, 21, 5, width=2.5)
        stroke(8, 5, 8, 15)
        circle(8, 17, 2)
        stroke(14, 14, 22, 14)
        stroke(18, 10, 18, 18)
    elif key == "insert_network":
        stroke(2, 6, 8, 6, 8, 18, 13, 18)
        stroke(8, 6, 13, 6)
        box(13, 3, 20, 9)
        box(13, 15, 20, 21)
    elif key == "vern_updates":
        pen.arc(12, 12, 8.5, 205, 350)
        pen.arc(12, 12, 8.5, 25, 170)
        stroke(15, 9, 20, 11, 22, 6)
        stroke(9, 15, 4, 13, 2, 18)
    elif key == "current_chart":
        stroke(3, 2, 3, 20, 21, 20)
        stroke(6, 2, 8, 8, 12, 8, 12, 16, 20, 16)
        stroke(11, 2, 13, 5, 17, 5, 17, 12, 21, 12)
    elif key == "report":
        stroke(5, 8, 5, 2, 17, 2, 17, 8)
        stroke(5, 16, 2, 16, 2, 8, 20, 8, 20, 16, 17, 16)
        box(5, 13, 17, 21)
    elif key == "settings":
        for y, x in ((5, 8), (12, 15), (19, 10)):
            stroke(3, y, x-2, y)
            circle(x, y, 2.3)
            stroke(x+2, y, 21, y)
    elif key == "scenarios":
        stroke(2, 7, 12, 2, 22, 7, 12, 12, 2, 7)
        for y in (12, 17):
            stroke(2, y, 12, y+5, 22, y)
    elif key == "project_checks":
        for y in (7, 16):
            stroke(3, y, 5, y+2, 9, y-3)
            stroke(13, y, 21, y)
    elif key == "basis":
        stroke(3, 3, 8, 3, 8, 16, 21, 16, 21, 21, 3, 21, 3, 3)
        for y in (7, 11):
            stroke(6, y, 8, y, width=1.4)
        for x in (12, 16):
            stroke(x, 16, x, 18, width=1.4)
    elif key == "end_results":
        box(3, 3, 21, 21)
        for y in (9, 15):
            stroke(3, y, 21, y)
        stroke(10, 3, 10, 21)
    elif key == "export_excel":
        stroke(14, 4, 21, 4, 21, 20, 14, 20)
        for y in (9, 15):
            stroke(14, y, 21, y)
        stroke(3, 6, 11, 18, width=2.2)
        stroke(3, 18, 11, 6, width=2.2)
    elif key in ("export_csv", "import_csv"):
        stroke(21, 16, 21, 21, 3, 21, 3, 3, 21, 3, 21, 8)
        stroke(3, 9, 10, 9)
        stroke(3, 15, 10, 15)
        stroke(10, 3, 10, 21)
        stroke(14, 12, 22, 12)
        if key == "export_csv":
            stroke(18, 8, 22, 12, 18, 16)
        else:
            stroke(18, 8, 14, 12, 18, 16)
    elif key == "open":
        stroke(3, 19, 3, 4, 9, 4, 11, 7, 19, 7, 19, 10)
        stroke(3, 19, 7, 10, 22, 10, 18, 19, 3, 19)
    elif key == "open_circuit":
        stroke(3, 3, 3, 21, width=2.7)
        stroke(3, 12, 8, 12, 13, 9)
        stroke(13, 12, 16, 12)
        box(16, 9, 22, 15)
    elif key == "review_proposal":
        box(4, 3, 20, 21)
        stroke(8, 12, 11, 15, 16, 8)
    elif key == "fix":
        pen.arc(15, 9, 6.5, -103, -198)
        stroke(13.5, 2.7, 12.5, 8, 16, 11.5, 21.3, 10.5)
        pen.arc(15, 9, 6.5, 13, 109)
        stroke(13, 15.2, 6.5, 21.7, 2.3, 17.5, 8.8, 11)
    elif key == "drawing_mode":
        stroke(3, 21, 5, 15, 17, 3, 21, 7, 9, 19, 3, 21)
        stroke(14, 6, 18, 10)
    elif key == "export_svg":
        box(10, 3, 14, 7)
        stroke(3, 5, 10, 5)
        stroke(14, 5, 21, 5)
        pen.arc(12, 14, 9, 180, 257)
        pen.arc(12, 14, 9, 283, 360)
        box(2, 14, 6, 18)
        box(18, 14, 22, 18)
    elif key == "new":
        stroke(12, 4, 12, 20, width=2.2)
        stroke(4, 12, 20, 12, width=2.2)
    elif key == "revision_view":
        pen.arc(12, 12, 9, 172, -132)
        stroke(12, 7, 12, 12, 16, 14)
        stroke(3, 4, 3, 10, 8, 9)
    else:
        stroke(4, 21, 4, 3, 14, 3, 20, 9, 20, 21, 4, 21)
        stroke(14, 3, 14, 9, 20, 9)
        if key == "revision_new":
            stroke(12, 11, 12, 17)
            stroke(9, 14, 15, 14)
        elif key in ("febdok_new", "febdok_merge"):
            stroke(8, 17, 8, 9, 11, 9)
            stroke(8, 13, 10, 13)
            if key == "febdok_merge":
                stroke(14, 12, 14, 18, width=1.5)
                stroke(11, 15, 14, 18, 17, 15, width=1.5)
        else:
            for y in (12, 16):
                stroke(8, y, 16, y)
