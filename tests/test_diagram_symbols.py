"""The same identifiers and connected geometry in drawings, controls and printouts."""

import tkinter as tk
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

from circuit_editor import _symbol
from diagram_symbols import REFERENCES, consumer_symbol, equipment_symbol
from drawing import Drawing
from main import icon
from project import new_project
from report import schematic
from report_print import pdf_report, scope_items


def fixture():
    p = new_project("Enlinjeskjema")
    for index, (uid, kind) in enumerate(
        (("X1", "socket"), ("E1", "lamp"), ("M1", "motor"))
    ):
        data = {"phase": "ABC"} if kind == "motor" else {}
        p["nodes"].append(
            {
                "id": uid,
                "name": uid,
                "x": 65 + 175 * index,
                "y": 70,
                "kind": kind,
                "data": data,
            }
        )
    p["edges"].append(
        {
            "id": "W1",
            "name": "W1",
            "source": "X1",
            "target": "E1",
            "data": {"kind": "cable"},
        }
    )
    return p


class ConsumerSymbols(unittest.TestCase):
    def test_graphical_meaning_and_explicit_motor_supply(self):
        socket = consumer_symbol("socket")
        self.assertFalse(socket.circles)
        self.assertEqual(socket.strokes[1][0], (-10, 8))
        self.assertEqual(socket.strokes[1][-1], (10, 8))
        self.assertEqual(min(y for x, y in socket.strokes[1]), -2)
        self.assertEqual(
            consumer_symbol("lamp").strokes[-2:],
            (((-13, -3), (-13, 3)), ((13, -3), (13, 3))),
        )
        self.assertEqual([s.text for s in consumer_symbol("motor").labels], ["M"])
        self.assertEqual(
            [s.text for s in consumer_symbol("motor", {"system": "AC3"}).labels],
            ["M", "3~"],
        )
        self.assertEqual(
            [
                s.text
                for s in consumer_symbol(
                    "motor", {"system": "AC3", "phase": "L1-N"}
                ).labels
            ],
            ["M", "1~"],
        )

    def test_classified_and_unclassified_protective_devices(self):
        self.assertEqual(equipment_symbol("switch").reference, "S00227")
        self.assertEqual(equipment_symbol("contactor").reference, "S00284")
        for cls in (
            "Automatsikring",
            "Effektbryter",
            "Jordfeilautomat",
            "Motorvernbryter",
        ):
            self.assertEqual(
                equipment_symbol("breaker", {"device_class": cls}).reference, "S00287"
            )
        self.assertEqual(
            equipment_symbol("breaker", {"icn_standard": "EN 60898-1"}).reference,
            "S00287",
        )
        self.assertEqual(
            equipment_symbol("breaker", {"device_class": "Smeltesikring"}).reference,
            "S00362",
        )
        for data in (
            {},
            {"manufacturer": "ABB"},
            {"characteristic": "B"},
            {"device_class": "Ukjent"},
        ):
            symbol = equipment_symbol("breaker", data, state="closed")
            self.assertEqual(
                (symbol.reference, symbol.labels[0].text), ("S00059", "Vern")
            )

    def test_scenario_contacts_in_export(self):
        model = new_project("Seksjonsbryter")
        model["nodes"] = [
            {"id": "Q1", "name": "Q1", "kind": "bus_tie", "x": 0, "y": 0, "data": {}}
        ]
        export = lambda: ElementTree.fromstring(schematic(model)).find(
            ".//*[@data-nek144]"
        )
        opened = export()
        model["settings"].update(
            scenario="Parallell", scenarios={"Parallell": {"Q1": "closed"}}
        )
        closed = export()
        self.assertEqual(opened.get("data-nek144"), "S00227")
        self.assertEqual(closed.get("data-nek144"), "S00227")
        self.assertNotEqual(opened[1].get("points"), closed[1].get("points"))
        self.assertTrue(closed[0].get("points").startswith("-24,0 "))
        self.assertTrue(closed[1].get("points").endswith(" 24,0"))
        self.assertIn("Lukket", schematic(model))
        model["settings"]["scenarios"]["Parallell"]["Q1"] = "unknown"
        self.assertEqual(export().get("data-nek144"), "S00059")
        self.assertIn("Uavklart", schematic(model))

    def test_onward_cable_taps_supply_outside_the_consumer(self):
        for kind in ("socket", "lamp"):
            body = consumer_symbol(kind)
            chained = consumer_symbol(kind, onward=True)
            self.assertEqual(chained.strokes[:-1], body.strokes)
            self.assertEqual(chained.circles, ((0, -13, 2, True),))
            branch = chained.strokes[-1]
            self.assertEqual(branch[0], (0, -13))
            self.assertEqual(branch[-1], (0, 24))
            self.assertLess(min(x for x, _ in branch), -13)

    def test_canvas_palette_and_circuit_strip(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        root.geometry("850x400")
        model = fixture()
        work = Drawing(root, *(lambda *args: None for _ in range(5)))
        work.pack(fill="both", expand=True)
        root.update()
        work.set_model(model)
        work._paint()
        for node in model["nodes"]:
            kind = node["kind"]
            tag = "nek-" + REFERENCES[kind]
            parts = work.find_withtag(tag)
            self.assertTrue(parts, kind)
            self.assertTrue(
                all(work._objects[i] == ("node", node["id"]) for i in parts)
            )
            palette, strip = tk.Canvas(root), tk.Canvas(root)
            icon(palette, kind, "black")
            _symbol(
                strip, 100, 60, node, "white", ("item",), None, onward=kind == "socket"
            )
            self.assertTrue(palette.find_withtag(tag))
            self.assertTrue(strip.find_withtag(tag))
            if kind == "motor":
                texts = [
                    work.itemcget(i, "text") for i in parts if work.type(i) == "text"
                ]
                self.assertEqual(texts, ["M", "3~"])

    def test_actual_svg_and_pdf(self):
        from reportlab.graphics.shapes import Circle, PolyLine, String
        from reportlab.graphics.shapes import Drawing as Chart

        model = fixture()
        groups = ElementTree.fromstring(schematic(model)).findall(".//*[@data-nek144]")
        self.assertEqual(
            [g.get("data-nek144") for g in groups], ["S00457", "S00484", "S00819"]
        )
        self.assertEqual(len(groups[0].findall("{*}polyline")), 3)
        self.assertEqual(len(groups[1].findall("{*}circle")), 0)
        self.assertEqual([s.text for s in groups[2].findall("{*}text")], ["M", "3~"])
        diagrams = []

        def capture(*args):
            drawing = Chart(*args)
            diagrams.append(drawing)
            return drawing

        with (
            TemporaryDirectory() as directory,
            patch("reportlab.graphics.shapes.Drawing", side_effect=capture),
        ):
            path = Path(directory, "enlinjeskjema.pdf")
            pdf_report(
                path,
                model,
                [],
                scope_items(model, "all", []),
                {"drawing"},
                "Hele anlegget",
            )
            self.assertEqual(path.read_bytes()[:4], b"%PDF")
        shapes = diagrams[0].contents
        self.assertEqual(
            len([s for s in shapes if isinstance(s, Circle)]), 2
        )  # tap dot and motor
        self.assertEqual(
            len([s for s in shapes if isinstance(s, PolyLine) and len(s.points) == 50]),
            1,
        )
        labels = [s.text for s in shapes if isinstance(s, String)]
        self.assertIn("M", labels)
        self.assertIn("3~", labels)
        self.assertIn("Belysningsarmatur", labels)
