"""Exercise the shared main window with genuine Tk actions and synthetic project data."""

from copy import deepcopy
import os
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from main import App
from project import load_project
from ribbon import FAVORITES, SYMBOLS
from test_arc_flash_ui import EXAMPLE, button


class StudyWorkspace(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=folder, XDG_DATA_HOME=folder))
        try:
            root = self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        self.app = App(root)
        self.app.switch(load_project(EXAMPLE))
        self.root.update()

    def enter(self):
        self.app.arc_button.invoke()
        self.root.update()
        return self.app.arc_window

    def test_one_window_round_trip_preserves_selection_and_pan(self):
        app = self.app
        app.select(("node", "T2"))
        app.drawing.zoom_by(1.2)
        self.root.update()
        state = app.selection, app.drawing.zoom, app.drawing.offset
        for _ in range(3):
            study = self.enter()
            self.assertIs(study.window.winfo_toplevel(), self.root)
            self.assertFalse(app.shell.winfo_ismapped())
            self.assertTrue(study.drawing.winfo_ismapped())
            self.assertEqual(study.uid, "T2")
            self.assertEqual(app.ribbon.tab, "Hendelsesenergi")
            self.assertIn("arc_site", app.ribbon.buttons)
            app.ribbon.invoke("arc_all")
            self.assertTrue(study.all_table.get_children())
            study.back_button.invoke()
            self.root.update()
            self.assertTrue(app.shell.winfo_ismapped())
            self.assertFalse(study.window.winfo_exists())
            self.assertEqual(app.ribbon.tab, FAVORITES)
            self.assertEqual(state, (app.selection, app.drawing.zoom, app.drawing.offset))

    def test_study_shortcuts_do_not_edit_hidden_circuit(self):
        self.app.select(("node", "T2"))
        project = deepcopy(self.app.project)
        study = self.enter()
        study.drawing.focus_force()
        self.root.update()
        for key in ("<Control-d>", "<Control-x>", "<Control-v>", "<Delete>", "r", "<F5>"):
            study.drawing.event_generate(key)
            self.root.update()
        self.assertEqual(project, self.app.project)
        self.assertIs(self.app.arc_window, study)
        study.drawing.event_generate("<Escape>")
        self.root.update()
        self.assertIsNone(self.app.arc_window)

    def test_large_text_keeps_drawing_and_all_sites_reachable(self):
        self.root.geometry("920x600+0+0")
        self.root.update()
        study = self.enter()
        # Simulate the reduced workspace when the scaled ribbon wraps to two rows.
        extra = tk.Frame(self.root, height=max(0, study.window.winfo_height() - 280))
        extra.pack(before=study.window, fill="x")
        self.root.update()
        self.assertTrue(study.picker.winfo_ismapped())
        self.assertTrue(study.drawing.winfo_ismapped())
        self.assertGreaterEqual(study.drawing.winfo_height(), 120)
        study.picker.current(1)
        study.picker.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(study.uid, "T2")
        self.assertEqual(study.site_table.selection(), ("T2",))
        extra.destroy()
        self.root.update()
        self.assertEqual(study.uid, "T2")

    def test_first_activation_and_switch_back_to_symbol_library(self):
        app = self.app
        app.project["settings"].pop("arc_flash")
        app.update_all()
        app.arc_button.invoke()
        modal = self.root.grab_current()
        self.assertEqual(modal.limit_var.get(), "8")
        button(modal, "Avbryt").invoke()
        self.assertIsNone(app.arc_window)
        app.arc_button.invoke()
        button(self.root.grab_current(), "Bruk").invoke()
        self.root.update()
        app.ribbon.invoke("arc_site")
        self.root.update()
        self.assertIn("Studiegrunnlag", self.root.grab_current().title())
        button(self.root.grab_current(), "Avbryt").invoke()
        app.ribbon.tabs[SYMBOLS][0].invoke()
        self.root.update()
        self.assertIsNone(app.arc_window)
        self.assertEqual(app.ribbon.tab, SYMBOLS)
        self.assertTrue(app.drawing.winfo_ismapped())
