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
    def open_picker(self, model):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, LOCALAPPDATA=folder.name, XDG_DATA_HOME=folder.name)
        env.start()
        self.addCleanup(env.stop)
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        app = App(root)
        app.switch(model)
        root.update()
        app.editor_select(('node', 'M1'))
        app.connect_spare()
        root.update()
        win = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
        tree = next(w for w in descendants(win) if isinstance(w, ttk.Treeview))
        return app, win, tree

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

    def test_recorded_load_makes_undrawn_outgoing_circuit_unavailable(self):
        model = existing_board()
        breaker = next(n for n in model['nodes'] if n['id'] == 'Q1')
        breaker['data']['existing_a'] = 12
        for uid, current in (('Q3', '0,0'), ('Q4', 'ukjent')):
            copy = deepcopy(breaker)
            copy.update(id=uid, name=uid)
            copy['data']['existing_a'] = current
            model['nodes'].append(copy)
            model['edges'].append(dict(id=f'F{uid}', source='T1', target=uid, data={'kind': 'wire'}))
        app, win, tree = self.open_picker(model)
        self.assertEqual(tree.get_children(), ('Q2', 'Q3'))
        join = next(w for w in descendants(win) if isinstance(w, ttk.Button) and w['text'] == 'Koble til')
        # The recorded existing demand may also be added after the list opens.
        app.item(('node', 'Q2'))['data']['existing_a'] = 4
        join.invoke()
        self.assertTrue(win.winfo_exists())
        self.assertFalse(any(e['target'] == 'M1' for e in app.project['edges']))

    def test_picker_shows_switch_position_in_active_scenario(self):
        model = existing_board()
        model['settings'].update(scenario='Vedlikehold', scenarios={'Vedlikehold': {'Q1': 'open', 'Q2': 'closed'}})
        _, _, tree = self.open_picker(model)
        self.assertIn('Stilling', tree['columns'])
        self.assertEqual(tree.set('Q1', 'Stilling'), 'Åpen')
        self.assertEqual(tree.set('Q2', 'Stilling'), 'Lukket')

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
            self.assertEqual(tree.item('Q2', 'values')[3:5], ('20', '2'))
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
