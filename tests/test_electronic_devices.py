"""Electronic 24 V channel presets and the boundary between display and design."""
from copy import deepcopy
import json
import unittest

from equipment_library import apply_equipment, validate_profile
from protection_curves import curve_evidence
from time_current import resolve_device
from vern_electronic import electronic_profiles, display_points
from vern_exchange import validate_device


def preset(code, amps):
    return next(r for r in electronic_profiles()
                if r["data"]["order_code"] == code and r["data"]["rating"] == amps)


class ElectronicProtection(unittest.TestCase):
    def test_every_channel_has_specific_identity_and_no_clearing_assumption(self):
        rows = list(electronic_profiles())
        self.assertEqual(len(rows), 75)
        self.assertEqual(len({r["id"] for r in rows}), 75)
        self.assertEqual(len({r["data"]["order_code"] for r in rows}), 17)
        self.assertEqual(len({r["data"]["gtin"] for r in rows if "gtin" in r["data"]}), 16)
        self.assertEqual(sum(len(display_points(r["data"])) for r in rows), 180)
        for row in rows:
            with self.subTest(device=row["id"]):
                exported = validate_device(json.loads(json.dumps(row, allow_nan=False)))
                d = validate_profile(exported)["data"]
                self.assertEqual(d["etim_class"], "EC003538")
                self.assertIn(d["order_code"], d["equipment_ref"])
                self.assertIn("https://", d["curve_ref"])
                self.assertIn(d["rating"], d["dc_settings_a"])
                self.assertEqual(d["poles"], 1)
                self.assertTrue(display_points(d, "DC"))
                evidence = curve_evidence(d, "DC")
                self.assertEqual(evidence.mcb_tests, display_points(d))
                self.assertFalse(evidence.bands or evidence.limits or evidence.reference_windows)
                self.assertFalse({"trip_s", "trip_a", "curve_points", "dc_trip_voltage",
                                  "i2_a", "instantaneous_a", "icu_ka"}.intersection(d))

    def test_cbm_eight_channels_use_per_output_current_not_total_module_current(self):
        cbm = preset("2905744", 2)["data"]
        self.assertEqual(cbm["dc_channels"], 8)
        self.assertEqual(cbm["dc_module_max_a"], 80)
        self.assertEqual(cbm["dc_settings_a"], [0.5, 1, 2, 4, 6, 10])
        self.assertEqual(cbm["dc_limit_factor"], 1.5)
        self.assertEqual(preset("2905744", 1)["data"]["dc_limit_factor"], 2)
        normal, fast = display_points(cbm)
        self.assertEqual((normal.current_a, normal.lower_s, normal.upper_s), (2.2, 29.5, 30.5))
        self.assertEqual((fast.current_a, fast.lower_s, fast.upper_s), (2.6, 0.005, 0.05))
        self.assertTrue(fast.above_threshold)
        self.assertFalse(normal.above_threshold)
        compact = preset("2906031", 4)["data"]
        self.assertEqual(compact["dc_channels"], 4)
        self.assertEqual(compact["dc_module_max_a"], 16)
        fast = display_points(compact)[1]
        self.assertEqual((fast.current_a, fast.lower_s, fast.upper_s), (8, None, 0.01))
        self.assertTrue(fast.above_threshold)

    def test_epd24_entry_advanced_and_single_output_have_different_limits(self):
        entry = display_points(preset("2CDE601102R0110", 6)["data"])
        self.assertEqual([p.current_a for p in entry], [6.3, 8.1, 12, 15, 18])
        self.assertTrue(all(p.above_threshold for p in entry))
        self.assertEqual([p.upper_s for p in entry], [3, 0.5, 0.1, 0.012, 0.002])
        for amps, factor in ((0.5, 8), (1, 4), (2, 2), (3, 1.6), (5, 1.6), (6, 1.4), (12, 1.4)):
            data = preset("2CDE601102R0512", amps)["data"]
            self.assertEqual(data["dc_limit_factor"], factor)
            fast = display_points(data)[1]
            self.assertAlmostEqual(fast.current_a, factor * amps)
            self.assertEqual((fast.lower_s, fast.upper_s), (0.01, 1))
        fixed = preset("2CDE601101R2006", 6)["data"]
        self.assertIn("0,104 s", fixed["curve_conditions"])
        self.assertEqual(fixed["dc_limit_factor"], 1.8)
        self.assertEqual(display_points(fixed)[1].lower_s, 0.1)
        self.assertNotIn("CP-C.1", preset("2CDE601101R2003", 3)["data"]["curve_conditions"])
        self.assertEqual(preset("2CDE601101R2008", 8)["data"]["dc_limit_factor"], 1.5)
        self.assertEqual(preset("2CDE601101R2012", 12)["data"]["dc_limit_factor"], 1.3)

    def test_mismatch_malformed_points_and_unrecorded_setting_are_not_plotted(self):
        data = preset("2905744", 4)["data"]
        for change in (dict(operating_system="AC"), dict(curve_setting_a=1), dict(rating=1),
                       dict(curve_ref=""), dict(curve_invalidated_by="rating"),
                       dict(voltage_v=48), dict(voltage_v=12), dict(ir_a=3), dict(dc_trip_points=[{}])):
            self.assertFalse(display_points(dict(data, **change)))
        self.assertFalse(display_points(data, "AC3"))
        for change in (dict(upper_s=float("nan")), dict(current_a=True), dict(lower_s=45),
                       dict(label=""), dict(label="SC"), dict(label=" SC "), dict(above_threshold="yes")):
            bad = deepcopy(data)
            bad["dc_trip_points"][0].update(change)
            self.assertFalse(display_points(bad))
        node = dict(kind="breaker", name="Q1", data=dict(order_code="2905744"))
        result, *_ = resolve_device(node, list(electronic_profiles()))
        self.assertFalse(display_points(result))

    def test_switching_profile_discards_stale_dc_and_external_times(self):
        node = dict(kind="breaker", name="Q1",
                    data=dict(trip_a=100, trip_s=0.01, trip_ref="Test", tag="-F02"))
        node["data"] = apply_equipment(node, preset("2905744", 1))
        self.assertNotIn("trip_s", node["data"])
        self.assertEqual(display_points(node["data"])[0].current_a, 1.1)
        node["data"] = apply_equipment(node, preset("2905744", 6))
        self.assertEqual(display_points(node["data"])[0].current_a, 6.6)
        node["data"] = apply_equipment(node, dict(
            id="ac", kind="breaker", name="AC", data=dict(operating_system="AC", rating=6)))
        self.assertFalse(any(k.startswith("dc_") for k in node["data"]))
        self.assertEqual(node["data"]["tag"], "-F02")


def dc_fixture():
    from equipment_types import draw_component
    from project import example_project
    project = example_project()
    project["nodes"][0]["data"] = dict(system="DC", voltage=24)
    node = project["nodes"][1]
    node["kind"], node["data"] = draw_component("electronic_dc")
    node["data"]["tag"] = "-F01"
    project["nodes"][2]["data"] = dict(kw=0.01)
    project["edges"].append(dict(id="W1", source="Q1", target="M1", data=dict(kind="wire")))
    return project, node


class ElectronicInstallation(unittest.TestCase):
    def test_active_terminal_voltage_mismatch_in_picker_and_installed_device(self):
        from engineering import evaluate
        from protection_picker import Screening, characteristic_data

        project, device = dc_fixture()
        row = preset("2905744", 2)
        device["data"] = apply_equipment(device, row)
        for system, volts, mismatch in (("DC", 12, True), ("DC", 16.5, False), ("DC", 24, False),
                                        ("DC", 30, False), ("DC", 48, True), ("AC1", 230, True)):
            with self.subTest(system=system, volts=volts):
                project["nodes"][0]["data"].update(system=system, voltage=volts)
                picked = Screening(project, device)
                checks = picked.assess_with_overload(row)
                fit = picked.suitability(row, checks, picked.breaking(row))
                self.assertEqual(fit.label == "Avvik", mismatch)
                local = characteristic_data(device["data"], picked.context)
                self.assertEqual(bool(display_points(local, system)), not mismatch)
                errors = [r for r in evaluate(project) if r["key"] == "protection_voltage"]
                self.assertEqual([(r["id"], r["status"]) for r in errors], [("Q1", "fail")] if mismatch else [])

    def test_manual_article_change_invalidates_channel_and_product_evidence(self):
        from circuit_editor import CircuitDraft

        project, device = dc_fixture()
        device["data"] = apply_equipment(device, preset("2905744", 4))
        draft = CircuitDraft(project)
        key = ("node", "Q1")
        draft.apply_fields(key, {"order_code": "ANNET"}, device["name"])
        updated = draft.items[key]["data"]
        self.assertEqual(updated["order_code"], "ANNET")
        self.assertFalse({"gtin", "curve_ref", "description", "equipment_profile_id"} & updated.keys())
        self.assertFalse(any(k.startswith("dc_") for k in updated))
        draft = CircuitDraft(project)
        draft.apply_fields(key, {"description": "Lokal beskrivelse"}, device["name"])
        draft.change_gear_type(key, "mcb")
        self.assertEqual(draft.items[key]["data"]["description"], "Lokal beskrivelse")

    def test_channel_selection_form_save_reopen_and_change_type(self):
        import tkinter as tk
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from circuit_editor import CircuitEditor
        from equipment_library import EquipmentDialog, Library
        from inspector import Inspector
        from project import load_project, save_project

        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.geometry("1050x740")
        root.update()
        key = ("node", "Q1")
        with TemporaryDirectory() as tmp, patch("vern_store.database", return_value=Path(tmp) / "test.sqlite"):
            for sku, rating, count in (("2905744", 2, 2), ("2CDE601102R0110", 6, 5), ("2CDE601101R2905", 0.5, 2)):
                with self.subTest(code=sku):
                    project, device = dc_fixture()
                    ui = CircuitEditor(root, project, key)
                    root.update()
                    self.assertNotIn("630", ui.fields.widgets["rating"]["values"])
                    self.assertNotIn("ir_a", ui.fields.variables)
                    picker = EquipmentDialog(ui, Library(),
                                             "breaker", ui.obj, None, True, ui.session.project)
                    self.assertEqual(picker.filters["device_class"].get(), "Elektronisk vern DC")
                    picker.filters["model"].set(sku)
                    picker.filters["rating"].set(str(rating).replace(".", ","))
                    self.assertEqual(len(picker.rows), 1)
                    picker.pages.select(2)
                    root.update()
                    self.assertEqual(len(picker.test_items), count)
                    picker.pages.select(1)
                    root.update()
                    self.assertTrue(picker.canvas.find_withtag("mcb-test"))
                    picker.use_button.invoke()
                    with patch("equipment_library.choose_protection", return_value=picker.project_result):
                        ui.pick_equipment()
                    self.assertNotIn("ir_a", ui.fields.variables)
                    self.assertNotIn("rating", ui.fields.variables)
                    self.assertIn("trip_s", ui.fields.variables)
                    self.assertNotIn("rating", device["data"])
                    ui.accept()
                    path = Path(tmp) / (sku + ".voltverk")
                    save_project(ui.answer, path)
                    stored = load_project(path)
                    self.assertEqual(ui.answer, stored)
                    original = stored["nodes"][1]["data"]
                    self.assertEqual(original["rating"], rating)
                    self.assertEqual(original["order_code"], sku)
                    self.assertEqual(len(display_points(original)), count)
                    panel = Inspector(root, lambda *args: None, self.fail)
                    panel.show(stored, key, [])
                    self.assertNotIn("ir_a", panel._fields)
                    self.assertNotIn("ac_breaking_ka", panel._fields)
                    panel.destroy()
                    ui = CircuitEditor(root, stored, key)
                    root.update()
                    for name in ("Automatsikring", "Elektronisk vern DC"):
                        ui.gear_kind.set(name)
                        ui.gear_kind.event_generate("<<ComboboxSelected>>")
                        root.update()
                        data = ui.obj["data"]
                        self.assertEqual(data["tag"], "-F01")
                        if name == "Automatsikring":
                            self.assertNotIn("description", data)
                            self.assertFalse(any(k.startswith("dc_") for k in data))
                        else:
                            self.assertEqual(data, original)
                    ui.cancel()
