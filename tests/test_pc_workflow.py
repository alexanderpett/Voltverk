"""Normal PC entry points for circuit editing and drawing parallel feeds."""
import copy
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from circuit_editor import CircuitEditor
from main import App


class DesktopCircuitWorkflow(unittest.TestCase):
    def setUp(self):
        config = TemporaryDirectory()
        self.addCleanup(config.cleanup)
        env = patch.dict(os.environ, LOCALAPPDATA=config.name)
        env.start()
        self.addCleanup(env.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        self.app = App(self.root)
        self.root.update()

    def test_project_basis_keeps_ac_frequency_when_switching_to_dc(self):
        from tkinter import ttk

        def controls(parent):
            for widget in parent.winfo_children():
                yield widget
                yield from controls(widget)

        defaults = self.app.project["settings"]["defaults"]
        defaults.update(system="AC3", frequency=60)
        self.app.basis()
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        widgets = list(controls(dialog))
        system = next(w for w in widgets if w.winfo_name() == "system")
        frequency = next(w for w in widgets if w.winfo_name() == "frequency")
        self.assertEqual(frequency.get(), "60")
        frequency.set("ugyldig")
        system.set("Likestrøm")
        self.assertFalse(frequency.winfo_manager())
        system.set("Trefase vekselstrøm")
        self.assertEqual(frequency.winfo_manager(), "grid")
        self.assertEqual(frequency.get(), "ugyldig")
        system.set("Likestrøm")
        next(w for w in widgets if isinstance(w, ttk.Button) and w.cget("text") == "Bruk").invoke()
        self.assertEqual(self.app.project["settings"]["defaults"]["system"], "DC")
        self.assertEqual(self.app.project["settings"]["defaults"]["frequency"], 60)

    def test_one_paste_per_keypress_and_no_diagonal_stack(self):
        app, root = self.app, self.root
        app.add("load", 100, 140)
        drawing = app.drawing
        drawing.focus_force()
        root.update()
        drawing.event_generate("<Control-c>", time=10)
        for stamp in (20, 27, 35):
            drawing.event_generate("<Control-v>", time=stamp)
        self.assertEqual(len(app.project["nodes"]), 2)
        # One X11 keyboard autorepeat event pair.
        drawing.event_generate("<KeyRelease-v>", time=45)
        drawing.event_generate("<Control-v>", time=45)
        self.assertEqual(len(app.project["nodes"]), 2)
        drawing.event_generate("<KeyRelease-v>", time=50)
        drawing.event_generate("<Control-v>", time=58)
        self.assertEqual(len(app.project["nodes"]), 3)
        positions = [(n["x"], n["y"]) for n in app.project["nodes"]]
        self.assertEqual(positions, [(100, 140), (300, 140), (500, 140)])
        app.undo()
        self.assertEqual(len(app.project["nodes"]), 2)

    def test_wires_are_visible_through_crowded_labels_and_cached_during_resize(self):
        app, root = self.app, self.root
        app.add("breaker", 100, 20)
        breaker = app.selection[1]
        for i in range(5):
            app.add("load", 60 + 50*i, 120 + 50*i)
            app.connect(breaker, app.selection[1])
        drawing = app.drawing
        drawing.fit()
        root.update()
        conductors = drawing.find_withtag("conductor")
        node_labels = [item for item in drawing.find_all()
                       if drawing.type(item) == "text" and drawing._objects.get(item, (None,))[0] == "node"
                       and any(tag.startswith("caption-") for tag in drawing.gettags(item))]
        self.assertEqual(len(conductors), 5)
        self.assertGreaterEqual(len(node_labels), 10)
        for item in node_labels:
            hits = drawing.find_overlapping(*drawing.bbox(item))
            self.assertTrue(set(conductors).isdisjoint(hits))
        # Native clipping handles a shrink within the retained sheet, preserving canvas item ids.
        with patch.object(drawing, "_paint", wraps=drawing._paint) as paint:
            drawing._resize(type("Resize", (), {"width": 320, "height": 400})())
            root.update_idletasks()
            self.assertFalse(paint.called)
            self.assertEqual(conductors, drawing.find_withtag("conductor"))

    def test_open_from_drawing_and_tree_cancel_then_undo(self):
        app, root = self.app, self.root
        app.add("ups", 100, 100)
        ups = app.selection
        app.add("board", 100, 260)
        app.connect(ups[1], app.selection[1])
        cable = app.selection
        app.select(ups)
        app.drawing.fit()
        root.update()
        original = copy.deepcopy(app.project)
        initial_history = len(app.history)
        assertions = []

        def edit(commit):
            win = next(w for w in root.winfo_children() if isinstance(w, CircuitEditor))
            try:
                assertions.append(win.key)
                win.fields.variables["rated_kva"].set("32,5")
                assertions.append(win.navigate(cable))
                win.name.set("Mating")
                if commit:
                    win.accept()
            finally:
                if win.winfo_exists():
                    win.cancel()

        root.after(80, edit, False)
        x, y = app.drawing._screen(100, 100)
        for stamp in (100, 180):
            app.drawing.event_generate("<ButtonPress-1>", x=round(x), y=round(y), time=stamp)
            app.drawing.event_generate("<ButtonRelease-1>", x=round(x), y=round(y), time=stamp + 15)
        root.update()
        self.assertEqual(assertions, [ups, True])
        self.assertEqual(app.project, original)
        self.assertEqual(len(app.history), initial_history)

        root.after(80, edit, True)
        app.objects.focus_force()
        app.objects.event_generate("<Return>")
        root.update()
        self.assertEqual(assertions, [ups, True, ups, True])
        self.assertEqual(app.item(ups)["data"]["rated_kva"], 32.5)
        self.assertEqual(app.item(cable)["name"], "Mating")
        self.assertEqual(len(app.history), initial_history + 1)
        app.undo()
        self.assertEqual(app.project, original)
        app.redo()
        self.assertEqual(app.item(cable)["name"], "Mating")

    def test_generator_connections_and_optional_sidebar(self):
        app = self.app
        self.assertFalse(app.show_properties.get())
        for x in (100, 350):
            app.add("generator", x, 100)
        first, second = app.project["nodes"]
        self.assertEqual(first["data"]["source_type"], "generator")
        for _ in range(2):
            app.drawing._wire_start = first["id"], "out"
            app.drawing._start_is_port = True
            app.drawing._finish_wire(("port", second["id"], "out"))
        one, two = app.project["edges"]
        self.assertNotEqual(app.drawing._edge_route(one), app.drawing._edge_route(two))
        for enabled in (True, False):
            app.show_properties.set(enabled)
            app.toggle_properties()
            self.root.update()
            self.assertEqual(str(app.inspector) in map(str, app.shell.panes()), enabled)
            self.assertTrue(Path(app.preference_file).exists())

    def test_ups_feed_leads_remain_separate_in_the_drawing(self):
        self.app.add("ups", 100, 270)
        ups = self.app.selection
        feeders = []
        for x in (280, 370):
            self.app.add("breaker", x, 110)
            feeders.append(self.app.selection[1])
            self.app.connect(feeders[-1], ups[1])
        self.app.apply(ups, "UPS", {"ups_rectifier_feed_id": feeders[0], "ups_bypass_feed_id": feeders[1]})
        routes = [self.app.drawing._edge_route(edge) for edge in self.app.project["edges"]]
        self.assertLess(routes[0][-1][0], routes[1][-1][0])
        self.assertNotEqual(routes[0][-2][1], routes[1][-2][1])


    def test_project_basis_suggestions_preserve_legacy_defaults(self):
        from tkinter import ttk

        def controls(parent):
            for child in parent.winfo_children():
                yield child
                yield from controls(child)

        self.app.project["settings"]["defaults"] = {
            "standard": ["IEC 61892", "IEC 60079"], "voltage": 440,
        }
        original = copy.deepcopy(self.app.project)
        self.app.basis()
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        fields = [w for w in controls(dialog) if hasattr(w, "field_advice")]
        frequency = next(w for w in fields if "60" in w.field_advice().suggestions)
        self.assertEqual(frequency.get(), "")
        confirm = next(w for w in controls(dialog) if isinstance(w, ttk.Button) and w["text"] == "Bruk")
        confirm.invoke()
        self.assertEqual(self.app.project, original)
        self.assertFalse(self.app.history)

    def test_new_project_previews_the_default_and_saves_custom_standards(self):
        from tkinter import ttk
        from standard_basis import project_basis

        def widgets(parent):
            for child in parent.winfo_children():
                yield child
                yield from widgets(child)

        self.app.new()
        dialog = next(window for window in self.root.winfo_children() if isinstance(window, tk.Toplevel))
        self.root.update()
        self.assertEqual(dialog.norms.selected, "base")
        self.assertIn("NEK 400:2026", dialog.norms.applies.cget("text"))
        self.assertIn("IEC 60364", dialog.norms.applies.cget("text"))
        create = next(widget for widget in widgets(dialog)
                      if isinstance(widget, ttk.Button) and widget.cget("text") == "Opprett prosjekt")
        create.invoke()
        self.assertEqual(project_basis(self.app.project)["standard_profile"], "base")

        self.app.new()
        dialog = next(window for window in self.root.winfo_children() if isinstance(window, tk.Toplevel))
        self.root.update()
        norms = dialog.norms
        norms.choice.set(norms.labels["custom"])
        norms.choice.event_generate("<<ComboboxSelected>>")
        norms.listbox.selection_set(0, "end")
        norms.remove.invoke()
        norms.entry.set("IEC 61892-2:2019")
        self.assertIn("IEC 61892-2:2019", norms.applies.cget("text"))
        self.assertNotIn("NEK 400", norms.applies.cget("text"))
        self.assertIn("Grensefaktor uavklart", norms.rule_text.cget("text"))
        create = next(widget for widget in widgets(dialog)
                      if isinstance(widget, ttk.Button) and widget.cget("text") == "Opprett prosjekt")
        create.invoke()
        self.assertEqual(self.app.project["settings"]["defaults"], {
            "standard_profile": "custom", "standard": "IEC 61892-2:2019",
            "system": "AC3", "earthing": "IT", "voltage": 230, "frequency": 50,
        })

    def test_circuit_norm_scope_and_reset_follow_the_drawn_branch(self):
        from engineering import resolve_settings
        from project import load_project

        path = Path(__file__).resolve().parents[1] / "examples" / "Offshore-og-boligkvarter.voltverk"
        project = load_project(path)
        board = next(node for node in project["nodes"] if node["data"].get("standard_profile") == "quarters")
        outgoing = next(edge for edge in project["edges"] if edge["source"] == board["id"])
        self.assertEqual(resolve_settings(project, "edge", outgoing["id"])["standard_profile"], "quarters")

        window = CircuitEditor(self.root, project, ("node", board["id"]))
        window.book.select(window.norm_page)
        self.root.update()
        self.assertEqual(window.norms.selected, "quarters")
        window.norms.scope.current(1)
        window.norms.scope.event_generate("<<ComboboxSelected>>")
        window.ok_button.invoke()
        local = window.answer
        self.assertEqual(resolve_settings(local, "node", board["id"])["standard_profile"], "quarters")
        self.assertEqual(resolve_settings(local, "edge", outgoing["id"])["standard_profile"], "offshore")

        window = CircuitEditor(self.root, local, ("node", board["id"]))
        window.book.select(window.norm_page)
        self.root.update()
        window.norms.reset.invoke()
        self.assertIn("Arvet fra Prosjekt", window.norms.origin.cget("text"))
        window.ok_button.invoke()
        self.assertEqual(resolve_settings(window.answer, "node", board["id"])["standard_profile"], "offshore")

    def test_opt_in_iec_overload_requirement_saves_factor_with_citation(self):
        from field_guidance import IEC_OVERLOAD_RULE
        from tkinter import ttk

        self.app.basis()
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        stack = [dialog]
        buttons = {}
        while stack:
            widget = stack.pop()
            stack.extend(widget.winfo_children())
            if isinstance(widget, ttk.Button):
                buttons[widget["text"]] = widget
        buttons["Bruk 1,45 × Iz (IEC)"].invoke()
        buttons["Bruk"].invoke()
        defaults = self.app.project["settings"]["defaults"]
        self.assertEqual((defaults["i2_factor"], defaults["i2_rule_ref"]), (1.45, IEC_OVERLOAD_RULE))

    def test_tooltip_setting_is_available_to_nested_dialogs(self):
        self.app.help_bubbles.set(False)
        self.app.toggle_help()
        dialog = tk.Toplevel(self.root)
        self.addCleanup(dialog.destroy)
        self.assertEqual(dialog.option_get("fieldHelp", "Voltverk"), "false")
        import json
        self.assertFalse(json.loads(self.app.preference_file.read_text())["felthjelp"])


class ExportedTerminals(unittest.TestCase):
    def test_generators_parallel_branches_and_ups_inputs_in_svg_and_pdf(self):
        from xml.etree import ElementTree
        from reportlab.graphics.shapes import Drawing, PolyLine, String
        from project import new_project
        from report import drawing_routes, schematic
        from report_print import pdf_report, scope_items

        model = new_project("Eksporttest")
        for uid, kind, x, y, data in [
            ("G1", "source", 40, 50, {"source_type": "generator", "system": "AC3"}),
            ("G2", "source", 300, 50, {"source_type": "generator", "system": "AC3"}),
            ("Nett", "source", 80, 160, {"system": "AC3"}),
            ("U", "ups", 320, 320, {"ups_rectifier_feed_id": "G2", "ups_bypass_feed_id": "Nett"}),
        ]:
            model["nodes"].append(dict(id=uid, kind=kind, name=uid, x=x, y=y, data=data))
        for uid, source, target in [
            ("A", "G1", "G2"), ("B", "G1", "G2"), ("O", "Nett", "U"), ("R", "G2", "U")
        ]:
            model["edges"].append(dict(id=uid, source=source, target=target, data={"kind":"wire"}))

        paths, _ = drawing_routes(model)
        self.assertNotEqual(paths["A"], paths["B"])
        self.assertEqual(paths["A"][-1], (300, 74))
        self.assertEqual(paths["B"][-1], (300, 74))
        self.assertEqual(paths["R"][-1], (312, 296))
        self.assertEqual(paths["O"][-1], (328, 296))
        svg = ElementTree.fromstring(schematic(model))
        self.assertEqual([el.text for el in svg.findall(".//{*}text")].count("G"), 2)
        for tagged in svg.findall("{*}path"):
            edge = tagged.find("{*}title").text
            end_x, end_y = paths[edge][-1]
            self.assertTrue(tagged.get("d").endswith(f"L{end_x:g},{end_y:g}"))

        charts = []
        def capture(*args, **kwargs):
            chart = Drawing(*args, **kwargs)
            charts.append(chart)
            return chart
        with TemporaryDirectory() as folder, patch("reportlab.graphics.shapes.Drawing", side_effect=capture):
            target = Path(folder, "schema.pdf")
            pdf_report(target, model, [], scope_items(model, "all", []), {"drawing"}, "Hele prosjektet")
            self.assertTrue(target.read_bytes().startswith(b"%PDF"))
        labels = [item.text for item in charts[0].contents if isinstance(item, String)]
        self.assertEqual(labels.count("G"), 2)
        self.assertIsNotNone(svg.find('.//{*}g[@data-voltverk="external-grid"]'))
        self.assertIn("UPS", labels)
        # Conductors are painted first; following strokes draw the network-equivalent symbol.
        branches = [item.points for item in charts[0].contents[:len(paths)] if isinstance(item, PolyLine)]
        self.assertEqual(len(branches), 4)
        self.assertNotEqual(branches[0], branches[1])
        self.assertEqual(branches[0][-2:], branches[1][-2:])
        self.assertEqual(branches[2][-1], branches[3][-1])
        self.assertGreater(branches[2][-2], branches[3][-2])
