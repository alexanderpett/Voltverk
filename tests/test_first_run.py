"""Locale detection and native first-launch flows with synthetic projects only."""

from copy import deepcopy
import json
import os
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from app_settings import (AC_PRESET, IEC_PRESET, ProjectDefaults, edit_preferences,
                          initial_project, preferences)
from first_run import Welcome, proposed, setup
from localization import LANGUAGES, get_language, set_language, tr
from main import App
from project import example_project, validate_project
from standard_basis import project_basis


class RegionTests(unittest.TestCase):
    def test_first_use_only_proposes_supported_standards(self):
        for locale, language, country in (
                (None, "nb", "NO"), ("nn_NO", "nb", "NO"), ("no-NO", "nb", "NO"),
                ("en_NO", "en", "NO"), ("sv_SE.UTF-8", "sv", "SE"), ("da_DK", "da", "DK"),
                ("de-DE", "de", "DE"), ("de_AT", "de", "INT"), ("fr_CA", "en", "INT")):
            with self.subTest(locale=locale):
                defaults = proposed(None, locale)
                self.assertEqual((defaults["language"], defaults["country"]), (language, country))
                self.assertFalse(defaults["setup_complete"])
                project = initial_project(defaults)
                electrical = project["settings"]["defaults"]
                self.assertNotIn("language", electrical)
                self.assertNotIn("country", electrical)
                self.assertEqual(electrical["frequency"], 50)
                if country == "NO":
                    self.assertEqual(defaults["network"], AC_PRESET)
                    self.assertIn("NEK 400", project_basis(project)["standard"])
                else:
                    self.assertEqual(defaults["network"], IEC_PRESET)
                    self.assertEqual(project_basis(project)["standard"], "IEC 60364")
                    self.assertEqual((electrical["voltage"], electrical["earthing"]), (400, "TN-S"))
                validate_project(project)

    def test_upgrade_preserves_existing_profile_supply_and_view(self):
        saved = dict(standard_profile="custom", standard="Spec A; Spec B", network="690 V IT · 3L + PE",
                     frequency=60, layout="generator", grid=False, wheel_zoom=True, routing="direct")
        self.assertEqual(proposed(saved, "de_DE"), {**preferences(saved), "language": "de", "country": "DE"})
        damaged = preferences(dict(setup_complete="false", language={}, country=[]))
        self.assertEqual(damaged, preferences({}))


class WelcomeTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, get_language())
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        environment = patch.dict(os.environ, LOCALAPPDATA=folder.name)
        environment.start()
        self.addCleanup(environment.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)

    def choose(self, box, value):
        box.select(value)
        box.event_generate("<<ComboboxSelected>>")
        self.root.update()

    def language(self, region, code):
        region.language.current(tuple(LANGUAGES).index(code))
        region.language.event_generate("<<ComboboxSelected>>")
        self.root.update()

    def test_first_launch_saves_once_then_reopens_via_settings(self):
        def start(root, defaults):
            window = Welcome(root, defaults)
            window.after_idle(window.start.invoke)
            return window

        with patch("first_run.system_locale", return_value="de_DE"), patch("first_run.Welcome", start):
            app = App(self.root, first_start=True)
        self.root.update()
        self.assertEqual(get_language(), "de")
        self.assertEqual(project_basis(app.project)["standard"], "IEC 60364")
        settings = json.loads(app.preference_file.read_text(encoding="utf-8"))["program"]
        self.assertEqual(settings, app.preferences)
        self.assertTrue(settings["setup_complete"])
        with patch("first_run.Welcome", side_effect=AssertionError("Dialog reopened")):
            self.assertEqual(setup(self.root, settings), settings)
        app.switch(example_project())
        original = deepcopy(app.project)
        window = edit_preferences(app)
        self.choose(window.region.country, "NO")
        self.language(window.region, "en")
        self.assertEqual(window.defaults.network.code, AC_PRESET)
        self.assertEqual(window.defaults.norms.selected, "base")
        button = next(c for bar in window.winfo_children() for c in bar.winfo_children()
                      if isinstance(c, ttk.Button) and c.cget("text") == tr("Lagre innstillinger"))
        button.invoke()
        self.assertEqual(app.project, original)
        self.assertEqual(get_language(), "de")
        self.assertEqual(app.preferences["language"], "en")
        saved = json.loads(app.preference_file.read_text(encoding="utf-8"))["program"]
        self.assertEqual(saved, app.preferences)
        self.assertEqual(setup(self.root, saved)["country"], "NO")
        self.assertEqual(get_language(), "en")

    def test_skip_does_not_apply_preview_or_complete_setup(self):
        def skip(root, defaults):
            window = Welcome(root, defaults)
            window.after_idle(window.later.invoke)
            return window

        saved = dict(layout="generator", grid=False)
        with patch("first_run.system_locale", return_value="sv_SE"), patch("first_run.Welcome", skip):
            result = setup(self.root, saved)
        self.assertEqual(result, preferences(saved))
        self.assertFalse(result["setup_complete"])
        self.assertEqual(get_language(), "nb")

    def test_live_preview_and_reversible_country_changes_keep_explicit_choices(self):
        dialog = Welcome(self.root, proposed({}, "nb_NO"))
        self.root.update()
        self.choose(dialog.region.country, "SE")
        self.assertEqual(dialog.network.code, IEC_PRESET)
        self.assertEqual(dialog.profile.code, "iec")
        self.choose(dialog.region.country, "NO")
        self.assertEqual(dialog.network.code, AC_PRESET)
        self.assertEqual(dialog.profile.code, "base")
        self.choose(dialog.network, "48 V DC TN-S · L+ til jord (telekom)")
        self.choose(dialog.profile, "offshore")
        self.choose(dialog.region.country, "DK")
        dialog.frequency.set("nan")
        for code in LANGUAGES:
            self.language(dialog.region, code)
            self.assertEqual(dialog.heading.cget("text"), tr("Velkommen til Voltverk"))
            self.assertEqual(dialog.profile.code, "offshore")
            self.assertFalse(dialog.frequency.winfo_ismapped())
            self.assertFalse(dialog.frequency_label.winfo_ismapped())
        dialog.start.invoke()
        self.assertEqual(dialog.result["country"], "DK")
        self.assertEqual(dialog.result["layout"], "dc")
        self.assertEqual(dialog.result["network"], "48 V DC TN-S · L+ til jord (telekom)")
        project = ProjectDefaults(self.root, dialog.result).create("Synthetic")
        source = project["nodes"][0]["data"]
        self.assertEqual((source["voltage"], source["network_ground"]), (48, "positive"))
        self.assertNotIn("frequency", source)
        self.assertNotIn("frequency", project["settings"]["defaults"])
        validate_project(project)

    def test_check_custom_basis_and_frequency_without_altering_user_text(self):
        dialog = Welcome(self.root, proposed({}, "en_GB"))
        self.root.update()
        self.choose(dialog.profile, "custom")
        dialog.start.invoke()
        self.assertIsNone(dialog.result)
        dialog.custom.set("Norge; Spec B")
        dialog.frequency.set("-1")
        dialog.start.invoke()
        self.assertIsNone(dialog.result)
        self.language(dialog.region, "da")
        dialog.frequency.set("59,9")
        dialog.start.invoke()
        self.assertEqual(dialog.result["standard"], "Norge; Spec B")
        self.assertEqual(dialog.result["frequency"], 59.9)
        self.assertEqual(project_basis(initial_project(dialog.result))["standard"], "Norge; Spec B")
