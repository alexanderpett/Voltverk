"""Visual guides must stay separate from product curves and controlling times."""
from copy import deepcopy
from math import isfinite
import unittest

from curve_continuation import continuation_lines, residual_lines, residual_points
from equipment_library import bundled_devices
from protection_characteristics import setting_defaults
from protection_curves import comparison_currents, curve_evidence, margin_at
from vern_reference import reference_profiles


DEVICES = {r["id"]: r["data"] for r in (*bundled_devices(), *reference_profiles())}


def path_points(lines):
    return {point for line in lines for point in line.points}


class ContinuationTests(unittest.TestCase):
    def test_cold_reference_no_warm_merge_no_inferred_times(self):
        data = DEVICES["IEC-MCB-C16"]
        curve = curve_evidence(data, "AC1")
        before = deepcopy(curve)
        lines = continuation_lines(curve, data)
        self.assertEqual([line.points for line in lines if line.kind == "iec"], [
            ((18.08, 3600), (40.8, 1), (80, .1)), ((18.08, 3600), (40.8, 60), (160, .1))])
        self.assertNotIn((23.2, 3600), path_points(lines))
        self.assertIn((160, .001), path_points(lines))
        self.assertEqual(curve, before)
        self.assertFalse(comparison_currents(curve, curve))
        self.assertIsNone(curve.band_at(120))
        self.assertEqual(margin_at(curve, curve, 120).status, "unavailable")

    def test_gG_minimum_and_maximum_gates_remain_separate(self):
        data = DEVICES["IEC-gG-16"]
        curve = curve_evidence(data)
        lines = continuation_lines(curve)
        self.assertEqual([line.points for line in lines if line.kind == "iec"],
                         [((20, 3600), (33, 10), (85, .1)), ((25.6, 3600), (65, 5), (150, .1))])
        self.assertTrue(any(x > 150 and t == .001 for x, t in path_points(lines)))
        clipped = continuation_lines(curve, min_s=.05, max_s=100, max_a=110)
        self.assertTrue(clipped)
        self.assertTrue(all(a <= 110 and .05 <= t <= 100 for a, t in path_points(clipped)))
        self.assertFalse(continuation_lines(curve, min_s=0))
        self.assertFalse(continuation_lines(curve, max_a=float("nan")))
        self.assertFalse(continuation_lines(curve_evidence(data, "DC"), data))

    def test_product_pickup_dominates_iec_and_existing_graphics_are_not_bridged(self):
        data = DEVICES["SE-A9F74106"]
        curve = curve_evidence(data)
        original = deepcopy(curve)
        lines = continuation_lines(curve, data, max_a=1000)
        ends = {line.points[-1] for line in lines if line.kind == "threshold"}
        self.assertEqual(ends, {(38.4, .001), (57.6, .001)})
        self.assertEqual(curve, original)
        self.assertIsNone(curve.band_at(45))
        complete = DEVICES["Siemens-5SL6214-7"]
        graph = curve_evidence(complete)
        self.assertTrue(graph.transitions)
        self.assertFalse(any(line.kind in ("bridge", "threshold")
                             for line in continuation_lines(graph, complete, max_a=1000)))

    def test_ir_and_ii_follow_current_setting_without_closing_a_real_gap(self):
        data = DEVICES["ABB-1SDA100261R1+1SDA100269R1"]
        self.assertFalse(continuation_lines(curve_evidence(data), data))
        for ii in (400, 280):
            configured = {**data, **setting_defaults(data), "ii_a": ii}
            curve = curve_evidence(configured, "AC3")
            lines = continuation_lines(curve, configured, max_a=1000)
            self.assertEqual(len([line for line in lines if line.kind == "bridge"]), 2)
            self.assertIn((.9 * ii, .001), path_points(lines))
            self.assertIn((1.1 * ii, .001), path_points(lines))
            self.assertIsNone(curve.band_at(140))
            self.assertEqual(margin_at(curve, curve, 140).status, "unavailable")
        invalid = dict(configured, curve_invalidated_by=["ir_a"])
        self.assertFalse(continuation_lines(curve, invalid))

    def test_current_only_and_time_only_use_axis_projections(self):
        data = DEVICES["Schneider Electric-A9D55604"]
        curve = curve_evidence(data)
        lines = continuation_lines(curve, data)
        self.assertEqual({p.points for p in lines},
                         {((12, 10000), (12, .001)), ((20, 10000), (20, .001))})
        self.assertFalse(curve.bands or curve.mcb_tests)
        point = dict(trip_ref="synthetic", trip_a=6, trip_s=.05, operating_system="DC")
        self.assertEqual(continuation_lines(curve_evidence(point))[0].points, ((6, .05), (6, .001)))
        self.assertFalse(continuation_lines(curve_evidence(dict(rating=6))))

    def test_all_bundled_characteristics_have_a_separate_plot_path(self):
        for uid, original in DEVICES.items():
            data = {**original, **setting_defaults(original)}
            curve = curve_evidence(data, data["operating_system"])
            lines = continuation_lines(curve, data, max_a=1e6)
            if data.get("dc_trip_points"):
                self.assertFalse(lines, uid)
                continue
            if data.get("residual_tests"):
                self.assertTrue(residual_points(data), uid)
                lines += residual_lines(data)
            self.assertTrue(lines, uid)
            for line in lines:
                self.assertTrue(line.label and len(line.points) >= 2, uid)
                self.assertTrue(all(isfinite(a) and 0 < a <= 1e6 and .001 <= t <= 10000
                                    for a, t in line.points), uid)


class ResidualTests(unittest.TestCase):
    def test_residual_axis_is_separate_and_in_amperes(self):
        data = DEVICES["Schneider Electric-A9R51225"]
        self.assertFalse(continuation_lines(curve_evidence(data), data))
        points = residual_points(data)
        self.assertEqual([(p.current_a, p.lower_s, p.upper_s) for p in points],
                         [(.03, None, .3), (.06, None, .15), (.15, None, .04)])
        self.assertTrue(all(p.reference == data["residual_ref"] for p in points))
        lines = residual_lines(data, max_s=10)
        self.assertIn(((.015, 10), (.015, .001)), [line.points for line in lines])
        self.assertNotIn(.015, [p.current_a for p in points])
        self.assertEqual([p.points for p in lines if p.kind == "residual"],
                         [((.03, .3), (.06, .15), (.15, .04))])

    def test_selective_bounds_include_500_amperes_not_milliamperes(self):
        data = DEVICES["Schneider Electric-A9R25240"]
        points = residual_points(data)
        self.assertEqual([p.current_a for p in points], [.3, .6, 1.5, 500])
        self.assertEqual([(p.lower_s, p.upper_s) for p in points],
                         [(.13, .5), (.06, .2), (.05, .15), (.04, .15)])
        self.assertEqual(len([p for p in residual_lines(data) if p.kind == "residual"]), 2)

    def test_invalid_current_binding_or_partial_data_suppresses_residual_view(self):
        data = DEVICES["Schneider Electric-A9R51225"]
        rows = data["residual_tests"]
        for override in (dict(residual_ma=60), dict(residual_ref=" "), dict(residual_conditions=None),
                         dict(operating_system="DC"), dict(frequency_hz=400), dict(_curve_warning="feil"),
                         dict(curve_invalidated_by=["residual_ma"]), dict(residual_tests=rows + rows[:1]),
                         *(dict(residual_tests=rows[:-1] + [dict(rows[-1], **bad)]) for bad in
                           (dict(lower_s=.5), dict(current_ma=0), dict(outcome="ok"),
                            dict(upper_s=None), dict(upper_s=float("nan")), dict(current_ma=True)))):
            changed = dict(data, **override)
            self.assertFalse(residual_points(changed), override)
            self.assertFalse(residual_lines(changed), override)
