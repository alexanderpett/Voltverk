"""Independent numerical references for incident energy and the 1.2 cal/cm² boundary."""
import math
import unittest

from arc_flash_calc import arc_result, arcing_currents


class ArcFlashCalculatorTests(unittest.TestCase):
    # References: IEEE 1584-2018 Annex D.1 and D.2. The published energies use J/cm².
    # Checking results at the printed reference precision also checks the conversions.
    def assert_annex(self, basis, geometry, cases):
        currents = arcing_currents(**basis)
        for reduced, (seconds, current_ka, joules, boundary_mm) in enumerate(cases):
            result = arc_result(**basis, **geometry, duration_s=seconds, reduced=bool(reduced))
            self.assertAlmostEqual(currents[reduced], current_ka, delta=0.0005)
            self.assertEqual(result["arcing_ka"], currents[reduced])
            self.assertAlmostEqual(result["energy_cal_cm2"] * 4.184, joules, delta=0.0005)
            self.assertAlmostEqual(result["boundary_mm"], boundary_mm, delta=0.5)

    def test_annex_d1_medium_voltage(self):
        self.assert_annex(
            dict(voltage_v=4160, bolted_ka=15, gap_mm=104, electrode="VCB"),
            dict(height_mm=1143, width_mm=762, depth_mm=508, distance_mm=914.4),
            [(0.197, 12.979, 12.152, 1606), (0.223, 12.675, 13.343, 1704)],
        )

    def test_annex_d2_reduced_arcing_current_has_longer_clearing_time(self):
        self.assert_annex(
            dict(voltage_v=480, bolted_ka=45, gap_mm=32, electrode="VCB"),
            dict(height_mm=610, width_mm=610, depth_mm=254, distance_mm=609.6),
            [(0.0613, 28.793, 11.585, 1029), (0.319, 25.244, 53.156, 2669)],
        )

    def test_electrodes_and_voltage_interpolation_against_calculator_fixtures(self):
        # Numerical checkpoints from the IEEE calculator export published in
        # LiaungYip/arcflash (2a4bd82), additional_test_cases/ieee_1584_spreadsheet_results.csv.
        # Use the reduced-current columns as well as the full-current columns.
        cases = [
            ("VCBB", 400, 25, 200, 200, 100, (15.336636, 9.273090, 641.798), (13.412187, 7.905515, 587.615)),
            ("HCB", 1000, 104, 600, 1000, 500, (15.046004, 52.076957, 1574.231), (13.431883, 48.963059, 1523.487)),
            ("VOA", 10000, 104, None, None, None, (16.808943, 18.240637, 1058.034), (16.524704, 18.700055, 1076.125)),
            ("HOA", 601, 104, None, None, None, (9.432891, 25.963769, 1044.275), (8.198190, 23.228711, 987.473)),
            ("VCB", 15000, 104, 1500, 1000, 500, (18.890051, 25.083677, 1275.565), (18.685156, 25.490931, 1288.801)),
        ]
        for electrode, volts, gap, height, width, depth, full, reduced in cases:
            with self.subTest(electrode=electrode, volts=volts):
                self.assert_annex(
                    dict(voltage_v=volts, bolted_ka=20, gap_mm=gap, electrode=electrode),
                    dict(height_mm=height, width_mm=width, depth_mm=depth, distance_mm=457.2),
                    [(0.1, *full), (0.1, *reduced)],
                )

    def test_limits_and_nonfinite_inputs(self):
        valid = dict(electrode="VCB", voltage_v=600, bolted_ka=106, gap_mm=76.2,
                     distance_mm=305, duration_s=0.1, height_mm=508, width_mm=508, depth_mm=254)
        self.assertGreater(arc_result(**valid)["energy_cal_cm2"], 0)
        # Both current/gap applicability intervals switch above 600 V.
        self.assertGreater(arc_result(**dict(valid, voltage_v=601, bolted_ka=0.2, gap_mm=19.05))["boundary_mm"], 0)
        invalid = (dict(voltage_v=207.9), dict(voltage_v=15001), dict(bolted_ka=106.01), dict(bolted_ka=.499),
                   dict(voltage_v=601, bolted_ka=65.01), dict(voltage_v=601, bolted_ka=0.199),
                   dict(gap_mm=76.21), dict(gap_mm=6.34), dict(voltage_v=601, bolted_ka=10, gap_mm=19.04),
                   dict(distance_mm=304.99), dict(width_mm=4*76.2-.01), dict(height_mm=None),
                   dict(width_mm=None), dict(depth_mm=None), dict(duration_s=0), dict(duration_s=math.inf),
                   dict(bolted_ka=math.nan), dict(gap_mm=True), dict(electrode=None))
        for changes in invalid:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                arc_result(**dict(valid, **changes))

    def test_time_is_total_seconds_and_not_capped(self):
        base = dict(voltage_v=400, bolted_ka=20, gap_mm=25, electrode="HOA", distance_mm=450)
        short = arc_result(**base, duration_s=0.2)
        long = arc_result(**base, duration_s=52.9)
        self.assertAlmostEqual(long["energy_cal_cm2"] / short["energy_cal_cm2"], 52.9 / 0.2)
        at_boundary = arc_result(**dict(base, distance_mm=long["boundary_mm"]), duration_s=52.9)
        self.assertAlmostEqual(at_boundary["energy_cal_cm2"], 1.2)
        further = arc_result(**dict(base, distance_mm=900), duration_s=52.9)
        self.assertLess(further["energy_cal_cm2"], long["energy_cal_cm2"])
        self.assertAlmostEqual(further["boundary_mm"], long["boundary_mm"])
