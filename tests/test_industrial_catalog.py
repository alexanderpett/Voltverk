"""Exact body and release combinations from ABB 1SDC210100D0206, August 2024."""

import unittest

from engine import protection_current
from equipment_library import apply_equipment, curve_basis_text, supplied_profiles
from fault_trip_evidence import assess_fault, documented_ac_breaking_capacity
from protection_characteristics import apply_setting, discrete_ir_steps, setting_characteristic, setting_defaults, setting_options
from protection_curves import curve_evidence
from vern_industrial_catalog import BODY, MODEL


class IndustrialCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {p["data"]["rating"]: p for p in supplied_profiles() if p["data"].get("protection_model") == MODEL}
        cls.context = {"system": "AC3", "voltage_v": 690, "frequency_hz": 50, "thermal_state": "cold"}

    def test_specific_breaking_part_release_and_voltage(self):
        expected = {40: "1SDA100269R1", 63: "1SDA100270R1", 100: "1SDA100271R1", 160: "1SDA100272R1"}
        self.assertEqual(self.rows.keys(), expected.keys())
        for amps, row in self.rows.items():
            data = row["data"]
            self.assertEqual(data["order_code"], f"{BODY} + {expected[amps]}")
            for volts, ka in ((230, 200), (415, 150), (440, 150), (500, 85), (525, 70), (690, 50)):
                self.assertEqual(documented_ac_breaking_capacity(data, {**self.context, "voltage_v": volts}, "3P"), 1000 * ka)
            for extra in ({"voltage_v": 600}, {"frequency_hz": 400}, {"system": "DC"}):
                self.assertIsNone(documented_ac_breaking_capacity(data, {**self.context, **extra}, "3P"))
            self.assertIn("Innstillingsmodell", curve_basis_text(data))
            self.assertNotIn("ir_a", data)
            self.assertEqual(setting_characteristic(data)["status"], "missing")
            self.assertEqual(curve_evidence(data).bands, ())

    def test_dials_follow_the_trip_unit_not_the_frame_or_ir(self):
        data = self.rows[63]["data"]
        self.assertEqual(len(discrete_ir_steps(data)), 31)
        self.assertEqual(discrete_ir_steps(data)[0], 25.2)
        for key in ("isd_a", "ii_a"):
            self.assertIn(283.5, setting_options(data)[key])
            self.assertNotIn(252, setting_options(data)[key])
            self.assertIn("off", setting_options(data)[key])
        selected = {**data, **setting_defaults(data)}
        half = apply_setting(selected, "ir_a", "31,5")
        self.assertEqual(protection_current(half), 31.5)
        self.assertIsNone(protection_current({**half, "ir_a": 31.4}))
        self.assertIsNone(protection_current({**half, "order_code": BODY}))
        self.assertEqual(half["isd_a"], 220.5)
        self.assertEqual(half["ii_a"], 630)
        self.assertEqual(setting_defaults(half)["isd_a"], 220.5)
        with self.assertRaises(ValueError):
            apply_setting(half, "tr_s", 48)
        for extra in ({"order_code": BODY}, {"rating": 160}, {"trip_unit": "Ekip Dip LS/I"}, {"poles": 4}):
            self.assertEqual(setting_options({**data, **extra}), {})
        self.assertEqual(setting_options(data, "AC1"), {})
        self.assertFalse(setting_characteristic({**selected, "frequency": 400}, "AC3")["bands"])

    def test_partial_trip_time_evidence_and_repeated_setting_changes(self):
        data = self.rows[63]["data"]
        data = {**data, **setting_defaults(data)}
        curve = curve_evidence(data, "AC3")
        for actual, expected in zip(curve.band_at(189), (10.8, 13.2)):
            self.assertAlmostEqual(actual, expected)
        self.assertIsNone(curve.band_at(210))  # Ambiguous S pickup.
        for actual, expected in zip(curve.band_at(246), (.09, .11)):
            self.assertAlmostEqual(actual, expected)
        self.assertIsNone(curve.band_at(700))  # I is an upper trip-time specification only.
        self.assertFalse(curve.limits)
        early = apply_setting(data, "ii_a", 63)
        self.assertIsNone(curve_evidence(early).band_at(189))
        back = apply_setting(early, "ii_a", "off")
        self.assertEqual(curve_evidence(back).band_at(189), curve.band_at(189))
        inverse_s = apply_setting(back, "short_i2t", "on")
        self.assertIsNone(curve_evidence(inverse_s).band_at(246))
        disabled_s = apply_setting(inverse_s, "isd_a", "off")
        disabled_s.pop("short_delay_s")
        self.assertTrue(curve_evidence(disabled_s).band_at(246))
        wrong = {**data, "short_delay_s": 0}
        self.assertFalse(curve_evidence(wrong).bands)
        at_anchor = assess_fault(data, self.context, 189, "3P", 14)
        self.assertEqual((at_anchor.time_kind, at_anchor.requirement), ("trip", "pending"))

    def test_reselect_keeps_dials_only_on_the_same_release(self):
        row = self.rows[63]
        data = apply_equipment({"kind": "breaker", "data": {}}, row)
        data.update(setting_defaults(data))
        data = apply_setting(data, "ir_a", 31.5)
        node = {"kind": "breaker", "data": data}
        repeated = apply_equipment(node, row)
        self.assertEqual((repeated["ir_a"], repeated["isd_a"]), (31.5, 220.5))
        swapped = apply_equipment(node, self.rows[160])
        self.assertNotIn("ir_a", swapped)
        self.assertNotIn("isd_a", swapped)
        self.assertFalse(curve_evidence(swapped).bands)


if __name__ == "__main__":
    unittest.main()
