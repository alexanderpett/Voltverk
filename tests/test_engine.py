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

    def test_c16_conventional_trip_and_governing_overload_relation(self):
        from engineering import evaluate
        from pathlib import Path
        from project import load_project

        p = load_project(Path(__file__).resolve().parents[1] / "examples" / "Automatsikring-C16.voltverk")
        rule = "IEC 60364-4-43:2023, 431.4.2 (3)"
        d = next(e["data"] for e in p["edges"] if e["id"] == "W1")
        d.pop("i2_factor", None)
        d.pop("i2_rule_ref", None)
        p["settings"].setdefault("defaults", {}).update(i2_factor=1.45, i2_rule_ref=rule)

        def checks():
            return {r["key"]:r for r in evaluate(p) if r["id"] == "W1"}

        r = checks()
        self.assertAlmostEqual(r["protection"]["ib_a"], 6600 / (400 * (3 ** .5) * .9))
        self.assertEqual((r["protection"]["status"], r["protection"]["rating_symbol"]), ("pass", "In"))
        self.assertEqual((r["i2"]["status"], r["i2"]["actual"], r["i2"]["limit"]), ("pass", 23.2, 34.8))
        self.assertEqual((r["i2"]["i2_basis"], r["i2"]["device_id"], r["i2"]["conventional_time_s"]),
                         ("standard", "Q1", 3600))
        self.assertEqual(r["i2"]["criterion_reference"], rule)
        self.assertEqual(r["protection"]["criterion_reference"], "IEC 60364-4-43:2023, 431.4.2 (2)")
        d["protection_rule_ref"] = "Spesifikasjon 7"
        self.assertEqual(checks()["protection"]["criterion_reference"], "Spesifikasjon 7")
        self.assertIn("60898-1", r["i2"]["i2_reference"])
        self.assertEqual(r["i2"]["overload_context"], dict(system="AC3", voltage_v=400, frequency_hz=50))
        d["iz"] = 12
        r = checks()
        self.assertEqual((r["protection"]["status"],r["protection"]["actual"],r["protection"]["limit"]),
                         ("fail", 16, 12))
        self.assertEqual((r["i2"]["status"],r["i2"]["actual"],r["i2"]["limit"]),("fail", 23.2, 17.4))
        d["iz"] = 16
        self.assertEqual(checks()["i2"]["status"], "pass")
        d["i2_factor"] = 1.1
        r = checks()["i2"]
        self.assertEqual(r["status"], "pending")  # An inherited source cannot justify a different limit.
        self.assertEqual(r["criterion_reference"], "")
        d["i2_rule_ref"] = rule
        self.assertIsNone(checks()["i2"]["limit"])
        d["i2_rule_ref"] = "Prosjektkrav, øvingskurs"
        self.assertEqual(checks()["i2"]["status"], "fail")
        d["skip_i2"] = True
        self.assertEqual(checks()["i2"]["status"], "skipped")

    def test_smaller_breaker_remedy_uses_load_and_cable_rating(self):
        from engineering import evaluate
        from equipment_library import apply_equipment, supplied_profiles
        from pathlib import Path
        from project import load_project
        from remedies import recommend_breaker

        p = load_project(Path(__file__).resolve().parents[1] / "examples" / "Automatsikring-C16.voltverk")
        device = next(n for n in p["nodes"] if n["id"] == "Q1")
        device["data"] = apply_equipment(device, next(r for r in supplied_profiles() if r["id"] == "ABB-S203-C20"))
        next(e for e in p["edges"] if e["id"] == "W1")["data"]["iz"] = 16
        row = next(r for r in evaluate(p) if r["id"] == "W1" and r["key"] == "protection")
        self.assertEqual((row["actual"], row["limit"]), (20, 16))
        name, adjusted = recommend_breaker(p, row, device)
        self.assertEqual(name, "S203-C16")
        self.assertEqual(adjusted["rating"], 16)

    def test_missing_and_manually_documented_conventional_trip(self):
        from overload import assess_overload, conventional_trip
        cable = dict(area=4, iz=20, i2_factor=1.45, i2_rule_ref="Illustrasjon")
        ctx = dict(system="AC3", voltage_v=400, frequency_hz=50)
        device = dict(rating=20, manufacturer="Eksempel", model="Q", characteristic="C", operating_system="AC")
        result = assess_overload(cable, device, load_a=None, **ctx)
        self.assertEqual(result["i2"]["status"], "pending")
        self.assertIsNone(result["i2"]["actual"])  # C label alone does not establish IEC/EN 60898-1.
        device.update(adjustable_ir=True, ir_a=16, i2_a=28, i2_ref="Utløserdokument, side 2")
        self.assertIsNone(conventional_trip(device, **ctx).current_a)
        device["i2_setting_a"] = 16
        r = assess_overload(cable, device, load_a=None, **ctx)
        self.assertEqual((r["i2"]["status"],r["i2"]["i2_basis"],r["i2"]["conventional_time_s"]),
                         ("pass", "product", None))
        self.assertEqual(r["protection"]["status"], "pending")
        device.update(i2_time_s=7200, ir_a=15)
        self.assertIsNone(conventional_trip(device, **ctx).current_a)
        device["i2_setting_a"] = 15
        self.assertEqual(conventional_trip(device, **ctx).conventional_time_s, 7200)
        self.assertIsNone(conventional_trip(device, **dict(ctx, system="DC")).current_a)
        device["i2_time_s"] = -1
        self.assertIsNone(conventional_trip(device, **ctx).current_a)

    def test_phase_branch_uses_pole_voltage_and_local_operating_current(self):
        from engineering import evaluate
        from equipment_library import supplied_profiles
        p = fixture()
        p["nodes"][0]["data"].update(frequency=50, network_secondary="Y", network_neutral="N", earthing="TN-S")
        p["nodes"][1]["data"] = next(r["data"] for r in supplied_profiles() if r["id"] == "ABB-S201-B16")
        p["nodes"][-1]["data"].update(kw=2, pf=1)
        p["edges"][-1]["data"].update(area=4, iz=19, phase="L2-N", i2_factor=1.45, i2_rule_ref="Kursgrunnlag")
        rows = {r["key"]:r for r in evaluate(p) if r["id"] == "VL"}
        self.assertAlmostEqual(rows["protection"]["ib_a"], 2000 / (400 / (3 ** .5)))
        self.assertEqual(rows["i2"]["status"], "pass")
        self.assertAlmostEqual(rows["i2"]["overload_context"]["voltage_v"], 400 / (3 ** .5))
        self.assertEqual(rows["i2"]["overload_context"]["system"], "AC1")
        del p["edges"][-1]["data"]["phase"]
        rows = {r["key"]:r for r in evaluate(p) if r["id"] == "VL"}
        self.assertIsNone(rows["protection"]["ib_a"])
        self.assertEqual(rows["i2"]["status"], "pending")

    def test_60898_test_domain_and_thermal_margin(self):
        from equipment_library import supplied_profiles
        from overload import assess_overload, conventional_trip
        d = next(r["data"] for r in supplied_profiles() if r["id"] == "Siemens-5SL6316-7")
        ctx = dict(system="AC3", voltage_v=400, frequency_hz=50)
        for key, val in (("frequency_hz",400),("system","DC"),("voltage_v",690),("frequency_hz",None)):
            self.assertIsNone(conventional_trip(d, **dict(ctx, **{key:val})).current_a)
        for key, val in (("rating",32),("poles",2),("characteristic","B")):
            self.assertIsNone(conventional_trip(dict(d, **{key:val}), **ctx).current_a)
        # A 2P product's separately documented 230 V application is valid on the named loop.
        two = next(r["data"] for r in supplied_profiles() if r["id"] == "ABB-S202-C16")
        self.assertEqual(conventional_trip(two, system="AC1", voltage_v="230", frequency_hz="50").current_a, 23.2)
        other = dict(rating=80, characteristic="B", operating_system="AC", product_standard="IEC 60898-1",
                     equipment_ref="Erklæring for fast B80 ved 400 V")
        self.assertEqual(conventional_trip(other, **ctx).conventional_time_s, 7200)
        for key, val in (("device_class","Effektbryter"), ("rating",126), ("equipment_ref"," ")):
            self.assertIsNone(conventional_trip(dict(other, **{key:val}), **ctx).current_a)
        cable = dict(area=4, iz=24, i2_factor=1.45, i2_rule_ref="Krav", cable_basis={
            "rating_status":"no_table","rating_reason":"Mangler tabell ved valgt temperatur."})
        r = assess_overload(cable, d, load_a=10, **ctx)
        self.assertIsNone(r["i2"]["iz_a"])
        self.assertEqual(r["i2"]["status"], "pending")
        self.assertEqual(r["protection"]["status"], "pending")

    def test_blank_sketch_and_decimal_comma(self):
        self.assertEqual(analyze({"nodes": [], "edges": []}), [])
        p = fixture()
        p["nodes"][-1]["data"]["pf"] = "0,8"
        p["nodes"][0]["data"]["capacity"] = "NaN"
        self.assertIn("18,04 A", result(p, "L", "load")["detail"])
        self.assertEqual(result(p, "T", "capacity")["status"], "pending")


if __name__ == "__main__":
    unittest.main()
