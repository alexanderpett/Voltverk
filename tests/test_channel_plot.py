"""Exercise a real chart, including the distinction between the draft, overlays and time evidence."""
from copy import deepcopy
from pathlib import Path
import tkinter as tk
import unittest

from coordination_ui import CoordinationWindow
from coordination_plot import residual_plot
from equipment_library import bundled_devices, apply_equipment
from project import load_project

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ChannelChart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = bundled_devices()

    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.root.destroy)
        self.root.update()
        self.project = load_project(EXAMPLES / "Elektroniske-vern-24V.voltverk")

    def open_chart(self, device="Q1", **options):
        w = CoordinationWindow(self.root, self.project, ("node", device), self.rows, **options)
        self.root.update()
        w._draw()
        return w

    def drawn_text(self, canvas):
        return " ".join(canvas.itemcget(k, "text") for k in canvas.find_all() if canvas.type(k) == "text")

    def test_dc_chart_shows_only_installed_curve_and_local_markers(self):
        base = deepcopy(self.project)
        w = self.open_chart("Q2")
        self.assertFalse(hasattr(w, "compare_picker"))
        self.assertEqual(w.test_table.set("SC", "ratio"), "> 1,3")
        w.dc_marks[0].set("4")
        w.dc_marks[1].set("10,5")
        w.cut.set("5,5")
        w._probe_update()
        self.root.update()
        canvas = w.canvas
        self.assertIn("0,02 s", w.probe_result.get())
        self.assertIn("Ik ende", self.drawn_text(canvas))
        self.assertIn("× In", self.drawn_text(canvas))
        self.assertTrue(canvas.find_withtag("dc-range"))
        self.assertTrue(canvas.find_withtag("assumed"))
        self.assertTrue(canvas.find_withtag("dc-step"))
        self.assertFalse(canvas.find_withtag("B"))
        self.assertEqual(len(w.series), 1)
        self.assertFalse(w.series[0][1].band_at(5.5))
        w.guide_button.invoke()
        w.axis_button.invoke()
        self.root.update()
        self.assertFalse(canvas.find_withtag("assumed"))
        self.assertEqual(w.probe_result.get().count("5,5 A"), 1)
        self.assertIn("Likestrøm [A]", self.drawn_text(canvas))
        w.dc_marks[1].set("-5")
        self.root.update()
        self.assertIn("positiv", w.mark_info.cget("text"))
        w.accept()
        self.assertIsNone(w.answer)
        self.assertEqual(base, self.project)

    def test_dc_profiles_cannot_be_pinned_in_library(self):
        from tempfile import TemporaryDirectory
        from equipment_library import EquipmentDialog, Library
        with TemporaryDirectory() as folder:
            ui = EquipmentDialog(self.root, Library(Path(folder) / "test.sqlite"),
                                 "breaker", None, None, False)
            self.addCleanup(ui.win.destroy)

            def select(uid):
                ui.tree.selection_set(uid)
                self.root.update()
                self.assertEqual(ui.current()["id"], uid)

            select("ABB-S201-B16")
            ui.pin_button.invoke()
            select("ABB-S201-C16")
            self.assertTrue(ui.canvas.find_withtag("B"))
            for uid in ("abb-2CDE601102R0110-4A", "phoenix-2905744-2A", "Eaton-279128"):
                select(uid)
                self.assertFalse(ui.pin_button.winfo_manager())
                self.assertFalse(ui.canvas.find_withtag("B"))
                self.assertIsNone(ui.pinned)
                ui.pin()
                self.assertIsNone(ui.pinned)
            select("ABB-S201-C16")
            self.assertTrue(ui.pin_button.winfo_manager())
            self.assertFalse(ui.canvas.find_withtag("B"))
            ui.pin_button.invoke()
            self.assertEqual(ui.pinned["id"], "ABB-S201-C16")

    def test_detached_chart_rejects_overlay_with_dc_data(self):
        from time_current import draw_chart
        canvas = tk.Canvas(self.root, width=800, height=420)
        canvas.pack()
        self.root.update()
        profiles = {r["id"]: r["data"] for r in self.rows}
        abb, phoenix, ac = (profiles[uid] for uid in (
            "abb-2CDE601102R0110-4A", "phoenix-2905744-2A", "ABB-S201-C16"))
        for active, pinned in ((abb, phoenix), (phoenix, ac), (ac, abb), (ac, profiles["Eaton-279128"])):
            draw_chart(canvas, active, compare=pinned)
            self.assertTrue(canvas.find_withtag("A"))
            self.assertFalse(canvas.find_withtag("B"))
        draw_chart(canvas, ac, compare=profiles["ABB-S201-B16"])
        self.assertTrue(canvas.find_withtag("B"))

    def test_adjust_and_commit_one_channel_only(self):
        original = deepcopy(self.project)
        w = self.open_chart("Q2")
        self.assertEqual(w.test_table.set("SC", "outcome"), "Typisk 0,02 s")
        self.assertIn("dc_double_feed", w.settings)
        w.cut.set("5,5")
        w._probe_update()
        w._draw()
        self.assertIn("0,02 s", w.probe_result.get())
        for key, value in (("dc_channel", 8), ("rating", 1)):
            widget = w.settings[key]
            widget.current(w.product_panel.fields[key].values.index(value))
            widget.event_generate("<<ComboboxSelected>>")
            self.root.update()
        self.assertIn("strømbegrensning", w.probe_result.get())
        self.assertEqual(w.test_table.set("SC", "amp"), "> 1,3")
        self.assertEqual(self.project, original)
        w.accept()
        node = next(n for n in w.answer["nodes"] if n["id"] == "Q2")
        data = node["data"]
        self.assertEqual((data["rating"], data["dc_channel"], data["dc_limit_factor"]), (1, 8, 2))
        self.assertEqual(data["dc_trip_points"][1]["current_a"], 1.3)
        self.assertNotIn("curve_invalidated_by", data)

    def test_read_only_or_cancel_does_not_alter_the_profile(self):
        original = deepcopy(self.project)
        for locked in (True, False):
            w = self.open_chart(read_only=locked)
            self.assertEqual(w.settings["rating"].instate(["disabled"]), locked)
            w.change_product("rating", 6)
            self.assertEqual(w.series[0][2]["rating"], 4 if locked else 6)
            w.cancel()
            self.assertEqual(self.project, original)

    def test_scaled_ac_display_survives_edit_without_creating_a_time_band(self):
        self.project = load_project(EXAMPLES / "Automatsikring-C16.voltverk")
        node = next(n for n in self.project["nodes"] if n["id"] == "Q1")
        row = next(r for r in self.rows if r["data"].get("order_code") == "259077")
        node["data"] = apply_equipment(dict(kind="breaker", data={"tag": "Q1"}), row)
        w = self.open_chart()
        for key, val in (("ir_a", "55,5"), ("magnetic_setting_a", "510")):
            box = w.settings[key]
            box.set(val)
            w._typed_setting(key, box)
            self.root.update()
        self.assertFalse(w.dc_box.winfo_manager())
        self.assertTrue(w.canvas.find_withtag("scaled-thermal"))
        self.assertFalse(w.series[0][1].bands)
        self.assertEqual(w.series[0][2]["ir_a"], 55.5)
        box = w.settings["ir_a"]
        box.set("90")
        w._typed_setting("ir_a", box)
        self.assertEqual(w.series[0][2]["ir_a"], 55.5)
        w.accept()
        self.assertTrue(any(n["data"].get("magnetic_setting_a") == 510 for n in w.answer["nodes"]))

    def test_residual_plot_in_milliamperes(self):
        data = next(r["data"] for r in self.rows if r["kind"]=="rcd" and r["data"].get("residual_tests"))
        canvas = tk.Canvas(self.root, width=800, height=420)
        canvas.pack()
        self.root.update()
        residual_plot(canvas, [data])
        self.assertIn("[mA]", self.drawn_text(canvas))
        self.assertIn("Holdestrøm", self.drawn_text(canvas))
        self.assertTrue(canvas.find_withtag("mcb-test"))
        residual_plot(canvas, [data], guides=False)
        self.assertFalse(canvas.find_withtag("assumed"))
        self.assertTrue(canvas.find_withtag("mcb-test"))

    def test_selector_follows_channel_rating_after_adjustment(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from equipment_library import EquipmentDialog, Library
        from vern_settings import apply_product_setting

        node = next(n for n in self.project["nodes"] if n["id"] == "Q2")
        with TemporaryDirectory() as folder:
            picker = EquipmentDialog(self.root, Library(Path(folder) / "test.sqlite"),
                                     "breaker", node, None, True, self.project)
            picker.filters["model"].set("2905744")
            picker.filters["rating"].set("4")
            self.root.update()
            self.assertNotIn("Sammenlign", picker.study_button.cget("text"))
            selection = picker.current()
            preview = deepcopy(picker.candidate_project(selection))
            selected = next(n for n in preview["nodes"] if n["id"] == "Q2")
            profiles = [r for r in picker.catalogue if not r.get("installed")]
            selected["data"] = apply_product_setting(selected["data"], "rating", .5, profiles)
            with patch("time_current.edit_coordination", return_value=preview):
                picker.coordinate()
            self.root.update()
            self.assertEqual(picker.current()["data"]["rating"], .5)
            self.assertEqual(picker.filters["rating"].get(), "0,5")
            self.assertEqual(picker.staged_id, picker.current()["id"])
            self.assertEqual(node["data"]["rating"], 4)
            picker.use()
            self.assertEqual(picker.project_result, preview)
