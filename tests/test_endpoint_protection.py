"""Independent phase-fault path checks; all networks here are synthetic."""
from copy import deepcopy
import json
import math
from pathlib import Path
import unittest

from cable_catalog import standard_rows
from cable_table import select_installed_cable
from engineering import evaluate
from equipment_library import supplied_profiles
from upstream import apply_study


PROFILES = {r["id"]:r["data"] for r in supplied_profiles()}


def node(uid, kind, **data):
    return dict(id=uid, name=uid, kind=kind, x=0, y=0, data=data)


def edge(uid, parent, target, kind="wire", **data):
    return dict(id=uid, source=parent, target=target, data=dict(kind=kind, **data))


def grid(system="AC1"):
    return dict(system=system, voltage=230 if system == "AC1" else 400,
                network_pair="LN" if system == "AC1" else "", source_type="network",
                frequency=50, network_neutral="N", network_secondary="Y", earthing="TN-S",
                ac_fault_mode="single_source", ac_fault_ref="Z1, modell G",
                ac_cmin=.95, ac_cmax=1.05, ac_r_max=.10, ac_x_max=.05, ac_r_min=.06, ac_x_min=.02,
                loop_kind="LN", loop_u=230, loop_cmin=.95, loop_cmax=1.05,
                loop_source_ref="Z(L+N), modell LN", loop_r_max=.20, loop_x_max=.10,
                loop_r_min=.10, loop_x_min=.05)


def circuit(system="AC1", length=20):
    return dict(settings={}, nodes=[node("G","source",**grid(system)),
                node("Q","breaker",**deepcopy(PROFILES["ABB-S201-B16"])),
                node("M","load",kw=1,pf=1)],
                edges=[edge("lead","G","Q"),edge("wire-end","Q","M","cable", length=length,
                     loop_kind="LN", loop_r_hot=19.28, loop_r_cold=15.12, loop_x=.214, loop_ref="R/X sløyfe")])

def endpoints(p, id_="wire-end"):
    return {r["fault_type"]:r for r in evaluate(p) if r["id"]==id_ and r["key"]=="endpoint_protection"}


class ACSeriesEndpointTests(unittest.TestCase):
    def _acti9_circuit(self, kind="3P"):
        p = circuit("AC1" if kind == "LN" else "AC3", length={"3P": 20, "LL": 18, "LN": 6}[kind])
        source, device, _ = p["nodes"]
        device["data"] = deepcopy(next(d for d in PROFILES.values() if d.get("order_code") == "A9F84363"))
        p["nodes"].append(node("B", "board", board_temperature_c=30))
        p["edges"][0]["target"] = "B"
        p["edges"].append(edge("bus", "B", "Q"))
        cable = p["edges"][1]["data"]
        cable.update(ac_r_hot=9.64, ac_r_cold=7.56, x_ohm_km=.107, ac_cable_ref="R/X per fase",
                     endpoint_time_limit=.1, endpoint_time_ref="Krav til total brytetid")
        if kind == "LL":
            source["data"].update(loop_kind="LL", loop_u=400)
            cable.update(loop_kind="LL", phase="L1-L2")
        return p

    def test_magnetic_clearing_uses_maximum_at_installed_breaker_for_same_fault(self):
        for kind in ("3P", "LL", "LN"):
            with self.subTest(kind=kind):
                p = self._acti9_circuit(kind)
                valid = endpoints(p)[kind]
                self.assertEqual((valid["pickup_status"], valid["time_status"], valid["upper_s"]),
                                 ("pass", "pass", .010))
                # Lower the source impedance for the upper bound only. The
                # minimum at the cable end stays inside the magnetic band.
                prefix = "ac" if kind == "3P" else "loop"
                p["nodes"][0]["data"].update({prefix + "_r_min": .01, prefix + "_x_min": .005})
                blocked = endpoints(p)[kind]
                self.assertEqual(blocked["ik_min_a"], valid["ik_min_a"])
                self.assertGreater(blocked["evidence_context"]["prospective_max_a"], 10000)
                self.assertEqual((blocked["pickup_status"], blocked["time_status"], blocked["upper_s"]),
                                 ("pending", "pending", None))
                self.assertIn("bryteevne", blocked["detail"])

    def test_magnetic_clearing_requires_terminal_max_and_permitted_board_temperature(self):
        p = self._acti9_circuit()
        board = p["nodes"][-1]["data"]
        board["board_temperature_c"] = 80
        hot = endpoints(p)["3P"]
        self.assertEqual((hot["pickup_status"], hot["status"], hot["upper_s"]), ("pending", "pending", None))
        self.assertIn("80 °C", hot["detail"])
        board["board_temperature_c"] = 70
        self.assertEqual(endpoints(p)["3P"]["upper_s"], .010)
        del p["nodes"][0]["data"]["ac_r_min"]
        missing = endpoints(p)["3P"]
        self.assertIsNotNone(missing["ik_min_a"])
        self.assertEqual(missing["time_status"], "pending")
        self.assertNotEqual(missing["time_kind"], "total_clearing")

    def test_electronic_clearing_requires_terminal_max_even_when_pickup_is_known(self):
        from protection_characteristics import setting_defaults

        p = self._acti9_circuit()
        source, device = p["nodes"][:2]
        p["edges"][1]["data"]["length"] = 1
        source["data"].update(ac_r_max=.04, ac_x_max=.01, ac_r_min=.011, ac_x_min=.005)
        data = deepcopy(next(d for d in PROFILES.values() if d.get("order_code") == "C63N32D630"))
        data.update(setting_defaults(data))
        data.update(ir_a=630, isd_a=3150)
        device["data"] = data
        valid = endpoints(p)["3P"]
        self.assertEqual((valid["stage"], valid["status"], valid["upper_s"]), ("S", "pass", .08))
        source["data"].update(ac_r_min=.002, ac_x_min=.001)
        self.assertEqual(endpoints(p)["3P"]["status"], "pending")
        for skip in (True, False):
            with self.subTest(skip=skip):
                data["skip_ac_fault"] = skip
                if not skip:
                    del source["data"]["ac_r_min"]
                row = endpoints(p)["3P"]
                self.assertIsNone(row["evidence_context"]["prospective_max_a"])
                self.assertEqual((row["pickup_status"], row["pickup_a"]), ("pass", valid["pickup_a"]))
                self.assertEqual((row["status"], row["time_status"], row["upper_s"]), ("pending", "pending", None))
                self.assertNotEqual(row["time_kind"], "total_clearing")
                self.assertIn("Ik,maks ved vernet", row["detail"])

    def test_hot_far_end_controls_response_as_length_changes(self):
        p=circuit()
        initial=deepcopy(p)
        short=endpoints(p)["LN"]
        self.assertEqual(p,initial)
        for row_id in ("device_id", "source_node_id", "end_node_id", "protection_reference", "source_reference"):
            self.assertTrue(short[row_id])
        self.assertEqual(short["required_fault_types"], ["LN"])
        self.assertEqual(short["device_id"], "Q")
        hand=.95*230/math.hypot(.2+19.28*.02,.1+.214*.02)
        self.assertAlmostEqual(short["ik_min_a"], hand)
        self.assertEqual((short["pickup_a"],short["pickup_status"],short["time_kind"],short["upper_s"]),
                         (80, "pass", "trip", .1))
        # Utløsning alone does not attest total interruption time.
        p["edges"][-1]["data"].update(endpoint_time_limit=.4,endpoint_time_ref="Kurs 4, total brytetid")
        self.assertEqual(endpoints(p)["LN"]["time_status"], "pending")
        p["edges"][-1]["data"]["length"]=500
        long=endpoints(p)["LN"]
        self.assertAlmostEqual(long["ik_min_a"], .95*230/math.hypot(.2+19.28*.5,.1+.214*.5))
        self.assertLess(long["ik_min_a"],long["pickup_a"])
        self.assertEqual((long["time_status"],long["pickup_status"]),("pending","pending"))
        self.assertIsNone(long["upper_s"])

    def test_1pole_two_core_on_3p_does_not_inherit_a_three_phase_fault(self):
        p=circuit("AC3",500)
        e=p["edges"][-1]["data"]
        e.update(ac_r_hot=9.64, ac_r_cold=7.56, ac_cable_ref="Målt faseimpedans",
                 x_ohm_km=.107,cable_basis=dict(cores=2,equal_working_cores=2,
                 r90=9.64,area=2.5,reference="Øving, kabel"),area=2.5)
        # Existing manually bound time and fully stored loop model cannot undo a
        # physically unresolved L-N versus L-L selection.
        e.update(time=.03,time_ref="Tidsstudie",time_fault_kind="external",
                 time_device_id="Q",time_case="Normal",time_limit=.1,time_rule_ref="Krav")
        es=endpoints(p)
        self.assertEqual(set(es),{"LN"})
        self.assertFalse(es["LN"]["connection_confirmed"])
        self.assertIsNone(es["LN"]["ik_min_a"])
        self.assertAlmostEqual(es["LN"]["cable_reference_a"],.95*(400/math.sqrt(3))/9.64)
        self.assertEqual(es["LN"]["relation"], "below")
        self.assertEqual(es["LN"]["pickup_a"],80)
        self.assertFalse(any(r["status"]=="pass" for r in evaluate(p) if r["id"]=="wire-end" and r["key"]=="time"))
        self.assertFalse(any(r.get("prospective_ka") or r.get("fault_bounds_a") for r in evaluate(p)
                             if r["id"] in ("Q","wire-end") and r["key"]=="ac_fault"))
        e["phase"]="L2-N"
        checked=endpoints(p)["LN"]
        self.assertTrue(checked["connection_confirmed"])
        self.assertAlmostEqual(checked["ik_min_a"],.95*230/math.hypot(.20+.5*19.28,.10+.5*.214))
        self.assertNotIn("cable_reference_a",checked)
        p["nodes"][0]["data"]["loop_u"]=400
        self.assertIsNone(endpoints(p)["LN"]["ik_min_a"])

    def test_two_pole_pair_choices_cannot_restore_three_phases_downstream(self):
        p=circuit("AC3")
        p["nodes"][1]["data"]["poles"]=2
        p["edges"][-1]["target"]="J"
        p["nodes"].append(node("J","board"))
        p["edges"].append(edge("tail","J","M","cable",length=4))
        for uid in ("wire-end","tail"):
            candidates=endpoints(p,uid)
            self.assertEqual(set(candidates),{"LN","LL"})
            self.assertTrue(all(r["phase_assignment"]=="2P?" and r["ik_min_a"] is None
                                and not r["connection_confirmed"] for r in candidates.values()))
        p["edges"][1]["data"]["phase"]="L2-N"
        self.assertEqual(set(endpoints(p,"tail")),{"LN"})
        self.assertTrue(endpoints(p)["LN"]["connection_confirmed"])
        p["edges"][-1]["data"]["phase"]="ABC"
        self.assertEqual(set(endpoints(p,"tail")),{"ukjent"})
        p["edges"][-1]["data"].pop("phase")
        p["edges"][1]["data"]["phase"]="LL"
        self.assertEqual(set(endpoints(p,"tail")),{"LL"})
        p["nodes"][0]["data"]["network_neutral"]="none"
        p["edges"][1]["data"].pop("phase")
        self.assertEqual(set(endpoints(p,"tail")),{"LL"})
        self.assertFalse(endpoints(p,"tail")["LL"]["connection_confirmed"])

    def test_protective_core_does_not_supply_a_third_phase(self):
        p = circuit("AC3")
        source, breaker, load = p["nodes"]
        source["data"].update(voltage=230, earthing="IT", network_secondary="D",
                              network_neutral="none", loop_kind="LL", loop_u=230)
        breaker["data"].update(poles=3)
        products = {r["name"]: r for r in standard_rows()}
        cable = p["edges"][-1]
        for product in ("BFOU 2x2.5/6 0,6/1 kV", "BFOU 3G2.5 0,6/1 kV"):
            with self.subTest(product=product):
                raw = products[product]
                cable["data"] = select_installed_cable(dict(kind="cable", length=20), raw,
                                                       source["data"])
                cable["data"].update(ac_r_hot=raw["r90"], ac_r_cold=raw["r20"],
                                     ac_cable_ref="Per conductor", loop_kind="LL", loop_ref="Pair",
                                     loop_r_hot=2 * raw["r90"], loop_r_cold=2 * raw["r20"],
                                     loop_x=2 * raw["x50"])
                rows = endpoints(p)
                self.assertEqual(set(rows), {"LL"})
                self.assertFalse(rows["LL"]["connection_confirmed"])
                self.assertIsNone(rows["LL"]["ik_min_a"])
                for declared in (cable["data"], load["data"]):
                    with self.subTest(phase_scope="edge" if declared is cable["data"] else "node"):
                        declared["phase"] = "ABC"
                        cases = endpoints(p)
                        del declared["phase"]
                        self.assertEqual(set(cases), {"ukjent"})
                        self.assertEqual(cases["ukjent"]["phase_assignment"], "konflikt")
                        self.assertIsNone(cases["ukjent"]["ik_min_a"])
                load["data"]["phase"] = "L1-L2"
                resolved = endpoints(p)["LL"]
                self.assertTrue(resolved["connection_confirmed"])
                self.assertAlmostEqual(resolved["ik_min_a"],
                                       .95 * 230 / math.hypot(.2 + .02 * 2 * raw["r90"],
                                                               .1 + .02 * 2 * raw["x50"]))
                load_current = next(r for r in evaluate(p) if r["id"] == "M" and r["key"] == "load")
                self.assertAlmostEqual(load_current["actual"], 1000 / 230)
                del load["data"]["phase"]

    def test_saved_ll_and_ln_sources_and_separate_conductors(self):
        p=circuit("AC3"); source=p["nodes"][0]
        p["nodes"][1]["data"]=deepcopy(PROFILES["Siemens-5SL6316-7"])
        for kind,voltage,resistance in (("LL",400,.14),("LN",230,.22)):
            def case(r,c):
                return dict(mode="rx", r=r, x=.03,c=c)
            source["data"]=apply_study(source["data"],"AC3",400,kind,
                 dict(reference="Beregningsgrunnlag "+kind,voltage=voltage,
                      min=case(resistance,.88 if kind=="LN" else .91),max=case(resistance/2,1.05)))
        cable=p["edges"][-1]["data"]
        cable.update(ac_r_hot=9.64,ac_r_cold=7.56,x_ohm_km=.107,ac_cable_ref="R/X per fase")
        rows=endpoints(p)
        self.assertEqual(set(rows),{"3P","LL","LN"})
        self.assertAlmostEqual(rows["LL"]["minimum_voltage_factor"],.91)
        self.assertAlmostEqual(rows["LN"]["minimum_voltage_factor"],.88)
        self.assertAlmostEqual(rows["LL"]["ik_min_a"],.91*400/math.hypot(.14+.02*19.28,.03+.02*.214))
        self.assertAlmostEqual(rows["LN"]["ik_min_a"],.88*230/math.hypot(.22+.02*19.28,.03+.02*.214))
        self.assertGreater(rows["3P"]["ik_min_a"],0)
        del cable["loop_ref"]
        self.assertIsNone(endpoints(p)["LN"]["ik_min_a"])
        self.assertGreater(endpoints(p)["LL"]["ik_min_a"],0)
        cable["loop_kind"]="LL"
        cable.update(loop_ref="Ny LL-sløyfe",neutral_same=True,neutral_ref="Dokumentert lik impedans i N")
        self.assertGreater(endpoints(p)["LN"]["ik_min_a"],0)
        cable["network_neutral"]="none"
        self.assertEqual(set(endpoints(p)),{"3P","LL"})

    def test_critical_clearing_times_criteria_and_device_location(self):
        # The versioned public synthetic teaching model, independent of uploads.
        p=json.loads((Path(__file__).resolve().parents[1]/"examples"/"Selektivitet.voltverk").read_text(encoding="utf-8"))
        physical=[("W1","Q1",9479.299697,.32),("W2","Q2",8352.083152,.20),("W3","Q3",6926.706488,.08)]
        p["settings"]["defaults"]=dict(endpoint_time_limit=.4,endpoint_time_ref="Øving §4, kortslutning")
        for cable,device,amps,seconds in physical:
            result=endpoints(p,cable)
            three=result["3P"]
            self.assertEqual(three["status"],"pass")
            self.assertAlmostEqual(three["ik_min_a"],amps,5)
            self.assertEqual(three["device_id"],device)
            self.assertEqual(three["upper_s"],seconds)
            self.assertIn("Øving §4",three["criterion_reference"])
            self.assertIsNone(result["LN"]["ik_min_a"])
            self.assertIsNone(result["LL"]["ik_min_a"])
            self.assertNotIn("cable_reference_a",result["LL"])
        w3=next(e["data"] for e in p["edges"] if e["id"]=="W3")
        w1=next(e["data"] for e in p["edges"] if e["id"]=="W1")
        w1["endpoint_time_limit"]=.30
        unguaranteed=endpoints(p,"W1")["3P"]
        self.assertEqual(unguaranteed["time_status"], "pending")
        self.assertIn("Øvre dokumenterte brytetid 0,32 s overstiger kravet 0,3 s", unguaranteed["detail"])
        w3.update(endpoint_time_override=.001,endpoint_time_reason="Kortere holdetid")
        strict=endpoints(p,"W3")["3P"]
        self.assertIsNone(strict["lower_s"])
        self.assertEqual(strict["time_status"],"pending")
        self.assertIn("Utkobling innen kravet er ikke garantert", strict["detail"])
        w3["endpoint_time_reason"]=""
        self.assertIsNone(endpoints(p,"W3")["3P"]["required_s"])
        p["settings"].pop("defaults")
        w3.pop("endpoint_time_override")
        w3.update(time_fault_kind="LPE",time_limit=.1,time_rule_ref="Jordfeil")
        self.assertIsNone(endpoints(p,"W3")["3P"]["required_s"])
        p["nodes"][0]["data"]["source_type"]="generator"
        gen=endpoints(p,"W3")["3P"]
        self.assertIsNotNone(gen["ik_min_a"])
        self.assertIsNone(gen["upper_s"])
        self.assertEqual(gen["pickup_status"],"pending")

    def test_ambiguous_and_open_cable_ends_remain_visible(self):
        p=circuit()
        p["nodes"].append(node("backup","source",**grid()))
        p["edges"].append(edge("backup-wire","backup","Q"))
        r=endpoints(p)["ukjent"]
        self.assertEqual(r["status"],"pending");self.assertIsNone(r["ik_min_a"])
        p=circuit()
        p["nodes"][1]["data"]["state"]="open"
        self.assertEqual(endpoints(p)["ukjent"]["status"],"skipped")
        p=circuit()
        p["settings"]["disabled_checks"]=["loop_fault"]
        self.assertIsNone(endpoints(p)["LN"]["ik_min_a"])

    def test_external_total_time_requires_same_fault_and_device(self):
        p=circuit(); e=p["edges"][-1]["data"]
        amps=endpoints(p)["LN"]["ik_min_a"]
        e.update(time=.06,time_ref="Feltmåling 7",time_fault_kind="LN",time_device_id="Q",
                 time_fault_a=amps,time_case="Normal",time_limit=.08,time_rule_ref="Prosjektkrav LN")
        r=endpoints(p)["LN"]
        self.assertEqual((r["status"],r["time_kind"],r["upper_s"]),("pass","total_clearing",.06))
        self.assertEqual(r["protection_reference"],"Feltmåling 7")
        for key,value in (("time_fault_a",amps*1.1),("time_device_id","other"),("time_fault_kind","LPE")):
            old=e[key];e[key]=value
            self.assertEqual(endpoints(p)["LN"]["time_status"],"pending")
            e[key]=old

    def test_external_time_cannot_exceed_documented_ac_breaking_current(self):
        p = circuit("AC3", length=.05)
        source, device, load = p["nodes"]
        profile = next(data for data in PROFILES.values() if data.get("order_code") == "2CDS252001R0164")
        device["data"] = deepcopy(profile)
        load["data"]["phase"] = "L1-L2"
        source["data"].update(loop_kind="LL", loop_u=400, loop_r_min=.04, loop_x_min=0, loop_x_max=0)
        tail = p["edges"][-1]["data"]
        tail.update(loop_kind="LL", loop_x=0, time=.12, time_ref="External clearing study",
                    time_case="Normal", time_device_id="Q", time_limit=.20, time_rule_ref="LL criterion")
        for amps, status in ((5999, "pass"), (6000, "pass"), (6001, "pending"), (6500, "pending")):
            source["data"]["loop_r_max"] = .95 * 400 / amps - .00005 * tail["loop_r_hot"]
            for fault_type in ("LL", "external"):
                with self.subTest(amps=amps, fault_type=fault_type):
                    tail.update(time_fault_kind=fault_type, time_fault_a=amps)
                    rows = [r for r in evaluate(p) if r["id"] == "wire-end"]
                    timing = next(r for r in rows if r["key"] == "time")
                    endpoint = next(r for r in rows if r["key"] == "endpoint_protection")
                    self.assertAlmostEqual(endpoint["ik_min_a"], amps)
                    self.assertEqual(timing["status"], status)
                    if fault_type == "LL":
                        self.assertEqual(endpoint["time_status"], status)
                    if status == "pending":
                        self.assertIsNone(timing["actual"])
                        self.assertIsNone(endpoint["upper_s"])
                        self.assertIn("overstiger vernets dokumenterte bryteevne", timing["detail"])


if __name__ == "__main__":
    unittest.main()
