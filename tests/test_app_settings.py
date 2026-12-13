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
from localization import get_language, set_language, tr
from main import App
from project import example_project, validate_project
from project_options import activate_scenario, edit_basis, edit_scenarios
from ups_operation import operating_mode


def walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)


def button(parent, label):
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

    def test_localized_project_defaults_and_scenario_identity(self):
        self.addCleanup(set_language, get_language())
        set_language("en")
        self.app.preferences = preferences(dict(frequency=60, language="en"))
        self.app.new()
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        self.assertEqual(dialog.title(), "New project")
        form = dialog.defaults
        form.layout.select("dc")
        form._layout_changed()
        dc = form.create("Lagre")
        self.assertEqual(dc["name"], "Lagre")
        self.assertNotIn("frequency", dc["nodes"][0]["data"])
        self.assertNotIn("frequency", dc["settings"]["defaults"])
        form.layout.select("network")
        form._layout_changed()
        button(dialog, tr("Opprett prosjekt")).invoke()
        project = self.app.project
        self.assertEqual(project["settings"]["defaults"]["frequency"], 60)
        self.assertEqual(project["nodes"][0]["data"]["frequency"], 60)
        self.assertEqual(project["nodes"][0]["data"]["network_profile"], AC_PRESET)
        name = tr("Grunnstilling")
        project["nodes"].append(dict(id="U1", name="Lagre", kind="ups", x=10, y=0, data={}))
        project["settings"]["scenarios"] = {name: {"G1": "open"}}
        window = edit_scenarios(self.app)
        self.assertNotEqual(window.choice.get(), name)
        window.choice.current(1)
        window.choice.event_generate("<<ComboboxSelected>>")
        window.filter.current(2)
        window.filter.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(window.tree.get_children(), ("U1",))
        self.assertEqual(window.tree.item("U1", "text"), "Lagre")
        self.assertEqual(window.tree.set("U1", "state"), tr("Velg driftsform"))
        window.tree.selection_set("U1")
        self.root.update()
        button(window, tr("Via bypass")).invoke()
        button(window, tr("Bruk scenario")).invoke()
        self.assertEqual(project["settings"]["scenario"], name)
        self.assertEqual(project["settings"]["scenarios"], {name: {"G1": "open", "U1": "ups_bypass"}})

    def test_localized_project_basis_validates_network_fields(self):
        self.addCleanup(set_language, get_language())
        set_language("de")
        self.app.switch(initial_project(dict(frequency=60)))
        edit_basis(self.app)
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        book = next(w for w in walk(dialog) if isinstance(w, ttk.Notebook))
        book.select(1)
        widgets = {w.winfo_name(): w for w in walk(dialog)}
        system, frequency = widgets["system"], widgets["frequency"]
        self.assertEqual(system.code, "AC3")
        system.select("DC")
        self.root.update()
        self.assertFalse(frequency.winfo_ismapped())
        system.select("AC1")
        self.root.update()
        self.assertTrue(frequency.winfo_ismapped())
        frequency.set("0")
        with patch("project_options.messagebox.showerror") as error:
            button(dialog, tr("Bruk")).invoke()
            self.assertIn(tr("Frekvens (Hz)"), error.call_args.args[1])
        self.assertEqual(self.app.project["settings"]["defaults"]["system"], "AC3")
        frequency.set("60")
        button(dialog, tr("Bruk")).invoke()
        self.assertEqual(self.app.project["settings"]["defaults"]["system"], "AC1")
