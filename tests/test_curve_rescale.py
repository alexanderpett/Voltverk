"""Display-only current rescaling at the published thermal settings."""
from copy import deepcopy
from unittest import TestCase

from curve_rescale import rescaled_display
from equipment_library import apply_equipment, bundled_devices
from fault_trip_evidence import assess_fault
from protection_characteristics import apply_setting, setting_options
from protection_curves import curve_evidence
from protection_picker import invalidate_replaced_time_bindings


class ThermalDisplayTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {r["data"]["order_code"]: r for r in bundled_devices()}
        cls.xt1 = cls.rows["1SDA067416R1"]
        cls.eaton = cls.rows["259077"]

    def test_abb_manual_1_24_axes_are_multiples_of_i1_not_i3(self):
        rows = [r for r in self.rows.values() if r["data"].get("trip_unit") == "TMD"]
        self.assertEqual(len(rows), 8)
        for row in rows:
            device = apply_equipment(dict(kind="breaker", data={}), row)
            for setting in setting_options(device)["ir_a"]:
                data = apply_setting(device, "ir_a", setting)
                before = deepcopy(data)
                band = rescaled_display(data, "AC3")
                if setting == data["rating"]:
                    self.assertFalse(band)
                    self.assertTrue(curve_evidence(data, "AC3").bands)
                else:
                    self.assertIsInstance(band, tuple)
                    self.assertEqual(len(band), 6)
                    self.assertEqual(band[3][0], 3 * setting)
                    self.assertEqual(band[3][1:], (14, 48) if data["rating"] <= 63 else (9.8, 37))
                    self.assertLess(band[-1][0], data["magnetic_setting_a"])
                    self.assertFalse(curve_evidence(data, "AC3").bands)
                self.assertEqual(data, before)

    def test_eaton_curve_051_uses_ir_and_independent_ii(self):
        node = dict(id="Q1", kind="breaker", data=apply_equipment(dict(kind="breaker", data={}), self.eaton))
        for ir in (50, 55.5, 63):
            for ii in (378, 504, 630):
                data = apply_setting(apply_setting(node["data"], "ir_a", ir), "magnetic_setting_a", ii)
                invalidate_replaced_time_bindings({}, node, data)
                band = rescaled_display(data, "AC3")
                self.assertAlmostEqual(band[0][0], 1.61 * ir)
                self.assertEqual(band[0][1:], (78, 1050))
                self.assertAlmostEqual(band[-1][0], 5.35 * ir)
                self.assertLess(band[-1][0], ii)
                self.assertEqual(data["magnetic_setting_a"], ii)
                self.assertFalse(curve_evidence(data, "AC3").bands)
                result = assess_fault(data, dict(system="AC3", voltage_v=400, frequency_hz=50),
                                      band[0][0], "3P", 2000)
                self.assertEqual(result.requirement, "pending")
        self.assertFalse(rescaled_display(dict(node["data"], ir_a=63)))
        self.assertTrue(rescaled_display(dict(node["data"], ir_a="55,5")))

    def test_no_replacement_or_unverified_curve(self):
        data = dict(self.xt1["data"], ir_a=85)
        for system in ("DC", "AC1", "RCD", ""):
            self.assertFalse(rescaled_display(data, system))
        for key, value in (
            ("ir_a", 84), ("ir_a", None), ("ir_a", float("nan")), ("order_code", []),
            ("equipment_profile_id", "local"), ("manufacturer", "example"), ("model", "copy"),
            ("system", "DC"), ("profile_id", "custom"), ("rating", 125), ("poles", 2), ("magnetic_setting_a", 900), ("trip_unit", "TMA"),
            ("frequency_hz", 400), ("curve_setting_a", 105), ("curve_ref", "unknown"),
            ("curve_conditions", "new"), ("curve_time_kind", "clearing"), ("curve_graphics", [{}]),
            ("curve_invalidated_by", ["magnetic_setting_a"]), ("_curve_warning", "stale"),
            ("instantaneous_a", [1, 2]), ("protection_model", "custom"),
        ):
            with self.subTest(key=key, value=value):
                self.assertFalse(rescaled_display({**data, key: value}))
        changed = deepcopy(data)
        changed["curve_points"][0][1] *= .5
        self.assertFalse(rescaled_display(changed))
        self.assertTrue(rescaled_display(data))
        self.assertFalse(rescaled_display(dict(self.rows["A9F74316"]["data"], ir_a=10)))

    def test_eaton_rejects_dial_conflicts(self):
        data = dict(self.eaton["data"], ir_a=54, magnetic_setting_a=504)
        for key, value in (
            ("ir_a", 49), ("ir_a", 64), ("magnetic_setting_a", 377), ("magnetic_setting_a", 631),
            ("magnetic_setting_range_a", [300, 600]), ("curve_invalidated_by", ["ii_a"]),
            ("curve_invalidated_by", ["magnetic_setting_a", "tr_s"]), ("trip_unit", "other"),
        ):
            with self.subTest(key=key):
                self.assertFalse(rescaled_display({**data, key: value}))
