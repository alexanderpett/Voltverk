"""Assess installed equipment at one actual, sustained fault current."""
import math
from unittest import TestCase

from equipment_library import supplied_profiles
from fault_trip_evidence import assess_fault
from protection_characteristics import setting_defaults


class FaultTripTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = {p["data"].get("order_code"): p["data"] for p in supplied_profiles()}
        cls.three = {"system": "AC3", "voltage_v": 400, "frequency_hz": 50}
        cls.single = {"system": "AC1", "voltage_v": 230, "frequency_hz": 50}

    def installed(self, sku, **changes):
        data = self.parts[sku]
        return {**data, **setting_defaults(data), **changes}

    def test_three_series_devices_below_between_and_above_pickups(self):
        # Installed dial positions in the submitted exercise. For the same
        # 6.927 kA three-phase fault, the three responses must stay distinct.
        q1 = self.installed("C100N350FM", isd_a=8000, short_delay_s=.3, ii_a="off")
        q2 = self.installed("C080N350FM", isd_a=4000, short_delay_s=.2, ii_a="off")
        q3 = self.installed("C063N350FM", isd_a=1890, short_delay_s=.1, ii_a=5040)
        a, b, c = (assess_fault(q, self.three, 6927, "3P", .4) for q in (q1, q2, q3))
        self.assertEqual((a.status, a.upper_s, a.requirement), ("pending", None, "pending"))
        self.assertEqual(a.pickup_a, 8800)
        self.assertIn("Langtidsutløser", a.reason)
        self.assertEqual((b.stage, b.upper_s, b.time_kind, b.requirement), ("S", .200, "total_clearing", "met"))
        self.assertEqual((c.stage, c.upper_s, c.requirement), ("I", .080, "met"))
        self.assertIn("page=19", b.reference)
        self.assertIn("page=21", c.reference)
        self.assertIsNone(b.lower_s)
        # A maximum of 0.2 s cannot establish failure against 0.15 s.
        self.assertEqual(assess_fault(q2, self.three, 6927, "3P", .15).requirement, "pending")
        cold = assess_fault(q2, dict(self.three, thermal_state="cold"), 6927, "3P", .10)
        self.assertEqual((cold.lower_s, cold.requirement), (.140, "not_met"))

    def test_standard_i5_is_trip_time_not_total_breaking_time(self):
        b16 = self.parts["2CDS251001R1165"]
        for voltage in (230, 400 / math.sqrt(3)):
            ctx = dict(self.single, voltage_v=voltage)
            no_current = assess_fault(b16, ctx, None, "LN", .4)
            self.assertEqual((no_current.status, no_current.pickup_a), ("pending", 80))
            # A cable-only upper estimate below I5 does not prove a device hold.
            low = assess_fault(b16, ctx, 22.76, "LN", .4)
            self.assertEqual((low.status, low.upper_s, low.lower_s), ("pending", None, None))
            for amps in (80, 250):
                seen = assess_fault(b16, ctx, amps, "LN", .4)
                self.assertEqual((seen.stage, seen.time_kind, seen.upper_s, seen.requirement),
                                 ("I5", "trip", .1, "pending"))
            self.assertEqual(assess_fault(b16, dict(ctx, time_requirement_kind="trip"), 250, "LN", .1).requirement,
                             "met")
        for ctx, amps, fault in [(self.three, 120, "3P"), (dict(self.single, voltage_v=400), 120, "LL"),
                                  (self.single, 6001, "LN"), (dict(self.single, frequency_hz=400), 120, "LN"),
                                  (self.single, 40, "DC")]:
            self.assertEqual(assess_fault(b16, ctx, amps, fault).status, "pending")
        no_source = dict(b16, icn_ref=" ")
        self.assertIsNone(assess_fault(no_source, self.single, 120, "LN").upper_s)

    def test_mcb_cold_test_hold_is_limited_in_time(self):
        b16 = self.parts["2CDS251001R1165"]
        cold = dict(self.single, thermal_state="cold")
        hold = assess_fault(b16, cold, 48, "LN", .1)
        self.assertEqual((hold.status, hold.lower_s, hold.upper_s, hold.requirement), ("holds", .1, None, "not_met"))
        self.assertEqual(assess_fault(b16, cold, 48, "LN", .4).requirement, "pending")
        self.assertEqual(assess_fault(b16, self.single, 48, "LN", .1).status, "pending")
        # I2 assumes a specific preheating procedure.
        self.assertEqual(assess_fault(b16, cold, 23.2, "LN", 3600).status, "pending")

    def test_nsx_s_i_and_unqualified_graph(self):
        nsx = self.installed("C63N32D630", ir_a=630, isd_a=3150)
        at = lambda amp: assess_fault(nsx, self.three, amp, "LL", .08)
        self.assertEqual((at(4000).stage, at(4000).upper_s), ("S", .08))
        self.assertEqual((at(8000).stage, at(8000).upper_s), ("I", .05))
        for amp in (1000, 3150, 6930, 10500):
            self.assertEqual(at(amp).status, "pending")
        self.assertIsNone(assess_fault(dict(nsx, ii_a=7000), self.three, 8900, "3P").upper_s)

    def test_unsupported_settings_and_inverse_graph_have_no_time_assessment(self):
        ns = self.installed("C080N350FM", isd_a=3200, short_delay_s=.2, short_i2t="on", ii_a="off")
        self.assertIsNone(assess_fault(ns, self.three, 4000, "3P", 2).upper_s)
        self.assertEqual(assess_fault(ns, self.three, 9000, "3P", 2).upper_s, .2)
        for modified in (dict(ns, **{"rating_plug": "annen"}), dict(ns, isd_a=None), dict(ns, poles=1),
                         dict(ns, trip_unit="MicroLogic 5.0 A"), dict(ns, icu_ratings=None)):
            self.assertIsNone(assess_fault(modified, self.three, 9000, "3P").upper_s)
        for extra in ({"active": False}, {"current_is_device_current": False}, {"sustained": False},
                      {"coupled": True}, {"voltage_v": 1000}, {"frequency_hz": None}):
            self.assertEqual(assess_fault(ns, {**self.three, **extra}, 9000, "3P").status, "pending")
        for amp in (float("nan"), True, -10):
            self.assertIsNone(assess_fault(ns, self.three, amp, "3P").upper_s)
