from copy import deepcopy
import os
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from main import App
from project import example_project
from spare_feeder import spare_feeders


def existing_board():
    model = example_project()
    device = next(n for n in model['nodes'] if n['id'] == 'Q1')
    device['data'].update(rating=16, characteristic='C', poles=2)
    second = deepcopy(device)
    second.update(id='Q2', name='Reserve C20')
    second['data'].update(rating=20, state='open')
    model['nodes'].append(second)
    model['edges'].append(dict(id='F2', source='T1', target='Q2', data={'kind':'wire'}))
    return model


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class SpareOutgoingCircuit(unittest.TestCase):
    def test_new_supply_and_board_are_optional_without_fictitious_source_data(self):
        from project import new_project, start_supply, validate_project
        for layout, kinds in (("generator", ["source", "board"]), ("network", ["source", "board"]),
                              ("dc", ["source", "board"]), ("transformer", ["source", "transformer", "board"])):
            with self.subTest(layout=layout):
                model = new_project()
                self.assertFalse(model["nodes"])
                start_supply(model, layout)
                validate_project(model)
                self.assertEqual([n["kind"] for n in model["nodes"]], kinds)
                self.assertEqual(len(model["edges"]), len(kinds) - 1)
                self.assertNotIn("source_studies", model["nodes"][0]["data"])
                self.assertNotIn("voltage", model["nodes"][0]["data"])
                with self.assertRaises(ValueError):
                    start_supply(model, layout)

    def test_only_unused_drawn_outgoers_on_board_even_when_open(self):
        model = existing_board()
        def ids():
            return [obj['id'] for _, obj in spare_feeders(model, 'M1')]
        self.assertEqual(ids(), ['Q1', 'Q2'])
        model['nodes'].append(dict(id='X',kind='junction',name='Rekke',x=30,y=35,data={}))
        model['edges'].append(dict(id='X1',source='Q2',target='X',data={'kind':'wire'}))
        self.assertEqual(ids(), ['Q1'])
        model['edges'].append(dict(id='loop',source='M1',target='T1',data={'kind':'cable'}))
        self.assertEqual(ids(), [])

    def test_choose_existing_c20_with_length_and_undo(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp):
            try:
                root = tk.Tk()
            except tk.TclError as error:
                self.skipTest(str(error))
            self.addCleanup(root.destroy)
            app = App(root)
            root.update_idletasks()
            app.switch(existing_board())
            app.editor_select(('node','M1'))
            initial = deepcopy(app.project)
            app.connect_spare()
            win = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
            widgets = list(descendants(win))
            tree = next(w for w in widgets if isinstance(w, ttk.Treeview))
            self.assertEqual(tree.item('Q2', 'values')[-2:], ('20', '2'))
            search, entry = [w for w in widgets if isinstance(w, ttk.Entry)]
            search.insert(0, 'C20')
            self.assertEqual(tree.get_children(), ('Q2',))
            apply = next(w for w in widgets if isinstance(w, ttk.Button) and w['text'] == 'Koble til')
            entry.insert(0, '-2')
            apply.invoke()
            self.assertEqual(initial, app.project)
            entry.delete(0, 'end')
            entry.insert(0, '150,5')
            apply.invoke()
            cable = app.item()
            self.assertEqual((cable['source'], cable['target'], cable['data']),
                             ('Q2', 'M1', {'kind':'cable', 'length':150.5}))
            self.assertEqual(spare_feeders(app.project, 'M1'), [])
            app.undo()
            self.assertEqual(app.project, initial)
