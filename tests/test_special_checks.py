import math
import unittest

from special_checks import supplemental


def node(ident, kind, **props):
    return {"id": ident, "kind": kind, "data": props}


def edge(ident, source, target, **props):
    return {"id": ident, "source": source, "target": target, "data": props}


class SpecialChecks(unittest.TestCase):
    def test_exact_motor_operating_point_and_device(self):
        m = node("M", "motor", ex_type="Ex eb", ex_te_s=8, ex_motor_ref="Certificate A",
                 ex_ia_in=6.5, ex_trip_s=7.5, ex_trip_ia_in=6.5, ex_trip_ref="Q1 curve B",
                 ex_protection_id="Q1")
        project = {"nodes": [node("Q1", "motor_protection"), m], "edges": [edge("C", "Q1", "M")]}
        check = lambda: supplemental(project, [], {})[0]
        self.assertEqual(check()["margin_s"], .5)
        self.assertEqual(check()["status"], "pass")
        m["data"]["ex_trip_s"] = 8
        self.assertEqual(check()["status"], "fail")
        m["data"]["ex_trip_ia_in"] = 6.45
        self.assertEqual(check()["status"], "pending")
        m["data"].update(ex_trip_ia_in=6.5, ex_protection_id="Q2")
        self.assertEqual(check()["status"], "pending")
        m["data"].update(ex_protection_id="Q1")
        project["nodes"].append(node("D", "vfd"))
        project["edges"].append(edge("D-Q", "D", "Q1"))
        self.assertEqual(check()["status"], "pending")
        m["data"]["skip_ex_te"] = True
        self.assertEqual(check()["status"], "skipped")

    def test_earthing_evidence_and_adiabatic_test_are_independent(self):
        e = edge("C", "A", "B", earth_roles="PE/IS, IE", earth_is_ref="IS loop doc",
                 pe_area=4, pe_k=100, pe_i2t=160001, pe_thermal_ref="Synthetic envelope")
        project = {"nodes": [node("A", "source"), node("B", "junction_box")], "edges": [e]}
        rows = {r["key"]: r for r in supplemental(project, [], {})}
        self.assertEqual(rows["earth_is"]["status"], "pass")
        self.assertEqual(rows["earth_pe"]["status"], "pending")
        self.assertEqual(rows["earth_ie"]["status"], "pending")
        self.assertEqual(rows["pe_adiabatic"]["limit"], 160000)
        self.assertEqual(rows["pe_adiabatic"]["status"], "pending")
        self.assertEqual(rows["pe_adiabatic"]["reported_i2t_a2s"], 160001)
        e["data"]["pe_i2t"] = 160000
        self.assertEqual(supplemental(project, [], {})[-1]["status"], "pending")
        del e["data"]["pe_thermal_ref"]
        self.assertEqual(supplemental(project, [], {})[-1]["status"], "pending")

    def test_operating_case_uses_actual_feeder_and_socket_demand(self):
        from engineering import evaluate

        nodes = [node("A", "source", voltage=230, system="AC1"),
                 node("Q", "breaker", rating=16),
                 node("S", "socket", kw=2.3, pf=1, ext_area=10, ext_rho=.025,
                      ext_drop_limit=3, ext_length=92, ext_ref="Case design")]
        for n in nodes:
            n["name"] = n["id"]
        p = {"nodes": nodes, "edges": [edge("F", "A", "Q", length=11.5, area=5, rho=.05),
                                      edge("C", "Q", "S", kind="wire")],
             "settings":{"scenarios":{"A":{"Q":"closed"}, "B":{"Q":"open"}}, "scenario":"A"}}
        rows = evaluate(p)
        ext = next(r for r in rows if r["key"] == "extension")
        self.assertEqual(ext["status"], "pass")
        self.assertAlmostEqual(ext["max_length_m"], 92.0)
        self.assertAlmostEqual(ext["basis_drop_pct"], 1.0)
        p["settings"]["scenario"] = "B"
        rows = evaluate(p)
        self.assertFalse(any(r["key"] == "extension" and r["status"] == "pass" for r in rows))

    def test_ac_extension_uses_full_complex_loop_and_lesser_length(self):
        from engineering import evaluate

        current = 230 / math.hypot(.2 + 40 * .003, .1 + 40 * .001)
        src = node("A", "source", voltage=230, system="AC1", loop_kind="LN", loop_u=230,
                   loop_cmin=1, loop_cmax=1, loop_source_ref="Network study",
                   loop_r_max=.19, loop_x_max=.095, loop_r_min=.09, loop_x_min=.04)
        s = node("S", "socket", kw=2.3, pf=1, ext_area=10, ext_rho=.025, ext_drop_limit=3,
                 ext_ref="Cable study", ext_cores=3, ext_criteria="both", ext_fault_kind="LN",
                 ext_fault_r_km=3, ext_fault_x_km=1, ext_fault_trip_a=current,
                 ext_fault_trip_s=.2, ext_fault_protection_id="Q", ext_fault_trip_ref="Curve Q",
                 ext_fault_time_limit=.4, ext_fault_rule_ref="Design T", ext_length=40)
        q = node("Q", "breaker", rating=16)
        for n in (src, q, s):
            n["name"] = n["id"]
        cable = edge("C", "Q", "S", area=5, length=10, rho=.05,
                     loop_kind="LN", loop_r_hot=1, loop_r_cold=.5, loop_x=.5, loop_ref="Feed cable")
        p = {"settings": {}, "nodes":[src, q, s], "edges":[edge("W", "A", "Q", kind="wire"), cable]}
        get = lambda: next(r for r in evaluate(p) if r["key"] == "extension")
        self.assertEqual(get()["status"], "pass")
        self.assertAlmostEqual(get()["max_voltage_drop_m"], 98)
        self.assertAlmostEqual(get()["max_fault_m"], 40)
        self.assertAlmostEqual(get()["max_length_m"], 40)
        self.assertEqual(get()["governing_criterion"], "Ik,min")
        self.assertEqual(get()["ext_cores"], 3)
        self.assertIn("3 × 10 mm²", get()["detail"])
        s["data"]["ext_length"] = 41
        self.assertEqual(get()["status"], "fail")
        s["data"]["ext_fault_kind"] = "LPE"
        self.assertEqual(get()["status"], "pending")
        self.assertNotIn("max_length_m", get())
        s["data"]["ext_fault_kind"] = "LN"
        del cable["data"]["loop_r_hot"]
        self.assertEqual(get()["status"], "pending")
        self.assertNotIn("max_length_m", get())

    def test_dc_extension_uses_hot_active_loop_and_configured_device(self):
        from engineering import evaluate

        src = node("A", "source", voltage=110, system="DC", dc_umin=100, dc_rmax=.15, dc_ref="DC-S1")
        q = node("Q", "breaker", rating=20)
        s = node("S", "socket", kw=.5, ext_criteria="fault", ext_ref="Cable operating data", ext_area=10,
                 ext_fault_kind="DC", ext_fault_r_km=4, ext_fault_trip_a=200,
                 ext_fault_trip_s=.25, ext_fault_protection_id="Q", ext_fault_trip_ref="DC curve",
                 ext_fault_time_limit=.4, ext_fault_rule_ref="Project requirement")
        for n in (src, q, s):
            n["name"] = n["id"]
        p={"settings":{}, "nodes":[src,q,s], "edges":[edge("A-Q","A","Q",kind="wire"),
                edge("C","Q","S",area=10,length=10,dc_rho_max=.025)]}
        get=lambda: next(r for r in evaluate(p) if r["key"]=="extension")
        self.assertEqual(get()["status"], "calculated")
        self.assertAlmostEqual(get()["max_length_m"], 75)
        self.assertEqual(get()["criterion_label"], "Ik,min")
        s["data"]["ext_length"] = 50
        self.assertEqual(get()["status"], "pending")
        self.assertAlmostEqual(get()["max_length_m"], 75)
        self.assertIn("forutsetter like", get()["detail"])
        s["data"].update(ext_criteria="both", ext_rho=.02, ext_drop_limit=3)
        p["edges"][-1]["data"]["rho"] = .025
        self.assertEqual(get()["status"], "pending")
        self.assertAlmostEqual(get()["max_fault_m"], 75)
        p["edges"][-1]["data"]["dc_return_path"] = "equal"
        self.assertEqual(get()["status"], "pass")
        s["data"]["ext_criteria"] = "fault"
        del s["data"]["ext_length"]
        s["data"]["ext_fault_trip_a"] = 501
        self.assertEqual(get()["status"], "fail")
        self.assertFalse(get()["feasible"])
        self.assertEqual(get()["max_length_m"], 0)
        s["data"]["ext_fault_protection_id"] = "Q_other"
        self.assertEqual(get()["status"], "pending")
        s["data"].update(ext_fault_protection_id="Q", ext_fault_trip_s=.41)
        self.assertEqual(get()["status"], "pending")

    def test_extension_length_includes_existing_drop(self):
        s = node("S", "socket", ext_area=10, ext_rho=.025, ext_ref="Project calc", ext_drop_limit=3)
        p = {"nodes": [node("A", "source"), s], "edges": [edge("C", "A", "S")]}
        rows = [{"scope":"edge", "id":"C", "key":"drop", "total_drop_pct":1,
                 "nominal_voltage":230, "status":"calculated"},
                {"scope":"node", "id":"S", "key":"load", "current_a":10,
                 "equivalent_pf":1, "status":"calculated"}]
        settings = {("node","S"):{"system":"AC1", "voltage":230}}
        check = lambda: supplemental(p,rows,settings)[0]
        self.assertAlmostEqual(check()["limit"], 92)
        self.assertEqual(check()["status"], "calculated")
        s["data"]["ext_length"] = 95
        self.assertEqual(check()["status"], "fail")
        s["data"]["ext_length"] = 90
        self.assertEqual(check()["status"], "pass")
        s["data"]["ext_current"] = 13
        self.assertEqual(check()["status"], "pending")
        del s["data"]["ext_current"]
        del s["data"]["ext_drop_limit"]
        settings[("node","S")].update(drop_limit=4, drop_ref="Clause B")
        self.assertAlmostEqual(check()["limit"], 138)
        rows[0]["total_drop_pct"] = 4.1
        self.assertEqual(check()["status"], "fail")
        self.assertEqual(check()["limit"], 0)
        rows[0].pop("total_drop_pct")
        self.assertEqual(check()["status"], "pending")


if __name__ == "__main__":
    unittest.main()
