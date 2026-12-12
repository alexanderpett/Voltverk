"""DC source editor, steady operating voltage and evidence on a synthetic branch."""

import os
import tempfile
import tkinter as tk
import unittest
from copy import deepcopy
from pathlib import Path

from app_settings import ProjectDefaults, preferences
from cable_overview import cable_overview
from circuit_editor import CircuitEditor
from dc_supply import DC_GROUND, MID_CONDUCTOR
from engineering import evaluate
from project import new_project
from protection_picker import characteristic_data
from protection_study import study_context
from report_print import object_inputs, source_schedule
from spreadsheet import Workbook, project_workbook
from upstream import NETWORK_PRESETS, SOURCE_TYPES, edit_network_fields

TELECOM = "48 V DC TN-S · L+ til jord (telekom)"


def network():
    project = new_project()
    supply = dict(NETWORK_PRESETS["24 V DC IT · isolert"], source_type="dc", dc_set_voltage=25,
                  dc_umin=22, dc_rmax=.1, dc_ref="Samlet modell", dc_psu_count=2,
                  dc_bank_current_a=6, dc_bank_ref="Syntetisk lastdeling")
    project["nodes"] = [
        dict(id="S", kind="source", name="DC", data=supply, x=150, y=80),
        dict(id="Q", kind="breaker", name="Q", data=dict(rating=6), x=150, y=180),
        dict(id="L", kind="load", name="L", data=dict(kw=.12), x=150, y=280),
    ]
    project["edges"] = [
        dict(id="w", name="w", source="S", target="Q", data=dict(kind="wire")),
        dict(id="C", name="C", source="Q", target="L", data=dict(kind="cable", length=10,
             area=2, rho=.02, dc_rho_max=.02, dc_return_path="equal", drop_limit=4, drop_ref="Krav")),
    ]
    return project


def row(project, key):
    return next(r for r in evaluate(project) if r["key"] == key)


class DCNetwork(unittest.TestCase):
    def test_regulated_source_changes_receiving_voltage_not_drop_or_fault_model(self):
        project = network()
        original = deepcopy(project)
        drop = row(project, "drop")
        # 5 A at nominal voltage, equal conductors, 0.2 ohm loop and 1 V drop.
        self.assertEqual(row(project, "load")["actual"], 5)
        self.assertAlmostEqual(drop["total_drop_v"], 1)
        self.assertAlmostEqual(drop["total_drop_pct"], 100 / 24)
        self.assertEqual(drop["status"], "fail")
        self.assertEqual(drop["end_voltage_v"], 24)
        self.assertEqual(cable_overview(project, project["edges"][-1])["voltages"], {"+/−": 24})
        self.assertAlmostEqual(row(project, "fault")["actual"], 22 / .3)
        self.assertEqual(project, original)
        del project["nodes"][0]["data"]["dc_set_voltage"]
        self.assertEqual(row(project, "drop")["end_voltage_v"], 23)
        self.assertAlmostEqual(row(project, "fault")["actual"], 22 / .3)

    def test_incompatible_return_invalidates_downstream_drops(self):
        project = network()
        upstream = project["edges"][0]["data"]
        upstream.update(project["edges"][-1]["data"], dc_return_path="other")
        final = project["edges"][-1]
        final["data"].update(drop_limit=20, drop_override=30, drop_reason="Syntetisk")
        def drops():
            return [r for r in evaluate(project) if r["key"] == "drop"]
        self.assertTrue(all(r["status"] == "pending" and r.get("end_voltage_v") is None for r in drops()))
        self.assertFalse(cable_overview(project, final)["voltages"])
        del upstream["dc_return_path"]
        self.assertTrue(all(r["status"] == "pending" for r in drops()))
        self.assertIn("Bekreft returveien", drops()[1]["detail"])
        upstream["dc_return_path"] = "equal"
        self.assertEqual(cable_overview(project, final)["voltages"], {"+/−": 23})
        self.assertEqual(drops()[-1]["status"], "pass")

    def test_parallel_capacity_is_a_documented_total(self):
        project = network()
        source = project["nodes"][0]["data"]
        supply = row(project, "dc_supply")
        self.assertEqual((supply["actual"], supply["limit"], supply["psu_count"], supply["status"]), (5, 6, 2, "pass"))
        del source["dc_bank_ref"]
        self.assertEqual(row(project, "dc_supply")["status"], "pending")
        source.update(dc_bank_current_a=4)
        self.assertEqual(row(project, "dc_supply")["status"], "fail")
        with self.assertRaises(ValueError):
            edit_network_fields(source, {"dc_psu_count": 1.25}, is_source=True)

    def test_voltage_and_count_changes_invalidate_old_data_but_preserve_assembly(self):
        source = network()["nodes"][0]["data"]
        for patch in ({"dc_psu_count": 3}, {"dc_set_voltage": 26}):
            result = edit_network_fields(source, patch, is_source=True)
            for key in ("dc_ref", "dc_umin", "dc_rmax", "dc_bank_ref", "dc_bank_current_a"):
                self.assertNotIn(key, result)
                self.assertEqual(result["network_study_archive"][-1]["data"][key], source[key])
        revised = edit_network_fields(source, dict(dc_psu_count=3, dc_bank_current_a=8,
                                                  dc_bank_ref="Ny dokumentasjon"), is_source=True)
        self.assertEqual((revised["dc_bank_current_a"], revised["dc_bank_ref"]), (8, "Ny dokumentasjon"))
        ac = edit_network_fields(source, {"source_type": "network"}, is_source=True)
        self.assertFalse(any(key.startswith("dc_") for key in ac))
        self.assertNotIn("network_ground", ac)

    def test_a_new_nominal_voltage_resets_trim_unless_replaced_explicitly(self):
        project = network()
        source = project["nodes"][0]["data"]
        for changes in ({"voltage": 48}, {"network_profile": TELECOM}):
            new = edit_network_fields(source, changes, is_source=True)
            self.assertNotIn("dc_set_voltage", new)
            self.assertEqual(new["network_study_archive"][-1]["data"]["dc_set_voltage"], 25)
            project["nodes"][0]["data"] = new
            self.assertEqual(row(project, "drop")["source_voltage_v"], 48)
        new = edit_network_fields(source, {"voltage": 48, "dc_set_voltage": 50}, is_source=True)
        self.assertEqual(new["dc_set_voltage"], 50)

    def test_legacy_network_is_readable_without_inferred_polarity_or_TN(self):
        prior = dict(system="DC", voltage=24, earthing="DC poljordet", network_ground="pole")
        project = network()
        project["nodes"][0]["data"] = prior
        self.assertEqual(row(project, "drop")["source_voltage_v"], 24)
        self.assertEqual(row(project, "dc_supply")["status"], "pending")
        self.assertEqual(edit_network_fields(prior, {}, is_source=True), prior)
        self.assertEqual(preferences({"network": "24 V DC · poljordet"})["layout"], "dc")
        self.assertEqual(preferences({"network": "110 V DC · isolert"})["layout"], "dc")

    def test_invalid_setting_blocks_fault_and_receiving_voltage(self):
        project = network()
        source = project["nodes"][0]["data"]
        source["dc_set_voltage"] = 21
        self.assertEqual(row(project, "fault")["status"], "pending")
        source["dc_set_voltage"] = "bad"
        self.assertIsNone(row(project, "drop")["end_voltage_v"])
        self.assertEqual(row(project, "dc_supply")["status"], "pending")
        self.assertFalse(cable_overview(project, project["edges"][-1])["voltages"])

    def test_polarity_and_midpoint_are_independent_of_distribution_system(self):
        source = network()["nodes"][0]["data"]
        for scheme in ("TN", "TN-S", "TT"):
            patched = edit_network_fields(source, dict(earthing=scheme), is_source=True)
            self.assertNotIn("network_ground", patched)
            for ground in ("positive", "negative", "mid"):
                result = edit_network_fields(patched, dict(network_ground=ground), is_source=True)
                self.assertEqual(result["earthing"], scheme)
                self.assertEqual(result["network_ground"], ground)
        for patch in (dict(network_ground="positive"), dict(dc_mid_conductor="PEM"),
                      dict(earthing="TN-S", network_ground="mid", dc_mid_conductor="PEM")):
            with self.assertRaises(ValueError):
                edit_network_fields(source, patch, is_source=True)
        valid = edit_network_fields(source, dict(earthing="TN-C", network_ground="mid",
                                                 dc_mid_conductor="PEM"), is_source=True)
        it = edit_network_fields(valid, dict(earthing="IT"), is_source=True)
        self.assertNotIn("dc_mid_conductor", it)
        self.assertEqual(it["network_ground"], "isolated")

    def test_sustained_dc_fault_needs_trip_evidence_at_the_setting(self):
        from test_dc_endpoint import circuit
        project = circuit()
        project["nodes"][0]["data"]["dc_set_voltage"] = 115
        self.assertEqual(row(project, "endpoint_protection")["status"], "pending")
        project["nodes"][1]["data"]["dc_trip_voltage"] = 115
        self.assertEqual(row(project, "endpoint_protection")["status"], "pass")
        project["nodes"][1]["data"].update(icu_voltage="110 V DC", icu_ref="Syntetisk prøve")
        self.assertEqual(row(project, "endpoint_protection")["status"], "pending")

    def test_extra_low_voltage_check_needs_review_above_the_limit(self):
        from test_shock_protection import installation, results
        project = installation(earthing="")
        project["nodes"][0]["data"].update(system="DC", voltage=110, dc_set_voltage=120)
        project["nodes"][-1]["data"] = {"shock_metal": "absent"}
        project["edges"][1]["data"].update(shock_method="selv", shock_selv="yes", shock_selv_ref="Test",
                                          shock_selv_earth="isolated", shock_selv_dc="yes")
        self.assertEqual(results(project)["C"]["status"], "pass")
        project["nodes"][0]["data"]["dc_set_voltage"] = 121
        self.assertEqual(results(project)["C"]["status"], "pending")

    def test_electronic_device_screen_covers_adjusted_voltage(self):
        project = network()
        dev = project["nodes"][1]["data"]
        dev.update(operating_system="DC", dc_trip_points=[{}], dc_voltage_range_v=[20, 24.5])
        context = study_context(project, ("node", "Q"))
        self.assertEqual((context["voltage_v"], context["source_voltage_v"]), (24, 25))
        self.assertIn("25 V", characteristic_data(dev, context)["_curve_warning"])
        self.assertEqual(row(project, "protection_voltage")["status"], "fail")

    def test_reports_include_both_voltages_and_reference(self):
        project = network()
        source = project["nodes"][0]
        source["data"].update(earthing="TN", network_ground="positive")
        record = list(source_schedule(project["nodes"]))[0]
        self.assertIn("Un 24 V", record[3])
        self.assertIn("Uinn 25 V", record[3])
        self.assertIn("DC ground", record[4])
        self.assertIn("Syntetisk lastdeling", record[4])
        self.assertIn("Innstilt spenning Uinn (V)", [k for k, *_ in object_inputs(source, {})])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "DC.xlsx"
            project_workbook(path, project, [], {})
            first = Workbook(path).table("Komponenter")[2][0][1]
            self.assertEqual(first["Nominell spenning (V)"], "24")
            self.assertEqual(float(first["Innstilt DC-spenning (V)"]), 25)
            self.assertIn("DC ground", first["DC-systemjording"])


@unittest.skipUnless(os.environ.get("DISPLAY") or os.name == "nt", "Krever Tk-skjerm")
class DCEditor(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.project = network()
        self.dialog = CircuitEditor(self.root, self.project, ("node", "S"))
        self.root.update()

    def choose(self, name, display):
        widget = self.dialog.fields.widgets[name]
        self.assertIn(display, widget.cget("values"))
        widget.set(display)
        widget.event_generate("<<ComboboxSelected>>")
        self.root.update()

    def test_telecom_preset_from_new_project_dialog(self):
        form = ProjectDefaults(self.root, {})
        form.network.set(TELECOM)
        form.network.event_generate("<<ComboboxSelected>>")
        self.root.update()
        project = form.create("Syntetisk 48 V telekom")
        supply = project["nodes"][0]["data"]
        self.assertEqual((supply["system"], supply["earthing"], supply["voltage"], supply["network_ground"]),
                         ("DC", "TN-S", 48, "positive"))
        self.assertNotIn("frequency", supply)
        supply.update(dc_set_voltage=50.5, dc_psu_count=2, dc_bank_current_a=12, dc_bank_ref="Test")
        project["nodes"][1]["data"].update(existing_a=5, capacity=15)
        project["edges"][0]["data"].update(length=10, area=2, rho=.02, dc_return_path="equal",
                                           drop_limit=4, drop_ref="Test")
        self.assertEqual(row(project, "dc_supply")["status"], "pass")
        self.assertEqual(row(project, "drop")["end_voltage_v"], 49.5)

    def test_network_changes_without_touching_the_saved_project(self):
        self.assertEqual(self.dialog.fields.values(), {})
        self.choose("network_profile", TELECOM)
        self.assertNotIn("dc_set_voltage", self.dialog.obj["data"])
        hint = self.dialog.fields.widgets["dc_set_voltage"].field_advice()
        self.assertIn("48 V", hint.prompt)
        self.assertEqual(self.dialog.fields.variables["network_ground"].get(), DC_GROUND["positive"])
        self.choose("earthing", "TT")
        self.choose("network_ground", DC_GROUND["negative"])
        self.assertEqual(self.dialog.obj["data"]["network_ground"], "negative")
        self.choose("dc_mid_conductor", MID_CONDUCTOR["M"])
        self.dialog.fields.variables["dc_set_voltage"].set("50,5")
        self.dialog.fields.variables["dc_psu_count"].set("3")
        self.assertEqual(self.dialog.fields.values()["dc_set_voltage"], 50.5)
        self.choose("source_type", SOURCE_TYPES["network"])
        self.assertNotIn("dc_set_voltage", self.dialog.fields.fields)
        self.assertNotIn("dc_set_voltage", self.dialog.obj["data"])
        self.assertNotIn("dc_psu_count", self.dialog.obj["data"])
        self.assertNotIn("dc_mid_conductor", self.dialog.fields.fields)
        self.assertIn("frequency", self.dialog.fields.fields)
        self.dialog.cancel()
        self.assertEqual(self.project["nodes"][0]["data"]["dc_set_voltage"], 25)
