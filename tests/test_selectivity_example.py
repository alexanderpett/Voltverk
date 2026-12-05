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
