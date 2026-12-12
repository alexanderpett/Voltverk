import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from arc_flash_ui import configure_project, energy_text
from main import App
from project import load_project, save_project
from project_sessions import ProjectSession


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "Lysbuestudie-8-cal.voltverk"


def widgets(parent, kind):
    for widget in parent.winfo_children():
        if isinstance(widget, kind):
            yield widget
        yield from widgets(widget, kind)


def button(parent, label):
    return next(b for b in widgets(parent, ttk.Button) if b.cget("text") == label)


def enter_limit(dialog, value):
    entry = next(widgets(dialog, ttk.Entry))
    entry.delete(0, "end")
    entry.insert(0, value)


class ArcFlashDesktop(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        prefs = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": prefs}))
        self.addCleanup(self.root.destroy)
        self.app = App(self.root)
        self.root.update()
        self.project = load_project(EXAMPLE)
        self.app.switch(self.project)
        self.root.update()

    def open_board(self, config):
        board = next(n for n in self.project["nodes"] if n["id"] == "T1")
        if config is None:
            board["data"].pop("arc_flash")
        else:
            board["data"]["arc_flash"] = config
        view = self.app.open_arc_study()
        view.select_point(board["id"])
        return board["data"], view

    def open_limit(self, parent):
        button(parent, "Prosjektgrense…").invoke()
        self.root.update()
        modal = self.root.grab_current()
        self.assertIsInstance(modal, tk.Toplevel)
        self.assertEqual(str(modal.transient()), str(parent.winfo_toplevel()))
        return modal

    def test_export_catalogue_for_selected_site_and_settings(self):
        view = self.app.open_arc_study()
        view.select_point("T2")
        self.root.update()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "coverage.csv"
            with patch("arc_flash_ui.filedialog.asksaveasfilename", return_value=str(path)):
                button(view.details, "Eksporter tidsgrunnlag for vern…").invoke()
            import csv
            with path.open(encoding="utf-8-sig", newline="") as file:
                rows = list(csv.DictReader(file, delimiter=";"))
            self.assertEqual(len(rows), 1185)
            self.assertEqual(len({r["Artikkelnummer"] for r in rows}), len(rows))
            self.assertTrue(all(r["Artikkelnummer"] for r in rows))
            c120 = next(r for r in rows if r["Artikkelnummer"] == "A9N18389")
            self.assertIn("CA908024E", c120["Kilde til tidsgrunnlag i katalogen"])
            self.assertEqual(c120["Kilde til anvendt brytetid"], "")
            row = next(r for r in rows if r["Innstillingsgrunnlag"] == "Montert i dette feltet")
            self.assertEqual(row["Oppstrøms vern"], "Q2")
            self.assertEqual(row["Arbeidssted"], "Tavlefelt B")
            self.assertEqual([value for key, value in row.items() if "total brytetid maks [s]" in key],
                             ["0,32"] * 4)

    def test_optional_module_and_limit_survive_native_save_and_undo(self):
        self.project["settings"].pop("arc_flash")
        self.app.update_all()
        self.assertTrue(self.app.arc_button.winfo_manager())
        dialog = self.app.open_arc_study()
        self.assertEqual(float(next(widgets(dialog, ttk.Entry)).get().replace(",", ".")), 8)
        button(dialog, "Avbryt").invoke()
        self.assertNotIn("arc_flash", self.project["settings"])
        dialog = self.app.open_arc_study()
        button(dialog, "Bruk").invoke()
        self.root.update()
        win = self.app.arc_window
        self.assertTrue(win.back_button.winfo_ismapped())
        self.assertEqual(win.sites["T1"]["status"], "pass")
        self.assertEqual(win.sites["T2"]["status"], "fail")
        self.assertEqual(win.sites["T2"]["ppe"], "PPE 3")

        dialog = configure_project(self.app)
        entry = next(widgets(dialog, ttk.Entry))
        entry.delete(0, "end")
        entry.insert(0, "10")
        button(dialog, "Bruk").invoke()
        self.root.update()
        self.assertEqual(win.sites["T2"]["status"], "pass")
        self.assertEqual(win.sites["T2"]["ppe"], "PPE 3")
        self.app.undo()
        self.root.update()
        self.assertEqual(win.sites["T2"]["status"], "fail")

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "Prøve.voltverk"
            with patch("main.filedialog.asksaveasfilename", return_value=path):
                self.assertTrue(self.app.save(as_new=True))
            disk = load_project(path)
            self.app.switch(disk)
            self.root.update()
            self.assertEqual(self.app.arc_window.result["limit_cal_cm2"], 8)
            dialog = configure_project(self.app)
            next(widgets(dialog, ttk.Checkbutton)).invoke()
            button(dialog, "Bruk").invoke()
            self.assertIsNone(self.app.arc_window)
            self.assertTrue(self.app.arc_button.winfo_manager())
            self.assertIn("arc_flash", next(n for n in self.app.project["nodes"] if n["id"] == "T2")["data"])

    def test_diagram_points_cases_and_all_scenarios_follow_active_model(self):
        win = self.app.open_arc_study()
        self.root.update()
        win.drawing.fit()
        self.root.update()
        self.assertIs(win.drawing.project, self.app.drawing.project)
        self.assertEqual(win.drawing._nodes["T1"]["x"], self.app.drawing._nodes["T1"]["x"])
        texts = [win.drawing.itemcget(i, "text") for i in win.drawing.find_withtag("arc-badge")]
        self.assertTrue(any("6,17 cal/cm²" in s and "PPE 2" in s for s in texts))
        self.assertTrue(any("9,88 cal/cm²" in s and "PPE 3" in s for s in texts))
        win.site_table.selection_set("T2")
        self.root.update()
        self.assertEqual(win.uid, "T2")
        self.assertEqual(set(win.case_table.get_children()), {"min_full", "max_full", "min_reduced", "max_reduced"})
        self.assertEqual(win.case_table.heading("sec", "text"), "Brytetid (ms)")
        maximum = next(c for c in win.sites["T2"]["cases"] if c["id"] == "max_full")
        displayed_ms = float(win.case_table.set("max_full", "sec").replace(",", "."))
        self.assertAlmostEqual(displayed_ms, maximum["duration_s"] * 1000, places=2)
        win.book.select(1)
        win.all_button.invoke()
        rows = [win.all_table.item(i, "values") for i in win.all_table.get_children()]
        self.assertTrue(any(r[-1] == "Frakoblet" and r[0] == "Felt B frakoblet" for r in rows))
        self.assertEqual(win.all_result["status"], "fail")
        self.assertEqual(self.app.project["settings"]["scenario"], "Normaldrift")
        self.project["settings"]["scenario"] = "Felt B frakoblet"
        self.app.update_all()
        self.root.update()
        self.assertIsNotNone(win.all_result)
        self.assertEqual(win.book.index("current"), 1)
        self.assertEqual(win.site_table.set("T2", "status"), "Frakoblet")
        self.assertEqual(win.site_table.set("T2", "energy"), "—")

    def test_limit_changes_refresh_diagram_and_visible_scenarios_without_changing_ppe(self):
        win = self.app.open_arc_study()
        win.book.select(1)
        win.all_button.invoke()
        self.root.update()
        diagram_colors = {}
        for limit, expected in ((8, ("Innenfor", "Over grensen")), (10, ("Innenfor", "Innenfor")),
                                (6, ("Over grensen", "Over grensen"))):
            if limit != 8:
                modal = self.open_limit(win.window)
                enter_limit(modal, str(limit))
                button(modal, "Bruk").invoke()
                self.root.update()
            self.assertIn(f"{limit} cal/cm²", win.summary.cget("text"))
            self.assertEqual(win.book.index("current"), 1)
            self.assertEqual(win.all_result["status"], "pass" if limit == 10 else "fail")
            scenario_rows = [win.all_table.item(i, "values") for i in win.all_table.get_children()]
            for uid, status, ppe in zip(("T1", "T2"), expected, ("PPE 2", "PPE 3")):
                self.assertEqual(win.site_table.set(uid, "status"), status)
                self.assertEqual(win.site_table.set(uid, "ppe"), ppe)
                captions = [(win.drawing.itemcget(i, "text"), win.drawing.itemcget(i, "fill"))
                            for i in win.drawing.find_all()
                            if win.drawing._objects.get(i) == ("node", uid) and win.drawing.type(i) == "text"]
                self.assertTrue(any(ppe in text and "cal/cm²" in text for text, _ in captions))
                colors = [color for text, color in captions if status in text]
                self.assertEqual(len(colors), 1)
                diagram_colors[limit, uid] = colors[0]
                rows = {r[0]: r[-1] for r in scenario_rows if r[1] == win.sites[uid]["name"]}
                self.assertEqual(rows, {"Normaldrift": status, "Normal": status,
                                        "Felt B frakoblet": "Frakoblet" if uid == "T2" else status})
        self.assertNotEqual(diagram_colors[8, "T2"], diagram_colors[10, "T2"])
        self.assertNotEqual(diagram_colors[10, "T1"], diagram_colors[6, "T1"])
        self.app.undo()
        self.root.update()
        self.assertEqual(win.result["limit_cal_cm2"], 10)
        self.assertEqual(win.all_result["status"], "pass")
        self.assertEqual(win.book.index("current"), 1)

    def test_limit_modal_restores_the_site_draft_and_keyboard_focus(self):
        win = self.app.open_arc_study()
        win.select_point("T1")
        site = win.edit_site()
        self.root.update()
        entry = next(e for e in widgets(site.window, ttk.Entry) if e.winfo_name() == "working_distance_mm")
        entry.delete(0, "end")
        entry.insert(0, "825,5")
        entry.focus_force()
        self.root.update()
        initial_energy = win.sites["T1"]["energy_cal_cm2"]
        for action, saved_limit in (("WM_DELETE_WINDOW", 8), ("Avbryt", 8), ("Bruk", 10)):
            modal = self.open_limit(site.window)
            self.assertFalse(list(widgets(modal, ttk.Checkbutton)))
            enter_limit(modal, "10")
            if action == "WM_DELETE_WINDOW":
                modal.tk.call(modal.protocol(action))
            else:
                button(modal, action).invoke()
            self.root.update()
            self.assertIs(self.root.grab_current(), site.window)
            self.assertIs(self.root.focus_get(), entry)
            self.assertEqual(entry.get(), "825,5")
            self.assertEqual(win.result["limit_cal_cm2"], saved_limit)
            self.assertEqual(win.sites["T1"]["energy_cal_cm2"], initial_energy)
        site.save_button.invoke()
        self.assertLess(win.sites["T1"]["energy_cal_cm2"], initial_energy)
        self.assertEqual(win.result["limit_cal_cm2"], 10)

    def test_explicit_blank_limit_survives_disabling_and_reopening(self):
        self.project["settings"]["arc_flash"]["limit_cal_cm2"] = 12.5
        win = self.app.open_arc_study()
        modal = self.open_limit(win.window)
        self.assertEqual(float(next(widgets(modal, ttk.Entry)).get().replace(",", ".")), 12.5)
        enter_limit(modal, "")
        button(modal, "Bruk").invoke()
        self.assertEqual(win.sites["T2"]["status"], "calculated")
        modal = configure_project(self.app)
        self.assertEqual(next(widgets(modal, ttk.Entry)).get(), "")
        next(widgets(modal, ttk.Checkbutton)).invoke()
        button(modal, "Bruk").invoke()
        self.assertIsNone(self.app.arc_window)
        path = Path(self.enterContext(TemporaryDirectory())) / "Uten prosjektgrense.voltverk"
        save_project(self.app.project, path)
        self.app.switch(load_project(path))
        modal = self.app.open_arc_study()
        self.assertEqual(next(widgets(modal, ttk.Entry)).get(), "")
        button(modal, "Bruk").invoke()
        win = self.app.arc_window
        self.assertIsNone(win.result["limit_cal_cm2"])
        self.assertEqual(win.site_table.set("T2", "status"), "Uten grense")

    def test_edit_geometry_and_distinguish_line_and_load_side_at_an_incomer(self):
        win = self.app.open_arc_study()
        win.select_point("T1")
        original_energy = win.sites["T1"]["energy_cal_cm2"]
        dialog = win.edit_site()
        dialog.fields["working_distance_mm"].set("609,6")
        dialog.save_button.invoke()
        self.assertLess(win.sites["T1"]["energy_cal_cm2"], original_energy)
        self.app.undo()
        self.assertAlmostEqual(win.sites["T1"]["energy_cal_cm2"], original_energy)
        dialog = win.edit_site()
        dialog.fields["time_mode"].set("Dokumenterte totale brytetider")
        dialog.fields["time_ref"].set("Syntetisk øvre brytetid ved hvert av de fire punktene")
        for key in ("min_full_s", "min_reduced_s", "max_full_s", "max_reduced_s"):
            dialog.fields[key].set("0,025")
        dialog.save_button.invoke()
        self.assertEqual(win.sites["T1"]["status"], "pending")
        dialog = win.edit_site()
        dialog.confirm.set(True)
        dialog.save_button.invoke()
        self.assertEqual(win.sites["T1"]["status"], "pass")
        self.assertAlmostEqual(win.sites["T1"]["cases"][0]["duration_s"], .025)
        win.select_point("Q1")
        dialog = win.edit_site()
        dialog.fields["side"].set("Tilførselsside")
        dialog.save_button.invoke()
        self.assertEqual(win.sites["Q1"]["side"], "line")
        self.assertIsNone(win.sites["Q1"]["device_id"])
        self.assertEqual(win.sites["Q1"]["status"], "pending")
        dialog = win.edit_site()
        dialog.fields["side"].set("Lastside")
        dialog.save_button.invoke()
        self.assertEqual(win.sites["Q1"]["device_id"], "Q1")
        dialog = win.edit_site()
        with patch("arc_flash_ui.messagebox.askyesno", return_value=True):
            button(dialog.window, "Fjern arbeidssted…").invoke()
        self.assertNotIn("Q1", win.sites)
        self.app.undo()
        self.assertIn("Q1", win.sites)

    def test_geometry_suggestions_take_effect_only_when_saved(self):
        board, win = self.open_board(None)
        dimensions = dict(gap_mm=32, working_distance_mm=610, height_mm=508, width_mm=508, depth_mm=508)
        self.assertEqual(win.sites["T1"]["status"], "pending")
        dialog = win.edit_site()
        self.root.update()
        self.assertTrue(dialog.example_note.winfo_ismapped())
        self.assertIn("eksempel", dialog.example_note.cget("text").lower())
        self.assertTrue(dialog.fields["electrode"].get().startswith("VCB ·"))
        entries = {e.winfo_name(): e for e in widgets(dialog.window, ttk.Entry)}
        for name, value in dimensions.items():
            with self.subTest(name=name):
                self.assertTrue(entries[name].instate(["!readonly", "!disabled"]))
                self.assertEqual(float(entries[name].get().replace(",", ".")), value)
        entries["width_mm"].insert("end", "0")
        self.assertNotIn("arc_flash", board)
        self.assertIsNone(win.sites["T1"]["energy_cal_cm2"])
        button(dialog.window, "Avbryt").invoke()
        self.assertNotIn("arc_flash", board)
        self.assertEqual(win.sites["T1"]["status"], "pending")

        dialog = win.edit_site()
        button(dialog.window, "Lagre").invoke()
        self.assertEqual(board["arc_flash"]["electrode"], "VCB")
        self.assertEqual({k: board["arc_flash"][k] for k in dimensions}, dimensions)
        self.assertIsNotNone(win.sites["T1"]["energy_cal_cm2"])
        self.app.undo()
        self.assertEqual(win.sites["T1"]["status"], "pending")

    def test_legacy_partial_geometry_preserves_registered_values_and_overrides(self):
        legacy = dict(electrode="HCB", working_distance_mm=710, width_mm=741.5, time_mode="curve")
        board, win = self.open_board(legacy.copy())
        self.assertEqual(win.sites["T1"]["status"], "pending")
        dialog = win.edit_site()
        self.assertTrue(dialog.fields["electrode"].get().startswith("HCB ·"))
        self.assertEqual(float(dialog.fields["width_mm"].get().replace(",", ".")), legacy["width_mm"])
        self.assertEqual(float(dialog.fields["gap_mm"].get().replace(",", ".")), 32)
        dialog.fields["working_distance_mm"].set("625,5")
        dialog.fields["gap_mm"].set("28")
        button(dialog.window, "Avbryt").invoke()
        self.assertEqual(board["arc_flash"], legacy)

        dialog = win.edit_site()
        dialog.fields["working_distance_mm"].set("625,5")
        dialog.fields["gap_mm"].set("28")
        dialog.save_button.invoke()
        self.assertIsNotNone(win.sites["T1"]["energy_cal_cm2"])
        path = Path(self.enterContext(TemporaryDirectory())) / "Delvis.voltverk"
        save_project(self.app.project, path)
        self.app.switch(load_project(path))
        win = self.app.open_arc_study()
        win.select_point("T1")
        dialog = win.edit_site()
        self.assertTrue(dialog.fields["electrode"].get().startswith("HCB ·"))
        for key, value in dict(gap_mm=28, working_distance_mm=625.5, width_mm=741.5,
                               height_mm=508, depth_mm=508).items():
            self.assertEqual(float(dialog.fields[key].get().replace(",", ".")), value)
        dialog.fields["electrode"].set(dialog.enums["electrode"]["VOA"])
        dialog.save_button.invoke()
        dialog = win.edit_site()
        self.assertTrue(dialog.fields["electrode"].get().startswith("VOA ·"))
        dialog.fields["electrode"].set(dialog.enums["electrode"]["HCB"])
        self.assertEqual(float(dialog.fields["width_mm"].get().replace(",", ".")), legacy["width_mm"])
        dialog.save_button.invoke()
        self.assertIsNotNone(win.sites["T1"]["energy_cal_cm2"])

    def test_geometry_panels_and_save_remain_visible_when_resized(self):
        _, win = self.open_board(None)
        dialog = win.edit_site()
        dialog.window.geometry("780x440")
        self.root.update()
        form, box = dialog.dimensions, dialog.enclosure
        self.assertGreaterEqual(box.winfo_rootx(), form.winfo_rootx() + form.winfo_width())
        self.assertLess(box.winfo_rooty(), form.winfo_rooty() + form.winfo_height())
        note = dialog.example_note
        self.assertIs(note.winfo_containing(note.winfo_rootx() + 4,
                                            note.winfo_rooty() + note.winfo_height() - 2), note)

        dialog.window.geometry("425x440")
        self.root.update()
        self.assertGreaterEqual(box.winfo_rooty(), form.winfo_rooty() + form.winfo_height())
        save = dialog.save_button
        self.assertIs(save.winfo_containing(save.winfo_rootx() + save.winfo_width() // 2,
                                            save.winfo_rooty() + save.winfo_height() // 2), save)
        save.invoke()
        self.assertIsNotNone(win.sites["T1"]["energy_cal_cm2"])

    def test_open_air_and_optional_manual_current_follow_the_selected_study(self):
        board, win = self.open_board(None)
        dialog = win.edit_site()
        dialog.fields["electrode"].set(dialog.enums["electrode"]["VOA"])
        self.root.update()
        self.assertFalse(dialog.enclosure.winfo_ismapped())
        dialog.tabs.select(1)
        self.root.update()
        self.assertFalse(dialog.manual_frame.winfo_ismapped())
        self.assertFalse(dialog.extra_input.winfo_ismapped())
        self.assertEqual(dialog.fields["extra_bolted_ka"].get(), "")
        dialog.save_button.invoke()
        self.assertTrue({"height_mm", "width_mm", "depth_mm"}.isdisjoint(board["arc_flash"]))
        self.assertIsNotNone(win.sites["T1"]["energy_cal_cm2"])
        self.assertFalse(any(c["id"].startswith("extra") for c in win.sites["T1"]["cases"]))

        dialog = win.edit_site()
        dialog.tabs.select(1)
        dialog.fields["time_mode"].set(dialog.enums["time_mode"]["manual"])
        self.root.update()
        self.assertTrue(dialog.manual_frame.winfo_ismapped())
        dialog.fields["time_ref"].set("Syntetisk dokumentasjon for total brytetid")
        for key in ("min_full_s", "min_reduced_s", "max_full_s", "max_reduced_s"):
            dialog.fields[key].set("0,025")
        dialog.extra_check.invoke()
        self.root.update()
        self.assertTrue(dialog.extra_input.winfo_ismapped())
        dialog.fields["extra_bolted_ka"].set("16")
        dialog.confirm.set(True)
        dialog.save_button.invoke()
        self.assertEqual(win.sites["T1"]["status"], "pending")
        cases = {c["id"]: c for c in win.sites["T1"]["cases"]}
        self.assertEqual(cases["max_full"]["duration_s"], .025)
        self.assertIsNone(cases["extra_full"]["duration_s"])
        self.assertIsNone(cases["extra_reduced"]["duration_s"])

        dialog = win.edit_site()
        dialog.fields["extra_full_s"].set("0,031")
        dialog.fields["extra_reduced_s"].set("0,046")
        dialog.confirm.set(True)
        dialog.save_button.invoke()
        self.assertIsNotNone(win.sites["T1"]["energy_cal_cm2"])
        cases = {c["id"]: c for c in win.sites["T1"]["cases"]}
        self.assertEqual(cases["extra_full"]["duration_s"], .031)
        self.assertEqual(cases["extra_reduced"]["duration_s"], .046)
        dialog = win.edit_site()
        dialog.extra_check.invoke()
        dialog.confirm.set(True)
        dialog.save_button.invoke()
        self.assertIsNotNone(win.sites["T1"]["energy_cal_cm2"])
        self.assertFalse(any(c["id"].startswith("extra") for c in win.sites["T1"]["cases"]))

    def test_reader_can_inspect_results_and_cannot_commit_geometry_or_settings(self):
        folder = self.enterContext(TemporaryDirectory())
        path = Path(folder) / "Leser.voltverk"
        board = next(n for n in self.project["nodes"] if n["id"] == "T1")
        board["data"]["arc_flash"].pop("depth_mm")
        save_project(self.project, path)
        session = ProjectSession.open(path, reading=True)
        self.addCleanup(session.close)
        self.app.switch(session.model, path, session)
        win = self.app.open_arc_study()
        win.select_point("T1")
        dialog = win.edit_site()
        self.assertEqual(win.sites["T1"]["status"], "pending")
        self.assertEqual(dialog.fields["depth_mm"].get(), "")
        self.assertFalse(hasattr(dialog, "save_button"))
        self.assertTrue(next(widgets(dialog.window, ttk.Entry)).instate(["readonly"]))
        nested = self.open_limit(dialog.window)
        entry = next(widgets(nested, ttk.Entry))
        self.assertTrue(entry.instate(["readonly"]))
        self.assertEqual(float(entry.get().replace(",", ".")), 8)
        self.assertFalse(any(b.cget("text") == "Bruk" for b in widgets(nested, ttk.Button)))
        button(nested, "Lukk").invoke()
        self.assertIs(self.root.grab_current(), dialog.window)
        dialog.fields["working_distance_mm"].set("609,6")
        before = self.app.project
        dialog.save()
        self.assertEqual(before, load_project(path))
        conf = self.open_limit(win.window)
        self.assertTrue(next(widgets(conf, ttk.Checkbutton)).instate(["disabled", "selected"]))
        entry = next(widgets(conf, ttk.Entry))
        self.assertTrue(entry.instate(["readonly"]))
        self.assertEqual(float(entry.get().replace(",", ".")), 8)
        self.assertFalse(any(b.cget("text") == "Bruk" for b in widgets(conf, ttk.Button)))

    def test_energy_on_either_side_of_limit_remains_distinguishable(self):
        self.assertEqual(energy_text(8.0, 8), "8")
        self.assertEqual(energy_text(8.0000002, 8), "> 8")
        self.assertEqual(energy_text(7.9999, 8), "< 8")
        self.assertEqual(energy_text(9.876, 9.876), "9,876")
        self.assertEqual(energy_text(9.8751, 9.876), "< 9,876")
        win = self.app.open_arc_study()
        modal = self.open_limit(win.window)
        enter_limit(modal, "9,876")
        button(modal, "Bruk").invoke()
        self.root.update()
        self.assertIn("9,876 cal/cm²", win.summary.cget("text"))
        self.assertEqual(win.site_table.set("T2", "energy"), "> 9,876")
