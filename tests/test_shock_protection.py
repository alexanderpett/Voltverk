import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from circuit_editor import CircuitDraft
from circuit_fields import SHOCK_TAB, groups_for
from engineering import evaluate
from project import new_project
from report import write_report
from shock_protection import ads_binding


def node(uid, kind, **data):
    return dict(id=uid, kind=kind, name=uid, x=10, y=10, data=data)


def edge(uid, source, target, kind="cable", **data):
    return dict(id=uid, name=uid, source=source, target=target, data=dict(kind=kind, **data))


def ads():
    return dict(shock_method="ads", shock_ads_mode="overcurrent", shock_ads_device_id="Q",
                shock_ads_source_id="G", shock_ads_case="Normal", shock_ads_time_s=.18,
                shock_ads_limit_s=.4, shock_ads_ref="Jordfeilstudie J-03", shock_ads_rule_ref="Krav J-01")


def metal(**overrides):
    return dict(shock_metal="present", shock_bonding="via_pe", shock_bonding_ref="Måling U-08", **overrides)


def pe():
    return dict(shock_pe="yes", shock_pe_ref="Måling PE-01")


def installation(earthing="TN-S"):
    p = new_project()
    p.update(nodes=[node("G", "source", system="AC1", voltage=230, frequency=50, earthing=earthing),
                    node("Q", "breaker", rating=16), node("L", "load", **metal())],
             edges=[edge("I", "G", "Q", "wire"), edge("C", "Q", "L", length=12, area=2.5, **ads(), **pe())])
    return p


def results(p):
    return {r["id"]: r for r in evaluate(p) if r["key"] == "shock_protection"}


def rebind(p, uid="C"):
    e = next(e for e in p["edges"] if e["id"] == uid)
    e["data"]["shock_ads_binding"] = ads_binding(p, "edge", uid)


class ShockProtectionTests(unittest.TestCase):
    def test_ads_requires_documented_pe_bonding_and_active_trip_evidence(self):
        p = installation()
        d = p["edges"][1]["data"]
        before = results(p)["C"]
        self.assertEqual((before["status"], before["circuit_pe_status"], before["bonding_status"]),
                         ("pending", "pass", "pass"))
        rebind(p)
        after = results(p)["C"]
        self.assertEqual(after["status"], "pass")
        self.assertIn("avsnitt 411", after["criterion_reference"])
        d.pop("shock_pe_ref")
        self.assertEqual(results(p)["C"]["circuit_pe_status"], "pending")
        d.update(shock_pe="no")
        self.assertEqual(results(p)["C"]["circuit_pe_status"], "fail")
        d.update(pe())
        load = p["nodes"][2]["data"]
        load.pop("shock_bonding")
        self.assertEqual(results(p)["C"]["bonding_status"], "pending")
        load["shock_bonding"] = "none"
        self.assertEqual(results(p)["C"]["bonding_status"], "fail")
        load.update(metal())
        d["shock_ads_time_s"] = .5
        rebind(p)
        self.assertEqual(results(p)["C"]["method_evidence_status"], "fail")
        d.update(shock_ads_time_s=.18, shock_ads_device_id="G")
        rebind(p)
        self.assertEqual(results(p)["C"]["method_evidence_status"], "pending")

    def test_upstream_and_downstream_exposed_parts_are_checked(self):
        p = installation()
        p["nodes"].extend((node("B", "board", **metal()), node("X", "junction_box", **metal())))
        c = p["edges"][1]
        c.update(source="B", target="X")
        p["edges"].extend((edge("UB", "Q", "B", **pe()), edge("XL", "X", "L", **pe())))
        rebind(p)
        row = results(p)["C"]
        self.assertEqual(row["status"], "pass")
        self.assertIn("B: Beskyttelse via kursens PE", row["detail"])
        self.assertIn("X: Beskyttelse via kursens PE", row["detail"])
        p["nodes"][3]["data"]["shock_bonding"] = "none"
        self.assertEqual(results(p)["C"]["status"], "fail")
        p["nodes"][3]["data"].update(metal())
        p["nodes"][-1]["data"].update(shock_bonding="separate", shock_bonding_ref="Egen utjevningsleder U-03")
        self.assertEqual(results(p)["C"]["status"], "pass")
        p["edges"][-1]["data"]["shock_pe"] = "no"
        self.assertEqual(results(p)["C"]["status"], "fail")

    def test_attached_class_ii_equipment_does_not_classify_socket(self):
        p = installation()
        socket = node("S", "socket")
        p["nodes"].append(socket)
        p["edges"][1]["target"] = "S"
        p["edges"].append(edge("S-L", "S", "L", "wire"))
        p["nodes"][2]["data"] = dict(shock_method="insulation", shock_insulation="yes",
                                     shock_insulation_ref="Produkt klasse II", shock_metal="isolated",
                                     shock_bonding="none", shock_bonding_ref="Utførelse I-05")
        rebind(p)
        rows = results(p)
        self.assertEqual(rows["L"]["status"], "pass")
        self.assertEqual(rows["S"]["status"], "pending")
        self.assertEqual(rows["S"]["protection_method"], "ads")
        socket["data"].update(shock_method="insulation", shock_insulation="yes",
                              shock_insulation_ref="Oppgitt klasse II", shock_metal="absent")
        self.assertEqual(results(p)["S"]["status"], "pending")

    def test_alternative_methods_have_separate_evidence(self):
        p = installation(earthing="")
        last = p["nodes"][2]
        last["data"] = dict(shock_metal="absent")
        d = p["edges"][1]["data"]
        d.update(shock_method="insulation", shock_insulation="yes", shock_insulation_ref="Kontroll I-02")
        self.assertEqual(results(p)["C"]["status"], "pass")
        d["shock_method"] = "separation"
        self.assertEqual(results(p)["C"]["status"], "pending")
        d.update(shock_separation="yes", shock_separation_ref="Skilletrafo K-02", shock_separation_earth="isolated")
        self.assertEqual(results(p)["C"]["status"], "pass")
        d["shock_separation_earth"] = "earthed"
        self.assertEqual(results(p)["C"]["status"], "fail")
        d["shock_separation_earth"] = "isolated"
        p["nodes"].append(node("L2", "load", shock_metal="absent"))
        p["edges"].append(edge("C2", "Q", "L2"))
        self.assertEqual(results(p)["C"]["status"], "pending")

    def test_selv_pelv_voltage_limits_and_earthing(self):
        p = installation(earthing="")
        source, _, load = p["nodes"]
        load["data"] = {"shock_metal": "absent"}
        source["data"]["voltage"] = 50
        d = p["edges"][1]["data"]
        d.update(shock_method="selv", shock_selv="yes", shock_selv_ref="SELV-kilde og tennkrets",
                 shock_selv_earth="isolated")
        self.assertEqual(results(p)["C"]["status"], "pass")
        source["data"]["voltage"] = 51
        self.assertEqual(results(p)["C"]["status"], "fail")
        source["data"].update(system="DC", voltage=120)
        self.assertEqual(results(p)["C"]["status"], "pending")
        d["shock_selv_dc"] = "yes"
        self.assertEqual(results(p)["C"]["status"], "pass")
        source["data"]["earthing"] = "DC poljordet"
        self.assertEqual(results(p)["C"]["status"], "fail")
        d.update(shock_method="pelv", shock_pelv="yes", shock_pelv_ref="Dokument PELV-01",
                 shock_pelv_earth="earthed", shock_pelv_dc="yes")
        self.assertEqual(results(p)["C"]["status"], "pass")

    def test_protection_is_independent_of_load_and_open_case_cannot_pass(self):
        p = installation()
        rebind(p)
        p["nodes"][2]["data"]["kw"] = 30
        self.assertEqual(results(p)["C"]["status"], "pass")
        p["edges"][1]["data"]["length"] = 40
        self.assertEqual(results(p)["C"]["status"], "pending")
        rebind(p)
        p["nodes"][1]["data"]["rating"] = 20
        self.assertEqual(results(p)["C"]["status"], "pending")
        rebind(p)
        p["settings"].update(scenario="Åpen", scenarios={"Åpen": {"Q": "open"}})
        self.assertEqual(results(p)["C"]["status"], "skipped")

    def test_rcd_requires_qualified_evidence_and_tt_touch_voltage(self):
        p = installation("TT")
        q = p["nodes"][1]["data"]
        d = p["edges"][1]["data"]
        d["shock_ads_mode"] = "rcd"
        q.update(residual_ma=30, rcd_type="A")
        self.assertEqual(results(p)["C"]["status"], "pending")
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "pending")
        d.update(shock_ads_tt_ra_ohm=1200, shock_ads_tt_ul_v=50)
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "pass")
        d["shock_ads_tt_ra_ohm"] = 2000
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "fail")
        p["nodes"][0]["data"]["earthing"] = "TN C"
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "fail")
        p["nodes"][0]["data"]["earthing"] = "TN-S"
        q["rcd_ma"] = 300
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "pending")
        q.pop("rcd_ma")
        q["rcd_type"] = "none"
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "fail")

    def test_ads_cannot_reuse_a_device_with_unsuitable_voltage_or_current_type(self):
        p = installation()
        source, breaker, _ = p["nodes"]
        source["data"].update(voltage=690, system="AC3", network_secondary="Y", network_neutral="N")
        breaker["data"].update(poles=2, phase="LL", max_operating_ac_v=440,
                               max_operating_ac_ref="Produktets driftsspenningsgrense")
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "fail")
        breaker["data"].update(max_operating_ac_v=690, operating_system="DC", equipment_ref="DC-produkt")
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "fail")

    def test_report_and_course_data_surface_the_scope_and_citations(self):
        p = installation()
        before = deepcopy(p)
        draft = CircuitDraft(p)
        draft.apply_fields(("edge", "C"), {"length": 20}, "C", confirm_shock=True)
        self.assertEqual(p, before)
        edited = draft.result()
        self.assertEqual(results(edited)["C"]["status"], "pass")
        for obj, scope in [(node("B", "board"), "node"), (p["nodes"][-1], "node"), (p["edges"][-1], "edge")]:
            groups = dict(groups_for(p, scope, obj))[SHOCK_TAB]
            keys = {f.key for _, fields, _ in groups for f in fields}
            self.assertTrue({"shock_method", "shock_metal", "shock_bonding", "shock_bonding_ref"} <= keys)
        with TemporaryDirectory() as directory:
            output = Path(directory) / "shock.html"
            write_report(output, edited, evaluate(edited))
            report = output.read_text(encoding="utf-8").partition("<details><summary>Prosjektdata")[0]
        for expected in ("Beskyttelse mot elektrisk sjokk", "avsnitt 411", "Jordfeilstudie J-03", "Måling PE-01"):
            self.assertIn(expected, report)
