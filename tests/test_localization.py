"""Translation contributions are checked without changing any project files."""
import ast
import copy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

import localization as loc


class DictionaryTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(loc.set_language, loc.get_language())

    def test_translations_cover_the_same_phrases_and_parameters(self):
        root = loc.DIRECTORY.parent
        literals = {"Fil", "Vis", "Hjelp", "Kom i gang", "Kontrollresultater", "Enlinjeskjema",
                    "Innstillinger", "Hendelsesenergi", "Lagre som…", "Avbryt", "Koble til Copilot"}
        for path in root.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_bytes())):
                if (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr"
                        and node.args and isinstance(node.args[0], ast.Constant)):
                    literals.add(node.args[0].value)
        keys = None
        for code in loc.LANGUAGES:
            if code == "nb":
                continue
            with self.subTest(code=code):
                phrases = loc.read_dictionary(loc.DIRECTORY / f"{code}.csv", code)
                self.assertFalse(literals - phrases.keys(), sorted(literals - phrases.keys()))
                if keys is not None:
                    self.assertSetEqual(keys, set(phrases))
                keys = set(phrases)

    def test_bad_translations_and_missing_language_revert_to_source(self):
        loc.set_language("../en")
        self.assertEqual(loc.get_language(), "nb")
        loc.set_language("de")
        self.assertEqual(loc.tr("Verdien {number}", number=8), "Verdien 8")
        self.assertEqual(loc.tr("Navn fra prosjektet {x}"), "Navn fra prosjektet {x}")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "en.csv"
            for row in ("X;one\nX;two", "X;", "X;one;two", "X {n};Y", "X;{n}",
                        "X {n};{n.value}", "X {n};{n[0]}", "X {n};{n!r}", "X {n};{n:20}"):
                with self.subTest(row=row):
                    path.write_text("nb;en\n" + row, encoding="utf-8-sig")
                    with self.assertRaises(ValueError):
                        loc.read_dictionary(path, "en")
            path.write_text('nb;en\n"Ja; nei";"Yes; no"\n', encoding="utf-8-sig")
            self.assertEqual(loc.read_dictionary(path, "en"), {"Ja; nei": "Yes; no"})


class WindowTests(unittest.TestCase):
    def test_saved_languages_render_the_menu_and_filter_without_changing_results(self):
        from main import App, STATUS
        from project import example_project
        self.addCleanup(loc.set_language, loc.get_language())
        expected = None
        for code in loc.LANGUAGES:
            with self.subTest(code=code), TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp):
                try:
                    root = tk.Tk()
                except tk.TclError as error:
                    self.skipTest(str(error))
                try:
                    prefs = Path(tmp, "Voltverk", "visning.json")
                    prefs.parent.mkdir()
                    prefs.write_text(json.dumps({"program": {"language": code, "setup_complete": True}}))
                    app = App(root, first_start=True)
                    root.update()
                    menu = root.nametowidget(root.cget("menu"))
                    self.assertEqual(menu.entrycget(0, "label"), loc.tr("Fil"))
                    self.assertEqual(app.arc_button.cget("text"), loc.tr("Hendelsesenergi"))
                    model = example_project()
                    model["name"] = "A · {value} · Test"
                    app.switch(copy.deepcopy(model))
                    app.run_checks()
                    self.assertTrue(app.results)
                    if expected is None:
                        expected = copy.deepcopy(app.results)
                    self.assertEqual(app.results, expected)
                    for status, label in STATUS.items():
                        app.status_filter.set(loc.tr(label))
                        app.fill_results()
                        self.assertEqual(list(app.report_rows.values()),
                                         [r for r in expected if r["status"] == status])
                    self.assertEqual(app.project, model)
                    self.assertIn(model["name"], root.title())
                finally:
                    root.destroy()
