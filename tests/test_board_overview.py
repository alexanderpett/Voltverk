import os
import tkinter as tk
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from board_overview import board_summary, board_supply
from circuit_editor import CircuitEditor
from engineering import evaluate, resolve_settings
from project import load_project, new_project, save_project


def distribution():
    project = new_project("Øvingsfordeling")
    project["nodes"] = [
        dict(id="G1", kind="source", name="Forsyning", x=60, y=80,
             data=dict(system="AC3", voltage=230, frequency=50, earthing="IT", network_neutral="none")),
        dict(id="Q1", kind="breaker", name="Tilførselsvern", x=190, y=80, data=dict(rating=63, existing_a=0)),
        dict(id="T1", kind="board", name="Fordeling verksted", x=360, y=80,
             data=dict(existing_a=0, capacity=100, tag="T1")),
        dict(id="H1", kind="load", name="Varmeelement", x=560, y=80, data=dict(phase="L1-L2", kw=2.3, pf=1)),
    ]
    project["edges"] = [
        dict(id="F1", source="G1", target="Q1", data=dict(kind="wire")),
        dict(id="W1", source="Q1", target="T1", data=dict(kind="cable", area=16, length=50,
                                                           rho=.02, x_ohm_km=.08, iz=82)),
        dict(id="F2", source="T1", target="H1", data=dict(kind="wire")),
    ]
    return project


class BoardOverviewTests(unittest.TestCase):
    def test_selected_board_tracks_branch_and_partial_phase_totals(self):
        project = distribution()
        board = project["nodes"][2]

        def summary():
            rows = [r for r in evaluate(project) if (r["scope"], r["id"]) == ("node", "T1")]
            return dict(board_summary(rows, resolve_settings(project, "node", "T1")))

        self.assertEqual(summary()["Sammenlagret strøm"], "L1  10 A   L2  10 A   L3  0 A")
        project["nodes"][-1]["data"].update(phase="L2-L3", kw=4.6)
        self.assertEqual(summary()["Sammenlagret strøm"], "L1  0 A   L2  20 A   L3  20 A")
        self.assertEqual(summary()["Effektfaktor cos φ"], "1")
        del board["data"]["existing_a"]
        partial = summary()
        self.assertIn("Tegnet last alene", partial)
        self.assertEqual(partial["Belastningsstrøm Ib"], "Uavklart")
        self.assertNotIn("Sammenlagret strøm", partial)

    def test_feed_matches_device_cable_and_fault_at_board_not_cable_start(self):
        project = load_project(Path(__file__).resolve().parents[1] / "examples/Selektivitet.voltverk")
        rows = evaluate(project)
        first = dict(board_supply(project, "T1", rows))
        second = dict(board_supply(project, "T2", rows))
        self.assertEqual((first["Tilførselskabel"], first["Vern for tilførselskabel"], first["Innstilt strøm Ir"]),
                         ("W1", "Q1", "1000 A"))
        self.assertEqual((second["Tilførselskabel"], second["Strømføringsevne Iz"]), ("W2", "850 A"))
        self.assertEqual(first["Ik3p min"], "9,4793 kA")
        self.assertNotIn("Ik3p maks", first)
        next(n for n in project["nodes"] if n["id"] == "Q1")["data"]["state"] = "open"
        disconnected = dict(board_supply(project, "T1", evaluate(project)))
        self.assertNotIn("Innstilt strøm Ir", disconnected)
        self.assertNotIn("Ik3p min", disconnected)

    def test_no_ac_phase_or_apparent_power_on_dc_board(self):
        values = dict(board_summary([dict(key="capacity", status="pass", current_a=20, active_kw=2.2,
                                          apparent_kva=2.2, margin_a=10)], {"system": "DC"}))
        self.assertEqual(values, {"Belastningsstrøm Ib": "20 A", "Aktiv effekt P": "2,2 kW", "Strømreserve": "10 A"})


class BoardWindowTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.root.destroy)
        self.project = distribution()
        self.key = ("node", "T1")

    def open(self, project):
        window = CircuitEditor(self.root, project, self.key)
        self.root.update()
        return window

    def test_double_click_and_inspector_open_the_selected_distribution(self):
        from main import App
        with TemporaryDirectory() as directory, patch.dict(os.environ, LOCALAPPDATA=directory):
            app = App(self.root)
            app.project = self.project
            app.show_properties.set(True)
            app.toggle_properties()
            app.update_all()
            self.root.update()
            app.drawing.fit()
            self.root.update()
            board = self.project["nodes"][2]
            x, y = app.drawing._screen(board["x"], board["y"])
            opened = []
            def check(master, project, key, **options):
                window = CircuitEditor(master, project, key, **options)
                self.root.update()
                opened.append((key, window._tab()))
                window.cancel()
            with patch("circuit_editor.edit_circuit", check):
                app.drawing._double_click(SimpleNamespace(x=round(x), y=round(y), state=0))
                app.inspector.guide()
            self.assertEqual(opened, [(self.key, "Fordeling"), (self.key, "Fordeling")])
            app.inspector._fields["capacity"][1].set("60")
            for group in app.inspector._board_readouts:
                self.assertEqual([w["text"] for w in group.winfo_children()],
                                 ["Bruk endringene for å oppdatere resultatene."])

    def test_switching_system_updates_input_and_result_visibility_before_f5(self):
        window = self.open(self.project)
        form = window.fields
        def results():
            return {w["text"] for w in form.result_group.winfo_children()}
        self.assertIn("Tilsynelatende effekt S", results())
        form.variables["system"].set("DC · likestrøm")
        self.root.update()
        self.assertTrue({"frequency", "phase"} <= form.inactive)
        self.assertFalse(form.widgets["frequency"].winfo_ismapped())
        self.assertNotIn("Tilsynelatende effekt S", results())
        self.assertNotIn("Effektfaktor cos φ", results())
        form.variables["system"].set("Uspesifisert")
        self.root.update()
        self.assertNotIn("frequency", form.inactive)
        self.assertIn("Effektfaktor cos φ", results())
        window.cancel()

    def test_edit_recalculate_cancel_save_and_reopen(self):
        before = deepcopy(self.project)
        window = self.open(self.project)
        variables = window.fields.variables
        self.assertEqual([window.book.tab(t, "text") for t in window.book.tabs()], ["Fordeling", "Avansert"])
        self.assertIn("230 V", window.fields.widgets["voltage"].field_advice().prompt)
        self.assertFalse(window.fields.values())
        variables["board_temperature_c"].set("-2,5")
        variables["description"].set("Varmefordeling")
        variables["board_operator"].set("Sakkyndig eller instruert person")
        variables["capacity"].set("80")
        window.calculate()
        values = {str(w["text"]) for w in window.fields.result_group.winfo_children()}
        self.assertIn("70 A", values)
        self.assertEqual(self.project, before)
        window.cancel()
        self.assertIsNone(window.answer)
        window = self.open(self.project)
        self.assertEqual(window.fields.variables["board_temperature_c"].get(), "")
        window.fields.variables["description"].set("Reservefordeling")
        window.fields.variables["board_temperature_c"].set("38,5")
        window.fields.variables["board_operator"].set("Ikke-sakkyndig person")
        window.accept()
        with TemporaryDirectory() as directory:
            path = Path(directory, "fordeling.voltverk")
            save_project(window.answer, path)
            saved = load_project(path)
        data = saved["nodes"][2]["data"]
        self.assertEqual((data["board_temperature_c"], data["board_operator"]), (38.5, "ordinary"))
        self.assertNotIn("ambient_temp", resolve_settings(saved, "edge", "F2"))
        reopened = self.open(saved)
        self.assertEqual(reopened.fields.variables["description"].get(), "Reservefordeling")
        self.assertEqual(reopened.fields.variables["board_temperature_c"].get(), "38,5")
        reopened.cancel()
