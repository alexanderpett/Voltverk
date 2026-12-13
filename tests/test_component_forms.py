"""Exercise live electrical context through the two desktop property entry points."""

import os
import tkinter as tk
import unittest
from copy import deepcopy

from circuit_editor import CircuitEditor
from inspector import Inspector
from project import new_project


def model(kind, **data):
    project = new_project()
    project["settings"]["defaults"].update(system="AC3", frequency=50, voltage=400)
    project["nodes"].append(dict(id="A1", name="Utstyr", kind=kind, x=100, y=100, data=data))
    return project


@unittest.skipUnless(os.environ.get("DISPLAY") or os.name == "nt", "Krever Tk-skjerm")
class ElectricalContextForms(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.key = ("node", "A1")

    def test_ups_input_output_and_bypass_are_independent_and_accept_preserves_hidden_data(self):
        project = model("ups", output_system="AC3", output_frequency=50, ups_bypass_voltage=400,
                        input_pf=0.98, ups_dc_voltage=110)
        old = deepcopy(project)
        dialog = CircuitEditor(self.root, project, self.key)
        self.root.update()
        form = dialog.fields
        self.assertEqual([dialog.book.tab(tab, "text") for tab in dialog.book.tabs()], ["UPS", "Avansert"])
        form.focus_field("ups_dc_voltage")
        self.assertEqual(dialog._tab(), "Nett- og beregningsgrunnlag")
        self.assertFalse(form.focus_field("dc_umin"))
        form.variables["output_frequency"].set("ugyldig")
        form.variables["output_system"].set(form.fields["output_system"].display("DC"))
        self.assertFalse(form.widgets["output_frequency"].winfo_manager())
        self.assertTrue(form.widgets["input_pf"].winfo_manager())
        self.assertTrue(form.focus_field("dc_umin"))
        form.variables["dc_umin"].set("95,5")
        self.assertTrue(form.focus_field("ups_bypass_mode"))
        form.variables["ups_bypass_voltage"].set("ugyldig")
        form.variables["ups_bypass_mode"].set(form.fields["ups_bypass_mode"].display("absent"))
        self.assertFalse(form.widgets["ups_bypass_voltage"].winfo_manager())
        self.assertTrue(form.widgets["ups_short_current_a"].winfo_manager())
        form.variables["ups_bypass_mode"].set(form.fields["ups_bypass_mode"].display("available"))
        with self.assertRaises(ValueError):
            form.values(focus_error=False)
        form.variables["ups_bypass_mode"].set(form.fields["ups_bypass_mode"].display("absent"))
        dialog.accept()
        saved = dialog.answer["nodes"][0]["data"]
        self.assertEqual((saved["output_system"], saved["dc_umin"]), ("DC", 95.5))
        self.assertEqual((saved["ups_bypass_voltage"], saved["output_frequency"]), (400, 50))
        self.assertEqual(project, old)

    def test_clear_local_override_and_cancel(self):
        project = model("load", system="DC", kw=2.0, pf=0.8)
        old = deepcopy(project)
        dialog = CircuitEditor(self.root, project, self.key)
        form = dialog.fields
        self.assertFalse(form.focus_field("pf"))
        self.assertNotIn("Hz", form.network_caption.get())
        form.variables["system"].set(form.fields["system"].display(None))
        self.assertTrue(form.focus_field("pf"))
        self.assertIn("50 Hz", form.network_caption.get())
        self.assertIn("400 V", form.network_caption.get())
        form.variables["pf"].set("0,93")
        dialog.calculate()
        self.assertEqual(dialog._tab(), "Kontroller")
        self.assertEqual(dialog.obj["data"]["pf"], 0.93)
        self.assertNotIn("system", dialog.obj["data"])
        dialog.cancel()
        self.assertEqual(project, old)

    def test_inspector_input_and_output_controls_track_nettype_before_apply(self):
        project = model("inverter", system="DC", output_system="AC3", output_frequency=50)
        saved = []
        ui = Inspector(self.root, lambda *args: saved.append(args), self.fail)
        ui.pack()
        ui.show(project, self.key, [])
        self.assertFalse(ui.focus_field("input_pf"))
        self.assertFalse(ui.focus_field("dc_umin"))
        self.assertTrue(ui.focus_field("output_frequency"))
        ui._fields["output_frequency"][1].set("ikke et tall")
        field, variable, _ = ui._fields["output_system"]
        variable.set(field.display("DC"))
        self.assertFalse(ui.focus_field("output_frequency"))
        self.assertTrue(ui.focus_field("dc_umin"))
        self.assertFalse(ui._groups_by_field["ac_fault_mode"].master.winfo_manager())
        variable.set(field.display("AC3"))
        self.assertTrue(ui._groups_by_field["ac_fault_mode"].master.winfo_manager())
        ui.revert()
        self.assertFalse(ui._dirty)
        self.assertFalse(saved)
        field, variable, _ = ui._fields["system"]
        variable.set(field.display(None))
        self.assertTrue(ui.focus_field("input_pf"))
        ui._fields["input_pf"][1].set("0,8")
        self.assertTrue(ui.flush())
        self.assertEqual(saved[-1][2]["input_pf"], 0.8)
        self.assertNotIn("system", saved[-1][2])

    def test_read_only_transformer_allows_navigation_and_excludes_new_dc_equivalents(self):
        project = model("transformer", output_system="AC3", rated_kva=100, output_voltage=230)
        dialog = CircuitEditor(self.root, project, self.key, read_only=True)
        self.root.update()
        self.assertNotIn("DC · likestrøm", dialog.fields.widgets["output_system"].cget("values"))
        self.assertNotIn("dc_umin", dialog.fields.fields)
        for title in ("Normgrunnlag", "Kontroller", "Nett- og beregningsgrunnlag", "Transformator"):
            dialog._select_tab(title)
            self.root.update()
            self.assertEqual(dialog._tab(), title)
        self.assertFalse(dialog.book.chooser.instate(["disabled"]))
        self.assertTrue(dialog.fields.widgets["rated_kva"].instate(["disabled"]))
        dialog.cancel()

    def test_change_shock_method_discards_inactive_invalid_draft_and_keeps_prior_study(self):
        project = model("load", kw=1, pf=1, shock_method="ads", shock_ads_mode="rcd", earthing="TT",
                        shock_ads_tt_ra_ohm=50)
        dialog = CircuitEditor(self.root, project, self.key)
        form = dialog.fields
        self.assertTrue(form.focus_field("shock_ads_tt_ra_ohm"))
        self.assertFalse(form.focus_field("shock_ads_it_first"))
        form.variables["shock_ads_tt_ra_ohm"].set("ugyldig")
        form.variables["shock_method"].set(form.fields["shock_method"].display("insulation"))
        self.assertFalse(form.focus_field("shock_ads_tt_ra_ohm"))
        self.assertTrue(form.focus_field("shock_insulation"))
        dialog.accept()
        data = dialog.answer["nodes"][0]["data"]
        self.assertEqual(data["shock_method"], "insulation")
        self.assertEqual(data["shock_ads_tt_ra_ohm"], 50)
