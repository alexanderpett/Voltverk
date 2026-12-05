"""Normal and bypass operation for two electrically independent UPS inputs."""
from copy import deepcopy
from math import sqrt
import unittest

from editor_actions import graph_fragment, paste_fragment
from engineering import active_edges, evaluate, resolve_settings
from field_guidance import advice_for
from project import new_project, validate_project


def twin_feed():
    p = new_project("Syntetisk UPS")
    def node(uid, kind, **data):
        p["nodes"].append(dict(id=uid, name=uid, kind=kind, data=data, x=0, y=0))
    for uid in ("Normal", "Bypass"):
        node(uid, "source", system="AC3", voltage=400, frequency=50)
        node("Q"+uid, "breaker", rating=63)
    node("UPS", "ups", ups_rectifier_feed_id="QNormal", ups_bypass_feed_id="QBypass",
         efficiency=.8, input_pf=.95, input_ref="Normal drift",
         output_system="AC3", output_voltage=400, output_frequency=50, output_ref="Nominell utgang",
         ac_fault_mode="single_source", ac_cmax=1.1, ac_cmin=.9, ac_r_min=.002, ac_x_min=.003, ac_r_max=.003,
         ac_x_max=.004, ac_fault_ref="Bare syntetisk vekselretterekvivalent",
         ups_bypass_ref="Bypass ved angitt last", ups_bypass_efficiency=.99, ups_bypass_pf=.9,
         ups_charger_kw=.5, ups_charger_pf=.8, ups_charger_ref="Lader mens bypass er aktiv")
    node("Last", "load", kw=10, pf=.9)
    for a,b in [("Normal","QNormal"), ("Bypass","QBypass"), ("QNormal","UPS"), ("QBypass","UPS"), ("UPS","Last")]:
        data = dict(kind="wire")
        if a == "UPS":
            data = dict(kind="cable", length=20, area=16, rho=.019, ac_r_cold=1,
                        ac_r_hot=1.3, x_ohm_km=.1, ac_cable_ref="Syntetisk kabel")
        p["edges"].append(dict(id=a+b, name=a+b, source=a, target=b, data=data))
    p["settings"].update(scenario="Normal", scenarios={"Normal":{"UPS":"ups_normal"}, "Bypass":{"UPS":"ups_bypass"}})
    return p


class UPSOperation(unittest.TestCase):
    def setUp(self):
        self.project = twin_feed()
    def item(self, rows, uid, key):
        return next(r for r in rows if r["id"] == uid and r["key"] == key)
    def test_each_feeder_has_its_own_loading_and_nominal_source(self):
        p = self.project
        validate_project(p)
        for case, p_normal, p_bypass, pf_normal, pf_bypass in [
            ("Normal",12.5,0,.95,1), ("Bypass",.5,10/.99,.8,.9)
        ]:
            with self.subTest(case=case):
                p["settings"]["scenario"]=case
                snapshot = deepcopy(p)
                rows = evaluate(p)
                self.assertEqual(p, snapshot)
                for name, power, pf in (("QNormal", p_normal, pf_normal), ("QBypass",p_bypass,pf_bypass)):
                    self.assertAlmostEqual(self.item(rows, name,"rating")["actual"],power*1000/400/sqrt(3)/pf)
                self.assertEqual(resolve_settings(p,"node","UPS")["voltage"],400)
                self.assertEqual([e["source"] for e in active_edges(p) if e["target"]=="UPS"],["Q"+case])
                ids = {obj["id"] for obj in p["nodes"]+p["edges"]}
                self.assertTrue(all(r["id"] in ids for r in rows))
                faults = [r for r in rows if r["id"]=="UPSLast" and r["key"]=="ac_fault"]
                self.assertTrue(faults)
                self.assertEqual(any(r["status"]=="calculated" for r in faults),case=="Normal")
    def test_missing_bypass_data_and_unknown_charge_do_not_certify_currents(self):
        p = self.project
        p["settings"]["scenario"]="Bypass"
        ups = p["nodes"][-2]["data"]
        ups.pop("ups_charger_ref")
        ups.pop("ups_bypass_efficiency")
        rows = evaluate(p)
        self.assertEqual(self.item(rows,"QNormal","rating")["status"],"pending")
        self.assertEqual(self.item(rows,"QBypass","rating")["status"],"pending")
        self.assertEqual(self.item(rows,"UPS","conversion")["status"],"pending")
        self.assertEqual(self.item(rows,"Last","load")["status"],"calculated")
        ups["ups_bypass_voltage"]=690
        rows = evaluate(p)
        self.assertEqual(self.item(rows,"UPS","ups_path")["status"],"pending")
        self.assertFalse(any(r["id"]=="Last" and r["status"]=="calculated" for r in rows))
    def test_active_bypass_alone_does_not_imply_transfer(self):
        p=self.project
        p["settings"].update(scenario="Unselected",scenarios={"Unselected":{"QNormal":"open"}})
        rows=evaluate(p)
        self.assertEqual(self.item(rows,"UPS","ups_path")["status"],"pending")
        self.assertFalse(any(r["id"]=="UPSLast" and r["key"]=="ac_fault" and r["status"]=="calculated" for r in rows))
    def test_invalid_input_mapping_and_paste_roundtrip(self):
        p=self.project
        clip=graph_fragment(p,[("node",n["id"]) for n in p["nodes"]])
        copy=new_project()
        paste_fragment(copy,clip)
        validate_project(copy)
        self.assertIn("ups_normal",copy["settings"]["scenarios"]["Normal"].values())
        p["nodes"][-2]["data"]["ups_bypass_feed_id"]="stale"
        rows=evaluate(p)
        self.assertEqual(self.item(rows,"UPS","ups_path")["status"],"pending")
        self.assertFalse(any(r["id"]=="Last" and r["key"]=="load" and r["status"]=="calculated" for r in rows))
        p["settings"]["scenarios"]["Normal"]["Normal"]="ups_normal"
        with self.assertRaises(ValueError):
            validate_project(p)
    def test_transformer_frequency_and_reference_suggestions(self):
        p=self.project
        p["nodes"][-2].update(kind="transformer")
        p["nodes"][-2]["data"]={"output_system":"AC3","output_voltage":230,"output_ref":"Forsøk"}
        p["edges"]=p["edges"][:1]+[p["edges"][2],p["edges"][-1]]
        self.assertEqual(resolve_settings(p,"node","Last")["frequency"],50)
        advice=advice_for("output_frequency", kind="transformer",effective={"frequency":50})
        self.assertIn("50 Hz",advice.prompt)
        p["nodes"][0]["data"]["earthing"] = "IT"
        self.assertNotIn("earthing",resolve_settings(p,"node","Last"))
        p["nodes"][-2]["data"]["output_earthing"] = "TN-S"
        self.assertEqual(resolve_settings(p,"node","Last")["earthing"],"TN-S")
        p["nodes"][-2]["data"]["output_frequency"]=60
        self.assertEqual(self.item(evaluate(p), "UPS","transformer_system")["status"],"pending")
        self.assertIn("Dok A",advice_for("output_ref",kind="transformer",data={"input_ref":"Dok A"}).suggestions)

    def test_cable_dc_fault_proposal_requires_traceable_r90_and_selected_dc(self):
        cable={"cable_product":{"r90":5.99,"area":4,"reference":"Tabell ved 90 °C"}}
        self.assertIn("0,02396",advice_for("dc_rho_max",data=cable,effective={"system":"DC"}).suggestions)
        self.assertFalse(advice_for("dc_rho_max",data=cable,effective={"system":"AC3"}).suggestions)
        cable["cable_product"].pop("reference")
        self.assertFalse(advice_for("dc_rho_max",data=cable,effective={"system":"DC"}).suggestions)
