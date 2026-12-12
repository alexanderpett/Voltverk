"""Offline vector and calculation report export, retaining the complete input snapshot."""

from collections import defaultdict
from datetime import datetime
from html import escape
import json
from pathlib import Path

from equipment_types import NAMES, source_caption, ups_input_offsets
from diagram_symbols import SYMBOL_KINDS, SWITCH_KINDS, equipment_symbol, symbol_svg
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
    elif y2 >= y1 + 12:
        turn = (y1 + y2) / 2
        turns = [(x1, turn), (x2, turn)]
    else:
        rail = min(x1, x2) - 58 if abs(x2 - x1) < 115 else (x1 + x2) / 2
        turns = [(x1, y1 + 12), (rail, y1 + 12), (rail, y2 - 12), (x2, y2 - 12)]
    return [(x1, y1), *turns, (x2, y2)]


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
        paths[edge["id"]] = conductor_path(
            (source["x"], source["y"]), (target["x"], target["y"]),
            source["kind"], target["kind"], parallel[pair], offset,
        )
        parallel[pair] += 1
    return paths, terminals


def symbol_leads(node, inputs):
    """Pin-to-body segments in symbol-local coordinates, with an independent UPS pin per feed."""
    if node["kind"] in SYMBOL_KINDS:
        return []
    pins = inputs.get(node["id"]) or (0,)
    boundary = 0 if node["kind"] == "board" else 12
    lines = [] if node["kind"] == "source" else [(dx, -24, dx, -boundary) for dx in pins]
    if node["kind"] != "motor":
        lines.append((0, boundary, 0, 24))
    return lines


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
    artwork = {
        "load": '<rect x="-11" y="-12" width="22" height="24"/><path d="M-11,12L11,-12"/>',
        "board": '<path d="M-36,0h72" stroke-width="4"/><path d="M0,-12v24"/>',
        "junction": '<path d="M0,-12v24"/><circle r="4" fill="#243e49"/>',
    }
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
        label = source_caption(n["data"]) if k == "source" else NAMES[k]
        value = n["data"].get(value_key)
        if value is not None:
            label += f" · {value} {unit}"
        lead = "".join(f'<path d="M{x1:g},{y1:g} L{x2:g},{y2:g}"/>'
                       for x1, y1, x2, y2 in symbol_leads(n, inputs))
        sx = 47 if k == "board" else 23
        name = esc(" · ".join(dict.fromkeys(str(v) for v in (n["data"].get("tag"),n["name"] or n["id"]) if v)))
        if k in SYMBOL_KINDS:
            state = state_of(project, n) if k in SWITCH_KINDS else None
            if k in SWITCH_KINDS:
                label += " · " + {"closed": "Lukket", "open": "Åpen"}.get(state, "Uavklart")
            symbol = equipment_symbol(k, n["data"], state=state, onward=n["id"] in outgoing, horizontal=k == "bus_tie")
            sym = symbol_svg(symbol)
        else:
            caption = {"transformer": "Tr", "vfd": "VFD", "junction_box": "JB",
                       "ups": "UPS", "inverter": "DC/AC"}.get(k, "")
            generic = ('<rect x="-16" y="-12" width="32" height="24"/>'
                       '<text x="0" y="4" text-anchor="middle" stroke="none" fill="#243e49" '
                       f'font-size="10">{caption}</text>')
            sym = artwork.get(k, generic)
        symbols.append(
            f'<g transform="translate({n["x"]} {n["y"]})"><g fill="white" stroke="#243e49" stroke-width="1.8">{lead}{sym}</g>'
            f'<text x="{sx}" y="-4" font-size="13" font-weight="600">{name}</text>'
            f'<text x="{sx}" y="13" font-size="11" fill="#4c626d">{esc(label)}</text></g>'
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
    from standard_basis import project_basis

    nodes = {n["id"]: n["name"] or n["id"] for n in project["nodes"]}
    edges = {
        e["id"]: e.get("name") or nodes[e["source"]] + " → " + nodes[e["target"]]
        for e in project["edges"]
    }
    body = []
    for r in rows:
        name = (edges if r["scope"] == "edge" else nodes).get(r["id"], r["id"])
        basis = "<br>".join(esc(line) for line in rule_lines(r))
        body.append(
            f'<tr><td>{esc(name)}</td><td>{esc(r["title"])}<br>{basis}</td><td class="{esc(r["status"])}">'
            f"{esc(STATUS[r['status']])}</td><td>{esc(r['detail'])}</td></tr>"
        )
    title = esc(project["name"])
    created = datetime.now().astimezone().strftime("%d.%m.%Y %H:%M %z")
    style = """*{box-sizing:border-box}body{max-width:1120px;margin:2em auto;padding:0 2em;color:#192f3b;font:16px/1.5 'Segoe UI',Arial,sans-serif}h1{font-size:2.3rem}h2{margin-top:2rem}header{border-bottom:2px solid #d38a42}svg{width:100%;height:410px;border:1px solid #c6d1d6;background:white}table{border-collapse:collapse;width:100%}td,th{padding:.55em;text-align:left;border-bottom:1px solid #c6d1d6;vertical-align:top}th{background:#eef3f4}.fail{color:#a42a1c}.pending{color:#7b5418}.pass{color:#276858}pre{font-size:12px;background:#f3f6f7;white-space:pre-wrap;overflow-wrap:anywhere}button{float:right;padding:.7em 1em}tr{break-inside:avoid}@media print{button{display:none}body{margin:0;padding:0;font-size:10pt}svg{height:300px}thead{display:table-header-group}}"""
    raw = esc(json.dumps(project, ensure_ascii=False, indent=2))
    Path(path).write_text(
        f"""<!doctype html><html lang="nb"><meta charset="utf-8"><title>{title} · Beregningsrapport</title>
<style>{style}</style><header><button onclick="window.print()">Skriv ut / PDF</button><p>Voltverk · Beregningsrapport</p><h1>{title}</h1><p>{created}</p></header>
<h2>Enlinjeskjema</h2>{schematic(project)}
<h2>Kontrollresultater</h2><p>Prosjektets standardgrunnlag · {esc(standard_name(project_basis(project)))}</p><p>{esc(COVERAGE_NOTE)}</p><table><thead><tr><th>Objekt</th><th>Kontroll og kravgrunnlag</th><th>Status</th><th>Grunnlag og resultat</th></tr></thead>
<tbody>{"".join(body)}</tbody></table><h2>Forutsetninger</h2>
<p>Stasjonær radiell drift ved nominell spenning. Trefaselast antas balansert. Eksisterende tavlestrøm må være oppgitt uten de tegnede lastene. En intern forbindelse har null impedans. Strømføringsevnen gjelder oppgitt kabel og installasjonsforhold. Tidskontrollen trenger dokumentert total brytetid eller et gyldig DC-utløsepunkt. Resultatene gjelder kriteriene i tabellen. Helhetlig normverifikasjon, selektivitet, jordfeil og dynamisk kildeanalyse krever ytterligere underlag.</p>
<details><summary>Prosjektdata ved beregningstidspunktet</summary><pre>{raw}</pre></details></html>""",
        encoding="utf-8",
    )
