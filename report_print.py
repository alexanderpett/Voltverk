"""Scope and paginate a calculation snapshot. The complete network is evaluated before filtering."""

import json
import os
import tempfile
import webbrowser
from collections import Counter, defaultdict
from functools import lru_cache
from datetime import datetime
from pathlib import Path
from html import escape
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from report import COVERAGE_NOTE, STATUS, drawing_routes, rule_lines, standard_name, symbol_leads
from equipment_types import NAMES, source_caption
from diagram_symbols import SYMBOL_KINDS, draw_symbol_pdf, equipment_symbol

SECTIONS = {
    "drawing": "Enlinjeskjema",
    "sources": "Foranliggende nett og oppgitte feilstrømmer",
    "schedule": "Kursfortegnelse med kabeldata og spenningsfall",
    "endpoints": "Kortslutning ved kursenden · feilstrøm, vern og utkoblingstid",
    "checks": "Verifikasjon og beregnede verdier",
    "coordination": "Vernkoordinering og selektivitetsgrenser",
    "inputs": "Registrerte objekt- og kabeldata",
}


def scope_items(project, mode, selection, active=None):
    nodes = {n["id"] for n in project["nodes"]}
    edges = {e["id"]: e for e in project["edges"]}
    all_items = {("node", i) for i in nodes} | {("edge", i) for i in edges}
    if mode == "all":
        return all_items
    chosen = set(selection) & all_items
    if mode == "branch":
        adj = defaultdict(list)
        oriented = {
            e["id"]: e for e in (project["edges"] if active is None else active)
        }
        for e in oriented.values():
            adj[e["source"]].append(e)
        queue = [uid for kind, uid in chosen if kind == "node"]
        queue.extend(
            oriented[uid]["target"]
            for kind, uid in chosen
            if kind == "edge" and uid in oriented
        )
        seen = set()
        while queue:
            uid = queue.pop()
            if uid in seen:
                continue
            seen.add(uid)
            chosen.add(("node", uid))
            for edge in adj[uid]:
                chosen.add(("edge", edge["id"]))
                queue.append(edge["target"])
    return chosen


def scope_snapshot(project, rows, items):
    nodes = [n for n in project["nodes"] if ("node", n["id"]) in items]
    edges = [e for e in project["edges"] if ("edge", e["id"]) in items]
    ids = {n["id"] for n in nodes}
    endpoints = {i for e in edges for i in (e["source"], e["target"])} - ids
    context = [
        {**n, "name": (n["name"] or n["id"]) + " (grensesnitt)", "data": {}}
        for n in project["nodes"]
        if n["id"] in endpoints
    ]
    current = [r for r in rows if (r["scope"], r["id"]) in items]
    return nodes, edges, context, current


def present(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return "Ja" if value else "Nei"
    if isinstance(value, float):
        return format(value, ".9g").replace(".", ",")
    if isinstance(value, list):
        return ", ".join(map(present, value))
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


RESULT_UNITS = {
    "load": "A",
    "capacity": "A",
    "rating": "A",
    "ampacity": "A",
    "protection": "A",
    "i2": "A",
    "adiabatic": "A²s",
    "pe_adiabatic": "A²s",
    "drop": "%",
    "time": "s",
    "ex_te": "s",
    "extension": "m",
    "fault": "A",
    "ac_fault": "kA",
    "loop_fault": "A",
    "source_data": "A",
    "conversion": "kW",
}
SOURCE_LABELS = {
    "loop_source_ref": "Feilsløyfens driftsbilde og referanse",
    "loop_u": "Spenning over feilsløyfe (V)",
    "loop_cmin": "Spenningsfaktor cmin",
    "loop_cmax": "Spenningsfaktor cmax",
    "loop_r_min": "R i sløyfen ved maksimal strøm (Ω)",
    "loop_x_min": "X i sløyfen ved maksimal strøm (Ω)",
    "loop_r_max": "R i sløyfen ved minimal strøm (Ω)",
    "loop_x_max": "X i sløyfen ved minimal strøm (Ω)",
    "ac_source_un": "Referansespenning for trefasekilden (V)",
    "loop_source_un": "Nominell spenning ved registrering (V)",
    "loop_source_system": "Registrert spenningssystem",
    "report_notes": "Merknad til kildegrunnlaget",
    "tag": "Tag",
    "manufacturer": "Fabrikat",
    "model": "Modell",
    "equipment_ref": "Utstyrsreferanse",
    "k_factor": "Materialfaktor k",
    "i2t": "Gjennomsluppet I²t (A²s)",
    "inherit_settings": "Arv grunnlag",
}


@lru_cache(maxsize=1)
def field_specs():
    import inspector

    specs = {}
    for name in (
        "BASIS",
        "META",
        "SYSTEM",
        "EDGE_KIND",
        "VOLTAGE",
        "CAPACITY",
        "BASELINE",
        "LOAD",
        "PF",
        "RATING",
        "CABLE",
        "AC_SOURCE",
        "AC_CABLE",
        "AC_BREAKER",
        "DC_SOURCE",
        "DC_TRIP",
        "TIME",
        "DROP",
        "MOTOR",
        "EARTH",
        "EXTENSION",
        "CONVERTER",
        "FEEDTHROUGH",
        "LOOP",
        "PE",
        "PROTECTION",
        "STATE",
    ):
        group = getattr(inspector, name, ())
        for field in group if isinstance(group, tuple) else (group,):
            specs[field.key] = field
    return specs


def labelled(key, value):
    field = field_specs().get(key)
    if field:
        value = dict(field.choices).get(value, value) if field.choices else value
        return field.label, present(value)
    return SOURCE_LABELS.get(key, key.replace("_", " ")), present(value)


def object_inputs(obj, settings):
    values = obj["data"]
    for key, value in settings.items():
        if key.startswith("_") or value in (None, ""):
            continue
        title, text = labelled(key, value)
        origin = settings.get("_sources", {}).get(key)
        yield title, text, origin or obj["id"]
    for key, value in values.items():
        if key in settings or key.startswith("_") or value in (None, ""):
            continue
        if key == "source_studies" and isinstance(value, dict):
            for kind, study in value.items():
                if not isinstance(study, dict):
                    continue
                ref = study.get("reference", "")
                for bound, title in (("min", "Min."), ("max", "Maks.")):
                    case = study.get(bound, {})
                    if not isinstance(case, dict):
                        continue
                    parts = []
                    for k, label, unit in (
                        ("ik", "Ik", " kA RMS"),
                        ("pf", "cos φ", ""),
                        ("r", "R", " Ω"),
                        ("x", "X", " Ω"),
                        ("c", "c", ""),
                    ):
                        if case.get(k) is not None:
                            parts.append(f"{label} = {present(case[k])}{unit}")
                    if parts:
                        yield (
                            f"{kind} · {title} · {present(study.get('voltage'))} V",
                            ", ".join(parts),
                            ref,
                        )
        elif key == "cable_basis" and isinstance(value, dict):
            from cable_table import FIELDS

            for field, data in value.items():
                if data not in (None, ""):
                    yield (
                        "Kabeltabell · " + FIELDS.get(field, field),
                        present(data),
                        value.get("reference", ""),
                    )
        elif isinstance(value, dict):
            for sub, v in value.items():
                yield key + " · " + sub, present(v), obj["id"]
        else:
            label, text = labelled(key, value)
            yield label, text, obj["id"]


def quantity(row, key):
    value = row.get(key)
    unit = row.get("unit", RESULT_UNITS.get(row["key"], ""))
    return present(value) + (f" {unit}" if unit and type(value) in (int, float) else "")


def standard_groups(nodes, edges, resolved):
    """Group only the selected objects, including those with no active check."""
    groups = defaultdict(list)
    for scope, objects in (("node", nodes), ("edge", edges)):
        for obj in objects:
            data = resolved.get((scope, obj["id"]), {})
            key = (standard_name(data), data.get("_sources", {}).get("standard") or "",
                   data.get("standard_conflict") or "")
            groups[key].append(str(obj["data"].get("tag") or obj.get("name") or obj["id"]))
    return groups


def source_schedule(nodes):
    """One row per documented case. The maximum and minimum can have different fault types."""
    types = {"3P": "Trefase", "LL": "L–L", "LN": "L–N", "LPE": "L–PE"}
    for node in nodes:
        data = node["data"]
        if data.get("system") == "DC" and any(data.get(k) is not None for k in ("dc_umin", "dc_rmax")):
            values = []
            for key, title, unit in (("dc_umin", "Umin", "V"), ("dc_rmax", "Rmax", "Ω")):
                if data.get(key) is not None:
                    values.append(f"{title} {present(data[key])} {unit}")
            yield node["id"], "DC", "Min.", "\n".join(values), data.get("dc_ref") or "Kilde mangler"
        for kind, study in (node["data"].get("source_studies") or {}).items():
            if not isinstance(study, dict):
                continue
            for bound, caption in (("max", "Maks."), ("min", "Min.")):
                case = study.get(bound) or {}
                if not isinstance(case, dict):
                    continue
                if case.get("mode") == "ik" and case.get("ik") is not None:
                    data = present(case["ik"]) + " kA"
                    if case.get("pf") is not None:
                        data += "\ncos φ " + present(case["pf"])
                elif case.get("mode") == "rx" and any(case.get(k) is not None for k in ("r", "x")):
                    data = f"R {present(case.get('r'))} Ω\nX {present(case.get('x'))} Ω"
                else:
                    continue
                yield (node["id"], types.get(kind, kind), caption, data,
                       study.get("reference") or "Kilde mangler")


def circuit_schedule(edges, checks, labels):
    """Read already-calculated, scoped values without recomputing the selected subnetwork."""
    results = defaultdict(dict)
    for row in checks:
        if row["scope"] == "edge" and row["status"] != "skipped":
            results[row["id"]][row["key"]] = row

    def amps(value):
        return format(value, ".5g").replace(".", ",") if isinstance(value, (int, float)) else present(value)

    def drop(values, prefix):
        volts, percent = (values.get(f"{prefix}_drop_{unit}") for unit in ("v", "pct"))
        if volts is None and percent is None:
            return "—"
        def measured(value, unit):
            return format(value, ".4g").replace(".", ",") + " " + unit
        return " / ".join(measured(v, unit) for v, unit in ((volts, "V"), (percent, "%")) if v is not None)

    for edge in edges:
        data = edge["data"]
        if data.get("kind", "cable") != "cable":
            continue
        result = results[edge["id"]]
        capacity = result.get("ampacity", {})
        voltage = result.get("drop", {})
        basis = data.get("cable_basis") or {}
        cable = basis.get("name") or data.get("cable_name")
        if not cable and data.get("area") is not None:
            cable = f"{present(data['area'])} mm²"
        if data.get("length") is not None:
            cable = (cable or "Kabeltype uoppgitt") + "\n" + present(data["length"]) + " m"
        yield (
            edge.get("name") or edge["id"], labels[edge["source"]] + " → " + labels[edge["target"]],
            cable or "—", amps(capacity.get("actual")), amps(capacity.get("limit")),
            drop(voltage, "segment"), drop(voltage, "total"),
        )


def pdf_report(path, project, rows, items, sections, scope_title, *, probe_a=None):
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import (
        SimpleDocTemplate,
        CondPageBreak,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
    )
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.graphics.shapes import Drawing, PolyLine, String, Line, Rect, Circle
    from engineering import _active, _basis, state_of, SWITCHES

    base = Path(__file__).parent
    for name, file in (
        ("VoltSans", "DejaVuSans.ttf"),
        ("VoltBold", "DejaVuSans-Bold.ttf"),
    ):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(base / "fonts" / file)))
    styles = getSampleStyleSheet()
    for key, size, font in (
        ("body", 8.5, "VoltSans"),
        ("small", 7.4, "VoltSans"),
        ("label", 8, "VoltBold"),
        ("heading", 10, "VoltBold"),
        ("section", 14, "VoltBold"),
        ("title", 21, "VoltBold"),
    ):
        styles.add(
            ParagraphStyle(
                "v" + key,
                fontName=font,
                fontSize=size,
                leading=size * 1.45,
                textColor=colors.HexColor("#1d3440"),
                spaceAfter=4,
                splitLongWords=True,
                keepWithNext=key == "title",
            )
        )

    def p(x, style="body"):
        return Paragraph(escape(present(x)).replace("\n", "<br/>"), styles["v" + style])

    ns, es, ctx, checks = scope_snapshot(project, rows, items)
    active_nodes, active_links, _ = _active(project)
    resolved = _basis(project, active_nodes, active_links)

    def table(cells, widths):
        result = Table(
            cells, colWidths=widths, repeatRows=1, splitByRow=1, splitInRow=1
        )
        result.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9eff1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.lightgrey),
                ]
            )
        )
        return result

    labels = {
        n["id"]: " · ".join(
            dict.fromkeys(
                str(v) for v in (n["data"].get("tag"), n["name"] or n["id"]) if v
            )
        )
        for n in ns + ctx
    }
    label_edge = {e["id"]: e.get("name") or e["id"] for e in es}
    dt = datetime.now().astimezone().strftime("%d.%m.%Y %H:%M %z")
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        rightMargin=40,
        leftMargin=40,
        topMargin=48,
        bottomMargin=46,
        title=project["name"] + " · Verifikasjonsrapport",
    )
    story = [
        p("VOLTVERK   /   VERIFIKASJONSRAPPORT", "label"),
        p(project["name"], "title"),
        p(f"{scope_title}   ·   {len(ns)} {'komponent' if len(ns) == 1 else 'komponenter'}   ·   "
          f"{len(es)} {'forbindelse' if len(es) == 1 else 'forbindelser'}"),
        p(
            "Driftsscenario: "
            + str(project["settings"].get("scenario") or "Normal")
            + "   ·   "
            + dt
        ),
    ]
    excluded = len(project["nodes"]) + len(project["edges"]) - len(ns) - len(es)
    if excluded:
        story.append(
            p(
                f"{excluded} objekter utenfor rapportutvalget. Grensesnitt viser tilstøtende komponenter kun med navn og type.",
                "small",
            )
        )
    off = [n for n in ns if n["kind"] in SWITCHES and state_of(project, n) != "closed"]
    if off:
        story.append(
            p(
                "Åpne eller uavklarte brytere i utvalget: "
                + ", ".join(labels[n["id"]] for n in off),
                "small",
            )
        )
    from ups_operation import MODES as UPS_MODES, operating_mode
    for node in ns:
        if node["kind"] == "ups":
            mode = operating_mode(project, node)
            story.append(p(f"{labels[node['id']]} · {UPS_MODES.get(mode, 'Driftsform uavklart')}", "small"))
    if not excluded:
        for text in project.get("settings", {}).get("import_notes", []):
            story.append(p(text, "small"))
    cnt = Counter(
        "supplied"
        if r.get("basis") == "supplied" and r["status"] == "calculated"
        else r["status"]
        for r in checks
    )
    story.append(
        p(
            "   ·   ".join(
                f"{cnt[k]} {v.lower()}"
                for k, v in {**STATUS, "supplied": "Oppgitt"}.items()
                if cnt[k]
            )
            or "Ingen kontroller i utvalget."
        )
    )
    from standard_basis import project_basis
    project_standard = standard_name(project_basis(project))
    story.append(p("Prosjektets standardgrunnlag · " + project_standard, "heading"))
    story.append(p(COVERAGE_NOTE + " Beregningen omfatter hele det aktive nettet.", "small"))
    groups = standard_groups(ns, es, resolved)
    if groups:
        cells = [[p(h, "label") for h in ("Standardgrunnlag i rapportutvalget", "Valgt på", "Omfatter")]]
        for (standard, origin, conflict), names in groups.items():
            examples = ", ".join(names[:3])
            if len(names) > 3:
                examples += f" og {len(names) - 3} til"
            cells.append([p(standard + ("\n" + str(conflict) if conflict else ""), "small"),
                          p(origin or "—", "small"), p(examples, "small")])
        story.append(table(cells, [210, 107, 184]))
    if "drawing" in sections and (ns or ctx):
        story.append(p("Enlinjeskjema", "section"))
        xmin = min(n["x"] for n in ns + ctx) - 55
        ymin = min(n["y"] for n in ns + ctx) - 45
        xmax = max(n["x"] + max(155, 7 * len(labels[n["id"]])) for n in ns + ctx)
        ymax = max(n["y"] for n in ns + ctx) + 40
        routes, inputs = drawing_routes(project)
        for edge in es:
            for px, py in routes[edge["id"]]:
                xmin, xmax = min(xmin, px - 5), max(xmax, px + 5)
                ymin, ymax = min(ymin, py - 5), max(ymax, py + 5)
        scale = min(1.5, 505 / max(1, xmax - xmin), 350 / max(1, ymax - ymin))
        d = Drawing((xmax - xmin) * scale, (ymax - ymin) * scale)

        def xy(x, y):
            return ((x - xmin) * scale, (ymax - y) * scale)

        all_nodes = {n["id"]: n for n in project["nodes"]}
        ink = colors.HexColor("#244352")
        for e in es:
            coords = [u for pt in routes[e["id"]] for u in xy(*pt)]
            d.add(PolyLine(coords, strokeColor=ink, strokeWidth=max(.3, scale)))
        context_ids = {node["id"] for node in ctx}
        outgoing = {e["source"] for e in es}
        for n in ns + ctx:
            x, y = xy(n["x"], n["y"])
            k = n["kind"]
            size = (13 if k == "source" else 12) * scale
            for x1, y1, x2, y2 in symbol_leads(n, inputs):
                d.add(Line(x + x1 * scale, y - y1 * scale, x + x2 * scale, y - y2 * scale,
                           strokeColor=ink, strokeWidth=max(.3, scale)))
            if k == "board":
                d.add(
                    Line(
                        x - 21 * scale,
                        y,
                        x + 21 * scale,
                        y,
                        strokeWidth=3,
                        strokeColor=ink,
                    )
                )
            elif k in SYMBOL_KINDS:
                state = None if n["id"] in context_ids else state_of(project, n)
                symbol_data = all_nodes[n["id"]]["data"] if k == "source" else n["data"]
                symbol = equipment_symbol(k, symbol_data, state=state, onward=n["id"] in outgoing,
                                          horizontal=k == "bus_tie")
                draw_symbol_pdf(d, symbol, x, y, scale, ink, colors.white)
            elif k == "junction":
                d.add(Circle(x, y, size, fillColor=colors.white, strokeColor=ink))
                d.add(
                    String(
                        x,
                        y - 3 * scale,
                        "·",
                        fontName="VoltSans",
                        fontSize=8 * scale,
                        textAnchor="middle",
                    )
                )
            else:
                d.add(
                    Rect(
                        x - size,
                        y - size,
                        2 * size,
                        2 * size,
                        fillColor=colors.white,
                        strokeColor=ink,
                    )
                )
                if k == "ups":
                    d.add(String(x, y - 3 * scale, "UPS", fontName="VoltBold",
                                 fontSize=8 * scale, fillColor=ink, textAnchor="middle"))
                else:
                    d.add(Line(x - size, y - size, x + size, y + size, strokeColor=ink))
            d.add(
                String(
                    x + 25 * scale,
                    y + 1,
                    labels[n["id"]],
                    fontName="VoltBold",
                    fontSize=8.2 * scale,
                    fillColor=ink,
                )
            )
            caption = [source_caption(all_nodes[n["id"]]["data"]) if k == "source" else NAMES[k]]
            if n["id"] not in context_ids:
                for key, unit in (
                    ("voltage", "V"),
                    ("capacity", "A"),
                    ("rating", "A"),
                    ("kw", "kW"),
                ):
                    if n["data"].get(key) not in (None, ""):
                        caption.append(f"{present(n['data'][key])} {unit}")
                if k in SWITCHES:
                    caption.append(
                        {"open": "Åpen", "closed": "Lukket"}.get(
                            state_of(project, n), "Uavklart"
                        )
                    )
            d.add(
                String(
                    x + 25 * scale,
                    y - 9 * scale,
                    " · ".join(caption),
                    fontName="VoltSans",
                    fontSize=7.2 * scale,
                )
            )
        story.extend([d, Spacer(1, 10)])
    if "sources" in sections:
        story.append(CondPageBreak(90))
        story.append(p("Foranliggende nett og oppgitte feilstrømmer", "section"))
        source_rows = list(source_schedule(ns))
        if source_rows:
            cells = [[p(t, "label") for t in
                      ("Matested", "Feiltype", "Tilfelle", "Oppgitt verdi", "Kilde og driftsbilde")]]
            cells.extend([[p(labels[uid], "small"), *(p(v, "small") for v in values)]
                          for uid, *values in source_rows])
            story.append(table(cells, [105, 48, 45, 82, 231]))
        else:
            story.append(p("Ingen oppgitte kortslutningsdata for matinger i dette utvalget.", "small"))
    if "schedule" in sections:
        story.append(CondPageBreak(98))
        story.append(p("Kursfortegnelse", "section"))
        circuits = list(circuit_schedule(es, checks, labels))
        if circuits:
            story.append(p("Hver rad følger én kabelstrekning i enlinjeskjemaet. "
                           "Samlet spenningsfall gjelder fra matingen. Manglende verdier vises med tankestrek.", "small"))
            cells = [[p(v, "label") for v in ("Kurs", "Fra → til", "Kabel / lengde", "IB (A)",
                                                "Iz (A)", "ΔU på kabel", "ΔU samlet")]]
            cells.extend([p(v, "small") for v in row] for row in circuits)
            story.append(table(cells, [60, 113, 81, 43, 43, 85, 86]))
        else:
            story.append(p("Ingen kabelstrekninger i dette utvalget.", "small"))
    if "endpoints" in sections:
        from endpoint_report import HEADING, end_cases

        story.extend([CondPageBreak(114), p(HEADING, "section")])
        cases = list(end_cases(project, es, checks))
        if cases:
            story.append(p("Hver rad gjelder én feiltype i enden av en kabel. Ik min er minste "
                           "prospektive kortslutningsstrøm ved endepunktet. Ia er strømmen som sikrer "
                           "utløsning for den vurderte utløseren. «Bare kabel» er en referanse med ideell kilde. "
                           "Ved manglende feilsløyfe står Ik min åpen. Utkoblingstid vurderes mot eget tidskrav.", "small"))
            cells = [[p(h, "label") for h in (
                "Kabel / endepunkt", "Feil / vern", "Ik min [A]", "Bare kabel [A]", "Ia [A] / utløsestrøm",
                "Øvre tid / krav [s]", "Tidskontroll", "Resultat / grunnlag")]]
            evidence = {}

            def cite(text):
                if text not in evidence:
                    evidence[text] = len(evidence) + 1
                return evidence[text]

            for case in cases:
                cable, end, fault, dev, ik, screening, ia, pickup, sec, limit, timing, overall = case.values
                notes = [*case.notes, *(label + " · " + text for label, text in case.references)]
                numbers = list(dict.fromkeys(cite(text) for text in notes))
                citations = "[" + ", ".join(map(str, numbers)) + "]" if numbers else ""
                cells.append([p(v, "small") for v in (
                    cable + "\n→ " + end, fault + "\n" + dev, ik, screening, ia + "\n" + pickup,
                    sec + " / " + limit, timing, overall + "\n" + citations)])
            # A4 text frame is 503 pt wide. The Ik column accommodates the longest
            # positive six-significant-digit value, including scientific notation.
            schedule = table(cells, [69, 70, 62, 58, 66, 62, 62, 53])
            schedule.setStyle(TableStyle([
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ]))
            story.append(schedule)
            if evidence:
                story.extend([CondPageBreak(54), p("Grunnlag for kursendekontrollen", "heading")])
                for text, index in evidence.items():
                    story.append(p(f"[{index}] {text}", "small"))
        else:
            story.append(p("Ingen kraftkabler i rapportutvalget.", "small"))
    if "coordination" in sections:
        from coordination_export import pair_readout, setting_text
        from equipment_library import supplied_profiles
        from protection_study import PROTECTION

        story.extend([CondPageBreak(100), p("Vernkoordinering", "section"),
                      p("Avlesning ved valgt strøm" if probe_a is not None else
                        "Avlesning ved Ik maks på nedstrømsvernets tilkoblingspunkt", "heading")])
        story.append(p("Tidsmarginen er tidligste oppstrøms tid minus seneste nedstrøms tid. "
                       "En produsentgrense gjelder det oppgitte vernparet, innstillingene og driftsforholdene.", "small"))
        in_scope = {n["id"] for n in ns}
        profiles, count = supplied_profiles(), 0
        def shown(value, unit):
            return "—" if value is None else f"{value:.5g} {unit}".replace(".", ",")
        for node in ns:
            if node["kind"] not in PROTECTION:
                continue
            pair = pair_readout(project, node["id"], probe_a, rows=rows, profiles=profiles)
            if "margin" not in pair or pair["chain_ids"][1] not in in_scope:
                continue
            count += 1
            down, up = pair["devices"]
            story.extend([CondPageBreak(100), p(f"{up['name']} → {down['name']}", "heading")])
            margin, criterion = pair["margin"], pair["table"]
            for dev in (up, down):
                settings = ", ".join(setting_text(k, v) for k, v in dev["settings"].items())
                story.append(p(" · ".join(v for v in (dev["name"], dev["model"], settings) if v), "small"))
            headings = ("Strøm", "Tidligst oppstrøms", "Senest nedstrøms", "Tidsmargin", "Ik maks", "Tabellgrense Is")
            readings = (shown(pair["current_a"], "A"), shown(margin["upstream_min_s"], "s"),
                        shown(margin["downstream_max_s"], "s"), shown(margin["delta_s"], "s"),
                        shown(pair["ik_max_a"], "A"), shown(criterion["limit_a"], "A"))
            story.append(table([[p(col, "label") for col in headings],
                                [p(v, "small") for v in readings]], [74, 88, 88, 75, 84, 102]))
            story.append(p(margin["reason"], "small"))
            story.append(p(criterion["reason"], "small"))
            references = [ref for dev in (up, down) for ref in dev["references"]]
            for ref in dict.fromkeys(references + [criterion["reference"]]):
                if ref:
                    story.append(p(ref, "small"))
        if not count:
            story.append(p("Ingen sammenhengende vernpar i rapportutvalget for dette driftsscenarioet.", "small"))
    if "checks" in sections:
        story.append(p("Verifikasjon per objekt", "section"))
        objrows = defaultdict(list)
        for r in checks:
            if "endpoints" in sections and r["key"] == "endpoint_protection" and r["scope"] == "edge":
                continue
            objrows[r["scope"], r["id"]].append(r)
        order = [("node", n["id"]) for n in ns] + [("edge", e["id"]) for e in es]
        for scope, uid in order:
            group = objrows.get((scope, uid), ())
            if not group:
                continue
            name = (labels if scope == "node" else label_edge).get(uid, uid)
            story.extend([CondPageBreak(78), p(name, "heading")])
            cells = [
                [
                    p(s, "label")
                    for s in (
                        name + " · Kontroll / kravgrunnlag",
                        "Verdi / grense",
                        "Resultat og vurdering",
                    )
                ]
            ]
            for r in group:
                lines = rule_lines(r)
                if not r.get("criterion_reference"):
                    reference = r.get("requirement") or r.get("reference")
                    if reference:
                        lines.append(str(reference))
                basis = "\n".join(lines)
                status = (
                    "Oppgitt i grunnlaget"
                    if r.get("basis") == "supplied" and r["status"] == "calculated"
                    else STATUS.get(r["status"], r["status"])
                )
                value = quantity(r, "actual")
                if r.get("limit") is not None:
                    value += "\nGrense: " + quantity(r, "limit")
                if r["key"] == "protection" and "ib_a" in r and r["status"] != "skipped":
                    from engine import fmt
                    readings = (("IB", "ib_a"), (r.get("rating_symbol", "In"), "device_rating_a"), ("Iz", "iz_a"))
                    value = "\n".join(label + "   " + (fmt(r[key], 3) + " A" if r.get(key) is not None else "—")
                                      for label, key in readings)
                cells.append(
                    [
                        p(r["title"] + "\n" + basis, "small"),
                        p(value, "small"),
                        p(status + "\n" + r["detail"], "small"),
                    ]
                )
            story.extend([table(cells, [147, 90, 274]), Spacer(1, 7)])
    if "inputs" in sections:
        story.append(p("Registrert beregningsgrunnlag", "section"))
        for scope, objects in (("node", ns), ("edge", es)):
            for obj in objects:
                title = (labels if scope == "node" else label_edge)[obj["id"]]
                typ = NAMES[obj["kind"]] if scope == "node" else "Forbindelse"
                story.extend([CondPageBreak(80), p(f"{title} · {typ} · ID {obj['id']}", "heading")])
                if scope == "edge":
                    story.append(
                        p(
                            labels[obj["source"]] + " → " + labels[obj["target"]],
                            "small",
                        )
                    )
                settings = resolved.get((scope, obj["id"]), {})
                cells = [
                    [
                        p(v, "label")
                        for v in (title + " · Felt", "Verdi", "Kilde / opphav")
                    ]
                ]
                for k, v, source in object_inputs(obj, settings):
                    cells.append([p(k, "small"), p(v, "small"), p(source, "small")])
                if len(cells) > 1:
                    story.extend([table(cells, [165, 177, 169]), Spacer(1, 7)])
                else:
                    story.append(p("Ingen elektriske data registrert.", "small"))

    def footer(c, d):
        c.setFont("VoltSans", 8)
        c.setFillColor(ink if "drawing" in sections and (ns or ctx) else colors.black)
        if d.page > 1:
            c.drawString(40, A4[1] - 25, "Voltverk  ·  Verifikasjonsrapport")
            from reportlab.lib.utils import simpleSplit
            name = simpleSplit(project["name"], "VoltSans", 8, 275)[0] if project["name"] else ""
            c.drawRightString(A4[0] - 40, A4[1] - 25, name)
        c.drawString(40, 24, "Voltverk  ·  " + dt)
        c.drawRightString(A4[0] - 40, 24, f"Side {d.page}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def report_dialog(app):
    if not app.inspector.flush():
        return
    win = tk.Toplevel(app.root)
    win.title("Rapport og utskrift")
    win.transient(app.root)
    panel = ttk.Frame(win, padding=20)
    panel.pack(fill="both", expand=True)
    ttk.Label(panel, text="Rapport og utskrift", font=("Segoe UI", 15, "bold")).pack(
        anchor="w"
    )
    ttk.Label(panel, text="Omfang").pack(anchor="w", pady=(12, 2))
    mode = tk.StringVar(value="all")
    saved_selection = list(app.selected_items)
    region = []
    info = tk.StringVar()
    last_mode = "all"
    from engineering import active_edges, evaluate

    def chosen(project):
        return scope_items(
            project,
            mode.get(),
            region if mode.get() == "rect" else saved_selection,
            active_edges(project),
        )

    def refresh():
        nonlocal last_mode
        last_mode = mode.get()
        selected = chosen(app.project)
        info.set(
            f"{sum(k == 'node' for k, _ in selected)} komponenter og {sum(k == 'edge' for k, _ in selected)} forbindelser"
        )

    def rectangle():
        win.grab_release()
        win.withdraw()
        app.note("Dra en ramme rundt rapportutvalget. Esc avbryter.")

        def done(bounds, items):
            if bounds is not None:
                region[:] = items
                mode.set("rect")
            else:
                mode.set(last_mode)
            win.deiconify()
            win.grab_set()
            refresh()

        app.drawing.begin_report_region(done)

    for value, title in (
        ("all", "Hele anlegget"),
        ("branch", "Valgt anleggsdel med aktive nedstrøms kurser"),
        ("selected", "Markerte objekter"),
        ("rect", "Innenfor ramme på tegningen"),
    ):
        ttk.Radiobutton(
            panel,
            text=title,
            variable=mode,
            value=value,
            command=rectangle if value == "rect" else refresh,
        ).pack(anchor="w")
    ttk.Label(panel, textvariable=info).pack(anchor="w", pady=5)
    ttk.Separator(panel).pack(fill="x", pady=8)
    options = {}
    for k, label in SECTIONS.items():
        options[k] = tk.BooleanVar(value=k != "coordination")
        ttk.Checkbutton(panel, variable=options[k], text=label).pack(anchor="w")

    probe = tk.StringVar()
    probe_panel = ttk.Frame(panel)
    probe_panel.pack(fill="x", pady=4)
    ttk.Label(probe_panel, text="Avlesningsstrøm (A)").pack(side="left")
    probe_input = ttk.Combobox(probe_panel, textvariable=probe, values=("Ik maks ved hvert vernpar",), width=24)
    probe_input.current(0)
    probe_input.pack(side="left", padx=6)
    def toggle_probe(*_):
        probe_input.configure(state="normal" if options["coordination"].get() else "disabled")
    options["coordination"].trace_add("write", toggle_probe)
    toggle_probe()

    def create(preview=False):
        project = app.project
        items = chosen(project)
        sections = {k for k, v in options.items() if v.get()}
        if not items or not sections:
            messagebox.showinfo(
                "Rapport", "Velg minst ett objekt og én rapportdel.", parent=win
            )
            return
        from coordination_export import read_current
        try:
            default_probe = probe_input.current() == 0 or not probe.get().strip()
            current = read_current(probe.get()) if "coordination" in sections and not default_probe else None
        except ValueError as exc:
            messagebox.showerror("Avlesningsstrøm", str(exc), parent=win)
            return
        if preview:
            fd, temp = tempfile.mkstemp(suffix=".pdf", prefix="Voltverk-")
            os.close(fd)
            path = Path(temp)
        else:
            f = filedialog.asksaveasfilename(
                parent=win, filetypes=[("PDF", "*.pdf")], defaultextension=".pdf"
            )
            if not f:
                return
            path = Path(f)
            # The reader can receive a new project while the file picker is open.
            if app.project is not project:
                project = app.project
                items = chosen(project)
                if not items:
                    messagebox.showinfo("Rapport", "Rapportutvalget er tomt i siste lagrede utgave.", parent=win)
                    return
        try:
            title = {
                "all": "Hele anlegget",
                "branch": "Valgt anleggsdel",
                "selected": "Markerte objekter",
                "rect": "Rammeutvalg",
            }[mode.get()]
            fd, temp = tempfile.mkstemp(dir=path.parent, suffix=".pdf")
            os.close(fd)
            try:
                pdf_report(temp, project, evaluate(project), items, sections, title, probe_a=current)
                os.replace(temp, path)
            finally:
                Path(temp).unlink(missing_ok=True)
            if preview:
                if os.name == "nt":
                    os.startfile(str(path))
                else:
                    webbrowser.open(path.resolve().as_uri())
            else:
                app.note("Rapport lagret i " + str(path))
        except Exception as exc:
            messagebox.showerror("Rapport", str(exc), parent=win)

    actions = ttk.Frame(panel)
    actions.pack(fill="x", pady=(14, 0))
    ttk.Button(actions, text="Lukk", command=win.destroy).pack(side="left")
    ttk.Button(
        actions, text="Forhåndsvis / skriv ut…", command=lambda: create(True)
    ).pack(side="left", padx=6)
    ttk.Button(actions, text="Lagre PDF…", command=create).pack(side="left")
    win.grab_set()
    refresh()
