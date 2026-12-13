"""Verified 2P S202 order references and the scoped ABB ratings."""
from collections import Counter
from math import sqrt
from unittest import TestCase

from engineering import evaluate
from equipment_library import apply_equipment, filter_profiles, supplied_profiles
from fault_trip_evidence import assess_fault
from mcb_characteristic import test_points as mcb_tests
from project import new_project
from protection_curves import curve_evidence
from protection_picker import Screening
from test_endpoint_protection import circuit, endpoints


class ABBTwoPoleTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = supplied_profiles()

    def select(self, **criteria):
        rows = filter_profiles(self.rows, kind="breaker", make="ABB", poles="2", **criteria)
        return [row for row in rows if row["data"]["model"].startswith("S202-")]

    def test_complete_verified_2p_order_selection(self):
        rows = self.select()
        data = [r["data"] for r in rows]
        self.assertEqual(Counter(d["characteristic"] for d in data), {"B": 11, "C": 17, "D": 17})
        self.assertEqual(len({d["order_code"] for d in data}), 45)
        self.assertEqual(len(self.select(rating="1,6", curve="C")), 1)
        for d in data:
            self.assertEqual(d["icn_ka"], 6)
            self.assertEqual(d["icn1_ka"], 6)
            self.assertTrue(d["icn_ref"].endswith(("#page=6", "#page=7", "#page=8")))
            self.assertIn("page=213", d["equipment_ref"])
            self.assertEqual(len(mcb_tests(d, "AC1")), 5)
        self.assertEqual(self.select(rating="0,5", curve="C")[0]["data"]["order_code"], "2CDS252001R0984")
        self.assertEqual(self.select(rating="1,6", curve="D")[0]["data"]["order_code"], "2CDS252001R0971")
        self.assertFalse(self.select(rating="8", curve="B"))
        self.assertFalse(self.select(rating="80", curve="C"))

    def test_normal_device_selection_per_pole_current_and_timing(self):
        d = apply_equipment({"id": "Q", "kind": "breaker", "data": {}}, self.select(rating="16", curve="B")[0])
        self.assertEqual(d["order_code"], "2CDS252001R0165")
        for system, voltage, fault in (("AC1", 400, "LL"), ("AC1", 400 / sqrt(3), "LN")):
            ctx = {"system": system, "voltage_v": voltage, "frequency_hz": 50}
            evidence = assess_fault(d, ctx, 100, fault)
            self.assertEqual((evidence.stage, evidence.upper_s, evidence.time_kind), ("I5", .1, "trip"))
            self.assertIsNone(assess_fault(d, ctx, 6001, fault).upper_s)
        # Icn1 (the individual-pole LN test) cannot qualify 230 V LL short circuit duty.
        ctx = {"system":"AC1", "voltage_v":230, "frequency_hz":50}
        self.assertIsNone(assess_fault(d, ctx, 100, "LL").upper_s)
        self.assertIsNone(assess_fault(d, dict(ctx, voltage_v=690), 100, "LL").upper_s)

    def test_operating_voltage_uses_actual_conductors_and_exact_legacy_article(self):
        row = self.select(rating="16", curve="C")[0]
        mounted = {**row["data"], "phase": "L1-N"}
        mounted.pop("max_operating_ac_v")
        mounted.pop("max_operating_ac_ref")
        project = new_project()
        source = dict(system="AC3", voltage=690, frequency=60,
                      network_neutral="N", network_secondary="Y", earthing="TN-S")
        breaker = dict(id="Q", kind="breaker", name="Q", x=0, y=100, data=mounted)
        project["nodes"] = [dict(id="S", kind="source", name="S", x=0, y=0, data=source), breaker]
        project["edges"] = [dict(id="F", source="S", target="Q", data=dict(kind="wire"))]

        def check():
            return next(r for r in evaluate(project) if r["key"] == "protection_voltage")

        ln = check()
        self.assertEqual(ln["status"], "pass")
        self.assertAlmostEqual(ln["actual"], 690 / sqrt(3))
        mounted["phase"] = "L1-L2"
        ll = check()
        self.assertEqual((ll["status"], ll["actual"], ll["limit"]), ("fail", 690, 440))
        self.assertEqual(Screening(project, breaker).breaking({"installed": True}).label, "For høy spenning")
        mounted.update(model="Prosjektvern", order_code="Egen artikkel")
        self.assertFalse(any(r["key"] == "protection_voltage" for r in evaluate(project)))

    def test_external_point_and_envelope_cannot_qualify_above_operating_voltage(self):
        row = self.select(rating="16", curve="C")[0]
        for voltage, expected in ((400, "pass"), (690, "pending")):
            with self.subTest(voltage=voltage):
                project = circuit()
                source, breaker = project["nodes"][:2]
                breaker["data"] = apply_equipment(breaker, row)
                source["data"].update(voltage=voltage, network_pair="LL", network_neutral="none",
                                      earthing="IT", loop_kind="LL", loop_u=voltage)
                cable = project["edges"][-1]["data"]
                cable.update(loop_kind="LL")
                amps = endpoints(project)["LL"]["ik_min_a"]
                self.assertGreater(amps, 0)
                cable.update(time=.06, time_ref="Site total clearing test", time_fault_kind="LL",
                             time_device_id="Q", time_fault_a=amps, time_case="Normal",
                             time_limit=.08, time_rule_ref="LL time criterion")
                for method in ("point", "certified_range"):
                    with self.subTest(method=method):
                        if method == "certified_range":
                            cable.update(time_method=method, time_source_ref="Stationary fault study")
                            breaker["data"].update(
                                bound_device_id="Q", bound_setting_a=16, bound_voltage=voltage,
                                bound_hz=50, bound_system="AC1", bound_fault_kind="LL",
                                bound_i_min=1, bound_i_max=10000, bound_t_s=.06,
                                bound_ref="Site total clearing test over the interval",
                                bound_conditions="Cold and reset",
                            )
                        rows = evaluate(project)
                        timing = next(r for r in rows if r["key"] == "time" and r["id"] == "wire-end")
                        endpoint = next(r for r in rows if r["key"] == "endpoint_protection" and r["id"] == "wire-end")
                        self.assertEqual((timing["status"], endpoint["time_status"]), (expected, expected))
                        self.assertEqual(endpoint["upper_s"], .06 if expected == "pass" else None)
                        if voltage == 690:
                            self.assertIsNone(timing["actual"])
                            self.assertIn("overstiger vernets dokumenterte maksimum", timing["detail"])
                            self.assertNotIn("Dokumentert øvre total brytetid ved samme feil", endpoint["detail"])

    def test_project_voltage_entry_cannot_extend_a_verified_article_rating(self):
        from fault_trip_evidence import ac_operating_limit

        data = dict(self.select(rating="16", curve="C")[0]["data"])
        catalogue_reference = data["max_operating_ac_ref"]
        data.update(max_operating_ac_v=690, max_operating_ac_ref="Prosjektdata")
        self.assertEqual(ac_operating_limit(data), (440, catalogue_reference))
        for changes in ({"manufacturer": " abb "}, {"model": " s202-c16 "},
                        {"order_code": " 2cds252001r0164 "}, {"model": "Q16 i tavle"}):
            with self.subTest(changes=changes):
                self.assertEqual(ac_operating_limit({**data, **changes}), (440, catalogue_reference))
        data["max_operating_ac_v"] = 380
        self.assertEqual(ac_operating_limit(data), (380, "Prosjektdata"))
        data.update(order_code="Annen artikkel", max_operating_ac_v=690)
        self.assertEqual(ac_operating_limit(data), (690, "Prosjektdata"))

    def test_overload_checks_require_device_operating_voltage_even_with_product_i2(self):
        project = circuit()
        source, breaker = project["nodes"][:2]
        source["data"].update(network_pair="LL", network_neutral="none", earthing="IT", loop_kind="LL")
        breaker["data"] = dict(rating=16, poles=2, operating_system="AC",
                               max_operating_ac_v=440, max_operating_ac_ref="Prøvevernets datablad",
                               i2_a=23.2, i2_ref="Konvensjonell utløseprøve")
        project["edges"][-1]["data"].update(area=6, iz=32, loop_kind="LL")
        for voltage, expected in ((400, "pass"), (440, "pass"), (690, "pending")):
            with self.subTest(voltage=voltage):
                source["data"].update(voltage=voltage, loop_u=voltage)
                checks = {r["key"]: r for r in evaluate(project) if r["id"] == "wire-end"}
                for key in ("protection", "i2"):
                    self.assertEqual(checks[key]["status"], expected)
                    if voltage == 690:
                        self.assertIn("440 V", checks[key]["detail"])
                self.assertEqual(checks["ampacity"]["status"], "pass")

    def test_b4_family_plot_not_extrapolated_below_6_a(self):
        b4 = self.select(rating="4", curve="B")[0]["data"]
        self.assertFalse(curve_evidence(b4, "AC1").bands)
        self.assertEqual(mcb_tests(b4)[-1].current_a, 20)
        self.assertTrue(curve_evidence(self.select(rating="6", curve="B")[0]["data"], "AC1").bands)
