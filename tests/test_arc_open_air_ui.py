import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from main import App
from project import load_project, save_project
from test_arc_flash_ui import EXAMPLE, widgets


class OpenAirSiteDialog(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": str(self.folder)}))
        self.app = App(self.root)
        self.project = load_project(EXAMPLE)
        self.board = next(n for n in self.project["nodes"] if n["id"] == "T1")["data"]
        self.app.switch(self.project)

    def open_site(self):
        view = self.app.open_arc_study()
        view.select_point("T1")
        dialog = view.edit_site()
        self.root.update()
        return dialog

    def choose_from_popup(self, dialog, key, mouse):
        if self.root.tk.call("tk", "windowingsystem") == "aqua":
            self.skipTest("Aqua uses a native menu instead of the Tk popup list.")
        box = dialog.electrode_box
        box.focus_force()
        self.root.update()
        if mouse:
            point = dict(x=box.winfo_width() - 4, y=box.winfo_height() // 2)
            box.event_generate("<ButtonPress-1>", **point)
            box.event_generate("<ButtonRelease-1>", **point)
        else:
            box.event_generate("<Down>")
        self.root.update()
        popup = str(box.tk.call("ttk::combobox::PopdownWindow", box)) + ".f.l"
        self.assertTrue(int(box.tk.call("winfo", "ismapped", popup)))
        index = list(dialog.enums["electrode"]).index(key)
        if mouse:
            x, y, _, height = box.tk.call(popup, "bbox", index)
            for event in ("<Motion>", "<ButtonPress-1>", "<ButtonRelease-1>"):
                box.tk.call("event", "generate", popup, event, "-x", x + 2, "-y", y + height // 2)
        else:
            for event in ["<Home>"] + ["<Down>"] * index + ["<Return>"]:
                box.tk.call("event", "generate", popup, event)
        self.root.update()
        self.assertEqual(box.get(), dialog.enums["electrode"][key])

    def assert_open_air_form(self, dialog):
        self.assertFalse(dialog.enclosure.winfo_manager())
        self.assertFalse(dialog.enclosure.winfo_children())
        self.assertFalse(dialog.enclosure.cget("text"))
        entries = {w.winfo_name() for w in widgets(dialog.locations, ttk.Entry)}
        self.assertTrue(set(dialog.ENCLOSURE).isdisjoint(entries))
        labels = [str(w.cget("text")) for w in widgets(dialog.locations, ttk.Label)]
        self.assertEqual(labels.count("mm"), 2)
        for caption in ("bredde", "høyde", "dybde", "kapsling", "tavlefelt"):
            self.assertNotIn(caption, " ".join(labels).lower())

    def test_popup_mouse_and_keyboard_remove_controls_after_redraw_and_restore_draft(self):
        self.board.pop("arc_flash")
        dialog = self.open_site()
        width = next(w for w in widgets(dialog.locations, ttk.Entry) if w.winfo_name() == "width_mm")
        width.delete(0, "end")
        width.insert(0, "741,5")
        for key, mouse, geometry in (("VOA", True, "425x440"), ("HOA", False, "780x440")):
            with self.subTest(electrode=key):
                self.choose_from_popup(dialog, key, mouse)
                self.assert_open_air_form(dialog)
                dialog.tabs.select(1)
                self.root.update()
                dialog.window.geometry(geometry)
                dialog.tabs.select(0)
                self.root.update()
                self.assert_open_air_form(dialog)
        self.choose_from_popup(dialog, "HCB", True)
        width = next(w for w in widgets(dialog.locations, ttk.Entry) if w.winfo_name() == "width_mm")
        self.assertEqual(width.get(), "741,5")
        self.assertTrue(width.winfo_viewable())
        self.assertNotIn("arc_flash", self.board)

    def test_saved_open_air_site_ignores_inactive_dimensions_after_reopening_project(self):
        geometry = self.board["arc_flash"]
        geometry.update(electrode="VOA", width_mm="legacy", height_mm=0, depth_mm=-1)
        dialog = self.open_site()
        self.assert_open_air_form(dialog)
        dialog.electrode_box.current(list(dialog.enums["electrode"]).index("HOA"))
        with patch("arc_flash_ui.messagebox.showerror") as errors:
            dialog.save_button.invoke()
        errors.assert_not_called()
        path = self.folder / "Friluft.voltverk"
        save_project(self.project, path)
        self.app.switch(load_project(path))
        dialog = self.open_site()
        self.assertEqual(dialog.electrode_box.get(), dialog.enums["electrode"]["HOA"])
        self.assert_open_air_form(dialog)
        self.assertIsNotNone(dialog.view.sites["T1"]["energy_cal_cm2"])
        self.assertEqual(dialog.cfg["width_mm"], "legacy")
