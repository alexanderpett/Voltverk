"""Exercise both File menu paths with a small, synthetic FDWB export."""
import gzip
from copy import deepcopy
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from main import App
from febdok_network import build_project
from febdok_reader import read_fdwb
from project import example_project, load_project, save_project


class FebdokFileMenuTests(unittest.TestCase):
    def setUp(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        # Windows TEMP may use an 8.3 directory alias. Project sessions
        # canonicalize the path before checking ownership or reopening.
        directory = Path(folder.name).resolve()
        preferences = patch.dict(os.environ, LOCALAPPDATA=folder.name)
        preferences.start()
        self.addCleanup(preferences.stop)
        self.app = App(root)
        self.addCleanup(self.app.end_session)
        self.errors = []
        self.app.error = lambda exc: self.errors.append(str(exc))
        root.update()
        menubar = root.nametowidget(root.cget("menu"))
        self.menu = root.nametowidget(menubar.entrycget("Fil", "menu"))
        self.source = directory / "Utveksling.fdwb"
        self.output = directory / "Nytt.voltverk"
        self.original = directory / "Eksisterende.voltverk"
        save_project(example_project(), self.original)
        xml = b"""<Plant><StartDistributionBoard>
        <Guid>SYNTHETIC-BOARD</Guid><ReferenceDesignation>Testtavle</ReferenceDesignation>
        <DbCircuits><Circuit><Index>0</Index><Guid>SYNTHETIC-CIRCUIT</Guid>
        <ReferenceDesignation>01</ReferenceDesignation><CircuitElement><Index>0</Index>
        <ElementType>CircuitFixedLoad</ElementType><CircuitFixedLoad><Guid>SYNTHETIC-LOAD</Guid>
        <ReferenceDesignation>Testlast</ReferenceDesignation></CircuitFixedLoad></CircuitElement>
        </Circuit></DbCircuits></StartDistributionBoard></Plant>"""
        self.source.write_bytes("Febdok".encode("utf-16le") + gzip.compress(xml))

    def invoke(self, mode, *, confirmed=True):
        label = ("Importer Febdok som nytt anlegg…" if mode == "new"
                 else "Importer Febdok til dette anlegget…")
        decision = {"resolutions": {}, "attach_to": None} if confirmed else None
        with patch("tkinter.filedialog.askopenfilename", return_value=str(self.source)), \
             patch("febdok_import_ui.choose_febdok_import", return_value=decision):
            self.menu.invoke(label)
        self.app.root.update()

    def test_new_is_unsaved_and_can_be_saved_separately(self):
        self.app.open(self.original, reading=True)
        self.invoke("new")
        self.assertFalse(self.errors)
        self.assertIsNone(self.app.path)
        self.assertFalse(self.app.is_reader())
        self.assertNotEqual(self.app.project, self.app.clean)
        self.assertEqual(self.app.item()["name"], "Testtavle")
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(self.output)):
            self.assertTrue(self.app.save())
        self.assertEqual(load_project(self.output), self.app.project)
        self.assertEqual(load_project(self.original), example_project())

    def test_merge_cancel_confirm_undo_redo_and_duplicate(self):
        self.app.open(self.original)
        self.invoke("merge", confirmed=False)
        self.assertEqual(self.app.project, example_project())
        self.assertFalse(self.app.history)
        self.invoke("merge")
        self.assertFalse(self.errors)
        merged = self.app.project
        self.assertEqual(self.app.path, self.original)
        self.assertEqual(len(self.app.history), 1)
        self.assertGreater(len(merged["nodes"]), len(example_project()["nodes"]))
        self.invoke("merge")
        self.assertIn("allerede", self.errors[-1])
        self.assertEqual(len(self.app.history), 1)
        self.app.undo()
        self.assertEqual(self.app.project, example_project())
        self.app.redo()
        self.assertEqual(self.app.project, merged)
        self.assertTrue(self.app.save())
        self.assertEqual(load_project(self.original), merged)

    def attached_project(self):
        study = read_fdwb(self.source)
        study["network"] = {"SystemVoltage": "400", "Ik3pMax": "12"}
        study["criteria"] = {"VoltageDropWarningLevelTotal": "6"}
        return build_project(study, existing=example_project(), attach_to="T1")

    def check_remapped(self, original):
        project = self.app.project
        record = project["settings"]["febdok_imports"]["SYNTHETIC-BOARD"]
        start = next(n for n in project["nodes"] if n.get("febdok_type") == "StartDistributionBoard")
        link = next(e for e in project["edges"] if e["target"] == start["id"])
        self.assertNotEqual(start["id"], original["root_id"])
        self.assertNotEqual(link["source"], original["connected_to"])
        self.assertEqual(record, dict(original, root_id=start["id"], connected_to=link["source"]))
        return deepcopy(record)

    def test_insert_saved_import_remaps_attachment_and_rejects_duplicate_atomically(self):
        source = self.attached_project()
        save_project(source, self.output)
        self.app.open(self.original)
        with patch("tkinter.filedialog.askopenfilename", return_value=str(self.output)), \
             patch.object(self.app, "import_notes"):
            self.app.insert_network()
            self.assertFalse(self.errors)
            self.check_remapped(source["settings"]["febdok_imports"]["SYNTHETIC-BOARD"])
            merged = deepcopy(self.app.project)
            self.app.insert_network()
        self.assertIn("allerede", self.errors[-1])
        self.assertEqual(self.app.project, merged)
        self.assertEqual(len(self.app.history), 1)
        self.app.undo()
        self.assertEqual(self.app.project, example_project())
        self.app.redo()
        self.assertTrue(self.app.save())
        self.assertEqual(load_project(self.original), merged)
        self.assertEqual(load_project(self.output), source)

    def test_cut_paste_rebinds_import_and_duplication_keeps_original(self):
        source = self.attached_project()
        original = deepcopy(source["settings"]["febdok_imports"]["SYNTHETIC-BOARD"])
        self.app.switch(source)
        self.app.editor_select_all()
        self.app.editor_cut()
        self.assertFalse(self.app.project["nodes"])
        self.app.editor_paste()
        remapped = self.check_remapped(original)
        self.app.editor_duplicate()
        self.assertEqual(self.app.project["settings"]["febdok_imports"]["SYNTHETIC-BOARD"], remapped)
        self.app.undo()
        self.app.undo()
        self.assertFalse(self.app.project["nodes"])
        self.app.undo()
        self.assertEqual(self.app.project["settings"]["febdok_imports"]["SYNTHETIC-BOARD"], original)

    def test_read_only_and_dirty_project_cancellation(self):
        self.app.open(self.original, reading=True)
        with patch("tkinter.filedialog.askopenfilename", side_effect=AssertionError):
            self.menu.invoke("Importer Febdok til dette anlegget…")
        self.assertEqual(self.app.project, example_project())
        self.app.reserve_current()
        self.app.add("board", 100, 200)
        previous = self.app.project
        with patch("tkinter.messagebox.askyesnocancel", return_value=None):
            self.invoke("new")
        self.assertFalse(self.errors)
        self.assertIs(self.app.project, previous)
        self.assertEqual(self.app.path, self.original)
