"""Native log/log plot for a series of protected devices on the same current basis."""

from math import ceil, floor, log10, sqrt

from native_layout import ui_font
from time_current import no, positive, scale_limits, tick_label, ticks
from vern_reference import point_title

# Fill and outline remain distinct on a dense log grid. Each curve also has an identifier.
PENS = (
    ("#075f48", "#4caa85", ()),
    ("#743c10", "#eda04e", (8, 3)),
    ("#284e87", "#85a6da", (6, 2, 2, 2)),
    ("#723c88", "#b58bca", (3, 2)),
    ("#82571a", "#d9b870", (9, 3, 2, 3)),
    ("#843454", "#d18ca5", (4, 2, 1, 2)),
)
MARKERS = (
    ("IB", "load_a", "#a13e36", (7, 2)),
    ("Iz", "iz_a", "#9a6705", (5, 2, 1, 2)),
    ("Ik min", "ik_min_a", "#234fba", (5, 2)),
    ("Ik maks", "ik_max_a", "#94577b", (8, 2, 2, 2)),
)
CONDUCTORS = {"phase": ("#493c88", (8, 3)), "pe": ("#2d6851", (3, 3))}
VISUAL_LABELS = {"graphic": "Grafisk avlest", "transition": "Grafisk sone"}


def engineering_value(value):
    """Decimal numbers for instrument readings without scientific notation in the usual range."""
    if value is None:
        return "–"
    if not value:
        return "0"
    if 1e-6 <= abs(value) < 1e10:
        return f"{value:,.8f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")
    return no(value)


def axis_label(value):
    if 1000 <= value < 1e8 and value == round(value):
        return f"{value:,.0f}".replace(",", " ")
    return tick_label(value)


def draw_hatching(canvas, coords, color, tags):
    """Clip individual diagonal strokes to the actual polygon on log/log paper."""
    if len(coords) < 3:
        return
    values = [x - y for x, y in coords]
    edges = list(zip(coords, coords[1:] + coords[:1]))
    for cut in range(6 * floor(min(values) / 6), ceil(max(values)), 6):
        hits = []
        for (x1, y1), (x2, y2) in edges:
            a, b = x1 - y1, x2 - y2
            if min(a, b) <= cut < max(a, b):
                f = (cut - a) / (b - a)
                hits.append(x1 + f * (x2 - x1))
        hits.sort()
        for xa, xb in zip(hits[::2], hits[1::2]):
            canvas.create_line(xa, xa - cut, xb, xb - cut, fill=color, tags=tags)


def draw_legend(canvas, x, y, entries, width, height):
    """Full legend when space permits; all model data also lives in the scrollable sidebar."""
    if not entries or width < 92 or height < 32:
        return
    font = ui_font(canvas)
    font.configure(size=9)
    step = max(16, font.metrics("linespace") + 2)
    slots = max(1, floor((height - step) / step))
    canvas.create_text(
        x,
        y,
        anchor="nw",
        text="Tegnforklaring",
        fill="#293f49",
        font=("TkDefaultFont", 9, "bold"),
        tags="legend",
    )
    visible = entries if len(entries) <= slots else entries[: max(0, slots - 1)]
    for index, (kind, color, dash, title) in enumerate(visible, 1):
        yy = y + step * index + step / 2
        if kind in ("band", "graphic", "transition"):
            coords = [(x, yy - 4), (x + 20, yy - 4), (x + 20, yy + 4), (x, yy + 4)]
            canvas.create_polygon(
                coords, fill=color if kind == "band" else "white", outline=color, width=1, tags="legend"
            )
            if kind == "graphic":
                canvas.create_polygon(
                    coords, fill=color, stipple="gray50", outline=color, dash=(5, 2), tags="legend"
                )
            if kind == "transition":
                draw_hatching(canvas, coords, color, "legend")
        elif kind == "test":
            canvas.create_polygon(
                x + 10,
                yy - 4,
                x + 14,
                yy,
                x + 10,
                yy + 4,
                x + 6,
                yy,
                fill="white",
                outline=color,
                width=1.5,
                tags="legend",
            )
        else:
            canvas.create_line(x, yy, x + 20, yy, fill=color, dash=dash, width=2, tags="legend")
        length = max(12, width - 26)
        shown = title
        if font.measure(shown) > length:
            count = len(title)
            while count and font.measure(title[:count] + "…") > length:
                count -= 1
            shown = title[:count] + "…"
        canvas.create_text(
            x + 26, yy, anchor="w", text=shown, fill="#263e48", font=("TkDefaultFont", 9), tags="legend"
        )
    if len(visible) < len(entries):
        canvas.create_text(
            x,
            y + step * (len(visible) + 1),
            anchor="nw",
            text=f"+ {len(entries) - len(visible)} i grunnlaget",
            font=("TkDefaultFont", 8),
            fill="#536771",
            tags="legend",
        )


def device_letter(index):
    name = ""
    while index >= 0:
        name = chr(65 + index % 26) + name
        index = index // 26 - 1
    return name


def plot(
    canvas,
    series,
    context,
    *,
    motor=None,
    current=None,
    readout=None,
    on_pick=None,
    overlays=True,
    hidden=(),
    focus=0,
):
    """Draw series of (identifier, Curve, projected data) in selected-to-upstream order."""
    canvas.delete("all")
    w, h = canvas.winfo_width(), canvas.winfo_height()
    if w < 170 or h < 115:
        return
    legend_width = min(198, max(138, w * 0.205)) if w >= 535 and h >= 170 else 0
    left, right, top, bottom = 62, w - 18 - legend_width, 29, h - 42
    canvas.create_rectangle(left, top, right, bottom, fill="#f9fcfc", outline="#92a5a9")
    font = ("TkDefaultFont", 8)
    amps, times, visible = [], [], []
    legend, tests = [], []
    zones = assumed = False
    for idx, (label, curve, data) in enumerate(series):
        if idx in hidden:
            continue
        limits = [(v.low_a, v.high_a, v.max_s, v.name) for v in curve.limits]
        visible.append((idx, label, curve, limits))
        model = str(data.get("model") or data.get("order_code") or "Vern").split(" · ")[0]
        if model.casefold().startswith("compact "):
            model = model.split(maxsplit=1)[1]
        legend.append(("band", PENS[idx % len(PENS)][0], (), f"{label}  {model}"))
        if curve.reference_windows:
            zones = True
            assumed |= point_title(curve.mcb_tests, curve.system).startswith("Antatt")
            for lo, hi, start, end in curve.reference_windows:
                amps.extend((lo, hi))
                times.extend((start, end))
        if idx == focus:
            tests = curve.mcb_tests
            test_title = point_title(tests, curve.system)
            for test in tests:
                amps.append(test.current_a)
                times.extend(t for t in (test.lower_s, test.upper_s) if t)
        for band in (*curve.bands, *curve.transitions):
            for a, low, high in band.points:
                amps.append(a)
                times.extend((low, high))
        for threshold in curve.thresholds:
            amps.extend((threshold.lo_a, threshold.hi_a))
        for a, b, t, _ in limits:
            amps.extend((a, b))
            times.append(t)
    markers = []
    if overlays:
        markers = [
            (label, positive(context.get(key)), color, dash) for label, key, color, dash in MARKERS
        ]
        if context.get("ik_min_kind"):
            markers = [(f"{label} {context['ik_min_kind']}" if label == "Ik min" else label, a, color, dash)
                       for label, a, color, dash in markers]
        amps.extend(a for _, a, _, _ in markers if a)
    trace = motor.get("points", []) if motor and overlays else []
    for t, a in trace:
        amps.append(a)
        times.append(t)
    if current:
        amps.append(current)
    conductors = []
    if overlays:
        for limit in context.get("conductor_limits", ()):
            ks = positive(limit.get("ks_a_sqrt_s"))
            if (
                not ks
                or not str(limit.get("reference") or "").strip()
                or limit.get("role") not in CONDUCTORS
            ):
                continue
            conductors.append((limit, ks))
            if not amps:
                amps.extend((ks / sqrt(5), ks / sqrt(0.1)))
            times.extend((0.1, 5))
    for kind, name in VISUAL_LABELS.items():
        if any(t.kind == kind for _, _, curve, _ in visible for t in curve.transitions):
            legend.append((kind, "#526773", (), name))
    if zones:
        legend.append(("transition", "#677484", (), "IEC · referansesone"))
    if tests:
        legend.append(("test", "#303c46", (), test_title))
    for label, a, color, dash in markers:
        if a:
            quantity = no(a / 1000) + " kA" if label.startswith("Ik") and a >= 1000 else no(a) + " A"
            description = f"{label}  {quantity}" + (" · varig" if label == "Iz" else "")
            legend.append(("line", color, dash, description))
    if trace:
        legend.append(("test", "#953257", (), "Motorstart"))
    for limit, _ks in conductors:
        color, dash = CONDUCTORS[limit["role"]]
        legend.append(("line", color, dash, "k²S² " + limit["label"]))
    if any(curve.limits for _, _, curve, _ in visible):
        legend.append(("line", "#53636a", (2, 3), "Øvre tidsgrense"))
    if legend_width:
        draw_legend(canvas, right + 12, top, legend, legend_width - 11, bottom - top + 9)
    xb = scale_limits(amps, (0, 4))
    yb = scale_limits(times, (-3, 4))
    if times and any(curve.bands or curve.transitions or curve.mcb_tests for _, _, curve, _ in visible):
        yb = (min(-3, floor(log10(min(times)))), max(4, ceil(log10(max(times)))))
    xp = (right - left) / (xb[1] - xb[0])
    yp = (bottom - top) / (yb[1] - yb[0])

    def x(a):
        return left + (log10(a) - xb[0]) * xp

    def y(t):
        return bottom - (log10(t) - yb[0]) * yp

    for limits, fn, span, x_axis in ((xb, x, xp, True), (yb, y, yp, False)):
        last_axis_label = None
        for value, m in ticks(limits):
            pos = fn(value)
            if m != 1 and (span < 23 or span < 55 and m not in (2, 5)):
                continue
            pts = (pos, top, pos, bottom) if x_axis else (left, pos, right, pos)
            canvas.create_line(*pts, fill="#9bafb3" if m == 1 else "#dce5e5", tags="grid")
            if m == 1 or m in (2, 5) and span >= (155 if x_axis else 94):
                # Give decade ticks priority when available space is tight.
                if (
                    m != 1
                    and last_axis_label is not None
                    and abs(pos - last_axis_label) < (33 if x_axis else 13)
                ):
                    continue
                coord = (pos, bottom + 4) if x_axis else (left - 7, pos)
                canvas.create_text(
                    *coord,
                    text=axis_label(value),
                    anchor="n" if x_axis else "e",
                    font=font,
                    fill="#374b55",
                    tags="tick",
                )
                last_axis_label = pos
    for idx, label, curve, limits in reversed(visible):
        color, shade, dash = PENS[idx % len(PENS)]
        for lo, hi, start, end in curve.reference_windows:
            # Bounded open time slices, with no fabricated samples between tests.
            polygon = [(x(lo), y(start)), (x(hi), y(start)), (x(hi), y(end)), (x(lo), y(end))]
            tags = ("iec-reference", label)
            canvas.create_polygon(polygon, fill="", outline=color, dash=(3, 3), width=1, tags=tags)
            draw_hatching(canvas, polygon, shade, tags)
        for band in curve.bands:
            if not band.points:
                continue
            low = [(x(a), y(lo)) for a, lo, hi in band.points]
            high = [(x(a), y(hi)) for a, lo, hi in band.points]
            if len(low) > 1:
                canvas.create_polygon(
                    low + high[::-1], fill=shade, outline="", tags=("band-fill", label)
                )
        for transition in curve.transitions:
            low = [(x(a), y(lo)) for a, lo, _ in transition.points]
            high = [(x(a), y(hi)) for a, _, hi in transition.points]
            polygon = low + high[::-1]
            if len(polygon) >= 4:
                visual = transition.kind == "graphic"
                tags = ("transition", transition.kind, label) if visual else ("transition", label)
                canvas.create_polygon(
                    polygon,
                    fill=shade,
                    stipple="gray50" if visual else "gray25",
                    outline=color,
                    dash=(6, 3) if visual else (2, 3),
                    width=2 if visual else 1,
                    tags=tags,
                )
                if not visual:
                    draw_hatching(canvas, polygon, color, tags)
        # A threshold without a time bound belongs to the current axis. Suppress
        # the auxiliary rails if its supported transition is already visible.
        for thr in curve.thresholds:
            if any(
                t.points[0][0] <= thr.lo_a * 1.0000001 and t.points[-1][0] >= thr.hi_a * 0.9999999
                for t in curve.transitions
            ):
                continue
            a, b = x(thr.lo_a), x(thr.hi_a)
            yy = bottom + 1 + (idx % 3) * 2
            canvas.create_line(a, yy, b, yy, fill=color, width=2, tags=("threshold", label))
            for px in (a, b):
                canvas.create_line(px, yy - 3, px, yy + 2, fill=color, tags=("threshold", label))
        for a, b, t, _ in limits:
            canvas.create_line(
                x(a), y(t), x(b), y(t), fill=color, dash=(2, 3), width=2, tags=("limit", label)
            )
            for px in (x(a), x(b)):
                canvas.create_rectangle(
                    px - 2,
                    y(t) - 2,
                    px + 2,
                    y(t) + 2,
                    fill="#ffffff",
                    outline=color,
                    tags=("limit", label),
                )
    if overlays:
        last_labels = []
        for label, a, color, dash in markers:
            if not a:
                continue
            px = x(a)
            # Iz is a continuous rating, not a time-dependent limit through a fault.
            if label == "Iz":
                canvas.create_polygon(px - 4, top, px + 4, top, px, top + 8,
                                      fill=color, tags=("criterion", "continuous-rating"))
            else:
                canvas.create_line(px, top, px, bottom, fill=color, dash=dash, width=1.5, tags="criterion")
            level = next(
                (
                    level
                    for level in range(4)
                    if all(abs(px - prev) > 48 or slot != level for prev, slot in last_labels)
                ),
                0,
            )
            last_labels.append((px, level))
            canvas.create_text(
                min(px + 3, right - 42),
                top + 3 + 14 * level,
                text="Iz (varig)" if label == "Iz" else label,
                anchor="nw",
                font=font,
                fill=color,
                tags="criterion",
            )
        for limit, ks in conductors:
            color, dash = CONDUCTORS[limit["role"]]
            a_min = max(10.0 ** xb[0], ks / sqrt(5))
            a_max = min(10.0 ** xb[1], ks / sqrt(0.1))
            if a_min >= a_max:
                continue
            canvas.create_line(
                x(a_min),
                y((ks / a_min) ** 2),
                x(a_max),
                y((ks / a_max) ** 2),
                fill=color,
                width=2,
                dash=dash,
                tags=("conductor-limit", limit["role"]),
            )
        if trace:
            coords = [(x(a), y(t)) for t, a in trace]
            if len(coords) > 1:
                canvas.create_line(coords, fill="#953257", width=2, tags="motor-start")
            for px, py in coords:
                canvas.create_polygon(
                    px, py - 4, px + 4, py, px, py + 4, px - 4, py, fill="#953257", tags="motor-start"
                )
    # All boundary strokes are drawn above the fills, so a dense band cannot mask another device.
    placed = []
    for idx, label, curve, limits in visible:
        color, _, dash = PENS[idx % len(PENS)]
        for band in curve.bands:
            if not band.points:
                continue
            low = [(x(a), y(lo)) for a, lo, hi in band.points]
            high = [(x(a), y(hi)) for a, lo, hi in band.points]
            if len(low) == 1:
                canvas.create_line(*low[0], *high[0], fill=color, width=2, tags=("curve", label))
                canvas.create_oval(
                    low[0][0] - 2,
                    low[0][1] - 2,
                    low[0][0] + 2,
                    low[0][1] + 2,
                    fill=color,
                    outline=color,
                    tags=("curve", label),
                )
            else:
                for edge in (low, high):
                    canvas.create_line(edge, fill=color, width=2, dash=dash, tags=("curve", label))
            px, py = high[len(high) // 2]
            dx, dy = min(px + 5, right - 18), max(top + 12, py - 8)
            if all(abs(dx - oldx) > 20 or abs(dy - oldy) > 15 for oldx, oldy in placed):
                placed.append((dx, dy))
                canvas.create_text(
                    dx,
                    dy,
                    text=label
                    + (" · " + band.name[0] if band.name.startswith(("L ·", "S ·", "I ·")) else ""),
                    anchor="w",
                    font=("TkDefaultFont", 8, "bold"),
                    fill=color,
                    tags="curve-letter",
                )
    # These are one- or two-sided type tests, not samples of product trip time.
    test_labels = []
    for test in tests:
        px = x(test.current_a)
        ys = [y(t) for t in (test.lower_s, test.upper_s) if t]
        if not ys:
            continue
        ink = "#303c46"
        if len(ys) == 2:
            canvas.create_line(px, ys[0], px, ys[1], fill=ink, dash=(3, 2), tags="mcb-test")
        else:
            end = max(top, ys[0] - 13) if test.lower_s else min(bottom, ys[0] + 13)
            canvas.create_line(px, ys[0], px, end, arrow="last", fill=ink, tags="mcb-test")
        for py in dict.fromkeys(ys):
            if test.above_threshold:
                canvas.create_line(px + 4, py, min(px + 22, right), py, arrow="last",
                                   fill=ink, tags="above-threshold")
            canvas.create_polygon(
                px,
                py - 4,
                px + 4,
                py,
                px,
                py + 4,
                px - 4,
                py,
                fill="white",
                outline=ink,
                width=1.4,
                tags="mcb-test",
            )
        py = min(ys)
        dx = max(left + 7, min(right - 7 * len(test.label) - 6, px + 5))
        dy = max(top + 8, min(bottom - 6, py - 8))
        while any(abs(dx - ox) < 22 and abs(dy - oy) < 12 for ox, oy in test_labels):
            dy += 13
        test_labels.append((dx, dy))
        canvas.create_text(
            dx,
            dy,
            text=("> " if test.above_threshold and not test.label.startswith(">") else "") + test.label,
            anchor="w",
            font=("TkDefaultFont", 8, "bold"),
            fill=ink,
            tags="mcb-test",
        )
    if zones:
        hint = "IEC · kun referanse"
        if assumed:
            hint = "Antatt IEC · kun referanse"
        canvas.create_text(right, top - 13, text=hint, anchor="e", font=font,
                           fill="#7d4619", tags="iec-notice")
    if current and positive(current):
        px = x(current)
        canvas.create_line(px, top, px, bottom, fill="#172c3b", width=1, dash=(1, 3), tags="probe")
        canvas.create_polygon(px - 4, top, px + 4, top, px, top + 6, fill="#172c3b", tags="probe")
    canvas.create_text(
        left, top - 13, text="Tid [s]", anchor="w", font=("TkDefaultFont", 9, "bold"), fill="#223944"
    )
    axis = (
        "Likestrøm [A]"
        if context.get("system") == "DC"
        else "Strøm [A RMS]"
        if context.get("system") in ("AC1", "AC3")
        else "Strøm [A]"
    )
    canvas.create_text(
        (left + right) / 2, h - 9, text=axis, font=("TkDefaultFont", 9, "bold"), fill="#223944"
    )
    if not any(
        curve.bands or curve.transitions or curve.limits or curve.mcb_tests for _, _, curve, _ in visible
    ):
        canvas.create_text(
            (left + right) / 2,
            (top + bottom) / 2,
            text="Ingen tidsbånd med dokumentert gyldighet",
            fill="#495f6a",
            font=("TkDefaultFont", 10),
            tags="missing",
        )

    def cursor(event, select=False):
        canvas.delete("crosshair")
        if not left <= event.x <= right or not top <= event.y <= bottom:
            if readout:
                readout.set("")
            return
        a, t = 10 ** (xb[0] + (event.x - left) / xp), 10 ** (yb[0] + (bottom - event.y) / yp)
        if select:
            if on_pick:
                on_pick(a)
            return
        canvas.create_line(left, event.y, right, event.y, fill="#97a8b0", dash=(2, 4), tags="crosshair")
        canvas.create_line(event.x, top, event.x, bottom, fill="#97a8b0", dash=(2, 4), tags="crosshair")
        if readout:
            readout.set(f"{no(a)} A   ·   {no(t)} s")

    def leave(_event):
        canvas.delete("crosshair")
        if readout:
            readout.set("")

    # Replace Python callbacks when rescaling; repeated Tcl registrations otherwise leak on resize.
    previous = getattr(canvas, "_coord_bindings", {})
    for seq, cb in previous.items():
        canvas.unbind(seq, cb)
    canvas._coord_bindings = {
        seq: canvas.bind(seq, fn)
        for seq, fn in (
            ("<Motion>", cursor),
            ("<Leave>", leave),
            ("<Button-1>", lambda e: cursor(e, True)),
        )
    }
