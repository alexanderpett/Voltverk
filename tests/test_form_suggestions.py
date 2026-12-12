"""Selection and input guidance should survive editing without changing source drawings."""

import os
import tempfile
import tkinter as tk
import unittest
from copy import deepcopy
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from circuit_editor import CircuitEditor
from circuit_fields import CircuitFields
from equipment_library import EquipmentDialog, Library, device_class
from equipment_types import gear_type
from inspector import Inspector
from project import new_project


@unittest.skipUnless(os.environ.get("DISPLAY") or os.name == "nt", "Krever Tk-skjerm")
class FormSuggestions(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.project = new_project()
        self.project["settings"]["defaults"].update(system="AC3", voltage=400, frequency=50, earthing="IT")
        self.node = dict(id="Q1", name="Q1 · Jordfeilautomat", kind="breaker", x=50, y=50,
                         data=dict(device_class="Jordfeilautomat"))
        self.project["nodes"].append(self.node)
        self.key = ("node", "Q1")

    def form(self):
        return CircuitFields(ttk.Notebook(self.root), self.project, self.key)

    def test_input_marker_tracks_live_values_and_preserves_inheritance(self):
        self.node["data"]["state"] = "unknown"
        form = self.form()
        self.assertEqual(form.values(), {})
        self.assertIn("30", form.widgets["residual_ma"]["values"])
        self.assertIn("A", form.widgets["rcd_type"]["values"])
        for key in ("rating", "state", "residual_ma", "rcd_type"):
            self.assertTrue(form.widgets[key].cget("style").startswith("Missing."))
        self.assertEqual(form.widgets["rating"].prompt_widget.cget("fg"), "#972717")
        form.variables["rating"].set("16")
        form.variables["state"].set("Lukket")
        self.assertFalse(form.widgets["rating"].cget("style"))
        self.assertFalse(form.widgets["state"].cget("style"))
        self.assertFalse(form.widgets["ir_a"].cget("style"))
        form.variables["adjustable_ir"].set("Ja")
        self.assertTrue(form.widgets["ir_a"].cget("style"))
        form.variables["adjustable_ir"].set("Nei")
        self.assertFalse(form.widgets["ir_a"].cget("style"))
        self.assertEqual(self.node["data"], {"device_class": "Jordfeilautomat", "state": "unknown"})

    def test_ac_dc_and_zero_baseline(self):
        self.node.update(kind="board", data={})
        form = self.form()
        self.assertFalse(form.widgets["voltage"].cget("style"))
        self.assertTrue(form.widgets["existing_a"].cget("style"))
        form.variables["existing_a"].set("0")
        self.assertFalse(form.widgets["existing_a"].cget("style"))
        self.node.update(kind="load", data={"kw": 4})
        self.project["edges"] = []
        ui = Inspector(self.root, lambda *args: None, self.fail)
        ui.show(self.project, self.key, [])
        field, variable, _ = ui._fields["system"]
        pf = ui._fields["pf"][2]
        self.assertTrue(pf.cget("style"))
        voltage = ui._fields["voltage"][2]
        variable.set(field.display("DC"))
        self.assertFalse(pf.cget("style"))
        self.assertTrue(voltage.cget("style"))
        self.assertNotIn("400 V", voltage.field_advice().prompt)
        variable.set(field.display("AC3"))
        self.assertTrue(pf.cget("style"))
        self.assertFalse(voltage.cget("style"))
        self.assertIn("400 V", voltage.field_advice().prompt)
        ui._fields["pf"][1].set("0,95")
        self.assertFalse(pf.cget("style"))

    def test_cable_requirements_follow_route_and_table_without_setting_values(self):
        from cable_catalog import GENERAL

        self.project["nodes"].append(dict(id="L1", name="Last", kind="load", x=200, y=50, data={}))
        self.project["edges"] = [dict(id="W1", source="Q1", target="L1", data=dict(kind="cable"))]
        editor = CircuitEditor(self.root, self.project, ("edge", "W1"))
        form = editor.fields
        self.assertTrue(form.widgets["length"].cget("style"))
        self.assertEqual(form.variables["cable_extra_factor"].get(), "1")
        self.assertNotIn("cable_extra_factor", form.values())
        form.variables["installation"].set(form.fields["installation"].display("E"))
        self.assertTrue(form.widgets["cable_e_circuits"].cget("style"))
        self.assertFalse(form.widgets["cable_e_clearance"].cget("style"))
        form.variables["cable_e_trays"].set("2")
        self.assertTrue(form.widgets["cable_e_clearance"].cget("style"))
        form.variables["installation"].set(form.fields["installation"].display(GENERAL))
        self.assertFalse(form.widgets["cable_e_circuits"].cget("style"))
        self.assertFalse(form.widgets["cable_e_clearance"].cget("style"))
        editor.cancel()
        self.assertEqual(self.project["edges"][0]["data"], {"kind": "cable"})

    def test_missing_class_keeps_filter_and_never_substitutes_a_different_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Library(Path(tmp) / "vern.sqlite")
            library.all = lambda: [dict(id="mcb", name="Test MCB", kind="breaker",
                                        data=dict(device_class="Automatsikring", rating=10))]
            picker = EquipmentDialog(self.root, library, "breaker", self.node, None, True, self.project)
            self.assertEqual(picker.filters["device_class"].get(), "Jordfeilautomat")
            self.assertEqual(set(picker.rows), {"@installed:Q1"})
            self.assertIn("Ingen katalogtreff", picker.counter.get())
            picker.use()
            self.assertEqual(picker.project_result, self.project)

    def picker(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        library = Library(Path(temp.name) / "vern.sqlite")
        library.save(dict(id="residual", name="Test jordfeilbryter", kind="rcd",
                          data=dict(rating=40, residual_ma=30, rcd_type="A")))
        library.save(dict(id="rcbo", name="Test jordfeilautomat", kind="breaker",
                          data=dict(device_class="RCBO", rating=16, residual_ma=30, rcd_type="A")))
        library.save(dict(id="motor", name="Test motorvern", kind="motor_protection", data=dict(rating=25)))
        return EquipmentDialog(self.root, library, self.node["kind"], self.node, None, True, self.project)

    def test_filtered_rcbo_then_select_mcb_and_cancel_outer_draft(self):
        self.node["data"].update(tag="-F01", residual_ma=30, starter_contactor_id="K1", skip_rating=True,
                                 febdok_equipment={"status": "source", "product": {"TrippingClass": "RCBO"}})
        before = deepcopy(self.project)
        picker = self.picker()
        self.assertEqual(picker.filters["device_class"].get(), "Jordfeilautomat")
        self.assertEqual(len(picker.rows), 234 + 2)
        self.assertTrue({"rcbo", "@installed:Q1", "ABB-2CSR256140R1164",
                         "Schneider Electric-A9D32616"}.issubset(picker.rows))
        self.assertEqual({device_class(r) for r in picker.rows.values()}, {"Jordfeilautomat"})
        picker.filters["basis"].set("Jordfeilprøver")
        self.assertEqual(len(picker.rows), 58)
        self.assertEqual(picker.tree.set("Schneider Electric-A9D32616", "basis"), "Jordfeilprøver")
        preview = picker.candidate_project(picker.rows["Schneider Electric-A9D32616"])["nodes"][0]
        self.assertEqual(gear_type(preview["kind"], preview["data"]), "rcbo")
        self.assertEqual(preview["data"]["residual_ma"], 30)
        self.assertEqual(preview["data"]["order_code"], "A9D32616")
        picker.reset_filters()
        picker.tree.selection_set("ABB-S203-C6")
        picker.use()
        chosen = picker.project_result
        result = chosen["nodes"][0]
        self.assertEqual(gear_type(result["kind"], result["data"]), "mcb")
        self.assertEqual(result["name"], "Q1 · Automatsikring")
        self.assertEqual(result["data"]["tag"], "-F01")
        self.assertEqual(result["data"]["starter_contactor_id"], "K1")
        self.assertTrue(result["data"]["skip_rating"])
        self.assertNotIn("residual_ma", result["data"])
        self.assertEqual(result["data"]["febdok_equipment"]["status"], "replaced")
        editor = CircuitEditor(self.root, self.project, self.key)
        with patch("equipment_library.choose_protection", return_value=chosen):
            editor.pick_equipment()
        self.assertEqual(editor.gear_kind.get(), "Automatsikring")
        self.assertNotIn("residual_ma", editor.fields.variables)
        editor.cancel()
        self.assertEqual(before, self.project)

    def test_rcd_and_motor_kind_changes_are_explicit_and_reversible(self):
        self.node.update(kind="rcd", name="Q1 · Jordfeilbryter",
                         data=dict(device_class="Jordfeilbryter", residual_ma=30))
        picker = self.picker()
        self.assertEqual(len(picker.rows), 95 + 2)
        self.assertTrue({"residual", "@installed:Q1", "Schneider Electric-A9R51240"}.issubset(picker.rows))
        self.assertEqual({device_class(r) for r in picker.rows.values()}, {"Jordfeilbryter"})
        self.assertFalse(picker.screening.context["chain"])
        self.assertEqual(picker.tree.set("residual", "fit"), "Uavklart")
        picker.reset_filters()
        result = picker.candidate_project(picker.rows["motor"])["nodes"][0]
        self.assertEqual(result["kind"], "motor_protection")
        self.assertNotIn("residual_ma", result["data"])
        self.assertEqual(self.node["kind"], "rcd")
        picker.win.destroy()
        self.node.update(kind="motor_protection", name="Q1 · Motorvern", data={})
        picker = self.picker()
        self.assertEqual(set(picker.rows), {"motor", "@installed:Q1"})
        picker.reset_filters()
        result = picker.candidate_project(picker.rows["residual"])["nodes"][0]
        self.assertEqual(result["kind"], "rcd")
        self.assertEqual(result["data"]["residual_ma"], 30)
        picker.win.destroy()
