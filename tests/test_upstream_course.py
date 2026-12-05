"""Changing a source in the desktop course form must preserve its topology and studies."""
import os
import tkinter as tk
import unittest
from copy import deepcopy

from circuit_editor import CircuitEditor
from project import new_project
from upstream import MODES, NETWORK_PRESETS, SOURCE_TYPES, TYPES, edit_network_fields


class UpstreamModel(unittest.TestCase):
    def test_dc_source_does_not_inherit_ac_specific_basis_from_the_project(self):
        from engineering import resolve_settings
        project = new_project()
        project["settings"]["defaults"] = dict(system="AC3", voltage=690, frequency=60, earthing="IT", standard="IEC 61892")
        project["nodes"].append(dict(id="B", kind="source", name="DC", x=0, y=0, data={"system":"DC"}))
        effective = resolve_settings(project, "node", "B")
        self.assertEqual(effective["standard"], "IEC 61892")
        self.assertFalse({"voltage", "frequency", "earthing"} & effective.keys())
        self.assertFalse({"voltage", "frequency", "earthing"} & effective["_sources"].keys())
        ac = edit_network_fields({}, {"source_type":"generator"}, is_source=True, effective={"system":"DC"})
        self.assertEqual(ac["system"], "AC3")

    def test_selecting_preset_clears_incompatible_values_and_archives_previous_evidence(self):
        before = {**NETWORK_PRESETS["400 V TN-S · 3L + N + PE"], "frequency": 50, "tag": "MAIN",
                  "source_type": "generator", "rated_kva": 100, "generator_pf": .8,
                  "generator_ref": "Plate 1", "ac_r_max": .053, "ac_x_max": .022, "ac_fault_ref": "former"}
        dc = edit_network_fields(before, {"source_type": "dc"}, is_source=True)
        self.assertEqual((dc["source_type"], dc["system"], dc["tag"]), ("dc", "DC", "MAIN"))
        self.assertFalse({"voltage", "frequency", "earthing", "network_secondary", "ac_r_max", "rated_kva"} & dc.keys())
        self.assertEqual(dc["source_nameplate_history"][0]["rated_kva"], 100)
        self.assertEqual(dc["network_study_archive"][0]["data"]["ac_fault_ref"], "former")
        act = edit_network_fields(dc, {"network_profile": "110 V DC · isolert"}, is_source=True)
        self.assertEqual((act["voltage"], act["network_ground"]), (110, "isolated"))
        self.assertEqual(before["rated_kva"], 100)


@unittest.skipUnless(os.environ.get("DISPLAY") or os.name == "nt", "Krever Tk-skjerm")
class CourseModelUI(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.project = new_project()
        self.project["nodes"].append(dict(kind="source", name="Inntak", id="A", x=0, y=0, data={}))
        self.key = ("node", "A")
        self.dialog = CircuitEditor(self.root, self.project, self.key)
        self.root.update()

    def tearDown(self):
        self.root.destroy()

    def choose(self, name, display):
        widget = self.dialog.fields.widgets[name]
        self.assertIn(display, widget.cget("values"))
        widget.set(display)
        widget.event_generate("<<ComboboxSelected>>")
        self.root.update()

    def test_range_and_type_flow_without_child_windows(self):
        self.assertEqual(self.dialog._tab(), "Mating")
        self.assertNotIn("Parallelle kilder", self.dialog.fields.pages)
        self.assertNotIn("dc_rmax", self.dialog.fields.fields)
        self.assertEqual(self.dialog.fields.values(), {})
        self.choose("source_type", SOURCE_TYPES["generator"])
        self.assertIn("generator_kw", self.dialog.fields.fields)
        self.choose("network_profile", "230 V IT · 3L + PE")
        self.assertEqual(self.dialog.obj["data"]["voltage"], 230)
        self.assertNotIn("ln_voltage", self.dialog.fields.fields)
        self.assertEqual(tuple(self.dialog.fields.fault_inputs.kind_widget.cget("values")), (TYPES["3P"], TYPES["LL"]))
        self.choose("source_type", SOURCE_TYPES["dc"])
        self.assertNotIn("generator_kw", self.dialog.fields.fields)
        self.assertNotIn("frequency", self.dialog.fields.fields)
        self.assertIn("dc_rmax", self.dialog.fields.fields)
        self.assertIsNone(self.dialog.fields.fault_inputs)
        self.assertFalse(any(isinstance(child, tk.Toplevel) for child in self.dialog.winfo_children()))
        self.dialog.cancel()
        self.assertEqual(self.project["nodes"][0]["data"], {})

    def test_fault_input_in_same_notebook_with_a_ka_and_partial_data(self):
        self.choose("network_profile", "400 V TN-S · 3L + N + PE")
        self.dialog._select_tab("Kortslutningsdata")
        self.root.update()
        form = self.dialog.fields.fault_inputs
        self.assertEqual(form.fault_voltage.get(), "400")
        self.assertEqual(form.kind, "3P")
        row = form.case_vars["max"]
        row["unit"].set("A")
        row["ik"].set("10000")
        row["pf"].set("0,5")
        row["c"].set("1,05")
        form.reference.set("Rapport R1 side 1")
        form.kind_var.set(TYPES["LN"])
        form.kind_widget.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertAlmostEqual(float(form.fault_voltage.get()), 400/3**.5, places=5)
        form.case_vars["min"]["mode"].set(MODES["rx"])
        form.case_vars["min"]["r"].set("0,02")
        # An incomplete second fault type can be saved without issuing a result for it.
        self.dialog.accept()
        data = self.dialog.answer["nodes"][0]["data"]
        self.assertEqual(data["source_studies"]["3P"]["max"]["ik"], 10)
        self.assertEqual(data["source_studies"]["LN"]["min"]["r"], .02)
        self.assertNotIn("loop_r_max", data)
        self.assertAlmostEqual(data["ac_r_min"], 1.05 * 400 / (3**.5 * 10000) * .5)
        self.assertEqual(self.project["nodes"][0]["data"], {})

    def test_connected_sources_show_parallel_inputs_without_forcing_a_radial_layout(self):
        self.dialog.destroy()
        second = dict(kind="source", name="Reserve", id="B", x=0, y=100, data={})
        self.project["nodes"].append(second)
        self.project["edges"].append(dict(source="B", target="A", id="W", data={"kind":"wire"}))
        original = deepcopy(self.project)
        self.dialog = CircuitEditor(self.root, self.project, self.key)
        self.assertIn("Parallelle kilder", self.dialog.fields.pages)
        self.dialog.accept()
        self.assertIsNone(self.dialog.answer)
        self.assertEqual(self.project, original)


if __name__ == "__main__":
    unittest.main()
