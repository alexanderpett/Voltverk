"""Electrical evidence tests for conservative coordination of series devices."""
import math
import unittest

from protection_curves import (comparison_currents, curve_evidence, margin_at,
                               table_assessment)


def sampled(points, **additional):
    return {"curve_ref": "Syntetisk kurve A", "curve_points": points,
            "operating_system": "AC", **additional}


class CurveComparisons(unittest.TestCase):
    def test_worst_edges_same_current_no_domain_extension(self):
        high = curve_evidence(sampled([[100, 10, 20], [1000, 1, 2]]), "AC3")
        low = curve_evidence(sampled([[150, 1, 2], [600, 0.25, 0.5]]), "AC3")
        row = margin_at(high, low, 300)
        self.assertEqual(row.status, "gap")
        self.assertAlmostEqual(row.upstream_min_s, 10 / 3)
        self.assertAlmostEqual(row.downstream_max_s, 1)
        self.assertAlmostEqual(row.delta_s, 7 / 3)
        self.assertAlmostEqual(row.ratio, 10 / 3)
        self.assertEqual(comparison_currents(high, low, (42, 300)), (42, 150, 300, 600))
        self.assertEqual(margin_at(high, low, 600.1).status, "unavailable")
        self.assertIsNone(margin_at(high, low, 90).delta_s)
        self.assertIn("utløsertid", row.reason)

    def test_crossing_between_points_and_negative_margin(self):
        upstream = curve_evidence(sampled([[100, 4, 8], [400, 0.25, 0.5]]), "AC1")
        downstream = curve_evidence(sampled([[100, 0.5, 1], [400, 0.5, 1]]), "AC1")
        self.assertEqual(len(comparison_currents(upstream, downstream)), 3)
        cross = comparison_currents(upstream, downstream)[1]
        self.assertAlmostEqual(cross, 200)
        self.assertEqual(margin_at(upstream, downstream, cross).status, "touch")
        self.assertLess(margin_at(upstream, downstream, 399).delta_s, 0)
        self.assertEqual(margin_at(downstream, upstream, 100).status, "reversed")

    def test_legacy_release_dials_pickup_system_and_one_sided_bound(self):
        d = sampled([[125, 1, 2], [400, .05, .08]], instantaneous_a=[300, 350],
                    adjustable_ir=True, ir_a=100, curve_setting_a=100,
                    bound_i_min=500, bound_i_max=600, bound_t_s=.04,
                    bound_ref="Syntetisk protokoll", bound_conditions="AC3")
        q = curve_evidence(d, "AC3")
        self.assertIsNotNone(q.band_at(299))
        self.assertIsNone(q.band_at(300))
        self.assertEqual(len(q.thresholds), 1)
        self.assertEqual(q.limits[0].max_s, .04)
        self.assertFalse(curve_evidence(dict(d, ir_a=80), "AC3").bands)
        self.assertFalse(curve_evidence(d, "DC").bands)
        self.assertFalse(curve_evidence(dict(d, curve_ref=""), "AC3").bands)
        uncited = curve_evidence(dict(d, curve_ref="  ", bound_ref="  "), "AC3")
        self.assertFalse(uncited.bands or uncited.thresholds or uncited.limits)
        wrong_phase = curve_evidence(dict(d, operating_system="AC1"), "AC3")
        self.assertFalse(wrong_phase.bands or wrong_phase.thresholds or wrong_phase.limits)
        stale = curve_evidence(dict(d, curve_invalidated_by=["short_delay_s"]), "AC3")
        self.assertFalse(stale.bands)
        self.assertFalse(stale.thresholds)
        self.assertIsNone(q.band_at(550))
        self.assertIsNone(q.band_at(float("nan")))
        clearing = curve_evidence(dict(d, curve_time_kind="clearing"), "AC3")
        self.assertEqual(clearing.bands[0].kind, "clearing")
        self.assertIn("Brytetid", clearing.bands[0].name)
        self.assertNotIn("utløsertid", margin_at(clearing, clearing, 250).reason)

    def test_disjoint_sections_have_no_invented_time(self):
        from protection_characteristics import setting_defaults, apply_setting
        from protective_catalog import additional_profiles
        data = next(p["data"] for p in additional_profiles() if p["data"].get("order_code") == "C063N350FM")
        self.assertIn("Mangler", " ".join(curve_evidence(data, "AC3").notes))
        configured = dict(data, **setting_defaults(data))
        before = curve_evidence(configured, "AC3")
        self.assertIsNotNone(before.band_at(4*630))
        self.assertIsNone(before.band_at(configured["isd_a"]))
        self.assertIsNotNone(before.band_at(1.11*configured["isd_a"]))
        self.assertEqual(before.band_at(configured["ii_a"]), None)
        changed = curve_evidence(apply_setting(configured, "isd_a", 2*630), "AC3")
        self.assertNotEqual(before.band_at(4*630), changed.band_at(4*630))
        self.assertIsNone(changed.band_at(30000))
        self.assertNotEqual(changed.thresholds[0].lo_a, before.thresholds[0].lo_a)


class PairTables(unittest.TestCase):
    up = {"manufacturer":"A", "order_code":"X", "rating":100, "poles":3}
    down = {"manufacturer":"A", "order_code":"Y", "rating":16, "poles":3}
    ctx = {"system":"AC3", "frequency_hz":50, "voltage_v":400,
           "ik_max_a":700, "ik_max_for_breaking":True}

    def assess(self, ctx=None, records=None, up=None, down=None):
        row = {"upstream":self.up, "downstream":self.down, "upstream_settings":{"ir_a":90},
               "downstream_settings":{}, "systems":["AC3"], "frequency_hz":[50,60], "voltage_v":[400],
               "limit_a":1000, "reference":"Syntetisk prøverapport side 4", "conditions":"Ir = 90 A"}
        return table_assessment(up if up is not None else dict(self.up, ir_a=90, adjustable_ir=True),
                                down if down is not None else self.down, ctx if ctx is not None else self.ctx,
                                [row, *(records or [])])

    def test_direction_settings_voltage_type_and_limit(self):
        self.assertEqual(self.assess().status, "within")
        self.assertEqual(self.assess(dict(self.ctx, ik_max_a=1300)).status, "exceeds")
        self.assertEqual(self.assess(dict(self.ctx, ik_max_a=1000)).status, "pending")
        self.assertEqual(self.assess(dict(self.ctx, voltage_v=690)).status, "pending")
        self.assertEqual(self.assess(dict(self.ctx, frequency_hz=None)).status, "pending")
        self.assertIsNone(self.assess(up=self.down, down=self.up).limit_a)
        self.assertIsNone(self.assess(up=self.up).limit_a)
        self.assertIsNone(self.assess(down=dict(self.down, ir_a=40)).limit_a)
        self.assertIsNone(self.assess(up=dict(self.up, ir_a=90, isd_a=280)).limit_a)
        self.assertIsNone(self.assess(down=dict(self.down, operating_system="DC")).limit_a)
        self.assertIsNone(self.assess(down=dict(self.down, operating_system="AC1")).limit_a)
        self.assertEqual(self.assess(dict(self.ctx, ik_max_for_breaking=False)).status, "pending")
        self.assertEqual(self.assess(dict(self.ctx, ik_max_for_breaking=False)).limit_a, 1000)
        self.assertEqual(self.assess(dict(self.ctx, ik_max_a=math.inf)).status, "pending")
