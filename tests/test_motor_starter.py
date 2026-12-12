"""Synthetic starter drawer workflows and isolation of control data from fault evidence."""
import json
import tkinter as tk
import unittest
from unittest.mock import patch

from editor_actions import graph_fragment, paste_fragment
from motor_starter import (
    ABB, DIRECT, FEEDER, SCHNEIDER, SIEMENS, SIEMENS_MCC, DrawerDialog,
    controller_for, create_drawer, edit_controller, open_starter,
)
from project import decode_project, example_project, new_project, load_project


def starter(**changes):
    values = dict(profile=ABB, mode=DIRECT, course="-F04", protection="Smeltesikring",
                  current_a="12,3", power_kw="7,2", pf="0,87", trip_class="10", sensing="Direkte")
    return dict(values, **changes)


class TestMotorDrawer(unittest.TestCase):
    def test_demonstration_has_three_independent_drawers_and_a_common_supply(self):
        from pathlib import Path
        from engineering import active_edges, evaluate
        from editor_actions import next_course_number

        model = load_project(Path(__file__).resolve().parents[1] / "examples" / "Motortavle.voltverk")
        self.assertEqual(next_course_number(model, "T1"), "-F04")
        units = [n for n in model["nodes"] if n["kind"] == "contactor"]
        self.assertEqual([n["data"]["motor_controller"]["profile"] for n in units],
                         [ABB, SIEMENS_MCC, SCHNEIDER])
        for scenario, tags in (("", {"M1", "M2", "E3"}), ("Vedlikehold av pumpe", {"M1", "E3"}),
                               ("Kun ventilasjon", {"M1"})):
            model["settings"]["scenario"] = scenario
            supplied = {e["target"] for e in active_edges(model) if e["data"]["kind"] == "cable"}
            self.assertEqual({n["data"]["tag"] for n in model["nodes"] if n["id"] in supplied}, tags)
            self.assertTrue(evaluate(model))

    def test_native_chain_and_controller_settings_survive_round_trip(self):
        initial = example_project()
        made, uid = create_drawer(initial, starter(external="Ja", external_ma=300, external_s=0.4), "T1")
        self.assertEqual(initial, example_project())
        stored = decode_project(json.dumps(made))
        breaker, contactor, load = stored["nodes"][-3:]
        self.assertEqual([n["kind"] for n in (breaker, contactor, load)], ["breaker", "contactor", "motor"])
        self.assertEqual([e["data"]["kind"] for e in stored["edges"][-3:]], ["wire", "wire", "cable"])
        self.assertEqual([e["source"] for e in stored["edges"][-3:]], ["T1", breaker["id"], uid])
        self.assertEqual(breaker["data"]["device_class"], "Smeltesikring")
        self.assertEqual(load["data"]["kw"], 7.2)
        self.assertEqual(load["data"]["pf"], 0.87)
        self.assertEqual(contactor["data"]["motor_controller"]["external_ma"], 300)
        for item in (breaker, contactor, load, *stored["edges"][-3:]):
            self.assertEqual(controller_for(stored, item)["id"], uid)
            self.assertNotIn("rating", item["data"])
            self.assertNotIn("trip_s", item["data"])
            self.assertNotIn("residual_ma", item["data"])

    def test_copy_and_partial_selection_are_independent(self):
        project, first_id = create_drawer(new_project(), starter(mode=FEEDER))
        self.assertEqual(project["nodes"][-1]["kind"], "load")
        selected = [("node", node["id"]) for node in project["nodes"]]
        paste_fragment(project, graph_fragment(project, selected))
        duplicate = controller_for(project, project["nodes"][-1])
        self.assertNotEqual(duplicate["id"], first_id)
        edited = edit_controller(project, duplicate["id"], dict(profile=SIEMENS, current_a="14,2", course="-F05"))
        self.assertEqual([n["data"]["course_no"] for n in edited["nodes"]], ["-F04"] * 3 + ["-F05"] * 3)
        self.assertEqual([e["data"]["course_no"] for e in edited["edges"]], ["-F04"] * 2 + ["-F05"] * 2)
        self.assertEqual(controller_for(edited, edited["nodes"][-1])["data"]["motor_controller"]["profile"], SIEMENS)
        self.assertEqual(controller_for(edited, edited["nodes"][0])["data"]["motor_controller"]["profile"], ABB)
        paste_fragment(edited, graph_fragment(edited, [selected[0]]))
        self.assertIsNone(controller_for(edited, edited["nodes"][-1]))

    def test_limits_unknowns_and_rejected_assemblies(self):
        initial = new_project()
        for invalid in (dict(current_a="nan"), dict(current_a="64"), dict(profile=SCHNEIDER, current_a="8,1"),
                        dict(locked_s="-0,1"), dict(pf="1.03"), dict(course="")):
            with self.assertRaises(ValueError):
                create_drawer(initial, starter(**invalid))
        self.assertEqual(initial, new_project())
        for profile in (ABB, SIEMENS, SIEMENS_MCC, SCHNEIDER):
            project, _ = create_drawer(initial, starter(profile=profile, current_a="", sensing="Ekstern strømtrafo"))
            self.assertNotIn("current_a", project["nodes"][1]["data"]["motor_controller"])
        dc = example_project()
        dc["nodes"][0]["data"]["system"] = "DC"
        with self.assertRaisesRegex(ValueError, "vekselstrømsfordeling"):
            create_drawer(dc, starter(), "T1")


class TestMotorDrawerUI(unittest.TestCase):
    def test_create_edit_switch_profile_cancel_and_undo(self):
        from main import App
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        app = App(root)
        self.addCleanup(app.end_session)
        app.switch(example_project())
        app.select(("node", "T1"))
        root.update()

        def add_dialog(dialog):
            self.assertIsInstance(dialog, DrawerDialog)
            self.assertEqual(dialog.fields["course"].get(), "-F01")
            dialog.fields["current_a"].set("7,8")
            dialog.fields["ptc"].set("Varsel")
            dialog.fields["profile"].set(SCHNEIDER)
            self.assertEqual(dialog.fields["bus"].get(), "Modbus")
            self.assertNotEqual(dialog.fields["ptc"].get(), "Varsel")
            dialog.fields["profile"].set(ABB)
            self.assertEqual(dialog.fields["ptc"].get(), "Varsel")
            dialog.fields["external"].set("Ja")
            dialog.fields["external_ma"].set("300")
            dialog.confirm.invoke()

        with patch.object(root, "wait_window", side_effect=add_dialog):
            open_starter(app)
        current = app.item()
        self.assertEqual(current["kind"], "contactor")
        self.assertEqual(current["data"]["motor_controller"]["external_ma"], 300)
        self.assertEqual(len(app.history), 1)
        with patch.object(root, "wait_window", side_effect=lambda d: d.destroy()):
            open_starter(app)
        self.assertEqual(len(app.history), 1)

        def edit_dialog(dialog):
            dialog.fields["external"].set("Nei")
            dialog.confirm.invoke()

        with patch.object(root, "wait_window", side_effect=edit_dialog):
            open_starter(app)
        self.assertNotIn("external_ma", app.item()["data"]["motor_controller"])
        app.undo()
        self.assertEqual(app.item()["data"]["motor_controller"]["external_ma"], 300)
        app.undo()
        self.assertEqual(app.project, example_project())
