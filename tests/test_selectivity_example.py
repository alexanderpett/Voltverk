"""Check that the teaching case ships with reproducible catalogue settings and readings."""
from pathlib import Path
import unittest

from project import load_project
from protection_curves import curve_evidence, margin_at
from protection_study import study_context


class SelectivityExampleTests(unittest.TestCase):
    def test_margin_in_reference_case_and_after_short_delay_change(self):
        model = load_project(Path(__file__).resolve().parents[1] / "examples" / "Selektivitet.voltverk")
        study = study_context(model, ("node", "Q3"))
        self.assertEqual([node["id"] for node in study["chain"]], ["Q3", "Q2", "Q1"])
        self.assertTrue(study["ik_min_a"] < 10000 < study["ik_max_a"])
        self.assertAlmostEqual(study["load_a"], 403.5244, places=3)
        downstream, middle, upstream = [curve_evidence(q["data"], "AC3") for q in study["chain"]]
        self.assertAlmostEqual(margin_at(middle, downstream, 10000).delta_s, .060)
        self.assertAlmostEqual(margin_at(upstream, middle, 10000).delta_s, .030)
        adjusted = curve_evidence(dict(study["chain"][1]["data"], short_delay_s=0), "AC3")
        self.assertAlmostEqual(margin_at(adjusted, downstream, 10000).delta_s, -.060)

    def test_c16_example_load_start_thresholds_and_separate_pe(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "Automatsikring-C16.voltverk"
        case = study_context(load_project(path), ("node", "Q1"))
        self.assertEqual([device["id"] for device in case["chain"]], ["Q1"])
        data = case["device"]["data"]
        self.assertEqual(data["order_code"], "5SL6316-7")
        curve = curve_evidence(dict(data, frequency=case["frequency_hz"]), case["system"])
        self.assertEqual([round(point.current_a, 2) for point in curve.mcb_tests],
                         [18.08, 23.2, 40.8, 80, 160])
        self.assertEqual(len(curve.transitions), 2)
        self.assertIsNone(curve.band_at(19.2))
        self.assertEqual(curve.band_at(40.8), (7.2, 49.0))
        self.assertIsNone(curve.band_at(100))
        self.assertAlmostEqual(case["load_a"], 10.58475, places=4)
        self.assertEqual(case["iz_a"], 24)
        self.assertEqual(len(case["motors"][0]["points"]), 5)
        self.assertEqual({c["role"]: c["ks_a_sqrt_s"] for c in case["conductor_limits"]},
                         {"phase": 572., "pe": 440.})
