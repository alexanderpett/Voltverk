"""Electronic DC display steps have no role in fault or arc-flash calculations."""
from copy import deepcopy
from math import inf, isfinite, nextafter
import unittest

from curve_steps import geometry, read_step, reading, steps
from manufacturer_clearing import clearing_source
from protection_curves import comparison_currents, curve_evidence, margin_at
from time_current import band_at, fields_for_curve, no
from vern_electronic import electronic_profiles


DEVICES = {(d["order_code"], d["rating"]): d
           for row in electronic_profiles() for d in (row["data"],)}


def diagram(code, amps):
    data = deepcopy(DEVICES[code, amps])
    return curve_evidence(data, "DC"), data


class ElectronicSteps(unittest.TestCase):
    def test_e4_strict_thresholds_use_highest_exceeded_step(self):
        curve, data = diagram("2CDE601102R0110", 4)
        rows = steps(curve, data)
        self.assertEqual([p.current for p in rows], [4.2, 5.4, 8, 10, 12])
        self.assertEqual([p.time for p in rows], [3, .5, .1, .012, .002])
        self.assertEqual([p.label for p in rows], ["T1", "T2", "T3", "T4", "T5"])
        previous = None
        for point in rows:
            self.assertTrue(point.typical and point.above)
            self.assertEqual(read_step(curve, data, nextafter(point.current, 0)), previous)
            self.assertEqual(read_step(curve, data, point.current), previous)
            self.assertEqual(read_step(curve, data, nextafter(point.current, inf)), point)
            previous = point
        self.assertIn("typisk 0,002 s", reading(curve, data, 15, no))
        lines = geometry(curve, data, max_a=20, max_s=100)
        self.assertTrue(all(line.kind == "step" for line in lines))
        self.assertEqual(lines[0].points, ((4.2, 100), (4.2, 3)))
        self.assertEqual(lines[-1].points, ((12, .002), (20, .002)))
        for left, right in zip(lines, lines[1:]):
            self.assertEqual(left.points[-1], right.points[0])

    def test_cbm_typical_times_and_bands_stop_at_channel_limit(self):
        for code, rating, start, knee, limit in (("2905744", 4, 4.4, 5.2, 6), ("2905743", 1, 1.1, 1.3, 2)):
            with self.subTest(code=code):
                curve, data = diagram(code, rating)
                slow, fast = steps(curve, data)
                self.assertEqual((slow.low, slow.time, slow.high), (29.5, 30, 30.5))
                self.assertEqual((fast.low, fast.time, fast.high), (.005, .020, .050))
                self.assertTrue(slow.typical and fast.typical)
                self.assertIsNone(read_step(curve, data, nextafter(start, 0)))
                self.assertEqual(read_step(curve, data, start), slow)
                self.assertEqual(read_step(curve, data, knee), slow)
                self.assertEqual(read_step(curve, data, nextafter(knee, inf)), fast)
                self.assertEqual(read_step(curve, data, limit), fast)
                self.assertIsNone(read_step(curve, data, nextafter(limit, inf)))
                self.assertIn("typisk 0,02 s", reading(curve, data, limit, no))
                self.assertIn("ingen bekreftet tid", reading(curve, data, 20, no))
                lines = geometry(curve, data, max_a=20, max_s=100)
                ranges = [line.points for line in lines if line.kind == "range"]
                self.assertEqual(ranges, [
                    ((start, 29.5), (knee, 29.5), (knee, 30.5), (start, 30.5)),
                    ((knee, .005), (limit, .005), (limit, .05), (knee, .05))])
                self.assertTrue(all(a <= limit for line in lines if line.kind != "guide" for a, _ in line.points))
                self.assertIn(((limit, .020), (20, .020)), [line.points for line in lines if line.kind == "guide"])

    def test_cbmc_short_time_is_only_an_upper_bound(self):
        curve, data = diagram("2906031", 4)
        normal, fast = steps(curve, data)
        self.assertEqual(read_step(curve, data, 8), normal)
        self.assertEqual(read_step(curve, data, nextafter(8., inf)), fast)
        self.assertEqual((fast.low, fast.high, fast.typical), (None, .01, False))
        self.assertIn("≤ 0,01 s", reading(curve, data, 8.1, no))
        self.assertNotIn("typisk", reading(curve, data, 8.1, no))

    def test_a4_and_tb101_three_second_plateau_ends_at_the_device_limit(self):
        # ABB 9AKK108467A8029, EPD24-A4 characteristic, curves a–e.
        for code, rating, overload, limit, low, high in (
            ("2CDE601102R0512", 6, 7.2, 8.4, .01, 1),
            ("2CDE601102R0512", 4, 4.8, 6.4, .01, 1),
            ("2CDE601102R0512", 2, 2.4, 4, .01, 1),
            ("2CDE601102R0512", 1, 1.2, 4, .01, 1),
            ("2CDE601102R0512", .5, .6, 4, .01, 1),
            ("2CDE601101R2004", 4, 4.4, 7.2, .1, 3),
            ("2CDE601101R2008", 8, 8.8, 12, .1, 3),
            ("2CDE601101R2012", 12, 13.2, 15.6, .1, 3),
        ):
            with self.subTest(code=code, rating=rating):
                curve, data = diagram(code, rating)
                slow, limiting = steps(curve, data)
                self.assertIsNone(read_step(curve, data, nextafter(overload, 0)))
                self.assertEqual((slow.time, slow.typical), (3, True))
                for amps in (overload, (overload + limit) / 2, nextafter(limit, 0)):
                    self.assertEqual(read_step(curve, data, amps), slow)
                self.assertEqual(read_step(curve, data, limit), limiting)
                self.assertIsNone(read_step(curve, data, nextafter(limit, inf)))
                self.assertTrue(limiting.limit and limiting.typical)
                self.assertEqual((limiting.low, limiting.high), (low, high))
                self.assertIn("Strømbegrensning", reading(curve, data, limit, no))
                lines = geometry(curve, data, max_a=20, max_s=100)
                self.assertIn(((overload, 3), (limit, 3)), [line.points for line in lines if line.kind == "step"])
                self.assertIn(((limit, high), (limit, low)), [line.points for line in lines if line.kind == "range"])
                self.assertFalse(any(a > limit for line in lines for a, _ in line.points))

    def test_changed_series_or_source_only_gets_illustrative_joins(self):
        for field in ("model", "curve_ref", "manufacturer", "order_code", "dc_trip_points",
                      "dc_voltage_range_v", "dc_limit_factor"):
            with self.subTest(field=field):
                _, data = diagram("2905744", 4)
                if field == "dc_trip_points":
                    data[field][1]["upper_s"] = .055
                elif field == "dc_voltage_range_v":
                    data[field] = [12, 48]
                elif field == "dc_limit_factor":
                    data[field] = 3
                else:
                    data[field] = "Test"
                curve = curve_evidence(data, "DC")
                self.assertTrue(curve.mcb_tests)
                self.assertFalse(steps(curve, data))
                lines = geometry(curve, data, max_a=20, max_s=100)
                self.assertTrue(lines and all(line.kind == "guide" for line in lines))
                self.assertIsNone(read_step(curve, data, 5.5))
                self.assertEqual(reading(curve, data, 5.5, no), "")

    def test_replaced_or_incompatible_curve_cannot_supply_steps(self):
        curve, data = diagram("2905744", 4)
        for new in (DEVICES["2905744", 6], DEVICES["2CDE601102R0110", 4],
                    dict(data, voltage_v=48), dict(data, curve_invalidated_by=["rating"])):
            self.assertFalse(steps(curve, new))
            self.assertFalse(geometry(curve, new, max_a=20, max_s=100))
            self.assertIsNone(read_step(curve, new, 5.6))
        ac = curve_evidence(data, "AC3")
        self.assertFalse(steps(ac, data))
        self.assertFalse(geometry(ac, data, max_a=20, max_s=100))

    def test_invalid_current_does_not_generate_a_readout(self):
        curve, data = diagram("2905744", 4)
        for amps in (None, -1, 0, True, "5,4", inf, float("nan")):
            with self.subTest(amps=amps):
                self.assertIsNone(read_step(curve, data, amps))
                self.assertEqual(reading(curve, data, amps, no), "")

    def test_all_75_projected_presets_preserve_separation_from_clearing_evidence(self):
        self.assertEqual(len(DEVICES), 75)
        for key, original in DEVICES.items():
            with self.subTest(preset=key):
                data = fields_for_curve(deepcopy(original))
                curve = curve_evidence(data, "DC")
                before = deepcopy((data, curve))
                rows = steps(curve, data)
                self.assertEqual(len(rows), len(original["dc_trip_points"]))
                lines = geometry(curve, data, max_s=1000, max_a=200)
                self.assertTrue(lines)
                self.assertTrue(all(isfinite(a) and isfinite(t) and 0 < a <= 200 and 0 < t <= 1000
                                    for line in lines for a, t in line.points))
                for row in rows:
                    current = nextafter(row.current, inf) if row.above else row.current
                    self.assertEqual(read_step(curve, data, current), row)
                    self.assertIsNone(band_at(data, current))
                    self.assertIsNone(curve.band_at(current))
                    self.assertEqual(margin_at(curve, curve, current).status, "unavailable")
                self.assertFalse(curve.bands or curve.limits or curve.transitions or curve.thresholds)
                self.assertFalse(clearing_source(data))
                self.assertFalse(comparison_currents(curve, curve))
                self.assertEqual((data, curve), before)
