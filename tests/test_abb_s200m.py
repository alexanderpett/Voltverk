from collections import Counter
from unittest import TestCase

from equipment_library import apply_equipment, filter_profiles, supplied_profiles
from fault_trip_evidence import ac_operating_limit, assess_fault, documented_ac_breaking_capacity
from protection_curves import curve_evidence


class ABBS200MTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles = [
            row for row in supplied_profiles()
            if row["id"].startswith(("ABB-S202M-", "ABB-S203M-", "ABB-S204M-"))
        ]

    def test_ordered_articles_and_cold_trip_curves(self):
        self.assertEqual(len({row["data"]["order_code"] for row in self.profiles}), 132)
        for poles in (2, 3, 4):
            rows = filter_profiles(self.profiles, make="ABB", poles=str(poles))
            self.assertEqual(Counter(row["data"]["characteristic"] for row in rows), {"B": 10, "C": 17, "D": 17})
            for row in rows:
                data = apply_equipment({"kind": "breaker", "data": {}}, row)
                amps, char = data["rating"], data["characteristic"]
                curve = curve_evidence(data, "AC1" if poles == 2 else "AC3")
                lower, upper = curve.band_at(2.55 * amps)
                expected = {"B": (3.2, 120), "C": (2.8, 94), "D": (2.5, 99)}[char]
                self.assertAlmostEqual(lower, expected[0])
                self.assertAlmostEqual(upper, expected[1])
                self.assertEqual(data["curve_time_kind"], "trip")
                self.assertIsNone(curve.band_at(11 * amps))
                self.assertFalse(curve_evidence(data, "DC").bands)
        orders = {row["data"]["model"]: row["data"]["order_code"] for row in self.profiles}
        self.assertEqual(orders["S202M-C16"], "2CDS272001R0164")
        self.assertEqual(orders["S203M-C0.5"], "2CDS273001R0984")
        self.assertEqual(orders["S204M-D1.6"], "2CDS274001R0971")

    def test_breaking_duty_voltage_and_time_are_independent(self):
        row, = filter_profiles(self.profiles, poles="2", rating="16", curve="C")
        data = row["data"]
        for voltage, expected in ((230, None), (400, 10000), (415, None), (440, 15000), (690, None)):
            ctx = dict(system="AC1", voltage_v=voltage, frequency_hz=50)
            self.assertEqual(documented_ac_breaking_capacity(data, ctx, "LL"), expected)
            self.assertEqual(assess_fault(data, ctx, 160, "LL").upper_s, .1 if voltage == 400 else None)
        self.assertIsNone(assess_fault(data, dict(system="AC1", voltage_v=400, frequency_hz=50),
                                       10001, "LL").upper_s)
        self.assertEqual(ac_operating_limit(dict(data, max_operating_ac_v=690))[0], 440)
        self.assertEqual(ac_operating_limit(dict(data, max_operating_ac_v=380,
                                                max_operating_ac_ref="Prosjektdata")), (380, "Prosjektdata"))
