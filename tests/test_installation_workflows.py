"""Installation workflows through the desktop menus, drawing, editors and pickers."""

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
from engineering import resolve_settings
from main import App
from manufacturer_curves import abb_s202_profiles
from project import example_project, new_project, save_project
from project_sessions import ProjectSession
from report_print import pdf_report


def widgets(parent, kind):
    for child in parent.winfo_children():
        if isinstance(child, kind):
            yield child
        yield from widgets(child, kind)


def click(widget, x=4, y=4, stamp=0):
    widget.event_generate("<ButtonPress-1>", x=x, y=y, time=stamp)
    widget.event_generate("<ButtonRelease-1>", x=x, y=y, time=stamp + 10)


class DesktopInstallationWorkflows(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.files = Path(folder.name)
        env = patch.dict(os.environ, LOCALAPPDATA=folder.name, XDG_DATA_HOME=folder.name)
        env.start()
        self.addCleanup(env.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        self.app = App(self.root)
        self.root.update()
        self.stamp = 100

    def button(self, parent, label):
        return next(w for w in widgets(parent, ttk.Button) if w["text"] == label)

    def menu(self, menu, item):
        bar = self.root.nametowidget(self.root["menu"])
        submenu = bar.nametowidget(bar.entrycget(menu, "menu"))
        return submenu.invoke(item)

    def modal(self, open_dialog, title, interact):
        errors = []
        visited = []

        def operate():
            window = next((w for w in widgets(self.root, tk.Toplevel) if
                           (isinstance(w, title) if isinstance(title, type) else w.title() == title)), None)
            try:
                self.assertIsNotNone(window, f"Dialog missing: {title}")
                visited.append(window)
                interact(window)
            except Exception as error:
                errors.append(error)
            finally:
                if window and window.winfo_exists():
                    window.destroy()

        self.root.after(0, operate)
        open_dialog()
        self.root.update()
        if errors:
            raise errors[0]
        self.assertTrue(visited, f"Dialog did not open: {title}")

    def click_on_sheet(self, position):
        x, y = self.app.drawing._screen(*position)
        self.stamp += 500
        click(self.app.drawing, round(x), round(y), stamp=self.stamp)
        self.root.update()

    def place(self, kind, x, y):
        if kind == "transformer":
            palette = next(w for w in widgets(self.root, ttk.Combobox) if "Energiomforming" in w["values"])
            palette.set("Energiomforming")
            palette.event_generate("<<ComboboxSelected>>")
            self.root.update()
        click(self.app.tool_buttons[kind][2], stamp=self.stamp)
        self.click_on_sheet((x, y))
        self.assertEqual(self.app.item()["kind"], kind)
        return self.app.item()["id"]

    def choose_node(self, ident):
        obj = self.app.item(("node", ident))
        self.click_on_sheet((obj["x"], obj["y"]))
        self.assertEqual(self.app.selection, ("node", ident))

    def draw_connection(self, source, destination):
        click(self.app.tool_buttons["connect"][2], stamp=self.stamp)
        self.click_on_sheet(self.app.drawing._port(source, "out"))
        self.click_on_sheet(self.app.drawing._port(destination, "in"))
        obj = self.app.item()
        self.assertEqual((obj["source"], obj["target"]), (source, destination), self.app.state_text.get())
        click(self.app.tool_buttons["select"][2], stamp=self.stamp)
        return obj["id"]

    def edit(self, selection, changes, name=None):
        def fill(window):
            self.assertEqual(window.key, selection)
            if name:
                window.name.set(name)
            for key, value in changes.items():
                field = window.fields.fields[key]
                control = window.fields.widgets[key]
                formatted = field.display(value)
                if isinstance(control, ttk.Combobox):
                    control.set(formatted)
                    if field.choices:
                        control.event_generate("<<ComboboxSelected>>")
                else:
                    control.delete(0, "end")
                    control.insert(0, formatted)
            self.button(window, "OK").invoke()
            self.assertFalse(window.winfo_exists(), window.note["text"] if window.winfo_exists() else "")

        self.assertEqual(self.app.selection, selection)
        self.modal(self.app.open_button.invoke, CircuitEditor, fill)

    def pick_protection(self, ident, amps, *, breaking_status, installed=False):
        self.choose_node(ident)

        def select(window):
            key = f"@installed:{ident}" if installed else f"ABB-S202-C{amps}"
            tree = next(w for w in widgets(window, ttk.Treeview) if "breaking" in w["columns"])
            self.assertTrue(tree.exists(key))
            tree.selection_set(key)
            tree.event_generate("<<TreeviewSelect>>")
            self.root.update_idletasks()
            self.assertEqual(tree.set(key, "breaking"), breaking_status)
            if breaking_status == "For høy spenning":
                self.assertIn("Avvik", tree.item(key, "values"))
                texts = [w.get("1.0", "end") for w in widgets(window, tk.Text)]
                self.assertTrue(any("690 V AC" in t and "440 V AC" in t for t in texts), texts)
            else:
                self.assertNotIn("Innen viste krav", tree.item(key, "values"))
            self.button(window, "Behold montert vern" if installed else "Velg vern").invoke()

        self.modal(lambda: self.menu("Bibliotek", "Velg vern eller utstyr…"), "Vernvalg", select)
        self.assertEqual(self.app.item()["data"]["model"], f"S202-C{amps}")

    def run_f5(self):
        self.app.drawing.focus_force()
        self.root.update()
        self.app.drawing.event_generate("<F5>")
        self.root.update()
        self.assertTrue(self.app.checking)

    def visible_row(self, uid, key):
        iid, row = next((iid, r) for iid, r in self.app.report_rows.items()
                        if r["id"] == uid and r["key"] == key)
        return self.app.result_list.item(iid, "values"), row

    def test_new_690_v_it_distribution_with_230_v_transformer(self):
        self.assertEqual(self.app.project["nodes"], [])
        source = self.place("source", 125, 45)
        self.edit(("node", source), {"network_profile": "690 V IT · 3L + PE", "frequency": 60})
        data = self.app.item()["data"]
        self.assertEqual((data["voltage"], data["earthing"], data["frequency"], data["network_neutral"]),
                         (690, "IT", 60, "none"))
        primary = self.place("board", 125, 125)
        self.edit(("node", primary), {"capacity": 160, "existing_a": 0}, "690 V hovedtavle")
        primary_breaker = self.place("breaker", 60, 230)
        transformer = self.place("transformer", 290, 220)
        self.edit(("node", transformer), {
            "input_ref": "Test: primærdata T1", "input_pf": .9, "efficiency": .97,
            "output_system": "AC1", "output_voltage": 230, "output_ref": "Test: sekundærdata T1",
            "output_earthing": "IT", "output_network_neutral": "none",
        }, "T1 · 690 / 230 V")
        palette = next(w for w in widgets(self.root, ttk.Combobox) if "Vanlige" in w["values"])
        palette.set("Vanlige")
        palette.event_generate("<<ComboboxSelected>>")
        self.root.update()
        secondary = self.place("board", 450, 135)
        self.edit(("node", secondary), {"capacity": 40, "existing_a": 0}, "230 V undertavle")
        secondary_breaker = self.place("breaker", 450, 235)
        load = self.place("load", 570, 265)
        self.edit(("node", load), {"kw": 1, "pf": 1}, "Last på sekundærsiden")
        self.draw_connection(source, primary)
        self.draw_connection(primary, primary_breaker)
        self.draw_connection(primary, transformer)
        self.draw_connection(transformer, secondary)
        self.draw_connection(secondary, secondary_breaker)
        final_cable = self.draw_connection(secondary_breaker, load)
        self.edit(("edge", final_cable), {"phase": "LL"})
        self.pick_protection(primary_breaker, 16, breaking_status="For høy spenning")
        self.pick_protection(secondary_breaker, 16, breaking_status="Mangler Ik")
        self.pick_protection(primary_breaker, 16, breaking_status="For høy spenning", installed=True)
        self.run_f5()
        values, primary_voltage = self.visible_row(primary_breaker, "protection_voltage")
        self.assertEqual((values[0], primary_voltage["actual"], primary_voltage["limit"]), ("Avvik", 690, 440))
        values, secondary_voltage = self.visible_row(secondary_breaker, "protection_voltage")
        self.assertEqual((values[0], secondary_voltage["actual"], secondary_voltage["limit"]), ("Innenfor", 230, 440))
        self.assertEqual(resolve_settings(self.app.project, "node", secondary_breaker)["frequency"], 60)
        _, load_current = self.visible_row(load, "load")
        self.assertAlmostEqual(load_current["current_a"], 1000 / 230)
        _, endpoint = self.visible_row(final_cable, "endpoint_protection")
        self.assertEqual(endpoint["time_status"], "pending")
        self.assertFalse(any(r["key"] == "topology" for r in self.app.results))

    def test_existing_board_spare_breaker_cable_choice_and_recheck(self):
        source = dict(system="AC1", voltage=230, frequency=60, earthing="IT",
                      network_pair="LL", network_neutral="none", loop_kind="LL", loop_u=230,
                      loop_r_min=.05, loop_r_max=.12, loop_x_min=.02, loop_x_max=.04,
                      loop_cmin=.95, loop_cmax=1.05, loop_source_ref="Test: dokumentert LL ved tavle")
        models = {r["id"]: r["data"] for r in abb_s202_profiles()}
        project = new_project("Eksisterende 230 V IT-fordeling")
        project["settings"]["defaults"] = {"drop_limit": 5, "drop_ref": "Prosjektkrav P5", "ambient_temp": 45}
        project["nodes"] = [
            dict(id=uid, name=name, kind=kind, x=x, y=y, data=data)
            for uid, name, kind, x, y, data in (
                ("S1", "Innmating", "source", 190, 50, source),
                ("T1", "Tavle T1", "board", 190, 150, dict(tag="T1", capacity=63, existing_a=0)),
                ("Q16", "Ledig C16", "breaker", 95, 270, models["ABB-S202-C16"]),
                ("Q20", "Ledig C20", "breaker", 300, 270, models["ABB-S202-C20"]),
            )
        ]
        project["edges"] = [
            dict(id=f"F{i}", source=a, target=b, data={"kind": "wire"})
            for i, (a, b) in enumerate((("S1", "T1"), ("T1", "Q16"), ("T1", "Q20")), 1)
        ]
        path = self.files / "Eksisterende.voltverk"
        save_project(project, path)
        with patch("main.filedialog.askopenfilename", return_value=str(path)):
            self.menu("Fil", "Åpne prosjekt…")
        self.assertTrue(self.app.path.samefile(path))
        load = self.place("load", 300, 415)
        self.edit(("node", load), {"kw": 3, "pf": 1}, "Ny 3 kW last")

        def choose_cable(name, expected_status):
            def pick(window):
                search = next(w for w in widgets(window, ttk.Entry) if w.winfo_name() == "product_search")
                search.delete(0, "end")
                search.insert(0, name)
                tree = next(w for w in widgets(window, ttk.Treeview) if "fit" in w["columns"])
                row = next(iid for iid in tree.get_children()
                           if tree.set(iid, "name") == name and tree.set(iid, "source") == "Standard")
                tree.selection_set(row)
                tree.event_generate("<<TreeviewSelect>>")
                self.root.update_idletasks()
                assessment = [w.get("1.0", "end") for w in widgets(window, tk.Text)]
                self.assertTrue(any(f"Spenningsfall fra mating · {expected_status}" in t
                                    for t in assessment), assessment)
                self.button(window, "Bruk valgt kabel").invoke()
            return pick

        def connect(window):
            tree = next(widgets(window, ttk.Treeview))
            self.assertEqual(tuple(tree.get_children()), ("Q16", "Q20"))
            self.assertEqual(tuple(tree.item("Q16", "values")[:4]), ("T1", "Ledig C16", "C", "16"))
            self.assertEqual(tuple(tree.item("Q20", "values")[:4]), ("T1", "Ledig C20", "C", "20"))
            tree.selection_set("Q20")
            list(widgets(window, ttk.Entry))[-1].insert(0, "100")
            self.modal(self.button(window, "Koble til og velg kabel…").invoke, "Velg kabel",
                       choose_cable("RFOU 2x1.5/4 0,6/1 kV", "Avvik"))

        self.modal(lambda: self.menu("Rediger", "Koble last til ledig avgang…"),
                   "Koble last til ledig avgang", connect)
        cable = self.app.item()
        uid = cable["id"]
        self.assertEqual((cable["source"], cable["target"], cable["data"]["length"]), ("Q20", load, 100))
        self.assertFalse(any(e["source"] == "Q16" for e in self.app.project["edges"]))
        self.run_f5()
        initial_values, initial_drop = self.visible_row(uid, "drop")
        self.assertEqual(initial_values[0], "Avvik")
        self.modal(lambda: self.menu("Kontroll", "Velg kabel fra tabell…"), "Velg kabel",
                   choose_cable("RFOU 2x10/10 0,6/1 kV", "Innenfor"))
        self.run_f5()
        final_values, final_drop = self.visible_row(uid, "drop")
        self.assertEqual(final_values[0], "Innenfor")
        self.assertLess(final_drop["actual"], initial_drop["actual"])
        self.assertEqual(self.app.item()["data"]["length"], 100)
        pending = [r for r in self.app.results if r["id"] == uid and r["key"] == "endpoint_protection"]
        self.assertTrue(pending)
        self.assertTrue(all(r["time_status"] == "pending" for r in pending))
        self.pick_protection("Q20", 20, breaking_status="Sjekk vilkår", installed=True)

    def test_reader_report_uses_same_revision_for_scope_and_results(self):
        project = example_project()
        path = self.files / "Tavle.voltverk"
        save_project(project, path)
        writer = ProjectSession.open(path, author="Testskriver")
        self.addCleanup(writer.close)
        self.addCleanup(self.app.end_session)
        with patch("main.filedialog.askopenfilename", return_value=str(path)):
            self.menu("Fil", "Åpne prosjekt…")
        self.assertTrue(self.app.is_reader())

        updated = deepcopy(project)
        updated["name"] = "Oppdatert tavle"
        updated["edges"].append(dict(id="W1", source="Q1", target="M1", data={"kind": "cable", "length": 20}))
        report = self.files / "Kontroll.pdf"

        def choose_after_writer_save(**_):
            writer.save(updated)
            settled = tk.BooleanVar(self.root)
            deadline = monotonic() + 5

            def wait_for_refresh():
                if self.app.project == updated or monotonic() >= deadline:
                    settled.set(True)
                else:
                    self.root.after(25, wait_for_refresh)

            self.root.after(0, wait_for_refresh)
            self.root.wait_variable(settled)
            return str(report)

        def export(window):
            self.button(window, "Lagre PDF…").invoke()

        with patch("report_print.filedialog.asksaveasfilename", side_effect=choose_after_writer_save), \
                patch("report_print.pdf_report", wraps=pdf_report) as render:
            self.modal(lambda: self.menu("Fil", "Rapport og utskrift…"), "Rapport og utskrift", export)
        self.assertEqual(self.app.project, updated)
        render.assert_called_once()
        _, snapshot, rows, items, *_ = render.call_args.args
        self.assertEqual(snapshot, updated)
        self.assertTrue(any(row["id"] == "W1" for row in rows))
        self.assertIn(("edge", "W1"), items)
        self.assertTrue(report.read_bytes().startswith(b"%PDF"))
