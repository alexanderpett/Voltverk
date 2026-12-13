"""Protective functions and terminal geometry shared by the canvas, SVG and PDF."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from diagram_symbols import equipment_symbol, rotate_point
from equipment_types import draw_component
from project import new_project
from report import drawing_routes, edge_path, export_symbol, schematic, terminal_position
from report_print import pdf_report, scope_items


def device(tool, **settings):
    kind, data = draw_component(tool)
    return equipment_symbol(kind, {**data, **settings}, state="closed")


class FunctionGlyphs(unittest.TestCase):
    def test_release_functions_use_geometry_instead_of_class_labels(self):
        mcb, mccb, rcbo, rcd = map(device, ("mcb", "mccb", "rcbo", "rcd"))
        for symbol in (mcb, mccb, rcbo, rcd):
            self.assertFalse(symbol.labels)
        step, loop = mcb.strokes[-2:]
        self.assertEqual(len(step), 6)
        self.assertLess(min(y for x, y in loop), loop[0][1])
        self.assertEqual(mcb.strokes, mccb.strokes + (step, loop))
        self.assertEqual(rcbo.strokes[:-4], mcb.strokes)
        self.assertEqual(len(rcd.strokes), 6)
        self.assertEqual(rcbo.strokes[-1][0], rcbo.strokes[-1][-1])
        self.assertEqual(device("fuse").reference, "S00362")
        self.assertEqual(equipment_symbol("breaker", {"icn_standard": "EN 60898-1"}, state="closed"), mcb)

    def test_release_type_survives_open_and_unknown_contact_state(self):
        step, loop = device("mcb").strokes[-2:]
        self.assertEqual(device("mccb", trip_class="Termomagnetisk").strokes[-2:], (step, loop))
        self.assertEqual(device("mccb", trip_class="Elektronisk · LSI").strokes, device("mccb").strokes)
        self.assertEqual(device("mccb", trip_class="Bimetal").strokes[-1], step)
        self.assertEqual(device("mccb", trip_class="Magnetisk").strokes[-1], loop)
        for state in ("open", "unknown"):
            symbol = equipment_symbol("breaker", {"device_class": "Automatsikring"}, state=state)
            self.assertNotEqual(symbol.strokes[0][-1], symbol.strokes[1][0])
            self.assertEqual(symbol.strokes[-2][:-1], step[:-1])
            self.assertEqual(symbol.strokes[-1][:-1], loop[:-1])

    def test_rotated_inputs_and_manual_path_are_shared_across_exports(self):
        from reportlab.graphics.shapes import Drawing, PolyLine

        model = new_project("Linjer")
        source = dict(id="Q1", name="Q1", kind="breaker", data={"device_class": "Jordfeilautomat"},
                      x=110, y=120, rotation=37)
        target = dict(id="U1", name="U1", kind="ups", data={}, x=270, y=140, rotation=90)
        model["nodes"] = [source, target]
        edge = dict(id="E1", source="Q1", target="U1", data={"kind": "wire"},
                    waypoints=[[40, 260], [318, 260], [318, 140]])
        model["edges"] = [edge]
        route = drawing_routes(model)[0]["E1"]
        source_symbol = export_symbol(source, {}, state="closed")
        u, v = source_symbol.strokes[1][-1]
        self.assertEqual(route[0], (110 + u, 120 + v))
        self.assertEqual(route[1:], [(40, 260), (318, 260), (318, 140), (294, 140)])
        self.assertEqual(terminal_position(target, "in", -8), (294, 132))
        self.assertEqual(rotate_point(0, 24, -90), (24, 0))
        svg = ElementTree.fromstring(schematic(model))
        line = svg.find("{*}path").get("d")
        self.assertTrue(line.endswith("L40,260 L318,260 L318,140 L294,140"))
        symbol = svg.find('.//*[@data-nek144="S00287"]')
        self.assertEqual(len(symbol.findall("{*}polyline")), len(source_symbol.strokes))
        self.assertTrue(symbol[1].get("points").endswith(f"{u:g},{v:g}"))

        diagrams = []

        def capture(*args):
            chart = Drawing(*args)
            diagrams.append(chart)
            return chart

        with TemporaryDirectory() as folder, patch("reportlab.graphics.shapes.Drawing", side_effect=capture):
            target_pdf = Path(folder, "test.pdf")
            pdf_report(target_pdf, model, [], scope_items(model, "all", []), {"drawing"}, "Hele anlegget")
            self.assertTrue(target_pdf.read_bytes().startswith(b"%PDF"))
        paths = [shape.points for shape in diagrams[0].contents if isinstance(shape, PolyLine)]
        self.assertEqual(len(paths[0]), 2 * len(route))
        self.assertAlmostEqual(paths[0][0], paths[2][-2])
        self.assertAlmostEqual(paths[0][1], paths[2][-1])
        ups_pin = paths[1 + len(source_symbol.strokes)]
        self.assertAlmostEqual(paths[0][-2], ups_pin[0])
        self.assertAlmostEqual(paths[0][-1], ups_pin[1])

    def test_orthogonal_and_parallel_routes_keep_explicit_ports(self):
        a = dict(kind="breaker", x=60, y=40, rotation=270)
        b = dict(kind="breaker", x=280, y=80, rotation=90)
        route = edge_path({}, a, b)
        self.assertTrue(all(x1 == x2 or y1 == y2 for (x1, y1), (x2, y2) in zip(route, route[1:])))
        parallel = dict(routing="direct", source_port="in", target_port="in")
        direct = edge_path(parallel, a, b)
        second = edge_path(parallel, a, b, lane=1)
        self.assertEqual(direct, [(36, 40), (304, 80)])
        self.assertEqual(direct, [second[0], second[-1]])
        self.assertEqual(len(second), 3)
        joint = dict(kind="junction", terminal_group="in", id="X", data={}, x=170, y=60)
        self.assertEqual(terminal_position(joint, "in"), (170, 60))
        self.assertEqual(terminal_position(joint, "out"), (170, 60))
        self.assertEqual(edge_path({"routing": "direct"}, joint, a), [(170, 60), (36, 40)])
        self.assertEqual(export_symbol(joint, {}).strokes, ())
        board = dict(kind="board", x=320, y=32)
        self.assertEqual(edge_path({}, board, joint), [(320, 56), (320, 60), (170, 60)])
        joint["x"] = 320
        self.assertEqual(edge_path({}, board, joint), [(320, 56), (320, 60)])
        self.assertNotEqual(edge_path({}, board, joint, lane=1), edge_path({}, board, joint))
        self.assertEqual(edge_path({}, board, dict(kind="breaker", x=240, y=84)),
                         [(320, 56), (320, 58), (240, 58), (240, 60)])
