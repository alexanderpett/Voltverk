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

    def test_current_samples_and_manufacturer_scope(self):
        w = self.window()
        w.table.selection_set("B/C")
        w._pair_popup()
        self.root.update()
        self.assertEqual(w.samples.item("10000.0", "values")[1], "0,03")
        self.assertIn("Ik maks ved Q2", w.pair_text.get("1.0", "end"))
        other = next(i for i in w.samples.get_children() if i != "10000.0")
        w.samples.selection_set(other)
        w._read_sample()
        self.assertAlmostEqual(w.probe, float(other), places=4)
        w.table.selection_set("A/C")
        w._describe_pair()
        self.assertIn("mellomliggende vern", w.pair_text.get("1.0", "end"))
        w.cancel()

    def test_old_bound_hidden_on_dial_change_and_restored_on_revert(self):
        data = next(n["data"] for n in self.project["nodes"] if n["id"] == "Q3")
        data.update(
            bound_device_id="Q3",
            bound_i_min=5000,
            bound_i_max=10000,
            bound_t_s=0.21,
            bound_ref="Syntetisk eksempel",
            bound_conditions="AC 50 Hz",
        )
        w = self.window()
        self.assertTrue(w.series[0][1].limits)
        w.change_setting("tr_s", 8)
        self.assertFalse(w.series[0][1].limits)
        w.change_setting("tr_s", 4)
        self.assertTrue(w.series[0][1].limits)
        w.change_setting("tr_s", 8)
        w.accept()
        draft = next(n["data"] for n in w.answer["nodes"] if n["id"] == "Q3")
        self.assertIn("bound_invalidated_by", draft)
        self.assertNotIn("bound_device_id", draft)
        self.assertEqual(data["bound_device_id"], "Q3")

    def test_local_frequency_controls_drawn_evidence(self):
        w = self.window()
        w.context["terminal_by_device"]["Q2"]["frequency_hz"] = 400
        w._update_models()
        w._probe_update()
        self.assertTrue(w.series[0][1].bands)
        self.assertFalse(w.series[1][1].bands)
        self.assertTrue(w.series[2][1].bands)
        self.assertEqual(w.table.set("A/B", "delta"), "–")
        w.cancel()

    def test_single_view_tracks_focus_and_hatching_is_visual_only(self):
        w = self.window()
        self.assertTrue(w.canvas.find_withtag("transition"))
        self.assertTrue(w.canvas.find_withtag("conductor-limit"))
        w.change_view("single")
        w._focus_index(1)
        self.root.update()
        self.assertEqual(w.hidden, {"Q3", "Q1"})
        plotted = w.canvas.find_withtag("curve")
        self.assertTrue(plotted)
        self.assertTrue(all("B" in w.canvas.gettags(i) for i in plotted))
        self.assertTrue(w.canvas.find_withtag("legend"))
        self.assertIsNone(w.series[1][1].band_at(w.devices[1]["data"]["isd_a"]))
        ticks = [w.canvas.itemcget(i, "text") for i in w.canvas.find_withtag("tick")]
        self.assertIn("0,001", ticks)
        self.assertIn("10 000", ticks)
        w.change_view("series")
        w.show_load.set(False)
        w._draw()
        self.assertFalse(w.canvas.find_withtag("conductor-limit"))
        self.assertFalse(w.canvas.find_withtag("motor-start"))
        self.assertTrue(w.canvas.find_withtag("curve"))
        w.cancel()

    def test_c16_type_tests_display_precise_values_and_bound_semantics(self):
        example = EXAMPLE.with_name("Automatsikring-C16.voltverk")
        w = CoordinationWindow(self.root, load_project(example), ("node", "Q1"), self.profiles)
        self.root.update()
        self.assertEqual(w.test_table.get_children(), ("I1", "I2", "I3", "I4", "I5"))
        self.assertEqual(w.test_table.set("I1", "amp"), "18,08")
        self.assertEqual(w.test_table.set("I1", "time"), "3 600 < t")
        self.assertEqual(w.test_table.set("I5", "time"), "t < 0,1")
        self.assertTrue(w.canvas.find_withtag("mcb-test"))
        self.assertTrue(w.canvas.find_withtag("phase"))
        self.assertTrue(w.canvas.find_withtag("pe"))
        self.assertEqual(w.book.select(), str(w.test_page))
        w.test_table.selection_set("I2")
        w._read_test()
        self.assertEqual(w.probe, 23.2)
        self.assertIn("I1", w.tests["I2"].condition)
        self.assertEqual(w.test_table.set("I2", "amp"), "23,2")
        w.cancel()

    def test_nsx_probe_separates_graphic_transition_and_timing(self):
        project = load_project(EXAMPLE.with_name("NSX630N.voltverk"))
        w = CoordinationWindow(self.root, project, ("node", "Q3"), self.profiles)
        for amps, expected in (("5000", "0,02–0,08 s"), ("3150", "tid uavklart"), ("9000", "≤ 0,05 s")):
            w.cut.set(amps)
            w._probe_update()
            self.root.update()
            self.assertIn(expected, w.probe_result.get())
        self.assertTrue(w.canvas.find_withtag("graphic"))
        w.cancel()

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
