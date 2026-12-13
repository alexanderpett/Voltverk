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

    def test_confirmed_pair_uses_local_voltage_only_at_its_own_breaker(self):
        from math import sqrt
        from protection_picker import Screening
        from test_endpoint_protection import circuit, edge, node, PROFILES

        p = circuit("AC3")
        q = p["nodes"][1]
        q["data"]["phase"] = p["edges"][1]["data"]["phase"] = "L1-N"
        p["nodes"].append(node("Main", "breaker", **copy.deepcopy(PROFILES["ABB-S203-C40"])))
        p["edges"][0]["source"] = "Main"
        p["edges"].append(edge("entry", "G", "Main"))
        w = CoordinationWindow(self.root, p, ("edge", "wire-end"), self.profiles)
        terminal = w.context["terminal_by_device"]
        self.assertEqual(terminal["Q"], Screening(p, q).context["terminal_by_device"]["Q"])
        self.assertEqual((terminal["Q"]["system"], terminal["Q"]["fault_type"]), ("AC1", "LN"))
        self.assertAlmostEqual(w.plot_sources[0]["voltage_v"], 400 / sqrt(3))
        self.assertEqual(len(w.series[0][1].mcb_tests), 5)
        self.assertTrue(w.series[0][1].bands)
        self.assertEqual((terminal["Main"]["system"], w.plot_sources[1]["voltage_v"]), ("AC3", 400))
        self.assertTrue(w.series[1][1].bands)
        # A conflicting assignment cannot borrow that confirmed pair.
        w.draft["edges"][1]["data"]["phase"] = "L2-N"
        w._load_context()
        self.assertEqual(w.context["system"], "AC3")
        self.assertFalse(w.series[0][1].mcb_tests)
        self.assertFalse(w.series[0][1].bands)
        w.cancel()

    def test_certified_time_tracks_engine_scope_and_preserves_product_curve(self):
        from test_protection_picker import fixture

        p, q, cable, _, _ = fixture()
        cable.update(time_method="certified_range", time_fault_kind="3P", time_source_ref="Strømstudie")
        q["data"].update(
            bound_device_id="q", bound_fault_kind="3P", bound_system="AC3", bound_setting_a=40,
            bound_voltage=400, bound_hz=50, bound_i_min=1000, bound_i_max=5500, bound_t_s=.07,
            bound_ref="Prøverapport", bound_conditions="50 Hz",
        )
        w = CoordinationWindow(self.root, p, ("node", "q"), self.profiles)

        def readout():
            w.cut.set("2000")
            w._probe_update()
            w._draw()
            return w.probe_result.get()

        self.assertIn("0,07", readout())
        source = w.draft["nodes"][0]["data"]
        data = w.draft["nodes"][1]["data"]
        edge = w.draft["edges"][1]["data"]
        for obj, key, value in (
            (source, "frequency", 60), (data, "bound_setting_a", 32), (data, "bound_voltage", 230),
            (data, "bound_device_id", "x"), (data, "bound_system", "AC1"), (data, "bound_i_max", 5000),
            (edge, "time_fault_kind", "LL"), (edge, "time_case", "Reserve"), (edge, "time_source_ref", ""),
        ):
            with self.subTest(key=key):
                old = obj[key]
                obj[key] = value
                w._load_context()
                self.assertEqual(next(r["status"] for r in w.checks if r["key"] == "time" and r["id"] == "a"),
                                 "pending")
                self.assertFalse(w.series[0][1].limits)
                self.assertNotIn("0,07", readout())
                self.assertTrue(w.series[0][1].bands)
                obj[key] = old
        w._load_context()
        self.assertIn("0,07", readout())
        self.assertEqual(p["nodes"][0]["data"]["frequency"], 50)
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
        self.assertIn("ikke verifisert", w.series[0][1].limits[0].name)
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

    def test_cable_readout_follows_draft_ir_and_upstream_focus(self):
        edge = next(e for e in self.project["edges"] if e["id"] == "W3")
        edge["data"]["iz"] = 550
        w = self.window()
        head, value = w.cables.cells["protection"]
        self.assertEqual(w.cables.selected, "W3")
        self.assertIn("Avvik", head.cget("text"))
        self.assertIn("Ir 630 · Iz 550 A", value.cget("text"))
        self.assertEqual(w.cable_context["iz_a"], 550)
        w.change_setting("ir_a", 504)
        self.assertIn("Innenfor", head.cget("text"))
        self.assertIn("Ir 504", value.cget("text"))
        w._focus_index(1)
        self.assertEqual(w.cables.selected, "W2")
        self.assertIn("Vern Q2", w.cables.scope.cget("text"))
        self.assertIn("Ir 800", value.cget("text"))
        w._focus_index(0)
        w.change_setting("ir_a", 630)
        self.assertIn("Avvik", head.cget("text"))
        w.cables.more.invoke()
        self.assertEqual(w.book.select(), str(w.source_page))
        self.assertIn("Ir overstiger korrigert Iz", w.source_text.get("1.0", "end"))
        self.assertTrue(w.canvas.find_withtag("continuous-rating"))
        w.cancel()

    def test_specific_cable_keeps_load_and_i2_separate_on_another_branch(self):
        p = load_project(EXAMPLE.with_name("Automatsikring-C16.voltverk"))
        other = copy.deepcopy(p["edges"][-1])
        other.update(id="W2", target="L2")
        other["data"].update(tag="W2", iz=12)
        p["edges"].append(other)
        p["nodes"].append(dict(id="L2", name="L2", kind="load", data={}, x=0, y=0))
        w = CoordinationWindow(self.root, p, ("edge", "W1"), self.profiles)
        self.root.update()
        self.assertEqual(w.cables.selected, "W1")
        self.assertIn("øvrige kabler med avvik: 1", w.cables.scope.cget("text"))
        i2_head, i2 = w.cables.cells["i2"]
        self.assertIn("Innenfor", i2_head.cget("text"))
        self.assertIn("23,2 A / 1,45 × Iz 34,8 A", i2.cget("text"))
        w.cables.choice.current(w.cables.cable_ids.index("W2"))
        w.cables.choice.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertIn("Avvik", i2_head.cget("text"))
        self.assertIn("17,4 A", i2.cget("text"))
        self.assertEqual(w.cables.selected, "W2")
        self.assertIn("IB – · In 16 · Iz 12 A", w.cables.cells["protection"][1].cget("text"))
        self.assertIsNone(w.cable_context["load_a"])
        self.assertEqual(w.cable_context["iz_a"], 12)
        self.assertTrue(all("W2" in limit["label"] for limit in w.cable_context["conductor_limits"]))
        w.cancel()

    def test_energy_and_skipped_controls_keep_engine_status_and_units(self):
        from engineering import evaluate

        p = load_project(EXAMPLE.with_name("Automatsikring-C16.voltverk"))
        rows = evaluate(p)
        # Use two opposed reported statuses to exercise the presentation of
        # limits and let-through energy without duplicating a manufacturer model.
        for row in rows:
            if row["scope"] == "edge" and row["id"] == "W1":
                if row["key"] == "adiabatic":
                    row.update(actual=400000, limit=327184, status="fail", detail="Kilde for faseleder")
                if row["key"] == "pe_adiabatic":
                    row.update(actual=None, limit=193600, status="pending", detail="PE-energien mangler")
        from unittest.mock import patch
        with patch("engineering.evaluate", return_value=rows):
            w = CoordinationWindow(self.root, p, ("edge", "W1"), self.profiles, read_only=True)
        self.root.update()
        self.assertIn("Avvik", w.cables.cells["adiabatic"][0].cget("text"))
        self.assertIn("400 000 / k²S² 327 184 A²s", w.cables.cells["adiabatic"][1].cget("text"))
        self.assertIn("Uavklart", w.cables.cells["pe_adiabatic"][0].cget("text"))
        self.assertIn("I²t – / k²S² 193 600", w.cables.cells["pe_adiabatic"][1].cget("text"))
        w.cancel()
        p["settings"]["scenarios"]["Frakoblet"] = {"Q1": "open"}
        w = CoordinationWindow(self.root, p, ("edge", "W1"), self.profiles)
        w.scenario_picker.current(w.scenario_values.index("Frakoblet"))
        w._change_scenario()
        self.assertEqual(w.cables.selected, "W1")
        self.assertTrue(all("Utelatt" in h.cget("text") for h, _ in w.cables.cells.values()))
        self.assertIsNone(w.cable_context["iz_a"])
        w.cancel()

    def test_open_uses_current_area_rules_after_standard_or_legacy_settings_change(self):
        from engineering import evaluate
        project = load_project(EXAMPLE.with_name("Automatsikring-C16.voltverk"))
        old_rows = evaluate(project)
        self.assertEqual(next(r["status"] for r in old_rows if r["id"] == "W1" and r["key"] == "i2"), "pass")
        project["settings"]["defaults"] = {"standard": ["Eldre prosjektgrunnlag"]}
        project["settings"]["branches"] = {"Q1": {"standard_profile":"quarters", "i2_factor":.8,
                                                   "i2_rule_ref":"BK-24 overlast"}}
        model_before = copy.deepcopy(project)
        w = CoordinationWindow(self.root, project, ("edge","W1"), self.profiles, old_rows, read_only=True)
        self.root.update()
        actual = next(r for r in evaluate(project) if r["id"] == "W1" and r["key"] == "i2")
        shown = w.cable_values["W1"]["i2"][0]
        for key in ("standard","standard_source","criterion_reference","criterion_source","status","limit"):
            self.assertEqual(shown.get(key), actual.get(key))
        self.assertIn("Avvik", w.cables.cells["i2"][0].cget("text"))
        self.assertIn("BK-24 overlast", "\n".join(w.cables.details))
        self.assertEqual(project, model_before)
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
