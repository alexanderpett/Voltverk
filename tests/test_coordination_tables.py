import unittest

from coordination_tables import known_pairs
from equipment_library import supplied_profiles
from protection_curves import table_assessment


class EatonTableTests(unittest.TestCase):
    def test_exact_400v_three_pole_european_devices_in_catalogue(self):
        records = {p["id"]: p["data"] for p in supplied_profiles()}
        pairs = known_pairs()
        self.assertEqual([p["limit_a"] for p in pairs], [2500, 2000, 1500, 1500, 1500, 1000])
        for row in pairs:
            for side in ("downstream", "upstream"):
                expected = row[side]
                actual = records["Eaton-" + expected["order_code"]]
                for key, value in expected.items():
                    self.assertEqual(actual[key], value)
            self.assertEqual(row["voltage_v"], [400])
            self.assertEqual(row["upstream_settings"], {"ir_a": 63, "magnetic_setting_a": 630})
            self.assertFalse(row["inclusive"])

    def test_nzmb1_a63_and_faz_c16_installed_pair(self):
        catalogue = {p["id"]: p["data"] for p in supplied_profiles()}
        # CA003028DE, p. 33, FAZ-C 16 A row and NZM1-A 63 A column.
        # The installed dials must be entered separately from the catalogue ranges.
        upstream_profile = catalogue["Eaton-259077"]
        upstream = dict(upstream_profile, ir_a=63, magnetic_setting_a=630)
        downstream = catalogue["Eaton-278873"]
        case = dict(system="AC3", voltage_v=400, frequency_hz=50,
                    ik_max_a=1499, ik_max_for_breaking=True)

        for fault_a, expected in ((1499, "within"), (1500, "pending"), (1501, "exceeds")):
            with self.subTest(fault_a=fault_a):
                result = table_assessment(upstream, downstream, dict(case, ik_max_a=fault_a))
                self.assertEqual(result.status, expected)
                self.assertEqual(result.limit_a, 1500)
                self.assertIn("CA003028DE", result.reference)

        for field, value in (("system", "DC"), ("voltage_v", 690), ("frequency_hz", 400)):
            with self.subTest(field=field, value=value):
                result = table_assessment(upstream, downstream, {**case, field: value})
                self.assertEqual(result.status, "pending")
                self.assertIsNone(result.limit_a)

        without_magnetic_setting = dict(upstream_profile, ir_a=63)
        self.assertNotIn("magnetic_setting_a", without_magnetic_setting)
        result = table_assessment(without_magnetic_setting, downstream, case)
        self.assertEqual(result.status, "pending")
        self.assertIsNone(result.limit_a)
        self.assertIn("Ii", result.reason)
