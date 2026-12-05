import copy
import tkinter as tk
import unittest
from pathlib import Path

from coordination_ui import CoordinationWindow, probe_current
from equipment_library import supplied_profiles
from project import load_project
from time_current import edit_coordination

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "Selektivitet.voltverk"


class CoordinationLive(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.root.destroy)
        self.root.geometry("900x640")
        self.project = load_project(EXAMPLE)
        self.profiles = supplied_profiles()

    def window(self, read_only=False):
        win = CoordinationWindow(
            self.root, self.project, ("node", "Q3"), self.profiles, read_only=read_only
        )
        win.geometry("940x595")
        win.cut.set("10 kA")
        win._probe_update()
        self.root.update()
        return win

    def test_series_and_probe_track_two_draft_dials(self):
        old = copy.deepcopy(self.project)
        w = self.window()
        self.assertEqual([n["id"] for n in w.devices], ["Q3", "Q2", "Q1"])
        self.assertAlmostEqual(probe_current("10,0 kA"), 10000.0)
        self.assertEqual(w.table.set("A/B", "delta"), "0,06")
        self.assertEqual(w.table.set("B/C", "delta"), "0,03")
        self.assertGreater(w.canvas.winfo_width(), 500)
        self.assertTrue(w.canvas.find_withtag("curve"))
        self.assertTrue(w.canvas.find_withtag("motor-start"))
        self.assertTrue(w.canvas.find_withtag("probe"))
        # Adjust the short-time delay of the middle device via its actual combobox.
        w._focus_index(1)
        delay = w.settings["short_delay_s"]
        delay.set("0,4 s")
        delay.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(w.table.set("A/B", "delta"), "0,27")
        w._focus_index(0)
        w.change_setting("ir_a", 504.0)
        self.assertEqual(w.devices[0]["data"]["isd_a"], 1512.0)
        self.assertEqual(self.project, old)
        w.accept()
        self.assertIsNotNone(w.answer)
        self.assertEqual(self.project, old)
        self.assertEqual(
            next(n["data"]["short_delay_s"] for n in w.answer["nodes"] if n["id"] == "Q2"), 0.4
        )

    def test_read_only_cancel_scenario_and_no_implied_settings(self):
        w = self.window(read_only=True)
        self.assertEqual(str(w.settings["ir_a"].cget("state")), "disabled")
        w.change_setting("ir_a", 504)
        w.cancel()
        self.assertIsNone(w.answer)
        q3 = next(n for n in self.project["nodes"] if n["id"] == "Q3")
        for k in ("ir_a", "isd_a", "tr_s", "short_delay_s", "ii_a", "short_i2t"):
            q3["data"].pop(k, None)
        w = self.window()
        self.assertFalse(w.series[0][1].bands)
        w.trial_defaults()
        self.assertTrue(w.series[0][1].bands)
        w.scenario_picker.current(0)
        w._change_scenario()
        w.cut.set("tekst")
        w._probe_update()
        self.assertIsNone(w.probe)
        self.assertIn("positiv", w.pair_summary.cget("text"))
        w.cancel()
        self.assertIsNone(w.answer)
        self.assertNotIn("ir_a", q3["data"])

    def test_modal_restores_parent_grab_after_closing(self):
        parent = tk.Toplevel(self.root)
        parent.update()
        parent.grab_set()

        def cancel():
            next(w for w in parent.winfo_children() if isinstance(w, CoordinationWindow)).cancel()

        parent.after(100, cancel)
        result = edit_coordination(parent, self.project, ("node", "Q3"), self.profiles)
        self.assertIsNone(result)
        self.assertEqual(parent.grab_current(), parent)
