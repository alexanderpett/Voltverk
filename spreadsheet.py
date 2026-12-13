"""A local, macro-free XLSX exchange for circuit schedules and calculation results."""

import math
import posixpath
import re
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from equipment_types import NAMES
from result_values import quantity, requirement

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
LIMIT = 48 * 1024 * 1024
MAX_COLS = 256
MAX_ROWS = 100000
ET.register_namespace("", MAIN)
ET.register_namespace("r", DOC)


def tag(name):
    return f"{{{MAIN}}}{name}"


def column_letters(index):
    name = ""
    while index:
        index, digit = divmod(index - 1, 26)
        name = chr(65 + digit) + name
    return name


class Workbook:
    def __init__(self, path):
        self.path = path
        try:
            with ZipFile(path) as archive:
                entries = archive.infolist()
                if len(entries) > 3000 or sum(entry.file_size for entry in entries) > LIMIT:
                    raise ValueError("Arbeidsboken er for stor til tabellimport.")
                if len({entry.filename for entry in entries}) != len(entries):
                    raise ValueError("Arbeidsboken inneholder flere deler med samme navn.")
                root = self._xml(archive, "xl/workbook.xml")
                rels = self._xml(archive, "xl/_rels/workbook.xml.rels")
                targets = {}
                self.strings = []
                for rel in rels:
                    if rel.get("TargetMode") == "External":
                        continue
                    target = rel.get("Target", "")
                    name = posixpath.normpath(target.lstrip("/") if target.startswith("/") else posixpath.join("xl", target))
                    if not name.startswith("xl/"):
                        continue
                    if rel.get("Type") == DOC + "/worksheet":
                        targets[rel.get("Id")] = name
                    if rel.get("Type") == DOC + "/sharedStrings":
                        self.strings = [self._text(item) for item in self._xml(archive, name)]
                self.sheets = {sheet.get("name"): targets[sheet.get(f"{{{DOC}}}id")]
                               for sheet in root.findall("./m:sheets/m:sheet", {"m": MAIN})
                               if sheet.get(f"{{{DOC}}}id") in targets}
                if not self.sheets:
                    raise ValueError("Fant ingen lesbare regneark.")
        except (BadZipFile, KeyError, ET.ParseError, RuntimeError) as exc:
            raise ValueError("Kunne ikke lese XLSX-filen. Lagre arbeidsboken som vanlig .xlsx.") from exc

    @staticmethod
    def _xml(archive, path):
        data = archive.read(path)
        if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
            raise ValueError("Regnearket bruker en XML-dokumenttype som ikke støttes.")
        return ET.fromstring(data)

    @staticmethod
    def _text(item):
        return "".join(node.text or "" for node in item.iter(tag("t")))

    def table(self, sheet):
        try:
            with ZipFile(self.path) as archive:
                root = self._xml(archive, self.sheets[sheet])
        except (KeyError, BadZipFile, ET.ParseError, RuntimeError) as exc:
            raise ValueError("Regnearket kunne ikke leses.") from exc
        rows = []
        for number, row in enumerate(root.iter(tag("row")), 1):
            cells = []
            for cell in row.findall(tag("c")):
                ref = cell.get("r", "")
                match = re.fullmatch(r"([A-Z]{1,3})[1-9][0-9]*", ref)
                column = 0
                if match:
                    for ch in match[1]:
                        column = 26 * column + ord(ch) - 64
                else:
                    column = len(cells) + 1
                raw = (cell.findtext(tag("v")) or "").strip()
                kind = cell.get("t")
                if cell.find(tag("f")) is not None and not raw:
                    raise ValueError(f"Formelen i {ref} mangler lagret verdi. Beregn og lagre filen i Excel.")
                if kind == "inlineStr":
                    raw = self._text(cell)
                elif kind == "s":
                    if not raw.isdigit() or int(raw) >= len(self.strings):
                        raise ValueError(f"Ugyldig tekstverdi i {ref}.")
                    raw = self.strings[int(raw)]
                elif kind == "e":
                    raise ValueError(f"Excel viser en feil i celle {ref}.")
                if not raw:
                    continue
                if column > MAX_COLS or column <= len(cells):
                    raise ValueError("Kontroller rekkefølgen og antall kolonner i regnearket.")
                cells.extend([""] * (column - len(cells) - 1))
                cells.append(raw.strip())
            if any(cells):
                rows.append((int(row.get("r", number)), cells))
            if number > MAX_ROWS:
                raise ValueError("Regnearket har for mange rader.")
        if len(rows) < 2:
            raise ValueError("Velg et ark med overskriftsrad og minst én datarad.")
        headers = rows[0][1]
        if any(not name for name in headers) or len(set(headers)) != len(headers):
            raise ValueError("Alle kolonner må ha forskjellige, utfylte overskrifter.")
        if any(len(values) > len(headers) for _, values in rows[1:]):
            raise ValueError("En datarad har verdier uten kolonneoverskrift.")
        return None, headers, [(line, dict(zip(headers, values + [""] * (len(headers) - len(values)))))
                               for line, values in rows[1:]]


def worksheet(rows):
    root = ET.Element(tag("worksheet"))
    view = ET.SubElement(ET.SubElement(root, tag("sheetViews")), tag("sheetView"), workbookViewId="0")
    ET.SubElement(view, tag("pane"), ySplit="1", topLeftCell="A2", activePane="bottomLeft", state="frozen")
    cols = ET.SubElement(root, tag("cols"))
    data = ET.SubElement(root, tag("sheetData"))
    widths = Counter()
    for number, row in enumerate(rows, 1):
        element = ET.SubElement(data, tag("row"), r=str(number))
        for i, value in enumerate(row, 1):
            if value is None or value == "":
                continue
            cell = ET.SubElement(element, tag("c"), r=f"{column_letters(i)}{number}")
            if isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value):
                ET.SubElement(cell, tag("v")).text = str(value)
            else:
                value = str(value)
                if len(value) > 32767 or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value):
                    raise ValueError("En verdi overskrider Excels tekstformat. Bruk prosjektets JSON-fil for komplett utveksling.")
                cell.set("t", "inlineStr")
                ET.SubElement(ET.SubElement(cell, tag("is")), tag("t")).text = value
            widths[i] = min(70, max(widths[i], len(str(value)) + 2, 12))
    for i, width in sorted(widths.items()):
        ET.SubElement(cols, tag("col"), min=str(i), max=str(i), width=str(width), customWidth="1")
    if widths:
        ET.SubElement(root, tag("autoFilter"), ref=f"A1:{column_letters(max(widths))}{number}")
    return root


def save_workbook(path, sheets):
    def xml(archive, path, root):
        archive.writestr(path, ET.tostring(root, encoding="utf-8", xml_declaration=True))

    def relation(root, rid, kind, target):
        ET.SubElement(root, "Relationship", Id=rid, Type=DOC + "/" + kind, Target=target)

    def override(types, name, fmt):
        ET.SubElement(types, "Override", PartName="/" + name,
                      ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml." + fmt + "+xml")
    path = Path(path)
    with NamedTemporaryFile(dir=path.parent, delete=False, suffix=".xlsx") as handle:
        staged = Path(handle.name)
    try:
        with ZipFile(staged, "w", ZIP_DEFLATED) as archive:
            top = ET.Element("Relationships", xmlns=PKG)
            relation(top, "rId1", "officeDocument", "xl/workbook.xml")
            xml(archive, "_rels/.rels", top)
            types = ET.Element("Types", xmlns=TYPES)
            ET.SubElement(types, "Default", Extension="rels", ContentType="application/vnd.openxmlformats-package.relationships+xml")
            ET.SubElement(types, "Default", Extension="xml", ContentType="application/xml")
            override(types, "xl/workbook.xml", "sheet.main")
            book = ET.Element(tag("workbook"))
            sheet_list = ET.SubElement(book, tag("sheets"))
            rels = ET.Element("Relationships", xmlns=PKG)
            for i, (name, rows) in enumerate(sheets.items(), 1):
                subpath = f"worksheets/sheet{i}.xml"
                ET.SubElement(sheet_list, tag("sheet"), {"name": name, "sheetId": str(i), f"{{{DOC}}}id": f"rId{i}"})
                relation(rels, f"rId{i}", "worksheet", subpath)
                override(types, "xl/" + subpath, "worksheet")
                xml(archive, "xl/" + subpath, worksheet(rows))
            xml(archive, "xl/workbook.xml", book)
            xml(archive, "xl/_rels/workbook.xml.rels", rels)
            xml(archive, "[Content_Types].xml", types)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def project_workbook(path, project, results, statuses):
    from report import RULE_COLUMNS, rule_values, standard_name
    from report_basis import assess
    from standard_basis import installation_bases

    settings = installation_bases(project)

    def object_basis(scope, uid):
        data = settings.get((scope, uid), {})
        return [standard_name(data), data.get("_sources", {}).get("standard"), data.get("standard_conflict")]

    nodes = {n["id"]: n for n in project["nodes"]}
    objects = {**nodes, **{edge["id"]: edge for edge in project["edges"]}}
    basis_headers = [RULE_COLUMNS[0], RULE_COLUMNS[1], RULE_COLUMNS[4]]
    from dc_supply import DC_GROUND, MID_CONDUCTOR, psu_count, source_voltage
    from engine import number
    components = [["Objekt-ID", "Tag", "Navn", "Objekttype", "Beskrivelse", "Nominell spenning (V)", "Aktiv effekt (kW)", *basis_headers,
                   "Fordelingssystem", "Innstilt DC-spenning (V)", "Antall PSU-er", "Tilgjengelig strøm totalt (A)",
                   "Kapasitetsgrunnlag", "DC-systemjording", "Midtleder"]]
    incoming = {edge["target"] for edge in project["edges"]}
    for node in nodes.values():
        d = node["data"]
        dc = []
        if d.get("system") == "DC" and (node["kind"] == "source" or node["kind"] == "board" and node["id"] not in incoming):
            dc = [source_voltage(d, number(d, "voltage")), psu_count(d), d.get("dc_bank_current_a"), d.get("dc_bank_ref"),
                  DC_GROUND.get(d.get("network_ground")), MID_CONDUCTOR.get(d.get("dc_mid_conductor"))]
        components.append([node["id"], d.get("tag"), node["name"], NAMES.get(node["kind"], node["kind"]),
                           d.get("description"), d.get("voltage"), d.get("kw"), *object_basis("node", node["id"]),
                           d.get("earthing"), *dc])
    edges = [["Forbindelse-ID", "Navn", "Fra ID", "Til ID", "Kabel / forbindelse", "Lengde (m)", *basis_headers]]
    for edge in project["edges"]:
        d = edge["data"]
        edges.append([edge["id"], edge.get("name"), edge["source"], edge["target"], (d.get("cable_basis") or {}).get("name") or d.get("kind"), d.get("length"),
                      *object_basis("edge", edge["id"])])
    checks = [["Objekt-ID", "Navn", "Kontroll", "Status", "Grunnlag", "Verdi", "Grense", "Detaljer", "Tallverdi", "Tallgrense", "Enhet", *RULE_COLUMNS]]
    assessment = assess(project, results)
    for r in assessment.exports():
        checks.append([r["id"], objects.get(r["id"], {}).get("name"), r["title"], statuses.get(r["status"], r["status"]),
                       requirement(r), quantity(r, "actual"), quantity(r, "limit"), r.get("detail"),
                       r.get("actual") if isinstance(r.get("actual"), (int,float)) else None,
                       r.get("limit") if isinstance(r.get("limit"), (int,float)) else None, r.get("unit"), *rule_values(r)])
    for sheet in (components, edges, checks):
        sheet[0].insert(0, "Rapportstatus")
        for row in sheet[1:]:
            row.insert(0, assessment.label)
    save_workbook(path, {"Komponenter": components, "Forbindelser": edges, "Kontroller": checks})
    return assessment.label
