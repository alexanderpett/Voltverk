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

    def test_switchgear_palette_matches_drawing_and_rotated_strip(self):
        from equipment_types import DRAW_TOOLS, GEAR_GROUPS, GEAR_TOOLS, draw_component
        from engineering import state_of
        import diagram_symbols
        from unittest.mock import Mock

        tools = [tool for group in GEAR_GROUPS.values() for tool in group]
        self.assertCountEqual(tools, DRAW_TOOLS)
        plot = Mock()
        for tool in GEAR_TOOLS:
            kind, data = draw_component(tool)
            normal = state_of(new_project(), {"id": "Q", "kind": kind, "data": data})
            with patch.object(diagram_symbols, "draw_symbol_tk") as render:
                icon(plot, tool, "black")
                palette = render.call_args.args[1]
            self.assertEqual(palette, equipment_symbol(kind, data, state=normal, pin=18))
        for state in ("open", "closed"):
            contact = equipment_symbol("switch", state=state)
            rotated = equipment_symbol("switch", state=state, horizontal=True)
            self.assertEqual(rotated.strokes, tuple(tuple((y, -x) for x, y in path)
                                                   for path in contact.strokes))
            self.assertEqual(contact.strokes[0][-1] == contact.strokes[1][0], state == "closed")
            self.assertEqual(contact.strokes[1][1:], ((0, 8), (0, 24)))
        def symbol(tool):
            kind, data = draw_component(tool)
            return equipment_symbol(kind, data, state="closed")
        self.assertEqual(len({symbol(tool) for tool in ("switch", "switch_disconnector", "mcb",
                                                       "mccb", "rcd", "rcbo", "fuse")}), 7)

    def test_switchgear_picker_preserves_identity_and_separates_functions(self):
        from circuit_editor import CircuitEditor
        from project import load_project, save_project, validate_project
        from endpoint_protection import endpoint_routes
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        p = new_project()
        p["nodes"] = [
            {"id": "G", "name": "G", "kind": "source", "x": 0, "y": 0, "data": {"system": "AC3"}},
            {"id": "Q", "name": "Q1 · Automatsikring", "kind": "breaker", "x": 0, "y": 80,
             "data": {"device_class": "Automatsikring", "rating": 16, "model": "Test A", "tag": "Q-L1"}},
            {"id": "L", "name": "L", "kind": "load", "x": 0, "y": 160, "data": {}},
        ]
        p["edges"] = [{"id": "W1", "source": "G", "target": "Q", "data": {"kind": "wire"}},
                      {"id": "W2", "source": "Q", "target": "L", "data": {"kind": "cable", "time_device_id": "Q"}}]
        view = CircuitEditor(root, p, ("node", "Q"))
        def select(label):
            view.gear_kind.set(label)
            view.gear_kind.event_generate("<<ComboboxSelected>>")
            root.update()
        root.update()
        self.assertEqual(view.gear_kind.get(), "Automatsikring")
        select("Jordfeilbryter")
        self.assertEqual(view.obj["kind"], "rcd")
        self.assertNotIn("model", view.obj["data"])
        self.assertEqual(view.obj["data"]["tag"], "Q-L1")
        self.assertIn("residual_ma", view.fields.variables)
        self.assertNotIn("trip_a", view.fields.variables)
        changed = view.session.project
        self.assertNotIn("time_device_id", changed["edges"][1]["data"])
        self.assertTrue(all(route[2] is None for route in endpoint_routes(changed)))
        with TemporaryDirectory() as directory:
            path = Path(directory, "endret.voltverk")
            save_project(changed, path)
            self.assertEqual(load_project(path)["nodes"][1], view.obj)
        select("Automatsikring")
        self.assertEqual(view.obj["data"]["model"], "Test A")
        self.assertEqual(view.obj["data"]["rating"], 16)
        validate_project(view.session.project)
        select("Jordfeilautomat")
        self.assertEqual(view.obj["kind"], "breaker")
        self.assertIn("residual_ma", view.fields.variables)
        view.fields.variables["rating"].set("20")
        self.assertTrue(view.commit_fields())
        self.assertEqual(view.obj["data"]["device_class"], "Jordfeilautomat")
        view.cancel()
        self.assertEqual(p["edges"][1]["data"]["time_device_id"], "Q")
        # Older files had no dedicated kind for a residual-only device.
        import json
        from project import decode_project
        from equipment_library import validate_profile
        p["nodes"][1]["data"] = {"device_class": "RCCB", "rating": 25}
        loaded = decode_project(json.dumps(p))
        self.assertEqual(loaded["nodes"][1]["kind"], "rcd")
        self.assertEqual(loaded["nodes"][1]["data"], p["nodes"][1]["data"])
        self.assertEqual(validate_profile(p["nodes"][1])["kind"], "rcd")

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
