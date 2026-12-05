import unittest

from engine import analyze


def node(id_, kind, **data):
    return dict(id=id_, name=id_, kind=kind, x=0, y=0, data=data)


def edge(a, b, **data):
    return dict(id=a + b, source=a, target=b, data=data)


def fixture():
    return dict(
        nodes=[
            node("T", "board", voltage=400, system="AC3", capacity=100, existing_a=80),
            node("V", "breaker", rating=20),
            node("L", "load", kw=10, pf=1),
        ],
        edges=[edge("T", "V", kind="wire"), edge("V", "L")],
    )


def result(project, id_, key):
    checks = [r for r in analyze(project) if r["id"] == id_ and r["key"] == key]
    if not checks:
        raise AssertionError((id_, key, analyze(project)))
    return checks[0]


class DrawingChecks(unittest.TestCase):
    def test_drawing_before_data(self):
        p = fixture()
        self.assertEqual(result(p, "T", "capacity")["status"], "pass")
        self.assertIn("94,43 A", result(p, "T", "capacity")["detail"])
        self.assertEqual(result(p, "VL", "ampacity")["status"], "pending")
        p["edges"][-1]["data"].update(area=4, iz=24)
        self.assertEqual(result(p, "VL", "ampacity")["status"], "pass")
        self.assertEqual(result(p, "VL", "protection")["status"], "pass")
        p["edges"][-1]["data"]["iz"] = 18
        self.assertEqual(result(p, "VL", "protection")["status"], "fail")
        p["nodes"][-1]["data"]["kw"] = 30
        self.assertEqual(result(p, "T", "capacity")["status"], "fail")
        self.assertEqual(result(p, "VL", "ampacity")["status"], "fail")

    def test_blank_inputs_propagate_only_to_affected_branches(self):
        p = fixture()
        p["nodes"].append(node("U", "load"))
        p["edges"].append(edge("T", "U"))
        self.assertEqual(result(p, "T", "capacity")["status"], "pending")
        self.assertEqual(result(p, "L", "load")["status"], "pass")
        self.assertEqual(result(p, "V", "rating")["status"], "pass")
        p["nodes"].append(node("B", "board", system="AC1", voltage=230, capacity=10))
        self.assertEqual(result(p, "B", "capacity")["status"], "pending")
        p["nodes"][-1]["data"]["existing_a"] = 0
        self.assertEqual(result(p, "B", "capacity")["status"], "pass")

    def test_partial_topology_and_parallel_feeds(self):
        p = fixture()
        p["edges"].append(edge("L", "T"))
        p["nodes"].append(node("B", "board", system="DC", voltage=24, capacity=10, existing_a=0))
        self.assertEqual(result(p, "T", "topology")["status"], "pending")
        self.assertEqual(result(p, "B", "capacity")["status"], "pass")
        p["edges"][-1] = edge("B", "L")
        self.assertEqual(result(p, "B", "topology")["status"], "pending")
        p["nodes"].append(node("Free", "load"))
        self.assertEqual(result(p, "Free", "topology")["status"], "pending")

    def test_ac_vector_sum_and_path(self):
        p = fixture()
        p["nodes"][-1]["data"]["pf"] = 0.8
        p["nodes"].extend([node("J", "junction"), node("L2", "load", kw=10, pf=1)])
        p["edges"] = [
            edge("T", "V", kind="wire"),
            edge("V", "J", length=100, area=10, rho=0.02, x_ohm_km=0.08),
            edge("J", "L", kind="wire"),
            edge("J", "L2", length=50, area=10, rho=0.02, drop_limit=3, drop_ref="Prosjekt A"),
        ]
        self.assertIn("110,83 A", result(p, "T", "capacity")["detail"])
        self.assertIn("3,162 %", result(p, "JL2", "drop")["detail"])
        self.assertEqual(result(p, "JL2", "drop")["status"], "fail")
        p["edges"][-1]["data"].update(drop_override=4, drop_reason="Beregning B")
        self.assertEqual(
            [r["status"] for r in analyze(p) if r["id"] == "JL2" and r["key"] == "drop"], ["fail", "pass"]
        )

    def test_time_reference_and_selected_project_requirement(self):
        p = fixture()
        d = p["edges"][1]["data"]
        d.update(
            time=0.6,
            time_ref="Vernrapport B",
            time_limit=0.4,
            time_rule_ref="Krav A §1",
            time_override=1,
            time_reason="Begrunnet prosjektkrav C",
        )
        checks = [r for r in analyze(p) if r["id"] == "VL" and r["key"] == "time"]
        self.assertEqual([r["status"] for r in checks], ["fail", "pass"])
        d.pop("time_ref")
        self.assertEqual(result(p, "VL", "time")["status"], "pending")
        d.update(skip_time=True)
        self.assertEqual(result(p, "VL", "time")["status"], "skipped")
        p["settings"] = dict(disabled_checks=["capacity"])
        self.assertEqual(result(p, "T", "capacity")["status"], "skipped")

    def test_dc_fault_and_trip(self):
        p = fixture()
        p["nodes"][0]["data"].update(
            voltage=110, system="DC", dc_umin=100, dc_rmax=0.1, dc_ref="Testdata"
        )
        p["nodes"][1]["data"].update(trip_a=499, trip_s=0.2, trip_ref="Testkurve")
        p["nodes"][2]["data"] = dict(kw=1.1)
        d = p["edges"][1]["data"]
        d.update(area=10, length=50, rho=0.008, dc_rho_max=0.01, time_limit=0.25, time_rule_ref="Krav A")
        self.assertIn("500 A", result(p, "VL", "fault")["detail"])
        self.assertEqual(result(p, "VL", "time")["status"], "pass")
        p["nodes"][1]["data"]["trip_a"] = 501
        self.assertEqual(result(p, "VL", "time")["status"], "pending")
        d.pop("dc_rho_max")
        self.assertEqual(result(p, "VL", "fault")["status"], "pending")

    def test_blank_sketch_and_decimal_comma(self):
        self.assertEqual(analyze({"nodes": [], "edges": []}), [])
        p = fixture()
        p["nodes"][-1]["data"]["pf"] = "0,8"
        p["nodes"][0]["data"]["capacity"] = "NaN"
        self.assertIn("18,04 A", result(p, "L", "load")["detail"])
        self.assertEqual(result(p, "T", "capacity")["status"], "pending")


if __name__ == "__main__":
    unittest.main()
