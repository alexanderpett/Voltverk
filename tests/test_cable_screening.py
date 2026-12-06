from copy import deepcopy
from pathlib import Path
import unittest

from cable_catalog import standard_rows
from cable_screening import CableScreening
from cable_table import cable_network, select_installed_cable
from equipment_library import supplied_profiles
from project import load_project


class CableCandidateTests(unittest.TestCase):
    def setUp(self):
        self.project = load_project(Path(__file__).resolve().parents[1] / "examples" / "Automatsikring-C16.voltverk")
        self.project["nodes"][2]["data"] = next(
            p["data"] for p in supplied_profiles() if p["id"] == "ABB-S201-B16")
        self.edge = self.project["edges"][-1]
        self.edge["data"] = dict(kind="cable", length=200, phase="L1-N")
        self.electrical = cable_network(self.project, self.edge)
        self.electrical.pop("ambient_temp", None)
        self.products = {r["area"]: r for r in standard_rows() if
                         r["family"] == "BFOU" and r.get("cores") == 2 and r.get("equal_working_cores") == 2}

    def screen(self, area, screen):
        raw = self.products[area]
        after = select_installed_cable(self.edge["data"], raw, self.electrical)
        return screen.indication(raw, after)

    def test_smallest_comparable_section_is_conditional_and_tracks_length(self):
        self.project["nodes"][-1]["data"]["kw"] = 1
        screen = CableScreening(self.project, self.edge, self.electrical)
        snapshot = deepcopy(self.project)
        thin, thicker = self.screen(2.5, screen), self.screen(4, screen)
        self.assertFalse(thin.qualifies)
        self.assertEqual(thin.label, "Under I₅")
        self.assertEqual(thin.group, thicker.group)
        self.assertTrue(thicker.qualifies)
        self.assertEqual(self.project, snapshot)
        self.edge["data"]["length"] *= 2
        self.assertFalse(self.screen(4, CableScreening(self.project, self.edge, self.electrical)).qualifies)

    def test_full_candidate_check_does_not_promote_ideal_source_reference(self):
        snapshot = deepcopy(self.project)
        screen = CableScreening(self.project, self.edge, self.electrical)
        after = select_installed_cable(self.edge["data"], self.products[10], self.electrical)
        rows = screen.selection_checks(after)
        self.assertTrue(any("kursenden" in k and "Mangler grunnlag" in d for k, d in rows))
        self.assertEqual(self.project, snapshot)

    def test_known_overload_cannot_be_recommended_even_with_adequate_fault_reference(self):
        self.edge["data"]["ambient_temp"] = 45
        screen = CableScreening(self.project, self.edge, self.electrical)
        fit = self.screen(10, screen)
        self.assertEqual(fit.overload_label, "Avvik")
        self.assertTrue(fit.sufficient_cable_reference)
        self.assertEqual(fit.label, "Mulig")
        self.assertFalse(fit.qualifies)
        self.assertIn("IB overstiger In", fit.detail)

    def test_same_i2_result_in_catalogue_and_checked_installation(self):
        self.project["nodes"][-1]["data"]["kw"] = 1
        self.edge["data"]["ambient_temp"] = 45
        self.edge["data"].update(i2_factor=.3, i2_rule_ref="Strengere prosjektkrav")
        screen = CableScreening(self.project, self.edge, cable_network(self.project, self.edge))
        raw = self.products[4]
        proposal = select_installed_cable(self.edge["data"], raw, screen.electrical)
        fit = screen.indication(raw, proposal)
        self.assertEqual(fit.overload_label, "Avvik")
        self.assertIn("I₂ = 23,2 A", fit.detail)
        self.assertFalse(fit.qualifies)
        actual = next(text for title, text in screen.selection_checks(proposal) if "I₂ ≤" in title)
        self.assertIn("Avvik", actual)
        self.assertIn("I₂ = 23,2 A", actual)
        self.edge["data"].update(i2_factor=1.45, i2_rule_ref="Overlastkrav")
        screen = CableScreening(self.project, self.edge, cable_network(self.project, self.edge))
        self.assertEqual(self.screen(4, screen).overload_label, "Innen krav")
        self.edge["data"]["skip_i2"] = True
        screen = CableScreening(self.project, self.edge, cable_network(self.project, self.edge))
        self.assertEqual(self.screen(4, screen).overload_label, "Uavklart")

    def test_changed_area_profile_uses_resolved_requirements_in_both_views(self):
        self.project["nodes"][-1]["data"]["kw"] = 1
        self.edge["data"]["ambient_temp"] = 45
        raw = self.products[4]
        # The library/network snapshot predates an unrecognised legacy standard.
        self.project["settings"]["defaults"] = {"standard": ["Eget normgrunnlag"]}
        screen = CableScreening(self.project, self.edge, self.electrical)
        after = select_installed_cable(self.edge["data"], raw, self.electrical)
        unqualified = screen.indication(raw, after)
        self.assertEqual(unqualified.overload_label, "Uavklart")
        detail = next(t for label, t in screen.selection_checks(after) if "I₂ ≤" in label)
        self.assertIn("Mangler grunnlag", detail)
        self.assertIn("Eget normgrunnlag", detail)

        self.project["settings"]["branches"] = {"Q1": {"standard_profile": "quarters",
            "i2_factor": .3, "i2_rule_ref": "Dimensjoneringskrav BK-12"}}
        screen = CableScreening(self.project, self.edge, self.electrical)
        self.assertEqual(screen.indication(raw, after).overload_label, "Avvik")
        detail = next(t for label, t in screen.selection_checks(after) if "I₂ ≤" in label)
        for expected in ("Avvik", "Dimensjoneringskrav BK-12", "NEK 400", "Gren Q1"):
            self.assertIn(expected, detail)

    def test_candidate_never_reuses_previous_products_loop(self):
        raw = self.products[2.5]
        prev = select_installed_cable(self.edge["data"], raw, self.electrical)
        prev.update(loop_kind="LN", loop_r_hot=.01, loop_x=.01, loop_ref="Forrige kabel")
        after = select_installed_cable(prev, self.products[6], self.electrical)
        self.assertNotIn("loop_r_hot", after)
        self.assertNotIn("loop_ref", after)
        self.assertIn("loop_ref", select_installed_cable(prev, raw, self.electrical))

    def test_inadequate_voltage_rating_blocks_a_positive_suggestion(self):
        screen = CableScreening(self.project, self.edge, self.electrical)
        raw = dict(self.products[10], voltage="150/250 V")
        after = select_installed_cable(self.edge["data"], raw, self.electrical)
        indication = screen.indication(raw, after)
        self.assertFalse(indication.qualifies)
        self.assertEqual(indication.label, "Spenning")

    def test_overtemperature_and_missing_breaker_never_qualify(self):
        screen = CableScreening(self.project, self.edge, self.electrical)
        raw = self.products[10]
        hot = select_installed_cable(dict(self.edge["data"], ambient_temp=90), raw, self.electrical)
        self.assertEqual(screen.indication(raw, hot).label, "Ingen margin")
        self.project["nodes"][2]["kind"] = "junction"
        self.assertFalse(self.screen(10, CableScreening(self.project, self.edge, self.electrical)).qualifies)
