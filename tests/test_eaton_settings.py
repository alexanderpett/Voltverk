"""Eaton CA013003EN p. 58, 259077. Installed readings and applicability."""

from math import inf, nextafter
from unittest import TestCase

from engine import protection_current
from equipment_library import apply_equipment, supplied_profiles
from fault_trip_evidence import assess_fault
from manufacturer_clearing import clearing_domains
from protection_characteristics import (
    apply_setting, discrete_ir_steps, setting_characteristic, setting_defaults,
    setting_options, setting_ranges,
)
from protection_curves import curve_evidence, table_assessment
from time_current import resolve_device


class EatonSettingTests(TestCase):
    @classmethod
    def setUpClass(cls):
        profiles = {p["id"]: p for p in supplied_profiles()}
        cls.profile = profiles["Eaton-259077"]
        cls.device = apply_equipment({"kind": "breaker", "data": {}}, cls.profile)
        cls.faz = profiles["Eaton-278873"]["data"]
        cls.context = dict(system="AC3", voltage_v=400, frequency_hz=50,
                           ik_max_a=1499, ik_max_for_breaking=True)

    def test_installed_readings_are_independent_and_do_not_create_dial_steps(self):
        device, _ = resolve_device({"kind": "breaker", "data": self.device}, [self.profile])
        bounds = {"ir_a": (50, 63), "magnetic_setting_a": (378, 630)}
        self.assertEqual(setting_ranges(device, "AC3"), bounds)
        self.assertEqual(setting_options(device), bounds)
        self.assertFalse(discrete_ir_steps(device))
        self.assertEqual(setting_defaults(device), {"ir_a": 63, "magnetic_setting_a": 630})
        magnetic = apply_setting(device, "magnetic_setting_a", "504")
        changed = apply_setting(magnetic, "ir_a", "55,5")
        self.assertEqual(protection_current(changed), 55.5)
        self.assertEqual(changed["magnetic_setting_a"], 8 * 63)  # 8 × In remains independent of Ir.
        self.assertEqual(setting_options(changed), bounds)
        self.assertNotIn("ir_a", magnetic)
        self.assertNotIn("magnetic_setting_a", device)
        self.assertEqual(apply_setting(changed, "magnetic_setting_a", "472.5")["magnetic_setting_a"], 472.5)

    def test_closed_limits_and_invalid_values(self):
        for key, (low, high) in setting_ranges(self.device).items():
            for value in (low, high):
                self.assertEqual(apply_setting(self.device, key, value)[key], value)
            for bad in (nextafter(low, -inf), nextafter(high, inf), None, False, True,
                        float("nan"), "inf", "off", "", "ukjent", "55 A", "6,3,0"):
                with self.subTest(key=key, value=bad), self.assertRaisesRegex(ValueError, f"{low}–{high} A"):
                    apply_setting(self.device, key, bad)
        with self.assertRaises(ValueError):
            apply_setting(self.device, "ii_a", 504)

    def test_matching_product_and_ratings_are_required(self):
        self.assertFalse(setting_ranges(self.device, "DC"))
        for change in (dict(manufacturer="Annen"), dict(order_code="112705"),
                       dict(model="NZMB1-A63-SVE"), dict(poles=4), dict(rating=50),
                       dict(operating_system="DC"), dict(adjustable_ir=False),
                       dict(protection_model="Annen"), dict(thermal_setting_range_a=[45, 63]),
                       dict(magnetic_setting_range_a=[378, 700])):
            other = {**self.device, **change}
            with self.subTest(change=change):
                self.assertFalse(setting_ranges(other))
                self.assertFalse(setting_options(other))
                self.assertFalse(setting_defaults(other))
                with self.assertRaises(ValueError):
                    apply_setting(other, "magnetic_setting_a", 504)

    def test_no_automatic_time_and_no_maximum_setting_selectivity_at_intermediate_values(self):
        full = {**self.device, **setting_defaults(self.device)}
        self.assertEqual(table_assessment(full, self.faz, self.context).status, "within")
        self.assertTrue(curve_evidence(full, "AC3").bands)
        for key, value in (("ir_a", 57), ("magnetic_setting_a", 504)):
            changed = apply_setting(full, key, value)
            with self.subTest(key=key):
                if key == "ir_a":
                    self.assertFalse(curve_evidence(changed, "AC3").bands)
                self.assertEqual(table_assessment(changed, self.faz, self.context).status, "pending")
                self.assertIsNone(setting_characteristic(changed, "AC3"))
                self.assertFalse(clearing_domains(changed, self.context))
                for current in (140, 700, 1499):
                    result = assess_fault(changed, self.context, current, "3P", .01)
                    self.assertIsNone(result.upper_s)
                    self.assertEqual(result.requirement, "pending")
