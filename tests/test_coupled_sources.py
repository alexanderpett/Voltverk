"""Analytical positive-sequence references; no commercial curves or customer data."""
import copy
from cmath import rect
from math import radians, sqrt
import unittest

from engineering import evaluate
from upstream import archive_changed_studies

SOURCE = dict(
    source_type="generator", system="AC3", voltage=400, frequency=50,
    ac_source_un=400, ac_r_min=.03, ac_x_min=.04, ac_cmax=1,
    ac_r_max=.06, ac_x_max=.08, ac_cmin=.9,
    ac_fault_mode="single_source", ac_fault_ref="Test source impedance per phase",
    mesh_source_ref="Independent source and common synchronous fault assumptions",
    mesh_op_r=.09, mesh_op_x=.12, mesh_op_e=400, mesh_op_angle=0,
    mesh_op_ref="Independent steady-state equivalent at specified excitation",
)


def n(i, kind, **data):
    return dict(id=i, name=i, kind=kind, x=0, y=0, data=data)


def e(i, a, b, kind="wire", **data):
    return dict(id=i, source=a, target=b, data=dict(kind=kind, **data))


def model():
    return dict(version=2, name="Analytic test", settings={},
                nodes=[n("A", "source", **SOURCE), n("B", "source", **SOURCE),
                       n("Board", "board", capacity=250, existing_a=0)],
                edges=[e("EA", "A", "Board"), e("EB", "Board", "B")])


def cable(i, a, b):
    return e(i, a, b, "cable", length=100, ac_r_cold=.1, ac_r_hot=.2,
             x_ohm_km=.2, mesh_op_r_km=.15, ac_cable_ref="Analytic per-conductor data")


def row(rows, key, i="Board"):
    return next(r for r in rows if r["key"] == key and r["id"] == i)


class TestCoupledSources(unittest.TestCase):
    def test_coincident_sources_fault_rms_and_phasor_conservation(self):
        p = model()
        original = copy.deepcopy(p)
        rows = evaluate(p)
        self.assertEqual(original, p)
        for case, emf, z in (("max", 400, .03+.04j), ("min", 360, .06+.08j)):
            result = row(rows, "mesh_fault_" + case)
            expected = emf / sqrt(3) / z
            self.assertEqual(result["status"], "calculated")
            self.assertAlmostEqual(result["actual"], 2 * abs(expected) / 1000)
            for source in ("A", "B"):
                actual = complex(*result["source_phasors_a"][source])
                self.assertAlmostEqual(abs(actual - expected), 0, places=9)
        self.assertEqual(row(rows, "mesh_operating")["status"], "pending")
        self.assertFalse(any(r["status"] == "pass" for r in rows))
        self.assertAlmostEqual(row(rows, "mesh_circulation", "A")["actual"], 0, places=9)

    def test_different_impedance_angles_vector_sum_not_arithmetic(self):
        p = model()
        p["nodes"][0]["data"].update(ac_r_min=.05, ac_x_min=0)
        p["nodes"][1]["data"].update(ac_r_min=0, ac_x_min=.05)
        result = row(evaluate(p), "mesh_fault_max")
        self.assertAlmostEqual(result["actual"], abs(1/.05+1/.05j)*400/sqrt(3)/1000)
        self.assertLess(result["fault_current_a"], sum(result["source_contributions_a"].values()))

    def test_parallel_cable_mesh_and_numeric_terminal_results(self):
        p = model()
        p["nodes"].extend([n("Middle", "junction"), n("End", "breaker")])
        p["edges"].extend([cable("top", "End", "Board"), cable("lower", "Board", "Middle"),
                           cable("back", "End", "Middle")])
        rows = evaluate(p)
        for case, supply, zsrc, zline in (("max", 400, .03+.04j, .01+.02j),
                                          ("min", 360, .06+.08j, .02+.02j)):
            # Two identical sources in parallel; then Z || 2Z to far bus.
            expected = supply / sqrt(3) / (zsrc/2 + 2*zline/3)
            self.assertAlmostEqual(row(rows, "mesh_fault_" + case, "End")["actual"], abs(expected)/1000)

    def test_circulation_through_cable_with_signed_terminal_power(self):
        p = model()
        p["edges"][1] = cable("CB", "Board", "B")
        p["nodes"][1]["data"].update(mesh_op_e=390, mesh_op_angle=-5)
        expected = (400 - rect(390, radians(-5))) / sqrt(3) / (2*(.09+.12j) + .015+.02j)
        rows = evaluate(p)
        a, b = (row(rows, "mesh_circulation", i) for i in ("A", "B"))
        self.assertAlmostEqual(abs(complex(*a["phasor_a"]) - expected), 0, places=8)
        self.assertAlmostEqual(abs(complex(*b["phasor_a"]) + expected), 0, places=8)
        self.assertAlmostEqual(row(rows, "mesh_circulation", "CB")["actual"], abs(expected))
        self.assertGreater(a["terminal_kw"], 0)
        self.assertLess(b["terminal_kw"], 0)
        self.assertAlmostEqual(a["terminal_kw"] + b["terminal_kw"], 3 * abs(expected)**2 * .015 / 1000)

    def test_missing_independent_scope_blocks_only_fault_calculation(self):
        p = model()
        del p["nodes"][1]["data"]["mesh_source_ref"]
        rows = evaluate(p)
        self.assertIn("Parallelle kilder", row(rows, "mesh_fault_max")["detail"])
        self.assertEqual(row(rows, "mesh_fault_min")["status"], "pending")
        self.assertEqual(row(rows, "mesh_circulation", "A")["status"], "calculated")
        p = model()
        del p["nodes"][1]["data"]["mesh_op_x"]
        rows = evaluate(p)
        self.assertEqual(row(rows, "mesh_circulation", "A")["status"], "pending")
        self.assertEqual(row(rows, "mesh_fault_max")["status"], "calculated")

    def test_incomplete_cold_cable_does_not_hide_valid_min_case(self):
        p = model()
        p["edges"][1] = cable("CableB", "Board", "B")
        del p["edges"][1]["data"]["ac_r_cold"]
        rows = evaluate(p)
        self.assertIn("CableB", row(rows, "mesh_fault_max")["detail"])
        self.assertEqual(row(rows, "mesh_fault_min")["status"], "calculated")

    def test_motor_infeed_requires_specific_basis_per_motor(self):
        p = model()
        p["nodes"].append(n("M1", "motor"))
        p["edges"].append(e("motorCable", "Board", "M1"))
        self.assertIn("motorbidrag", row(evaluate(p), "mesh_fault_max")["detail"])
        p["nodes"][-1]["data"]["mesh_motor_ref"] = "Contribution omitted for these two specified states"
        self.assertEqual(row(evaluate(p), "mesh_fault_max")["status"], "calculated")

    def test_mixed_or_incomplete_sources_and_disabled_inheritance(self):
        for change in ({"system":"DC"}, {"frequency":60}, {"voltage":690}, {"frequency":""}):
            p = model()
            p["nodes"][1]["data"].update(change)
            self.assertEqual(row(evaluate(p), "scenario")["status"], "pending")
        p = model()
        p["nodes"][2]["data"]["inherit_settings"] = False
        self.assertIn("arv", row(evaluate(p), "scenario")["detail"])
        p["nodes"][2]["data"].update(system="AC3", voltage=400)
        self.assertEqual(row(evaluate(p), "mesh_fault_max")["status"], "calculated")

    def test_one_or_none_source_in_service_even_with_reversed_strokes(self):
        p = model()
        p["settings"].update(scenario="single", scenarios={"single": {"B":"open"}})
        res = row(evaluate(p), "mesh_fault_max")
        self.assertAlmostEqual(res["actual"], 400/sqrt(3)/.05/1000)
        p["edges"][0] = e("EA", "Board", "A")
        p["settings"]["scenarios"]["single"]["A"] = "open"
        rows = evaluate(p)
        self.assertEqual(row(rows, "scenario")["status"], "skipped")
        self.assertFalse(any(r["status"] in ("pass", "calculated") for r in rows))

    def test_unknown_switch_converter_and_nonphysical_cases(self):
        p = model()
        p["nodes"][0]["data"]["state"]="unknown"
        self.assertIn("bryterstilling", row(evaluate(p), "scenario")["detail"])
        p = model()
        p["nodes"].append(n("T2","transformer"))
        p["edges"].append(e("ET","Board","T2"))
        self.assertIn("omformingsgrense", row(evaluate(p), "scenario")["detail"])
        p = model()
        p["nodes"][0]["data"].update(ac_x_min=-.1)
        self.assertEqual(row(evaluate(p), "mesh_fault_max")["status"], "pending")
        p["nodes"][0]["data"].update(ac_x_min=1e300)
        p["nodes"][1]["data"].update(ac_r_min=1e300)
        self.assertEqual(row(evaluate(p), "mesh_fault_min")["status"], "pending")

    def test_finite_guard_and_node_limit(self):
        p = model()
        p["edges"][1] = cable("ill", "Board", "B")
        p["edges"][1]["data"].update(ac_r_cold=1e-20, x_ohm_km=0)
        self.assertIn("numerisk", row(evaluate(p), "mesh_fault_max")["detail"])
        p = model()
        for i in range(97):
            p["nodes"].append(n(str(i),"junction"))
            p["edges"].append(cable("E"+str(i),"Board",str(i)))
        self.assertIn("96", row(evaluate(p), "mesh_fault_max")["detail"])

    def test_disabled_fault_criteria_and_missing_data_are_not_passes(self):
        p=model()
        p["settings"]["disabled_checks"]=["ac_fault"]
        self.assertEqual(row(evaluate(p),"mesh_fault_max")["status"],"skipped")
        p=model()
        p["nodes"][1]["data"]["ac_source_un"]=690
        self.assertIn("annen nominell",row(evaluate(p),"mesh_fault_min")["detail"])

    def test_archiving_free_draft_and_recognizing_numeric_equivalence(self):
        d = dict(SOURCE)
        unchanged = archive_changed_studies(d, dict(d, voltage="400,0", frequency="50,00"))
        self.assertEqual(unchanged["mesh_source_ref"], d["mesh_source_ref"])
        empty = archive_changed_studies(d, dict(d, system="", voltage=""))
        self.assertNotIn("mesh_source_ref", empty)
        self.assertNotIn("mesh_op_e", empty)
        self.assertNotIn("ac_fault_ref", empty)
        self.assertEqual(empty["network_study_archive"][0]["data"]["mesh_source_ref"], d["mesh_source_ref"])
        changed = archive_changed_studies(d, dict(d, ac_r_min=.04))
        self.assertNotIn("mesh_source_ref", changed)
        self.assertEqual(changed["mesh_op_e"], d["mesh_op_e"])

    def test_manual_3p_edit_archives_obsolete_published_current_only(self):
        from upstream import apply_study
        study = dict(reference="first source", voltage=400,
                     max=dict(mode="ik", c=1, ik=4000, pf=.8),
                     min=dict(mode="ik", c=1, ik=2000, pf=.8))
        old = apply_study(dict(system="AC3",voltage=400), "AC3", 400, "3P", study)
        old["source_studies"]["LL"] = {"reference":"separate loop study"}
        old["mesh_source_ref"] = "old 3P"
        changed = archive_changed_studies(old, dict(old, ac_r_min=.01234))
        self.assertNotIn("3P", changed["source_studies"])
        self.assertIn("LL", changed["source_studies"])
        self.assertEqual(changed["network_study_archive"][-1]["data"]["source_studies"]["3P"], old["source_studies"]["3P"])
        self.assertNotIn("mesh_source_ref", changed)
        new_study = dict(study, reference="replacement", max=dict(mode="ik", c=1, ik=5000, pf=.7))
        via_wizard = apply_study(old, "AC3", 400, "3P", new_study)
        self.assertEqual(via_wizard["source_studies"]["3P"]["max"]["ik"], 5000)
        self.assertNotIn("mesh_source_ref", via_wizard)
        self.assertIn("LL", via_wizard["source_studies"])

    def test_radial_current_and_power_still_available(self):
        p=model()
        p["nodes"].pop(1)
        p["edges"].pop(1)
        p["nodes"].append(n("Load","load", kw=10,pf=.8))
        p["edges"].append(e("EL","Board","Load"))
        rows=evaluate(p)
        self.assertFalse(any(r["key"].startswith("mesh") for r in rows))
        board=row(rows,"capacity")
        self.assertAlmostEqual(board["active_kw"],10)
        self.assertAlmostEqual(board["apparent_kva"],12.5)
        self.assertAlmostEqual(board["actual"],12500/400/sqrt(3))
        p["nodes"][1]["data"]["existing_a"]=20
        self.assertNotIn("active_kw", row(evaluate(p),"capacity"))

if __name__ == "__main__":
    unittest.main()
