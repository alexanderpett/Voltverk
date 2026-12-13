"""End-to-end checks of the two installed breakers in the public 8 cal/cm² exercise."""
from pathlib import Path
import unittest

from arc_flash import all_scenarios, study
from project import load_project


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "Lysbuestudie-8-cal.voltverk"


class ArcFlashExampleTests(unittest.TestCase):
    def test_installed_breakers_give_different_energy_on_identical_busbars(self):
        result = study(load_project(EXAMPLE))
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["limit_cal_cm2"], 8)
        sites = {site["id"]: site for site in result["sites"]}
        self.assertEqual(set(sites), {"T1", "T2"})

        # IEEE spreadsheet v2.6.6, 400 V / 20 kA / VCB / 25 mm / 457.2 mm /
        # 600 x 600 x 500 mm, gives 12.91463 J/cm² at 100 ms with full Iarc.
        # Energy at the same location scales linearly with total clearing time.
        # Boundaries cross-checked separately against J. Grimard's implementation.
        for uid, breaker, seconds, boundary, band, status in (
            ("T1", "Q1", .200, 1274.23, "PPE 2", "pass"),
            ("T2", "Q2", .320, 1709.95, "PPE 3", "fail"),
        ):
            with self.subTest(board=uid):
                site = sites[uid]
                self.assertEqual((site["device_id"], site["ppe"], site["status"]), (breaker, band, status))
                self.assertAlmostEqual(site["ik_min_ka"], 12)
                self.assertAlmostEqual(site["ik_max_ka"], 20)
                self.assertEqual(site["working_distance_mm"], 457.2)
                self.assertAlmostEqual(site["energy_cal_cm2"], 12.91463 / 4.184 * seconds / .100, delta=.00002)
                self.assertAlmostEqual(site["boundary_mm"], boundary, delta=.02)

    def test_invalid_extra_current_preserves_known_exceedance_without_completing_study(self):
        project = load_project(EXAMPLE)
        board = next(n for n in project["nodes"] if n["id"] == "T2")
        baseline = next(s for s in study(project)["sites"] if s["id"] == "T2")
        board["data"]["arc_flash"]["extra_bolted_ka"] = 21  # Outside 12–20 kA.
        result = study(project)
        site = next(s for s in result["sites"] if s["id"] == "T2")
        self.assertEqual(result["status"], "fail")
        self.assertEqual(site["status"], "fail")
        self.assertEqual([c for c in site["cases"] if c["energy_cal_cm2"] is not None], baseline["cases"])
        self.assertEqual(site["known_energy_cal_cm2"], baseline["energy_cal_cm2"])
        self.assertFalse(site["complete"])
        self.assertIsNone(site["energy_cal_cm2"])
        self.assertIsNone(site["ppe"])
        self.assertIn("Mellomliggende Ik3p", site["reason"])
        project["settings"]["arc_flash"]["limit_cal_cm2"] = 10
        self.assertEqual(study(project)["status"], "pending")

    def test_breaker_cannot_use_bus_as_a_terminal_side(self):
        project = load_project(EXAMPLE)
        project["settings"]["scenario"] = "Felt B frakoblet"
        nodes = {n["id"]: n for n in project["nodes"]}
        nodes["Q1"]["data"]["arc_flash"] = dict(nodes["T1"]["data"]["arc_flash"], side="bus")
        result = study(project)
        site = next(s for s in result["sites"] if s["id"] == "Q1")
        self.assertEqual(result["status"], "pending")
        self.assertIsNone(site["device_id"])
        self.assertIsNone(site["energy_cal_cm2"])
        self.assertIn("side av vernet", site["reason"])

    def test_open_branch_and_changed_project_limit_use_the_current_study_scope(self):
        project = load_project(EXAMPLE)
        project["settings"]["scenario"] = "Felt B frakoblet"
        active = study(project)
        sites = {site["id"]: site for site in active["sites"]}
        self.assertEqual(active["status"], "pass")
        self.assertEqual(sites["T1"]["status"], "pass")
        self.assertEqual(sites["T2"]["status"], "offline")
        self.assertIsNone(sites["T2"]["energy_cal_cm2"])

        self.assertEqual(all_scenarios(project)["status"], "fail")
        project["settings"]["arc_flash"]["limit_cal_cm2"] = 10
        self.assertEqual(all_scenarios(project)["status"], "pass")
        self.assertEqual(project["settings"]["scenario"], "Felt B frakoblet")
