"""Editing installed channel and trip unit data through both project editors."""
from copy import deepcopy
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from circuit_editor import CircuitEditor, gear_choices
from equipment_library import apply_equipment, supplied_profiles
from project import example_project, load_project, save_project
from test_electronic_devices import dc_fixture, preset
from vern_electronic import display_points


KEY = "node", "Q1"


class InstalledControls(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, LOCALAPPDATA=self.tmp.name, XDG_DATA_HOME=self.tmp.name)
        env.start()
        self.addCleanup(env.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("No graphical display")
        self.addCleanup(self.root.destroy)
        self.root.geometry("1024x750")
        self.errors = []
        self.root.report_callback_exception = lambda cls, err, tb: self.errors.append(err)
        self.root.update()

    def tearDown(self):
        self.root.update()
        self.assertFalse(self.errors)

    def dc(self, code="2905744", rating=.5):
        project, node = dc_fixture()
        node["data"] = apply_equipment(node, preset(code, rating))
        return project, node

    def choose(self, panel, key, value):
        combo = panel.widgets[key]
        combo.current(panel.fields[key].values.index(value))
        combo.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertFalse(self.errors)

    def test_channel_controls_follow_rating_and_survive_save_load(self):
        project, node = self.dc()
        node["data"].update(trip_s=.3, trip_ref="Previous evidence")
        original = deepcopy(project)
        ui = CircuitEditor(self.root, project, KEY)
        self.root.update()
        ui.tag.set("-F17")
        ui.fields.variables["description"].set("Pump 17")
        ui.fields.variables["state"].set("Av")
        for key, value in (("dc_channel", 5), ("dc_signal", "yes"), ("rating", 6)):
            self.choose(ui.fields.product_settings, key, value)
        controls = ui.fields.product_settings
        self.assertEqual(controls.fields["dc_channel"].text, "5")
        self.assertEqual(controls.fields["dc_signal"].text, "Ja")
        self.assertEqual(controls.fields["rating"].text, "6 A")
        self.assertIn("4,8 A", controls.notes)
        self.assertNotIn("ir_a", ui.fields.variables)
        self.assertNotIn("rating", ui.fields.variables)
        ui.accept()
        self.assertEqual(original, project)
        path = Path(self.tmp.name) / "pump.voltverk"
        save_project(ui.answer, path)
        reopened = load_project(path)
        data = reopened["nodes"][1]["data"]
        self.assertEqual((data["tag"], data["description"], data["state"]), ("-F17", "Pump 17", "open"))
        self.assertEqual(display_points(data)[0].current_a, 6.6)
        self.assertNotIn("trip_s", data)
        self.assertNotIn("trip_ref", data)
        ui = CircuitEditor(self.root, reopened, KEY)
        self.assertEqual(ui.fields.product_settings.fields["dc_channel"].current, 5)
        ui.accept()
        self.assertIsNone(ui.answer)

    def test_cancel_type_change_readonly_and_invalid_pending_edit(self):
        project, node = self.dc("2CDE601102R0110", 4)
        original = deepcopy(project)
        ui = CircuitEditor(self.root, project, KEY)
        self.root.update()
        ui.fields.variables["trip_s"].set("-1")
        self.choose(ui.fields.product_settings, "rating", 6)
        self.assertEqual(ui.fields.product_settings.widgets["rating"].get(), "4 A")
        self.assertEqual(ui.obj["data"]["rating"], 4)
        ui.fields.variables["trip_s"].set("")
        for key, value in (("dc_channel", 4), ("dc_battery_buffer", "yes"), ("rating", 6)):
            self.choose(ui.fields.product_settings, key, value)
        for old, new in (("electronic_dc", "mcb"), ("mcb", "electronic_dc")):
            ui.gear_kind.current(gear_choices(old).index(new))
            ui.gear_kind.event_generate("<<ComboboxSelected>>")
            self.root.update()
            self.assertEqual(ui.fields.product_settings is not None, new == "electronic_dc")
        self.assertEqual(ui.fields.product_settings.fields["dc_battery_buffer"].current, "yes")
        self.assertEqual(ui.obj["data"]["rating"], 6)
        ui.cancel()
        self.assertIsNone(ui.answer)
        self.assertEqual(original, project)
        ui = CircuitEditor(self.root, project, KEY, read_only=True)
        self.root.update()
        self.assertTrue(ui.fields.product_settings.widgets["rating"].instate(["disabled"]))
        self.choose(ui.fields.product_settings, "rating", 6)
        self.assertEqual(ui.obj["data"], node["data"])
        ui.cancel()

    def test_order_option_locks_current_and_iol_controls_are_product_specific(self):
        project, node = self.dc("2908716", 4)
        ui = CircuitEditor(self.root, project, KEY)
        self.root.update()
        self.choose(ui.fields.product_settings, "dc_contact", "NO2")
        self.choose(ui.fields.product_settings, "dc_fixed", "fixed")
        self.assertNotIn("rating", ui.fields.product_settings.widgets)
        self.assertIn("4 A", ui.fields.product_settings.notes)
        self.choose(ui.fields.product_settings, "dc_fixed", "adjustable")
        self.choose(ui.fields.product_settings, "rating", 6)
        self.assertEqual(ui.obj["data"]["dc_contact"], "NO2")
        ui.cancel()
        node["data"] = apply_equipment(node, preset("2910411", 4))
        ui = CircuitEditor(self.root, project, KEY)
        self.root.update()
        self.assertNotIn("dc_fixed", ui.fields.product_settings.widgets)
        self.choose(ui.fields.product_settings, "dc_startup", "off")
        self.choose(ui.fields.product_settings, "dc_channel_lock", "yes")
        ui.accept()
        data = ui.answer["nodes"][1]["data"]
        self.assertEqual((data["dc_startup"], data["dc_channel_lock"]), ("off", "yes"))

    def test_inspector_applies_in_one_reversible_action(self):
        from main import App

        project, node = self.dc("2CDE601102R0110", 4)
        node["data"].update(trip_s=.5, trip_ref="Old")
        app = App(self.root)
        app.switch(project)
        app.show_properties.set(True)
        app.select(KEY)
        self.root.update()
        panel = app.inspector
        self.choose(panel.product_settings, "rating", 6)
        panel.revert()
        self.assertEqual(panel.product_settings.widgets["rating"].get(), "4 A")
        panel._fields["tag"][1].set("-F08")
        self.choose(panel.product_settings, "dc_channel", 3)
        self.choose(panel.product_settings, "rating", 6)
        self.assertEqual(panel._fields["trip_s"][1].get(), "")
        self.assertEqual(app.item(KEY)["data"]["rating"], 4)
        self.assertTrue(panel.flush())
        edited = deepcopy(app.item(KEY)["data"])
        self.assertEqual((edited["tag"], edited["rating"], edited["dc_channel"]), ("-F08", 6, 3))
        self.assertNotIn("trip_s", edited)
        app.undo()
        self.assertEqual(app.item(KEY)["data"]["rating"], 4)
        self.assertEqual(app.item(KEY)["data"]["trip_s"], .5)
        app.redo()
        self.assertEqual(app.item(KEY)["data"], edited)

    def ac(self, code):
        project = example_project()
        node = project["nodes"][1]
        profile = next(p for p in supplied_profiles() if p["data"].get("order_code") == code)
        node["data"] = apply_equipment(node, profile)
        return project, node

    def test_eaton_installed_settings_allow_decimal_intermediate_values(self):
        project, node = self.ac("259077")
        node["data"].update(bound_ref="Previous setting")
        ui = CircuitEditor(self.root, project, KEY)
        self.root.update()
        self.assertNotIn("adjustable_ir", ui.fields.variables)
        self.assertTrue(ui.fields.widgets["magnetic_setting_a"].missing_input)
        ui.fields.variables["ir_a"].set("55,5")
        ui.fields.variables["magnetic_setting_a"].set("631")
        self.assertFalse(ui.commit_fields())
        ui.fields.variables["magnetic_setting_a"].set("472.5")
        ui.accept()
        data = ui.answer["nodes"][1]["data"]
        self.assertEqual((data["ir_a"], data["magnetic_setting_a"]), (55.5, 472.5))
        self.assertNotIn("bound_ref", data)

    def test_documented_ac_dials_follow_long_time_pickup_and_i2t(self):
        project, node = self.ac("C100N350FM")
        ui = CircuitEditor(self.root, project, KEY)
        self.root.update()
        self.assertNotIn("ir_a", ui.fields.variables)
        controls = ui.fields.product_settings
        self.assertTrue(controls.widgets["ir_a"].missing_input)
        self.assertTrue(controls.widgets["isd_a"].instate(["disabled"]))
        for key, value in (("ir_a", 1000), ("isd_a", 5000), ("short_delay_s", 0), ("short_i2t", "on"),
                           ("ir_a", 800), ("ii_a", "off")):
            self.choose(ui.fields.product_settings, key, value)
        controls = ui.fields.product_settings
        self.assertNotIn(0, controls.fields["short_delay_s"].values)
        self.assertEqual(controls.fields["isd_a"].current, 4000)
        ui.accept()
        data = ui.answer["nodes"][1]["data"]
        self.assertNotIn("short_delay_s", data)
        self.assertEqual((data["ii_a"], data["ir_a"]), ("off", 800))

    def test_inspector_keeps_independent_switch_choices_and_clears_dependent_pickup(self):
        from inspector import Inspector

        project, node = self.ac("C100N350FM")
        node["data"].update(ir_a=800, isd_a=4000, ii_a=10000, bound_ref="Former setting")
        saved, notices = [], []
        panel = Inspector(self.root, lambda key, name, data: saved.append(data), notices.append)
        panel.pack(fill="both", expand=True)
        panel.show(project, KEY, [])
        self.root.update()
        self.choose(panel.product_settings, "ir_a", None)
        self.assertTrue(panel.product_settings.widgets["isd_a"].instate(["disabled"]))
        self.assertEqual(panel._fields["bound_ref"][1].get(), "")
        self.assertIn("utløserdata", notices[-1])
        self.assertTrue(panel.flush())
        self.assertNotIn("isd_a", saved[0])
        self.assertNotIn("ir_a", saved[0])
        self.assertEqual(saved[0]["ii_a"], 10000)
