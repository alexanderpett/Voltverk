"""A curve can cross a slow plateau or an undocumented gap between two fast points."""
import unittest
from unittest.mock import patch

from arc_flash_calc import arc_result, arcing_currents
from arc_flash_transitions import constant_time_peaks, transition_cases
from equipment_library import supplied_profiles
from fault_trip_evidence import assess_fault
from protection_characteristics import setting_defaults


class ArcFlashTransitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        profile = next(p["data"] for p in supplied_profiles() if p["data"].get("order_code") == "C100N350FM")
        cls.device = dict(profile, **setting_defaults(profile))
        cls.device.update(isd_a=2000, short_delay_s=.3, ii_a=8000)
        cls.ctx = dict(system="AC3", voltage_v=400, frequency_hz=50)
        cls.geo = dict(voltage_v=400, gap_mm=32, electrode="VCB")
        cls.box = dict(height_mm=508, width_mm=508, depth_mm=508, distance_mm=305)

    def time_and_energy(self, bolted, reduced):
        amps = arcing_currents(**self.geo, bolted_ka=bolted)[reduced]*1000
        evidence = assess_fault(self.device, self.ctx, amps, "3P")
        energy = None
        if evidence.upper_s is not None:
            energy = arc_result(**self.geo, **self.box, bolted_ka=bolted, reduced=reduced,
                                duration_s=evidence.upper_s)["energy_cal_cm2"]
        return amps, evidence.upper_s, energy

    def test_slower_plateau_and_transition_gap_between_two_acceptable_endpoints(self):
        # S/I transition at 8 kA ±10%. Endpoints are below 8 cal/cm².
        baseline = [self.time_and_energy(b, r) for b in (6, 18) for r in (False, True)]
        self.assertLess(max(e for _, _, e in baseline), 5.76)
        probes = transition_cases(self.device, self.ctx, self.geo, 6, 18, exposure=self.box)
        self.assertEqual(len(probes), 6)
        for reduced in (False, True):
            tested = [self.time_and_energy(b, red) for b, red in probes if red == reduced]
            expected = 10.9284 if reduced else 10.7787
            slow, missing, fast = tested
            self.assertLess(slow[0], 7200)
            self.assertAlmostEqual(slow[0], 7200, delta=1e-6)
            self.assertEqual(slow[1], .32)
            self.assertAlmostEqual(slow[2], expected, delta=.0001)
            self.assertAlmostEqual(missing[0], 8000, delta=1e-6)
            self.assertIsNone(missing[1])
            self.assertGreater(fast[0], 8800)
            self.assertAlmostEqual(fast[0], 8800, delta=1e-6)
            self.assertEqual(fast[1], .08)

    def test_no_extra_probes_inside_a_single_monotone_definite_time_region(self):
        device = dict(self.device, ii_a="off")
        self.assertEqual(transition_cases(device, self.ctx, self.geo, 12, 20, exposure=self.box), [])
        self.assertEqual(transition_cases(self.device, self.ctx, self.geo, 9, 9, exposure=self.box), [])

    def test_product_time_ceiling_and_missing_settings(self):
        # For NS1000N the verified S/I range ends at 19.2 kA; Icu alone cannot extend it.
        probes = transition_cases(self.device, self.ctx, self.geo, 24, 38, exposure=self.box)
        for reduced in (False, True):
            tested = [self.time_and_energy(b, red) for b, red in probes if red == reduced]
            self.assertTrue(any(abs(amps - 19200) < 1e-5 and time == .08 for amps, time, _ in tested))
            self.assertTrue(any(amps > 19200 and time is None for amps, time, _ in tested))
        self.assertEqual(transition_cases(dict(self.device, ir_a=None), self.ctx, self.geo, 6, 18), [])

    def test_documented_endpoints_alone_do_not_cover_an_open_gap(self):
        endpoints = {arcing_currents(**self.geo, bolted_ka=b)[0]*1000 for b in (6, 18)}
        limits = [dict(low_a=x, high_a=x) for x in endpoints]
        synthetic = dict(status="available", bands=[], limits=limits)
        def at_point_only(device, context, amps):
            return ("I", .08) if amps in endpoints else None

        def same_currents(**kwargs):
            nominal, _ = arcing_currents(**kwargs)
            return nominal, nominal

        with patch("arc_flash_transitions.arcing_currents", side_effect=same_currents), \
                patch("arc_flash_transitions.setting_characteristic", return_value=synthetic), \
                patch("arc_flash_transitions._time", side_effect=at_point_only):
            probes = transition_cases(self.device, self.ctx, self.geo, 6, 18)
        interior = [b for b, reduced in probes if not reduced]
        self.assertEqual(len(interior), 1)
        mid = arcing_currents(**self.geo, bolted_ka=interior[0])[0]*1000
        self.assertAlmostEqual(mid, sum(endpoints)/2)
        self.assertNotIn(mid, endpoints)

    def test_uncertain_nonmonotone_arcing_current_prevents_unchecked_inversion(self):
        geometry = dict(voltage_v=208, gap_mm=6.35, electrode="VOA")
        with self.assertRaisesRegex(ValueError, "avgrenses"):
            transition_cases(self.device, dict(self.ctx, voltage_v=208), geometry, 45, 100)

    def test_energy_peak_on_constant_duration_can_exceed_project_target(self):
        geo = dict(voltage_v=208, gap_mm=6.35, electrode="VCBB")
        box = dict(height_mm=900, width_mm=1100, depth_mm=500, distance_mm=457.2)
        base = dict(**geo, **box, duration_s=.1905, reduced=False)
        for amps in (45, 80):
            self.assertLess(arc_result(**base, bolted_ka=amps)["energy_cal_cm2"], 8)
        peaks = constant_time_peaks(geo, box, 45, 80, duration_s=.1905, reduced=False)
        self.assertEqual(len(peaks), 1)
        self.assertAlmostEqual(peaks[0], 61.93449, places=4)
        near_edge = constant_time_peaks(geo, box, 45, 61.936, duration_s=.1905, reduced=False)
        self.assertEqual(len(near_edge), 1)
        self.assertAlmostEqual(near_edge[0], 61.93449, places=4)
        self.assertAlmostEqual(arc_result(**base, bolted_ka=peaks[0])["energy_cal_cm2"], 8.021630, places=6)
