"""Offline vector and calculation report export, retaining the complete input snapshot."""

from collections import defaultdict
from datetime import datetime
from html import escape
import json
from math import hypot
from pathlib import Path

from equipment_types import component_caption, NAMES, ups_input_offsets
from diagram_symbols import (
    Label, Symbol, SYMBOL_KINDS, SWITCH_KINDS, equipment_symbol, rotate_point, rotate_symbol, symbol_svg,
)
from engineering import state_of

STATUS = {
    "pass": "Innenfor",
    "fail": "Avvik",
    "pending": "Mangler grunnlag",
    "skipped": "Utelatt",
    "calculated": "Beregnet",
}

RULE_COLUMNS = ("Standardgrunnlag", "Grunnlag valgt på", "Kravreferanse",
                "Krav fastsatt på", "Konflikt i standardgrunnlag", "Konflikt i krav", "Regelens virkeområde")
COVERAGE_NOTE = ("Standardgrunnlaget angir hvilke standarder som er valgt for anleggsdelen. "
                 "Hvert kontrollresultat gjelder det viste kravet og de oppgitte driftsforholdene. "
                 "Øvrige normkrav må vurderes særskilt.")


def standard_name(data):
    if data.get("standard_profile") == "none":
        return "Uten standardgrunnlag"
    if data.get("standard_profile") == "conflict":
        return "Uavklart standardgrunnlag"
    return data.get("standard") or "Ikke angitt"


def rule_values(row):
    """Keep the selected standards, the actual criterion and their origins distinct."""
    return (standard_name(row), row.get("standard_source") or "",
            row.get("criterion_reference") or "", row.get("criterion_source") or "",
            row.get("standard_conflict") or "", row.get("criterion_conflict") or "",
            row.get("criterion_scope") or "")


def rule_lines(row):
    standard, origin, criterion, criterion_origin, conflict, rule_conflict, scope = rule_values(row)
    lines = [f"Standardgrunnlag · {standard}" + (f" ({origin})" if origin else "")]
    if criterion:
        lines.append(f"Krav · {criterion}" + (f" ({criterion_origin})" if criterion_origin else ""))
    elif row.get("status") in ("pass", "fail"):
        lines.append("Kravreferanse ikke angitt")
    if conflict:
        lines.append(f"Konflikt · {conflict}")
    if rule_conflict:
        lines.append(f"Kravkonflikt · {rule_conflict}")
    if scope:
        lines.append(str(scope))
    return lines


def esc(value):
    return escape(str(value), quote=True)


def conductor_path(source_xy, target_xy, source_kind, target_kind, lane=0, ups_offset=None):
    """World coordinates of the actual conductor between two symbol centres."""
    sx, sy = source_xy
    tx, ty = target_xy
    x1, y1 = (sx + 24, sy) if source_kind == "bus_tie" else (sx, sy + 24)
    if target_kind == "bus_tie":
        x2, y2 = tx - 24, ty
    elif target_kind == "source":
        x2, y2 = tx, ty + 24
    else:
        x2, y2 = tx + (ups_offset or 0), ty - 24
    if ups_offset is not None and y2 > y1 + 35:
        turn = (y1 + y2) / 2 + ups_offset
        turns = [(x1, turn), (x2, turn)]
    elif target_kind == "source":
        stub = 24 + 18 * lane
        if abs(x1 - x2) < 45 and abs(y1 - y2) > 20:
            rail = min(x1, x2) - 58 - 20 * lane
            turns = [(x1, y1 + stub), (rail, y1 + stub), (rail, y2 + stub), (x2, y2 + stub)]
        else:
            turn = max(y1, y2) + stub
            turns = [(x1, turn), (x2, turn)]
    elif lane:
        rail = min(x1, x2) - 45 - 24 * lane
        turns = [(x1, y1 + 12), (rail, y1 + 12), (rail, y2 - 12), (x2, y2 - 12)]
    elif target_kind == "bus_tie":
        turns = [(x1, y2)]
    elif source_kind == "bus_tie":
        if target_kind == "board":
            y2 = target_xy[1] + 24
        turns = [(x2, y1)]
    elif y2 >= y1:
        turn = (y1 + y2) / 2
        turns = [(x1, turn), (x2, turn)]
    else:
        rail = min(x1, x2) - 58 if abs(x2 - x1) < 115 else (x1 + x2) / 2
        turns = [(x1, y1 + 12), (rail, y1 + 12), (rail, y2 - 12), (x2, y2 - 12)]
    return [(x1, y1), *turns, (x2, y2)]


def implicit_joint(node):
    """Automatically added branch dots need a caption only after renaming."""
    return node.get("terminal_group") and node.get("name") == "Felles tilkobling" and not node["data"].get("tag")


def terminal_position(node, side, ups_offset=0):
    """World position of a logical terminal. A rotation never swaps the circuit ends."""
    if node.get("terminal_group"):
        # A branch point has one physical contact, independent of power flow.
        return node["x"], node["y"]
    input_side = side == "in" and node["kind"] != "source"
    length = -24 if input_side else 24
    dx, dy = 0, length
    if node["kind"] == "bus_tie":
        dx, dy = length, 0
    elif input_side:
        dx = ups_offset or 0
    x, y = rotate_point(dx, dy, node.get("rotation", 0))
    return node["x"] + x, node["y"] + y


def _orthogonal(start, end, source, target, lane):
    """Leave each rotated contact along its own axis before turning."""
    def stub(port, node):
        dx, dy = port[0] - node["x"], port[1] - node["y"]
        horizontal = abs(dx) > abs(dy)
        offset = 12 + 18 * lane
        if horizontal:
            return (port[0] + (offset if dx > 0 else -offset), port[1]), horizontal
        return (port[0], port[1] + (offset if dy > 0 else -offset)), horizontal

    a, horizontal = stub(start, source)
    b, finish_horizontal = stub(end, target)
    if lane and (source.get("terminal_group") or target.get("terminal_group")):
        if abs(start[0] - end[0]) > abs(start[1] - end[1]):
            rail = min(start[1], end[1]) - 24 * lane
            return [start, (start[0], rail), (end[0], rail), end]
        rail = min(start[0], end[0]) - 24 * lane
        return [start, (rail, start[1]), (rail, end[1]), end]
    if start == (source["x"], source["y"]):
        bend = (start[0], end[1]) if finish_horizontal else (end[0], start[1])
        return [start, end] if bend in (start, end) else [start, bend, end]
    if end == (target["x"], target["y"]):
        bend = (end[0], start[1]) if horizontal else (start[0], end[1])
        return [start, end] if bend in (start, end) else [start, bend, end]
    if horizontal != finish_horizontal:
        bend = (a[0], b[1]) if horizontal else (b[0], a[1])
        return [start, a, bend, b, end]
    # Sideways ports use the same routing rule with the axes exchanged.
    axis = 0 if horizontal else 1
    across = 1 - axis
    if (a[axis] - start[axis]) * (end[axis] - start[axis]) > 0 and (
            b[axis] - end[axis]) * (start[axis] - end[axis]) > 0 and not lane:
        mid = (start[axis] + end[axis]) / 2
        a = (mid, a[1]) if horizontal else (a[0], mid)
        b = (mid, b[1]) if horizontal else (b[0], mid)
        return [start, a, b, end]
    rail = (a[across] + b[across]) / 2
    if abs(a[across] - b[across]) < 100 or lane:
        rail = min(a[across], b[across]) - 54 - 18 * lane
    bends = [(a[0], rail), (b[0], rail)] if horizontal else [(rail, a[1]), (rail, b[1])]
    return [start, a, *bends, b, end]


def edge_path(edge, source, target, lane=0, ups_offset=None):
    """The shared canvas, SVG and PDF path, including explicit user bends."""
    source_port = edge.get("source_port", "out")
    target_port = edge.get("target_port", "in")
    start = terminal_position(source, source_port)
    end = terminal_position(target, target_port, ups_offset)
    if edge.get("waypoints"):
        return [start, *(tuple(point) for point in edge.get("waypoints", ())), end]
    if edge.get("routing") == "direct":
        if lane:
            dx, dy = end[0] - start[0], end[1] - start[1]
            separation = 24 * lane / (hypot(dx, dy) or 1)
            mid = (start[0] + dx / 2 - dy * separation, start[1] + dy / 2 + dx * separation)
            return [start, mid, end]
        return [start, end]
    if (source.get("rotation") or target.get("rotation") or source_port != "out" or target_port != "in"
            or source.get("terminal_group") or target.get("terminal_group")):
        return _orthogonal(start, end, source, target, lane)
    return conductor_path((source["x"], source["y"]), (target["x"], target["y"]),
                          source["kind"], target["kind"], lane, ups_offset)


def drawing_routes(project):
    nodes = {n["id"]: n for n in project["nodes"]}
    offsets = ups_input_offsets(project["nodes"], project["edges"])
    terminals = defaultdict(list)
    parallel = defaultdict(int)
    paths = {}
    for edge in project["edges"]:
        source, target = nodes[edge["source"]], nodes[edge["target"]]
        pair = tuple(sorted((source["id"], target["id"])))
        offset = offsets.get(edge["id"])
        if offset is not None:
            terminals[target["id"]].append(offset)
        paths[edge["id"]] = edge_path(edge, source, target, parallel[pair], offset)
        parallel[pair] += 1
    return paths, terminals


def symbol_leads(node, inputs):
    """Pin-to-body segments in symbol-local coordinates, with an independent UPS pin per feed."""
    if node["kind"] in SYMBOL_KINDS or node.get("terminal_group"):
        return []
    pins = inputs.get(node["id"]) or (0,)
    boundary = 0 if node["kind"] == "board" else 12
    lines = [] if node["kind"] == "source" else [(dx, -24, dx, -boundary) for dx in pins]
    if node["kind"] != "motor":
        lines.append((0, boundary, 0, 24))
    return lines


def export_symbol(node, inputs, *, state=None, onward=False):
    """Use the same rotated strokes and independent terminals in SVG and PDF."""
    kind = node["kind"]
    angle = node.get("rotation", 0)
    if kind in SYMBOL_KINDS:
        return equipment_symbol(kind, node["data"], state=state, onward=onward,
                                horizontal=kind == "bus_tie", rotation=angle)
    strokes = [((x1, y1), (x2, y2)) for x1, y1, x2, y2 in symbol_leads(node, inputs)]
    circles, labels = (), ()
    if kind == "board":
        strokes.append(((-37, 0), (37, 0)))
    elif kind == "junction":
        if not node.get("terminal_group"):
            strokes.append(((0, -12), (0, 12)))
        circles = ((0, 0, 4.5, True),)
    elif kind == "transformer":
        circles = ((0, -6, 8.6, False), (0, 6, 8.6, False))
    else:
        w, h = (11, 12) if kind in ("load", "junction_box") else (13, 13)
        strokes.append(((-w, -h), (w, -h), (w, h), (-w, h), (-w, -h)))
        if kind == "load":
            strokes.append(((-10, 11), (10, -11)))
        elif kind == "junction_box":
            strokes.extend([((0, -12), (0, 12)), ((0, 0), (11, 0))])
            circles = ((0, 0, 2.4, True),)
        elif kind == "ups":
            labels = (Label(0, 8, "UPS"),)
        elif kind in ("vfd", "inverter"):
            strokes.append(((-12, 12), (12, -12)))
            marks = ("~", "ƒ") if kind == "vfd" else ("=", "~")
            labels = (Label(-6, 9, marks[0], -6), Label(6, 9, marks[1], 6))
    return rotate_symbol(Symbol(kind, tuple(strokes), circles, labels), angle)


def schematic(project):
    nodes = {n["id"]: n for n in project["nodes"]}
    routes, inputs = drawing_routes(project)
    outgoing = {edge["source"] for edge in project["edges"]}
    paths, symbols = [], []
    for e in project["edges"]:
        route = " ".join(f"{'M' if i == 0 else 'L'}{x:g},{y:g}" for i, (x, y) in enumerate(routes[e["id"]]))
        paths.append(
            f'<path d="{route}" fill="none" stroke="#405b68" stroke-width="1.7"><title>{esc(e.get("name") or e["id"])}</title></path>'
        )
    for n in nodes.values():
        k = n["kind"]
        value_key, unit = {
            "source": ("voltage", "V"),
            "load": ("kw", "kW"),
            "motor": ("kw", "kW"),
            "lamp": ("kw", "kW"),
            "board": ("capacity", "A"),
            "breaker": ("rating", "A"),
            "junction": ("", ""),
        }.get(k, ("rating", "A"))
        label = component_caption(k, n["data"])
        value = n["data"].get(value_key)
        if value is not None:
            label += f" · {value} {unit}"
        sx = 47 if k == "board" else 30
        name = esc(" · ".join(dict.fromkeys(str(v) for v in (n["data"].get("tag"), n["name"] or n["id"]) if v)))
        state = state_of(project, n) if k in SWITCH_KINDS else None
        if k in SWITCH_KINDS:
            label += " · " + {"closed": "Lukket", "open": "Åpen"}.get(state, "Uavklart")
        sym = symbol_svg(export_symbol(n, inputs, state=state, onward=n["id"] in outgoing))
        caption = "" if implicit_joint(n) else (
            f'<text x="{sx}" y="-4" font-size="13" font-weight="600">{name}</text>'
            f'<text x="{sx}" y="13" font-size="11" fill="#4c626d">{esc(label)}</text>'
        )
        symbols.append(
            f'<g transform="translate({n["x"]} {n["y"]})"><g fill="white" stroke="#243e49" stroke-width="1.8">{sym}</g>'
            f'{caption}</g>'
        )
    xmin = min((n["x"] for n in nodes.values()), default=0) - 76
    xmax = max((n["x"] + max(190, 55 + 8 * len(n["name"])) for n in nodes.values()), default=400) + 20
    ymin = min((n["y"] for n in nodes.values()), default=0) - 54
    ymax = max((n["y"] for n in nodes.values()), default=200) + 54
    for route in routes.values():
        for x, y in route:
            xmin, xmax = min(xmin, x - 5), max(xmax, x + 5)
            ymin, ymax = min(ymin, y - 5), max(ymax, y + 5)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Enlinjeskjema" '
        f'viewBox="{xmin} {ymin} {xmax - xmin} {ymax - ymin}" font-family="Segoe UI, Arial, sans-serif" fill="#243e49">'
        + "".join(paths + symbols)
        + "</svg>"
    )


def write_report(path, project, rows):
    from report_basis import assess
    from standard_basis import project_basis

    nodes = {n["id"]: n["name"] or n["id"] for n in project["nodes"]}
    edges = {
        e["id"]: e.get("name") or nodes[e["source"]] + " → " + nodes[e["target"]]
        for e in project["edges"]
    }
    assessment = assess(project, rows)
    body = []
    for r in assessment.exports():
        name = (edges if r["scope"] == "edge" else nodes).get(r["id"], r["id"])
        basis = "<br>".join(esc(line) for line in rule_lines(r))
        body.append(
            f'<tr><td>{esc(name)}</td><td>{esc(r["title"])}<br>{basis}</td><td class="{esc(r["status"])}">'
            f"{esc(STATUS[r['status']])}</td><td>{esc(r['detail'])}</td></tr>"
        )
    title = esc(project["name"])
    flag = esc(assessment.label)
    created = datetime.now().astimezone().strftime("%d.%m.%Y %H:%M %z")
    style = """*{box-sizing:border-box}body{max-width:1120px;margin:2em auto;padding:0 2em;color:#192f3b;font:16px/1.5 'Segoe UI',Arial,sans-serif}h1{font-size:2.3rem}h2{margin-top:2rem}header{border-bottom:2px solid #d38a42}svg{width:100%;height:410px;border:1px solid #c6d1d6;background:white}table{border-collapse:collapse;width:100%}td,th{padding:.55em;text-align:left;border-bottom:1px solid #c6d1d6;vertical-align:top}th{background:#eef3f4}.fail{color:#a42a1c}.pending{color:#7b5418}.pass{color:#276858}pre{font-size:12px;background:#f3f6f7;white-space:pre-wrap;overflow-wrap:anywhere}button{float:right;padding:.7em 1em}tr{break-inside:avoid}@media print{button{display:none}body{margin:0;padding:0;font-size:10pt}svg{height:300px}thead{display:table-header-group}}"""
    raw = esc(json.dumps(project, ensure_ascii=False, indent=2))
    Path(path).write_text(
        f"""<!doctype html><html lang="nb"><meta charset="utf-8"><title>{flag} · {title} · Beregningsrapport</title>
<style>{style}</style><header><button onclick="window.print()">Skriv ut / PDF</button><p>Voltverk · Beregningsrapport</p><h1>{title}</h1><p>{created}</p></header>
<section style="border-left:5px solid {assessment.color};padding-left:1em"><h2 style="color:{assessment.color}">{flag}</h2>
<strong>{esc(assessment.summary)}</strong><p>{esc(assessment.notice)}</p></section>
<h2>Enlinjeskjema</h2>{schematic(project)}
<h2>Kontrollresultater</h2><p>Prosjektets standardgrunnlag · {esc(standard_name(project_basis(project)))}</p><p>{esc(COVERAGE_NOTE)}</p><table><thead><tr><th colspan="4" style="color:{assessment.color}">{flag}</th></tr><tr><th>Objekt</th><th>Kontroll og kravgrunnlag</th><th>Status</th><th>Grunnlag og resultat</th></tr></thead>
<tbody>{"".join(body)}</tbody></table><h2>Forutsetninger</h2>
<p>Stasjonær radiell drift ved nominell spenning. Trefaselast antas balansert. Eksisterende tavlestrøm må være oppgitt uten de tegnede lastene. En intern forbindelse har null impedans. Strømføringsevnen gjelder oppgitt kabel og installasjonsforhold. Tidskontrollen trenger dokumentert total brytetid eller et gyldig DC-utløsepunkt. Resultatene gjelder kriteriene i tabellen. Helhetlig normverifikasjon, selektivitet, jordfeil og dynamisk kildeanalyse krever ytterligere underlag.</p>
<details><summary>Prosjektdata ved beregningstidspunktet</summary><pre>{raw}</pre></details></html>""",
        encoding="utf-8",
    )
