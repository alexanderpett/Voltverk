import unittest
from math import sqrt

from endpoint_cable import cable_reference_estimates


class CableReferenceTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(kind="cable", length=200, area=4, cable_basis=dict(
            area=4, r90=6, equal_working_cores=2, cores=2, usage="unrated", reference="Testtabell"))
        self.inputs = dict(line_v=400, cmin=.95, modes=["LN", "LL"], device_data=dict(
            characteristic="B", rating=32, operating_system="AC",
            icn_standard="EN 60898-1", icn_ref="Produktsertifikat"), frequency_hz=50)

    def estimates(self):
        return cable_reference_estimates(dict(data=self.data), **self.inputs)

    def test_conditional_loop_keeps_reference_separate_from_fault(self):
        ln, ll = self.estimates()
        self.assertAlmostEqual(ln["cable_reference_a"], 400 / sqrt(3) * .95 / 2.4)
        self.assertAlmostEqual(ll["cable_reference_a"], 400 * .95 / 2.4)
        self.assertEqual(ln["relation"], "below")
        self.assertEqual(ll["relation"], "inside")
        self.assertNotIn("ik_min_a", ln)

    def test_explicit_single_phase_voltage(self):
        self.inputs["ln_v"] = 220
        self.assertEqual(self.estimates()[0]["reference_v"], 220)

    def test_shield_or_overridden_neutral_is_not_assumed_return(self):
        self.data["neutral_overridden"] = True
        self.assertEqual([v["fault_type"] for v in self.estimates()], ["LL"])
        self.data["cable_basis"].update(cores=2, equal_working_cores=1)
        self.assertEqual(self.estimates(), [])

    def test_reject_stale_profile_unsupported_frequency_or_nonfinite_input(self):
        self.data.update(area=10)
        self.assertFalse(self.estimates())
        self.data.update(area=4)
        self.inputs.update(frequency_hz=400)
        self.assertFalse(self.estimates())
        self.inputs.update(frequency_hz=50, cmin=float("nan"))
        self.assertFalse(self.estimates())

    def test_without_verified_curve_and_ac_rating_no_magnetic_claim(self):
        self.inputs["device_data"]["operating_system"] = "DC"
        self.assertEqual(self.estimates()[0]["relation"], "unknown")

    def test_magnetic_limits_are_not_available_from_modified_device(self):
        self.inputs["device_data"]["ir_a"] = 16
        self.assertEqual(self.estimates()[0]["relation"], "unknown")
