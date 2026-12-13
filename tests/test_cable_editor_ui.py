"""Drive the cable overview through the same draft, catalogue and controls as the desktop."""
from copy import deepcopy
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from circuit_editor import CircuitEditor
from engineering import evaluate
from main import App
from project import load_project, new_project, save_project


def descendants(parent, kind):
    for child in parent.winfo_children():
        if isinstance(child, kind):
            yield child
        yield from descendants(child, kind)


def simple_project():
    project = new_project("Mating av varmeelement")
    project["nodes"] = [
        dict(id="T1", name="Testtavle", kind="board", x=100, y=100,
             data=dict(system="AC1", voltage=230, network_pair="LL", earthing="IT",
                       frequency=50, ambient_temp=45, existing_a=0)),
        dict(id="L1", name="Testlast", kind="load", x=100, y=250, data=dict(kw=2, pf=1)),
    ]
    project["edges"] = [dict(id="K1", source="T1", target="L1",
                             data=dict(kind="cable", length=30, drop_limit=5, drop_ref="Prosjektkrav",
                                       scenario_note={"revision": [2, 5]}))]
    return project


class CableEditorWorkflow(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        env = patch.dict(os.environ, LOCALAPPDATA=temp.name, XDG_DATA_HOME=temp.name)
        env.start()
        self.addCleanup(env.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        self.root.geometry("1000x640")
        self.root.update()

    def replace(self, editor, field, value):
        widget = editor.fields.widgets[field]
        widget.delete(0, "end")
        widget.insert(0, value)
        return widget

    def button(self, parent, caption):
        return next(w for w in descendants(parent, ttk.Button) if str(w["text"]) == caption)

    def modal(self, opener, match, exercise):
        errors = []
        visited = []

        def interact():
            dialog = next((w for w in descendants(self.root, tk.Toplevel) if match(w)), None)
            try:
                self.assertIsNotNone(dialog, "The requested dialog did not open")
                visited.append(dialog)
                exercise(dialog)
            except Exception as error:
                errors.append(error)
            finally:
                if dialog is not None and dialog.winfo_exists():
                    dialog.destroy()

        self.root.after(40, interact)
        opener()
        if errors:
            raise errors[0]
        self.assertTrue(visited)

    def wait_for(self, predicate):
        done = tk.BooleanVar(self.root)
        deadline = monotonic() + 4

        def check():
            if predicate() or monotonic() >= deadline:
                done.set(True)
            else:
                self.root.after(20, check)

        self.root.after(0, check)
        self.root.wait_variable(done)
        self.assertTrue(predicate(), "Result did not update in the open cable overview")

    def output(self, editor, value):
        text = editor.cable.outputs[value].get()
        try:
            return float(text.replace(",", "."))
        except ValueError:
            return None

    def test_advanced_sections_remain_scrollable_after_expansion(self):
        editor = CircuitEditor(self.root, simple_project(), ("edge", "K1"))
        page = editor.fields.pages["Avansert"]
        editor.book.select(page)
        self.root.update()
        for title in ("Kontrollvalg og referanser", "Kortslutning ved kursende"):
            button, _ = editor.fields.sections[title]
            button.invoke()
            self.root.update()
            self.assertTrue(page.yscroll.winfo_ismapped(), title)
            page.canvas.yview_moveto(1)
            self.root.update()
            last = editor.fields.sections["Kontroller"][0]
            self.assertTrue(last.winfo_ismapped(), title)
            bottom = last.winfo_rooty() + last.winfo_height()
            self.assertLessEqual(bottom, page.canvas.winfo_rooty() + page.canvas.winfo_height())
            self.assertGreaterEqual(last.winfo_rooty(), page.canvas.winfo_rooty())
            button.invoke()
            self.root.update()
        editor.cancel()

    def test_values_follow_draft_length_and_advanced_data(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "Selektivitet.voltverk"
        model = load_project(path)
        original = deepcopy(model)
        edge = next(e for e in model["edges"] if e["id"] == "W3")
        editor = CircuitEditor(self.root, model, ("edge", "W3"))
        self.root.update()
        self.assertEqual([editor.book.tab(tab, "text") for tab in editor.book.tabs()], ["Kabel", "Avansert"])
        self.assertEqual(editor._tab(), "Kabel")

        def drop(p):
            return next(r for r in evaluate(p) if r["id"] == "W3" and r["key"] == "drop")

        initial = drop(model)
        self.assertAlmostEqual(self.output(editor, "segment_drop_pct"), initial["segment_drop_pct"], delta=.01)
        self.assertAlmostEqual(self.output(editor, "total_drop_pct"), initial["total_drop_pct"], delta=.01)
        doubled = str(2 * edge["data"]["length"])
        entry = self.replace(editor, "length", doubled)
        expected_model = deepcopy(model)
        next(e for e in expected_model["edges"] if e["id"] == "W3")["data"]["length"] *= 2
        final = drop(expected_model)
        self.assertAlmostEqual(final["segment_drop_pct"], 2 * initial["segment_drop_pct"])
        self.wait_for(lambda: self.output(editor, "total_drop_pct") is not None
                      and abs(self.output(editor, "total_drop_pct") - final["total_drop_pct"]) <= .01)
        self.assertAlmostEqual(self.output(editor, "segment_drop_pct"), final["segment_drop_pct"], delta=.01)
        self.assertAlmostEqual(self.output(editor, "ib_a"), 403.5244, delta=.01)
        self.assertEqual(self.output(editor, "iz_a"), 650)
        self.assertEqual(model, original)

        self.replace(editor, "length", "x")
        self.wait_for(lambda: self.output(editor, "total_drop_pct") is None)
        editor.ok_button.invoke()
        self.assertTrue(editor.winfo_exists())
        self.assertEqual(entry.get(), "x")
        self.replace(editor, "length", doubled)
        from circuit_fields import ENDPOINT_TAB
        editor._select_tab(ENDPOINT_TAB)
        self.root.update()
        self.assertEqual(editor.book.tab(editor.book.select(), "text"), "Avansert")
        self.replace(editor, "endpoint_time_limit", "0,27")
        editor._select_tab("Kabel")
        self.root.update()
        editor.ok_button.invoke()
        self.assertFalse(editor.winfo_exists())
        result = next(e["data"] for e in editor.answer["edges"] if e["id"] == "W3")
        self.assertEqual(result["length"], 2 * edge["data"]["length"])
        self.assertEqual(result["endpoint_time_limit"], .27)
        self.assertEqual(model, original)

    def test_catalogue_route_cancel_save_undo_and_reopen(self):
        app = App(self.root)
        project = simple_project()
        original = deepcopy(project)
        key = ("edge", "K1")
        app.switch(project)
        app.select(key)
        self.root.update()

        def choose_product(picker):
            search = next(w for w in descendants(picker, ttk.Entry) if w.winfo_name() == "product_search")
            search.insert(0, "BFOU 2x6/6")
            tree = next(w for w in descendants(picker, ttk.Treeview) if "fit" in w["columns"])
            picker.update_idletasks()
            target = next(i for i in tree.get_children() if tree.set(i, "name") == "BFOU 2x6/6 0,6/1 kV")
            tree.selection_set(target)
            tree.event_generate("<<TreeviewSelect>>")
            self.button(picker, "Bruk valgt kabel").invoke()

        def exercise(editor, accept):
            self.assertEqual(editor.key, key)
            self.assertEqual(editor._tab(), "Kabel")
            self.replace(editor, "length", "37,5")
            self.modal(self.button(editor, "Valg av kabel…").invoke,
                       lambda w: w.title() == "Velg kabel", choose_product)
            self.root.update()
            self.assertEqual(editor.fields.widgets["length"].get().replace(",", "."), "37.5")
            first_iz = self.output(editor, "iz_a")
            self.assertIsNotNone(first_iz)
            self.assertEqual(self.output(editor, "conductor_limit_c"), 90)
            self.replace(editor, "cable_extra_factor", "0,7")
            self.wait_for(lambda: self.output(editor, "iz_a") is not None
                          and abs(self.output(editor, "iz_a") - first_iz * .7) < .011)
            self.replace(editor, "ambient_temp", "90")
            self.wait_for(lambda: self.output(editor, "iz_a") is None)
            self.assertEqual(self.output(editor, "conductor_limit_c"), 90)
            self.replace(editor, "ambient_temp", "x")
            self.wait_for(lambda: editor.cable.outputs["ib_a"].get() == "—")
            self.assertEqual(self.output(editor, "conductor_limit_c"), 90)
            self.replace(editor, "ambient_temp", "45")
            self.wait_for(lambda: self.output(editor, "iz_a") is not None)
            self.assertAlmostEqual(self.output(editor, "ib_a"), 2000/230, delta=.01)
            (editor.ok_button if accept else editor.cancel_button).invoke()

        self.modal(lambda: app.ribbon.invoke("open_circuit"), lambda w: isinstance(w, CircuitEditor),
                   lambda editor: exercise(editor, False))
        self.assertEqual(app.project, original)
        self.assertFalse(app.history)

        app.objects.focus_force()
        self.root.update()
        self.modal(lambda: app.objects.event_generate("<Return>"), lambda w: isinstance(w, CircuitEditor),
                   lambda editor: exercise(editor, True))
        self.assertEqual(len(app.history), 1)
        result = deepcopy(app.project)
        data = app.item(key)["data"]
        self.assertEqual(data["length"], 37.5)
        self.assertAlmostEqual(data["cable_extra_factor"], .7)
        self.assertEqual(data["scenario_note"], {"revision": [2, 5]})
        self.assertEqual(data["cable_basis"]["name"], "BFOU 2x6/6 0,6/1 kV")
        app.undo()
        self.assertEqual(app.project, original)
        app.redo()
        self.assertEqual(app.project, result)
        path = self.folder / "Kabel.voltverk"
        save_project(result, path)
        reopened = CircuitEditor(self.root, load_project(path), key)
        self.root.update()
        self.assertEqual(reopened.fields.widgets["length"].get().replace(",", "."), "37.5")
        self.assertIsNotNone(self.output(reopened, "iz_a"))
        self.assertEqual(self.output(reopened, "conductor_limit_c"), 90)
        reopened.ok_button.invoke()
        self.assertIsNone(reopened.answer)

    def test_legacy_e_route_shows_same_factor_and_circuits_as_its_rating(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "Febdok-referanse-230V-IT.voltverk"
        model = load_project(path)
        data = next(e["data"] for e in model["edges"] if e["id"] == "W1")
        del data["cable_product"]
        for key in ("cable_extra_factor", "cable_e_circuits"):
            data["cable_basis"][key] = data.pop(key)
        data["cable_grouping"] = "4 kretser"
        original = deepcopy(model)
        editor = CircuitEditor(self.root, model, ("edge", "W1"))
        self.root.update()
        widgets = editor.fields.widgets
        self.assertEqual(float(widgets["cable_extra_factor"].get().replace(",", ".")), .7)
        self.assertEqual(int(widgets["cable_e_circuits"].get()), 8)
        self.assertAlmostEqual(self.output(editor, "iz_a"), 36 * .96 * .78 * .7, delta=.01)
        editor.ok_button.invoke()
        self.assertIsNone(editor.answer)
        self.assertEqual(model, original)

    def test_existing_free_text_installation_and_unknown_rating_survive_browsing(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "Febdok-referanse-230V-IT.voltverk"
        model = load_project(path)
        # Older project files recorded E and a grouping description without structured layout fields.
        route = next(e["data"] for e in model["edges"] if e["id"] == "W1")
        for record in (route, route.get("cable_basis", {})):
            for key in ("cable_e_circuits", "cable_e_spacing", "cable_e_support",
                        "cable_e_trays", "cable_extra_factor"):
                record.pop(key, None)
        original = deepcopy(model)
        editor = CircuitEditor(self.root, model, ("edge", "W1"))
        self.root.update()
        self.assertIn("E", editor.fields.widgets["installation"].get())
        count = editor.fields.widgets["cable_e_circuits"]
        self.assertTrue(count.winfo_ismapped())
        self.assertEqual(count.get(), "")
        self.assertTrue(count.missing_input)
        self.assertTrue(count.prompt_widget.winfo_ismapped())
        self.assertIn("8 kretser", count.field_advice().prompt)
        self.assertIn("én bro eller stige", count.field_advice().help)
        self.assertEqual(float(editor.fields.widgets["ambient_temp"].get().replace(",", ".")), 35)
        self.assertEqual(float(editor.fields.widgets["length"].get().replace(",", ".")), 150)
        self.assertIsNone(self.output(editor, "iz_a"))
        self.assertAlmostEqual(self.output(editor, "ib_a"), 2000/230, delta=.01)
        editor._select_tab("Avansert")
        self.root.update()
        editor._select_tab("Kabel")
        self.root.update()
        editor.ok_button.invoke()
        self.assertIsNone(editor.answer)
        self.assertEqual(model, original)

    def test_legacy_e_grouping_requires_explicit_count_even_when_number_matches(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "Febdok-referanse-230V-IT.voltverk"
        key = ("edge", "W1")
        for basis_only in (False, True):
            with self.subTest(basis_only=basis_only):
                model = load_project(path)
                data = next(e["data"] for e in model["edges"] if e["id"] == "W1")
                del data["cable_e_circuits"]
                if basis_only:
                    del data["cable_product"], data["cable_grouping"]
                    for field in ("cable_e_support", "cable_e_spacing", "cable_e_trays", "cable_extra_factor"):
                        data["cable_basis"][field] = data.pop(field)
                original = deepcopy(model)
                editor = CircuitEditor(self.root, model, key)
                self.root.update()
                count = editor.fields.widgets["cable_e_circuits"]
                self.assertEqual(count.get(), "")
                self.assertTrue(count.missing_input)
                self.assertIn("8 kretser", count.field_advice().prompt)
                self.assertEqual(editor.fields.values(), {})
                self.assertIsNone(self.output(editor, "iz_a"))
                self.assertIn("antall kurser per bro", editor.cable.rating_note.cget("text"))

                self.replace(editor, "cable_e_circuits", "8")
                self.assertFalse(count.missing_input)
                self.assertEqual(editor.fields.values(), {"cable_e_circuits": 8})
                expected = 36 * .96 * .78 * .7
                self.wait_for(lambda: self.output(editor, "iz_a") == round(expected, 2))
                editor.ok_button.invoke()
                saved = next(e["data"] for e in editor.answer["edges"] if e["id"] == "W1")
                self.assertEqual(saved["cable_e_circuits"], 8)
                self.assertAlmostEqual(saved["iz"], expected)
                self.assertEqual(model, original)
                reopened = CircuitEditor(self.root, editor.answer, key)
                self.assertEqual(reopened.fields.widgets["cable_e_circuits"].get(), "8")
                self.assertAlmostEqual(self.output(reopened, "iz_a"), expected, delta=.01)
                reopened.ok_button.invoke()
                self.assertIsNone(reopened.answer)

    def test_inherited_method_e_regrouping_invalidates_manual_ratings(self):
        model = simple_project()
        model["nodes"][0]["data"]["installation"] = "E"
        model["edges"][0]["data"].update(area=10, iz=40, neutral_iz=24, cable_e_circuits=1,
                                         cable_e_trays=1, cable_e_support="Stiger, knekter mm.",
                                         cable_e_spacing="Uten avstand")
        key = ("edge", "K1")
        editor = CircuitEditor(self.root, model, key)
        self.assertEqual(self.output(editor, "iz_a"), 40)
        editor.ok_button.invoke()
        self.assertIsNone(editor.answer)

        editor = CircuitEditor(self.root, model, key)
        self.root.update()
        self.assertTrue(editor.fields.widgets["cable_e_circuits"].winfo_ismapped())
        self.replace(editor, "cable_e_circuits", "8")
        editor.ok_button.invoke()
        saved = editor.answer["edges"][0]["data"]
        self.assertEqual(saved["cable_e_circuits"], 8)
        self.assertNotIn("iz", saved)
        self.assertNotIn("neutral_iz", saved)
        check = next(r for r in evaluate(editor.answer) if r["id"] == "K1" and r["key"] == "ampacity")
        self.assertEqual(check["status"], "pending")

    def test_switching_installation_method_ignores_only_inactive_values(self):
        from cable_catalog import GENERAL
        path = Path(__file__).resolve().parents[1] / "examples" / "Febdok-referanse-230V-IT.voltverk"
        model = load_project(path)
        editor = CircuitEditor(self.root, model, ("edge", "W1"))
        self.root.update()
        self.assertAlmostEqual(self.output(editor, "iz_a"), 36 * .96 * .78 * .7, delta=.01)
        self.assertFalse(editor.fields.widgets["cable_e_clearance"].winfo_ismapped())
        self.replace(editor, "cable_e_trays", "1,5")
        editor.ok_button.invoke()
        self.assertTrue(editor.winfo_exists())
        methods = editor.fields.widgets["installation"]
        methods.set(editor.fields.fields["installation"].display(GENERAL))
        methods.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertFalse(editor.fields.widgets["cable_e_trays"].winfo_ismapped())
        self.assertTrue(editor.fields.widgets["cable_grouping"].winfo_ismapped())
        methods.set(editor.fields.fields["installation"].display("E"))
        methods.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(editor.fields.widgets["cable_e_trays"].get(), "1,5")
        self.replace(editor, "cable_e_trays", "1")
        self.replace(editor, "cable_e_circuits", "6")
        self.wait_for(lambda: self.output(editor, "iz_a") == round(36 * .96 * .79 * .7, 2))
        editor.ok_button.invoke()
        data = next(e["data"] for e in editor.answer["edges"] if e["id"] == "W1")
        self.assertEqual((data["cable_e_circuits"], data["cable_e_trays"]), (6, 1))
        self.assertAlmostEqual(data["iz"], 36 * .96 * .79 * .7)
        reopened = CircuitEditor(self.root, editor.answer, ("edge", "W1"))
        self.root.update()
        self.replace(reopened, "cable_e_trays", "1,5")
        methods = reopened.fields.widgets["installation"]
        methods.set(reopened.fields.fields["installation"].display(GENERAL))
        methods.event_generate("<<ComboboxSelected>>")
        self.root.update()
        reopened.ok_button.invoke()
        self.assertFalse(reopened.winfo_exists())
        data = next(e["data"] for e in reopened.answer["edges"] if e["id"] == "W1")
        self.assertEqual(data["installation"], GENERAL)
        self.assertNotEqual(data.get("cable_e_trays"), 1.5)

    def test_compact_read_only_and_internal_connection(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "Selektivitet.voltverk"
        project = load_project(path)
        original = deepcopy(project)
        editor = CircuitEditor(self.root, project, ("edge", "W3"), read_only=True)
        editor.geometry("780x520")
        self.root.update()
        self.assertTrue(editor.fields.widgets["length"].instate(["disabled"]))
        self.assertTrue(self.button(editor, "Valg av kabel…").instate(["disabled"]))
        self.assertFalse(editor.ok_button.winfo_ismapped())
        self.assertTrue(editor.cancel_button.winfo_ismapped())
        self.assertGreaterEqual(editor.cancel_button.winfo_rootx(), editor.winfo_rootx())
        self.assertLessEqual(editor.cancel_button.winfo_rootx() + editor.cancel_button.winfo_width(),
                             editor.winfo_rootx() + editor.winfo_width())
        self.assertAlmostEqual(self.output(editor, "ib_a"), 403.5244, delta=.01)

        def inspect(dialog):
            content = next(descendants(dialog, tk.Text))
            self.assertEqual(str(content["state"]), "disabled")
            text = content.get("1.0", "end")
            self.assertIn("650", text)
            self.assertIn("300", text)
            self.assertTrue(all(w["text"] == "Lukk" for w in descendants(dialog, ttk.Button)))
            self.button(dialog, "Lukk").invoke()

        self.modal(self.button(editor, "Data…").invoke, lambda w: w.title() == "Kabeldata", inspect)
        editor._select_tab("Avansert")
        self.root.update()
        self.assertEqual(editor._tab(), "Avansert")
        wire = ("edge", "T2-Q3")
        editor.lookup.current(editor.choices.index(wire))
        editor.lookup.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(editor.key, wire)
        self.assertNotIn("Valg av kabel…", [w["text"] for w in descendants(editor, ttk.Button)])
        self.assertNotIn("length", editor.fields.variables)
        self.assertFalse(editor.ok_button.winfo_ismapped())
        editor.cancel_button.invoke()
        self.assertIsNone(editor.answer)
        self.assertEqual(project, original)
