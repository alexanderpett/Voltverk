"""Verified 2P S202 order references and the scoped ABB ratings."""
from collections import Counter
from math import sqrt
from unittest import TestCase

from equipment_library import apply_equipment, filter_profiles, supplied_profiles
from fault_trip_evidence import assess_fault
from mcb_characteristic import test_points as mcb_tests
from protection_curves import curve_evidence


class ABBTwoPoleTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = supplied_profiles()

    def select(self, **criteria):
        return filter_profiles(self.rows, kind="breaker", make="ABB", poles="2", **criteria)

    def test_complete_verified_2p_order_selection(self):
        rows = self.select()
        data = [r["data"] for r in rows]
        self.assertEqual(Counter(d["characteristic"] for d in data), {"B": 11, "C": 17, "D": 17})
        self.assertEqual(len({d["order_code"] for d in data}), 45)
        self.assertEqual(len(self.select(rating="1,6", curve="C")), 1)
        for d in data:
            self.assertEqual(d["icn_ka"], 6)
            self.assertEqual(d["icn1_ka"], 6)
            self.assertTrue(d["icn_ref"].endswith(("#page=6", "#page=7", "#page=8")))
            self.assertIn("page=213", d["equipment_ref"])
            self.assertEqual(len(mcb_tests(d, "AC1")), 5)
        self.assertEqual(self.select(rating="0,5", curve="C")[0]["data"]["order_code"], "2CDS252001R0984")
        self.assertEqual(self.select(rating="1,6", curve="D")[0]["data"]["order_code"], "2CDS252001R0971")
        self.assertFalse(self.select(rating="8", curve="B"))
        self.assertFalse(self.select(rating="80", curve="C"))

    def test_normal_device_selection_per_pole_current_and_timing(self):
        d = apply_equipment({"id": "Q", "kind": "breaker", "data": {}}, self.select(rating="16", curve="B")[0])
        self.assertEqual(d["order_code"], "2CDS252001R0165")
        for system, voltage, fault in (("AC1", 400, "LL"), ("AC1", 400 / sqrt(3), "LN")):
            ctx = {"system": system, "voltage_v": voltage, "frequency_hz": 50}
            evidence = assess_fault(d, ctx, 100, fault)
            self.assertEqual((evidence.stage, evidence.upper_s, evidence.time_kind), ("I5", .1, "trip"))
            self.assertIsNone(assess_fault(d, ctx, 6001, fault).upper_s)
        # Icn1 (the individual-pole LN test) cannot qualify 230 V LL short circuit duty.
        ctx = {"system":"AC1", "voltage_v":230, "frequency_hz":50}
        self.assertIsNone(assess_fault(d, ctx, 100, "LL").upper_s)
        self.assertIsNone(assess_fault(d, dict(ctx, voltage_v=690), 100, "LL").upper_s)

    def test_b4_family_plot_not_extrapolated_below_6_a(self):
        b4 = self.select(rating="4", curve="B")[0]["data"]
        self.assertFalse(curve_evidence(b4, "AC1").bands)
        self.assertEqual(mcb_tests(b4)[-1].current_a, 20)
        self.assertTrue(curve_evidence(self.select(rating="6", curve="B")[0]["data"], "AC1").bands)
