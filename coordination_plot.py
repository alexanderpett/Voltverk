"""Native log/log plot for a series of protected devices on the same current basis."""

from math import log10

from time_current import no, positive, scale_limits, tick_label, ticks

# Outline, light band fill and dash distinguish devices on a light background and in grayscale.
PENS = (
    ("#005a95", "#dcebf6", ()),
    ("#b64c00", "#f9e8d7", (8, 3)),
    ("#007862", "#daede7", (6, 2, 2, 2)),
    ("#754394", "#eae2f1", (3, 2)),
    ("#875018", "#f3e8da", (9, 3, 2, 3)),
    ("#914965", "#f4e0e8", (4, 2, 1, 2)),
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
):
    """Draw series of (identifier, Curve, projected data) in selected-to-upstream order."""
    canvas.delete("all")
    w, h = canvas.winfo_width(), canvas.winfo_height()
    if w < 170 or h < 115:
        return
    left, right, top, bottom = 64, w - 22, 31, h - 42
    canvas.create_rectangle(left, top, right, bottom, fill="#ffffff", outline="#a5b4ba")
    font = ("TkDefaultFont", 8)
    amps, times, visible = [], [], []
    for idx, (label, curve, data) in enumerate(series):
        if idx in hidden:
            continue
        limits = [(v.low_a, v.high_a, v.max_s, v.name) for v in curve.limits]
        visible.append((idx, label, curve, limits))
        for band in curve.bands:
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
            (label, positive(context.get(key)), color, dash)
            for label, key, color, dash in (
                ("IB", "load_a", "#336950", (6, 3)),
                ("Iz", "iz_a", "#865a26", (4, 2, 1, 2)),
                ("Ik min", "ik_min_a", "#51477e", (3, 3)),
                ("Ik maks", "ik_max_a", "#813d48", (8, 3)),
            )
        ]
        amps.extend(a for _, a, _, _ in markers if a)
    trace = motor.get("points", []) if motor and overlays else []
    for t, a in trace:
        amps.append(a)
        times.append(t)
    if current:
        amps.append(current)
    xb = scale_limits(amps, (0, 4))
    yb = scale_limits(times, (-2, 3))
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
            if m != 1 and span < 28:
                continue
            pts = (pos, top, pos, bottom) if x_axis else (left, pos, right, pos)
            canvas.create_line(*pts, fill="#abb8bf" if m == 1 else "#e0e6e8", tags="grid")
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
                    text=tick_label(value),
                    anchor="n" if x_axis else "e",
                    font=font,
                    fill="#374b55",
                    tags="tick",
                )
                last_axis_label = pos
    for idx, label, curve, limits in reversed(visible):
        color, shade, dash = PENS[idx % len(PENS)]
        for band in curve.bands:
            if not band.points:
                continue
            low = [(x(a), y(lo)) for a, lo, hi in band.points]
            high = [(x(a), y(hi)) for a, lo, hi in band.points]
            if len(low) > 1:
                canvas.create_polygon(
                    low + high[::-1], fill=shade, stipple="gray50", outline="", tags=("band-fill", label)
                )
        for i, thr in enumerate(curve.thresholds):
            # A pickup tolerance is drawn as a rail, never extrapolated as a trip-time curve.
            a, b = x(thr.lo_a), x(thr.hi_a)
            yy = bottom - 6 - (idx % 5) * 5
            canvas.create_line(a, yy, b, yy, fill=color, width=3, tags=("threshold", label))
            for px in (a, b):
                canvas.create_line(px, yy - 3, px, yy + 3, fill=color, tags=("threshold", label))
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
            canvas.create_line(px, top, px, bottom, fill=color, dash=dash, tags="criterion")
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
                text=label,
                anchor="nw",
                font=font,
                fill=color,
                tags="criterion",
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
                    text=device_letter(idx),
                    anchor="w",
                    font=("TkDefaultFont", 8, "bold"),
                    fill=color,
                    tags="curve-letter",
                )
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
    if not any(curve.bands for _, _, curve, _ in visible):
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
