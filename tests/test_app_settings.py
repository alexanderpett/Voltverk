"""Per-user settings, electrical defaults, and staged operating scenarios."""
from copy import deepcopy
import json
import os
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from app_settings import AC_PRESET, DC_PRESET, LAYOUTS, edit_preferences, initial_project, preferences
from engineering import state_of
from main import App
from project import example_project, validate_project
from project_options import activate_scenario, edit_scenarios
from ups_operation import operating_mode


def button(parent, label):
    def walk(widget):
        for child in widget.winfo_children():
            yield child
            yield from walk(child)

    return next(w for w in walk(parent) if isinstance(w, ttk.Button) and w.cget("text") == label)


class DefaultsTests(unittest.TestCase):
    def test_first_use_and_damaged_saved_preferences(self):
        standard = initial_project(None)
        self.assertEqual(standard["nodes"], [])
        self.assertEqual(standard["settings"]["defaults"],
                         dict(system="AC3", earthing="IT", frequency=50, voltage=230, standard_profile="base"))
        self.assertEqual(initial_project(dict(frequency="nan", network=[], layout=42, standard_profile={})),
                         standard)
        self.assertEqual(preferences(dict(standard_profile="custom"))["standard_profile"], "base")
        self.assertFalse(preferences(dict(wheel_zoom="false"))["wheel_zoom"])
        dc = initial_project(dict(network=DC_PRESET, frequency=60))
        self.assertEqual(dc["settings"]["defaults"]["system"], "DC")
        self.assertNotIn("frequency", dc["settings"]["defaults"])


class SettingsWindowTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = patch.dict(os.environ, LOCALAPPDATA=folder.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app = App(self.root)
        self.root.update()

    def test_settings_apply_only_to_future_projects_and_save_navigation(self):
        self.app.switch(example_project())
        before = deepcopy(self.app.project)
        window = edit_preferences(self.app)
        window.defaults.network.set("690 V IT · 3L + PE")
        window.defaults.frequency.set("60")
        window.defaults.layout.set(LAYOUTS["generator"])
        window.wheel.current(1)
        window.route.current(1)
        window.snap.set(False)
        button(window, "Lagre innstillinger").invoke()
        self.assertEqual(before, self.app.project)
        self.assertFalse(self.app.history)
        prefs = json.loads(self.app.preference_file.read_text(encoding="utf-8"))["program"]
        self.assertEqual(self.app.drawing.preferences, prefs)
        self.assertEqual(prefs["routing"], "direct")
        self.assertTrue(prefs["wheel_zoom"])
        self.assertFalse(prefs["snap"])
        self.app.new()
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        button(dialog, "Opprett prosjekt").invoke()
        source, board = self.app.project["nodes"]
        self.assertEqual(board["kind"], "board")
        self.assertEqual(source["data"]["source_type"], "generator")
        self.assertEqual(source["data"]["voltage"], 690)
        self.assertEqual(source["data"]["frequency"], 60)
        validate_project(self.app.project)

    def test_dc_ac_switch_hides_frequency_and_invalid_values_are_atomic(self):
        dialog = edit_preferences(self.app)
        self.root.update()
        form = dialog.defaults
        form.frequency.set("0")
        button(dialog, "Lagre innstillinger").invoke()
        self.assertTrue(dialog.winfo_exists())
        form.layout.set(LAYOUTS["dc"])
        form.layout.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertFalse(form.frequency.winfo_ismapped())
        project = form.create("Likestrøm")
        self.assertNotIn("frequency", project["settings"]["defaults"])
        self.assertNotIn("frequency", project["nodes"][0]["data"])
        self.assertEqual(project["nodes"][0]["data"]["source_type"], "dc")
        form.network.set(AC_PRESET)
        form.network.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertTrue(form.frequency.winfo_ismapped())
        self.assertEqual(form.layout.get(), LAYOUTS["network"])
        button(dialog, "Avbryt").invoke()
        self.assertEqual(self.app.preferences, preferences({}))

    def test_scenario_states_ups_cancel_and_undo(self):
        project = example_project()
        project["nodes"].append(dict(id="U1", name="UPS", kind="ups", x=10, y=0, data={}))
        project["settings"]["scenarios"] = {"Reserve": {"Q1": "open", "U1": "ups_normal"}}
        self.app.switch(project)
        original = deepcopy(project)
        window = edit_scenarios(self.app)
        window.choice.current(1)
        window.choice.event_generate("<<ComboboxSelected>>")
        self.root.update()
        window.tree.selection_set("Q1")
        self.root.update()
        button(window, "Lukk / koble inn").invoke()
        button(window, "Avbryt").invoke()
        self.assertEqual(project, original)
        self.assertTrue(activate_scenario(self.app, "Reserve"))
        self.assertTrue(self.app.checking)
        self.assertEqual(self.app.ribbon.scenario.get(), "Reserve")
        self.assertEqual(state_of(project, project["nodes"][1]), "open")
        window = edit_scenarios(self.app)
        window.tree.selection_set("Q1")
        self.root.update()
        button(window, "Følg grunnstilling").invoke()
        window.tree.selection_set("U1")
        self.root.update()
        button(window, "Via bypass").invoke()
        button(window, "Bruk scenario").invoke()
        self.assertNotIn("Q1", project["settings"]["scenarios"]["Reserve"])
        self.assertEqual(operating_mode(project, project["nodes"][-1]), "ups_bypass")
        self.app.undo()
        self.app.undo()
        self.assertEqual(self.app.project, original)
        self.assertEqual(self.app.ribbon.scenario.get(), "Grunnstilling")
        self.assertFalse(activate_scenario(self.app, "Finnes ikke"))
