"""Exercise the desktop graph edits against the normal project/session model."""
from copy import deepcopy
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from editor_actions import find_object, next_course_number
from engineering import active_edges, evaluate
from localization import get_language, set_language, tr
from main import App
from project import load_project, save_project, validate_project


class EditorConnections(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        config = patch.dict(os.environ, LOCALAPPDATA=folder.name)
        config.start()
        self.addCleanup(config.stop)
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        self.app = App(root)
        root.update()

    def add(self, kind, x, y):
        self.app.add(kind, x, y)
        return self.app.item()["id"]

    @patch.object(tk.Menu, "tk_popup")
    def test_localized_search_and_menus_preserve_project_names(self, _post):
        app = self.app
        self.addCleanup(set_language, get_language())
        node = self.add("mcb", 130, 180)
        app.item()["name"] = "Lagre"
        before = deepcopy(app.project)
        set_language("en")
        app.update_all()
        app.root.update()
        event = SimpleNamespace(x=5, y=5, x_root=5, y_root=5)
        with patch.object(app.drawing, "_hit", return_value=("node", node)):
            app.drawing_menu(event)
        app._drawing_popup.invoke(tr("Kopier"))
        self.assertIn("Lagre", app.root.clipboard_get())
        with patch.object(app.objects, "identify_row", return_value="node:" + node):
            app.editor_object_menu(event)
        with patch("editor_actions.messagebox.askyesno", return_value=False) as confirm:
            app._object_popup.invoke(tr("Slett utvalg…"))
            self.assertEqual(confirm.call_args.args[0], tr("Slett utvalg"))

        def descendants(parent):
            for child in parent.winfo_children():
                yield child
                yield from descendants(child)

        def search(dialog):
            widgets = list(descendants(dialog))
            entry = next(w for w in widgets if isinstance(w, ttk.Entry))
            tree = next(w for w in widgets if isinstance(w, ttk.Treeview))
            for text in ("Automatsikring", tr("Automatsikring"), "Lagre"):
                entry.delete(0, "end")
                entry.insert(0, text)
                self.assertEqual(tree.selection(), ("node:" + node,))
                self.assertEqual(tree.set("node:" + node, "name"), "Lagre")
                self.assertEqual(tree.set("node:" + node, "type"), tr("Automatsikring"))
            next(w for w in widgets if isinstance(w, ttk.Button) and w.cget("text") == tr("Vis i tegning")).invoke()

        with patch.object(app.root, "wait_window", search):
            self.assertEqual(find_object(app.root, app.project), ("node", node))
        self.assertEqual(app.project, before)

    def test_existing_cable_survives_branch_and_open_sibling(self):
        app = self.app
        source = self.add("source", 100, 10)
        left = self.add("mcb", 100, 240)
        right = self.add("rcbo", 380, 240)
        feed = app.connect(source, left, length_m=12)
        before = deepcopy(app.project)
        app.connect(left, right, source_port="in", target_port="in")
        joint = feed["target"]
        self.assertNotIn(joint, (left, right))
        self.assertEqual(feed["data"], {"kind": "cable", "length": 12})
        self.assertEqual({e["target"] for e in active_edges(app.project) if e["source"] == joint},
                         {left, right})
        app.project["settings"]["scenarios"] = {"Arbeid": {left: "open"}}
        app.project["settings"]["scenario"] = "Arbeid"
        self.assertEqual({e["target"] for e in active_edges(app.project)}, {joint, right})
        app.undo()
        self.assertEqual(app.project, before)

    def test_common_input_before_supply_and_more_branches(self):
        app = self.app
        board = self.add("board", 100, 10)
        a, b, c = [self.add("mcb", x, 250) for x in (80, 280, 480)]
        lead = app.connect(a, b, source_port="in", target_port="in")
        group = lead["source"]
        self.assertEqual(app.connect(board, b)["target"], group)
        app.connect(b, c, source_port="in", target_port="in")
        self.assertEqual(len(app.project["nodes"]), 5)
        self.assertEqual(len(active_edges(app.project)), 4)
        self.assertEqual(next_course_number(app.project, board), "-F04")
        app.connect(a, c, source_port="in", target_port="in")
        self.assertEqual(len(app.project["edges"]), 4)
        app.connect(a, b, source_port="out", target_port="out")
        self.assertEqual(app.project["edges"][-1]["target"], app.project["edges"][-2]["target"])
        self.assertTrue(evaluate(app.project))

    def test_join_two_pairs_then_add_one_supply(self):
        app = self.app
        board = self.add("board", 320, 20)
        a, b, c, d = [self.add("mcb", x, 240) for x in (80, 240, 400, 560)]
        for first, second in ((a, b), (c, d), (b, c)):
            app.connect(first, second, source_port="in", target_port="in")
        app.connect(board, d)
        self.assertEqual(next_course_number(app.project, board), "-F05")
        self.assertEqual(app._common_terminal(a, "in"), app._common_terminal(d, "in"))
        self.assertIsNone(app.connect(d, a, source_port="in", target_port="in"))
        self.assertEqual(len(active_edges(app.project)), 6)
        validate_project(app.project)

    def test_short_feeder_hits_branch_dot_without_overlap(self):
        board = self.add("board", 320, 20)
        first = self.add("mcb", 125, 120)
        second = self.add("mcb", 465, 120)
        feed = self.app.connect(board, first)
        self.app.connect(first, second, source_port="in", target_port="in")
        group = self.app.item(("node", feed["target"]))
        self.assertEqual(group["x"], 320)
        self.assertTrue(44 < group["y"] < 96)

    def test_number_series_is_local_and_preserves_user_input(self):
        app = self.app
        board = self.add("board", 100, 10)
        for number in ("-F01", "-F02", "-F03"):
            device = self.add("breaker", 100, 150)
            app.item()["data"]["course_no"] = number
            app.connect(board, device)
        other = self.add("board", 500, 10)
        self.assertEqual(next_course_number(app.project, other), "-F01")
        fourth = self.add("breaker", 300, 150)
        app.connect(board, fourth)
        self.assertEqual(app.item(("node", fourth))["data"]["course_no"], "-F04")
        app.undo()
        self.assertNotIn("course_no", app.item(("node", fourth))["data"])

    def test_cancel_partial_cut_preserves_both_cables_and_clipboard(self):
        app = self.app
        board = self.add("board", 100, 20)
        breaker = self.add("mcb", 100, 160)
        load = self.add("load", 100, 320)
        app.connect(board, breaker, length_m=18)
        app.connect(breaker, load, length_m=30)
        app.select(("node", breaker))
        before = deepcopy(app.project)
        app.root.clipboard_clear()
        app.root.clipboard_append("Forrige utvalg")
        with patch("editor_actions.messagebox.askyesno", return_value=False) as confirm:
            app.editor_cut()
        self.assertEqual(before, app.project)
        self.assertEqual(app.root.clipboard_get(), "Forrige utvalg")
        self.assertEqual(confirm.call_args.kwargs["default"], "no")
        self.assertIn("2 forbindelser", confirm.call_args.args[1])
        with patch("editor_actions.messagebox.askyesno", return_value=True):
            app.editor_cut()
        self.assertEqual(app.project["edges"], [])
        app.undo()
        self.assertEqual(before, app.project)

    def test_cut_single_cable_warns_about_endpoint_copies(self):
        app = self.app
        board = self.add("board", 100, 20)
        breaker = self.add("mcb", 100, 160)
        edge = app.connect(board, breaker, length_m=18)
        app.select(("edge", edge["id"]))
        before = deepcopy(app.project)
        with patch("editor_actions.messagebox.askyesno", return_value=False) as confirm:
            app.editor_cut()
        self.assertEqual(before, app.project)
        self.assertIn("2 symboler", confirm.call_args.args[1])

    def test_rotation_and_bends_do_not_change_results_and_follow_cut_group(self):
        app = self.app
        a = self.add("board", 40, 60)
        b = self.add("breaker", 100, 290)
        edge = app.connect(a, b)
        original = evaluate(app.project)
        app.change_route(edge["id"], [[20, 130], [80, 210]], "direct")
        app.select(("node", b))
        app.rotate_selection(-45)
        self.assertEqual(app.item()["rotation"], 315)
        self.assertEqual(evaluate(app.project), original)
        app.editor_move_group({a: (50, 90), b: (110, 320)})
        self.assertEqual(edge["waypoints"], [[30, 160], [90, 240]])
        app.editor_select_all()
        with patch("editor_actions.messagebox.askyesno") as confirm:
            app.editor_cut()
        confirm.assert_not_called()
        self.assertEqual(app.project["nodes"], [])
        app.editor_paste((250, 190))
        copied = app.project["edges"][0]
        self.assertEqual(copied["waypoints"], [[230, 260], [290, 340]])
        path = self.folder / "Roter.voltverk"
        save_project(app.project, path)
        self.assertEqual(load_project(path), app.project)
        copied["waypoints"] = [[1, float("nan")]]
        with self.assertRaises(ValueError):
            validate_project(app.project)
