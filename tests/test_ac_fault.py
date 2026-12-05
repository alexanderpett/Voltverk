from copy import deepcopy
import unittest

from ac_fault import analyze_ac
from project import new_project


def network():
    result = new_project()

    def node(uid, kind, **data):
        result["nodes"].append({"id": uid, "name": uid, "kind": kind, "x": 0, "y": 0, "data": data})

    def edge(uid, source, target, kind, **data):
        result["edges"].append(
            {"id": uid, "source": source, "target": target, "data": {"kind": kind, **data}}
        )

    node(
        "s",
        "source",
        system="AC3",
        voltage=400,
        ac_fault_mode="single_source",
        ac_r_min=0.03,
        ac_x_min=0.04,
        ac_r_max=0.06,
        ac_x_max=0.08,
        ac_cmin=0.95,
        ac_cmax=1.1,
        ac_fault_ref="Generator og aggregat",
    )
    node("q", "breaker", ac_breaking_ka=5, ac_breaking_ref="5 kA ved 400 V")
    node("q2", "breaker", ac_breaking_ka=4, ac_breaking_ref="4 kA ved 400 V")
    node("load", "load")
    cable = {
        "length": 100,
        "ac_r_cold": 0.1,
        "ac_r_hot": 0.2,
        "x_ohm_km": 0.2,
        "ac_cable_ref": "Datablad XY",
    }
    edge("w", "s", "q", "wire")
    edge("a", "q", "q2", "cable", **cable)
    edge("b", "q2", "load", "cable", **cable)
    return result


def outputs(project):
    return {entry["id"]: entry for entry in analyze_ac(project)}


class ACFault(unittest.TestCase):
    def test_reference_currents_and_location(self):
        actual = outputs(network())
        self.assertEqual(set(actual), {"q", "q2", "a", "b"})
        # Per-phase source Z = .03+j.04 ohm; maximum phase emf = 440/sqrt(3) V.
        self.assertAlmostEqual(actual["q"]["prospective_ka"], 5.080682368869)
        self.assertEqual(actual["q"]["status"], "fail")
        # At Q2 add one cold conductor (.01+j.02 ohm).
        self.assertAlmostEqual(actual["q2"]["prospective_ka"], 3.522819383712)
        self.assertEqual(actual["q2"]["status"], "pass")
        # Minimum phase emf = 380/sqrt(3) V. End A: .08+j.10 ohm,
        # end B: .10+j.12 ohm. There is no factor two on a balanced AC3 path.
        self.assertAlmostEqual(actual["a"]["prospective_ka"], 1.713172305868)
        self.assertAlmostEqual(actual["b"]["prospective_ka"], 1.404520414814)

    def test_incomplete_path_is_local(self):
        p = network()
        del p["edges"][1]["data"]["ac_r_cold"]
        actual = outputs(p)
        self.assertEqual(actual["q"]["status"], "fail")
        self.assertEqual(actual["q2"]["status"], "pending")
        self.assertEqual(actual["a"]["status"], "pass")
        p["edges"][1]["data"].pop("ac_cable_ref")
        actual = outputs(p)
        self.assertEqual(actual["b"]["status"], "pending")
        self.assertEqual(actual["q"]["status"], "fail")

    def test_expected_missing_source_and_breaker_data(self):
        for key in ("ac_fault_mode", "ac_fault_ref", "ac_r_min", "ac_x_min", "ac_cmax", "voltage"):
            with self.subTest(key=key):
                p = network()
                p["nodes"][0]["data"].pop(key)
                self.assertEqual(outputs(p)["q"]["status"], "pending")
        p = network()
        p["nodes"][1]["data"].pop("ac_breaking_ref")
        self.assertEqual(outputs(p)["q"]["status"], "pending")
        self.assertEqual(outputs(p)["q2"]["status"], "pass")

    def test_impedance_and_voltage_bounds(self):
        for key, value in [("ac_cmax", 0.8), ("ac_r_min", 0.12), ("ac_x_max", 0.03), ("ac_cmin", 0)]:
            with self.subTest(key=key):
                p = network()
                p["nodes"][0]["data"][key] = value
                self.assertEqual(outputs(p)["a"]["status"], "pending")
        p = network()
        p["edges"][1]["data"]["ac_r_hot"] = 0.09
        self.assertEqual(outputs(p)["b"]["status"], "pending")
        p = network()
        p["nodes"][0]["data"].update(ac_r_min=0, ac_x_min=0)
        self.assertEqual(outputs(p)["q"]["status"], "pending")

    def test_parallel_routes_sources_and_voltage_levels(self):
        p = network()
        edge = deepcopy(p["edges"][0])
        edge["id"] = "parallel"
        p["edges"].append(edge)
        self.assertTrue(all(c["status"] == "pending" for c in analyze_ac(p)))
        p = network()
        p["nodes"][-1]["kind"] = "source"
        self.assertTrue(all(c["status"] == "pending" for c in analyze_ac(p)))
        p = network()
        p["nodes"][1]["data"]["voltage"] = 690
        self.assertTrue(all(c["status"] == "pending" for c in analyze_ac(p)))

    def test_skips_are_independent(self):
        p = network()
        p["edges"][1]["data"]["skip_ac_fault"] = True
        actual = outputs(p)
        self.assertEqual(actual["a"]["status"], "skipped")
        self.assertEqual(actual["b"]["status"], "pass")
        p["settings"]["disabled_checks"] = ["ac_fault"]
        self.assertTrue(all(c["status"] == "skipped" for c in analyze_ac(p)))
        for system in ("AC1", "DC", ""):
            p["nodes"][0]["data"]["system"] = system
            self.assertEqual(analyze_ac(p), [])


if __name__ == "__main__":
    unittest.main()
