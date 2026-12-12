from unittest import TestCase

from equipment_library import apply_equipment, filter_profiles, supplied_profiles
from fault_trip_evidence import documented_ac_breaking_capacity
from mcb_characteristic import test_points
from protection_curves import curve_evidence


class SchneiderIC60HTests(TestCase):
    def test_order_codes_ratings_and_pole_configuration(self):
        profiles = filter_profiles(supplied_profiles(), make="Schneider Electric", model="iC60H")
        self.assertEqual(len(profiles), 168)
        for poles in (2, 3, 4):
            for letter, digit in (("B", 3), ("C", 4)):
                rows = [p for p in filter_profiles(profiles, poles=str(poles), curve=letter)
                        if p["data"]["rating"] >= 6]
                expected = {f"A9F8{digit}{poles}{a:02d}" for a in (6, 10, 13, 16, 20, 25, 32, 40, 50, 63)}
                self.assertEqual({p["data"]["order_code"] for p in rows}, expected)
                for row in rows:
                    data = apply_equipment({"kind": "breaker", "data": {}}, row)
                    amps = data["rating"]
                    self.assertEqual(len(test_points(data, "AC3")), 5)
                    self.assertIn("page=11", data["equipment_ref"])
                    self.assertEqual(curve_evidence(data, "AC3").band_at(2 * amps), (6.2, 140))
                    self.assertIsNone(curve_evidence(data, "AC3").band_at(4 * amps))
                    self.assertFalse(curve_evidence(data, "DC").bands)

    def test_ten_ka_only_at_documented_ac_duty(self):
        rows = filter_profiles(supplied_profiles(), model="iC60H", curve="C", rating="16")
        for row in rows:
            data = row["data"]
            self.assertEqual(data["instantaneous_a"], [102.4, 153.6])
            phase_neutral = {"system": "AC1", "frequency_hz": 50, "voltage_v": 230}
            self.assertEqual(documented_ac_breaking_capacity(data, phase_neutral, "LN"), 10000)
            for voltage, fault, expected in ((400, "LL", 10000 if data["poles"] >= 2 else None), (690, "LL", None),
                                            (400, "3P", 10000 if data["poles"] >= 3 else None)):
                ctx = {"system": "AC3", "frequency_hz": 50, "voltage_v": voltage}
                self.assertEqual(documented_ac_breaking_capacity(data, ctx, fault), expected)
