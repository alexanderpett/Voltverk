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
from test_ups_operation import twin_feed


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
    def test_tn_pe_continuity_extends_upstream_of_selected_breaker(self):
        p = installation()
        p["edges"][0]["data"].update(kind="cable", **pe())
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "pass")
        p["edges"][0]["data"]["shock_pe"] = "no"
        for uid in ("C", "L"):
            with self.subTest(uid=uid):
                row = results(p)[uid]
                self.assertEqual((row["status"], row["circuit_pe_status"]), ("fail", "fail"))
                self.assertIn("I: PE-kontinuitet", row["detail"])

    def test_it_needs_distinct_first_and_second_fault_evidence(self):
        p = installation("IT")
        p["nodes"][0]["data"]["network_ground"] = "isolated"
        d = p["edges"][1]["data"]
        rebind(p)
        self.assertEqual(results(p)["C"]["method_evidence_status"], "pending")
        d.update(shock_ads_it_first="yes", shock_ads_it_first_ref="Berøringsspenning og overvåking J-IT-1")
        rebind(p)
        self.assertEqual(results(p)["C"]["method_evidence_status"], "pending")
        d["shock_ads_it_second_bonding"] = "separate"
        rebind(p)
        row = results(p)["C"]
        self.assertEqual(row["status"], "pass")
        self.assertIn("første jordfeil", row["detail"])
        self.assertIn("andre jordfeil", row["detail"])
        self.assertIn("separate jordelektroder", row["detail"])
        d["shock_ads_it_first"] = "no"
        rebind(p)
        self.assertEqual(results(p)["C"]["method_evidence_status"], "fail")

    def test_it_study_tracks_other_energized_circuits_on_same_secondary(self):
        p = installation("IT")
        d = p["edges"][1]["data"]
        d.update(shock_ads_it_first="yes", shock_ads_it_first_ref="Berøringsspenning J-IT-1",
                 shock_ads_it_second_bonding="common")
        p["nodes"].extend((node("S", "switch"), node("L2", "load", **metal())))
        p["edges"].extend((edge("IS", "G", "S", "wire"), edge("C2", "S", "L2", length=12, **pe())))
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "pass")
        p["edges"][-1]["data"]["length"] = 300
        self.assertEqual(results(p)["C"]["method_evidence_status"], "pending")
        rebind(p)
        p["nodes"][-2]["data"]["state"] = "open"
        self.assertEqual(results(p)["C"]["method_evidence_status"], "pending")
        rebind(p)
        p["edges"][-1]["data"]["length"] = 400
        self.assertEqual(results(p)["C"]["status"], "pass")

    def test_ads_flags_conflicting_imported_source_grounding(self):
        p = installation("IT")
        p["nodes"][0]["data"]["network_ground"] = "neutral"
        p["edges"][1]["data"].update(shock_ads_it_first="yes", shock_ads_it_first_ref="Studie J-IT-1",
                                    shock_ads_it_second_bonding="common")
        rebind(p)
        row = results(p)["C"]
        self.assertEqual(row["method_evidence_status"], "pending")
        self.assertIn("Jordreferansen ved aktiv kilde", row["detail"])

    def test_low_voltage_ads_does_not_cover_medium_voltage_earthing(self):
        p = installation("Impedansjordet")
        p["nodes"][0]["data"].update(system="AC3", voltage=6600, network_ground="impedance")
        p["edges"][1]["data"].update(shock_ads_it_first="yes", shock_ads_it_first_ref="Studie MV-1",
                                    shock_ads_it_second_bonding="common")
        rebind(p)
        row = results(p)["C"]
        self.assertEqual(row["method_evidence_status"], "pending")
        self.assertIn("lavspenningskontroll", row["detail"])

    def test_ads_requires_source_grounding_compatible_with_ac_or_dc(self):
        cases = (
            (dict(system="AC3", earthing="DC poljordet", network_ground="pole"), "pending"),
            (dict(system="AC3", earthing="TN-S", network_ground="neutral"), "pass"),
            (dict(system="DC", earthing="TN-S", network_ground="neutral"), "pending"),
            (dict(system="DC", earthing="TN-S", network_ground="mid"), "pass"),
        )
        for source_data, expected in cases:
            with self.subTest(source=source_data):
                p = installation()
                p["nodes"][0]["data"].update(source_data)
                rebind(p)
                row = results(p)["C"]
                self.assertEqual(row["method_evidence_status"], expected)
                if expected == "pending":
                    self.assertIn("strømarten", row["detail"])

    def test_ads_study_cannot_cover_an_explicit_conductor_conflict(self):
        p = installation()
        p["nodes"][0]["data"].update(system="AC3", voltage=400, network_secondary="Y", network_neutral="N")
        p["nodes"][1]["data"].update(poles=2, phase="L1-N")
        p["nodes"][2]["data"]["phase"] = "L2-L3"
        rebind(p)
        for uid in ("C", "L"):
            row = results(p)[uid]
            self.assertEqual(row["method_evidence_status"], "pending")
            self.assertIn("Motstridende lederføring", row["detail"])
        p["nodes"][2]["data"]["phase"] = "L1-N"
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "pass")

    def test_covered_endpoint_basis_change_invalidates_inherited_ads(self):
        p = installation()
        rebind(p)
        self.assertEqual(results(p)["L"]["status"], "pass")
        p["settings"]["branches"] = {"L": {"earthing": "TT"}}
        for uid in ("C", "L"):
            with self.subTest(uid=uid):
                row = results(p)[uid]
                self.assertEqual(row["method_evidence_status"], "pending")
                self.assertIn("gjeldende matevei", row["detail"])

    def test_inactive_default_switch_state_does_not_invalidate_study(self):
        p = installation()
        p["settings"].update(scenario="Normal", scenarios={"Normal": {"Q": "closed"}})
        rebind(p)
        p["nodes"][1]["data"]["state"] = "open"
        self.assertEqual(results(p)["C"]["status"], "pass")

    def test_transformer_secondary_must_have_documented_qualified_output(self):
        p = installation()
        transformer = node("T", "transformer", output_system="AC1", output_voltage=230,
                           output_earthing="TN-S", output_ref="Merkedata T")
        p["nodes"].append(transformer)
        p["edges"][0]["source"] = "T"
        p["edges"].append(edge("GT", "G", "T", "wire", shock_pe="no"))
        p["edges"][1]["data"]["shock_ads_source_id"] = "T"
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "pass")
        transformer["data"].pop("output_ref")
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "pending")
        transformer["data"].update(output_ref="Merkedata T", output_frequency=60)
        rebind(p)
        self.assertEqual(results(p)["C"]["status"], "pending")

    def test_rcd_cannot_ignore_converter_secondary_pen(self):
        p = installation()
        p["nodes"].append(node("T", "transformer", output_system="AC1", output_voltage=230,
                               output_earthing="TN-C-S", output_network_neutral="PEN", output_ref="Merkedata T"))
        p["edges"][0]["source"] = "T"
        p["edges"].append(edge("GT", "G", "T", "wire"))
        p["nodes"][1]["data"].update(residual_ma=30, rcd_type="A")
        p["edges"][1]["data"].update(shock_ads_source_id="T", shock_ads_mode="rcd")
        rebind(p)
        row = results(p)["C"]
        self.assertEqual(row["method_evidence_status"], "fail")
        self.assertIn("kombinert PEN", row["detail"])

    def test_direct_ups_bypass_uses_active_source_earthing(self):
        p = twin_feed()
        p["nodes"][2]["data"].update(earthing="TN-S", network_ground="neutral")
        p["nodes"][-1]["data"].update(metal())
        ups = p["nodes"][-2]["data"]
        d = p["edges"][-1]["data"]
        d.update(ads(), **pe())
        d.update(shock_ads_device_id="QBypass", shock_ads_source_id="Bypass", shock_ads_case="Bypass")
        p["settings"]["scenario"] = "Bypass"
        rebind(p, "UPSLast")
        self.assertEqual(results(p)["UPSLast"]["status"], "pass")
        ups["output_earthing"] = "IT"
        rebind(p, "UPSLast")
        row = results(p)["UPSLast"]
        self.assertEqual(row["method_evidence_status"], "pending")
        self.assertIn("bypassmating og utgang", row["detail"])
        ups.pop("output_earthing")
        p["settings"]["scenario"] = "Normal"
        self.assertEqual(results(p)["UPSLast"]["status"], "pending")

    def test_direct_ups_bypass_does_not_infer_a_pen_split_or_tt_boundary(self):
        p = twin_feed()
        source = p["nodes"][2]["data"]
        source.update(earthing="TN-C", network_ground="neutral")
        device = p["nodes"][3]["data"]
        device.update(residual_ma=30, rcd_type="A")
        p["nodes"][-1]["data"].update(metal())
        ups = p["nodes"][-2]["data"]
        ups["output_earthing"] = "TN-S"
        d = p["edges"][-1]["data"]
        d.update(ads(), **pe())
        d.update(shock_ads_mode="rcd", shock_ads_device_id="QBypass", shock_ads_source_id="Bypass", shock_ads_case="Bypass")
        p["settings"]["scenario"] = "Bypass"
        rebind(p, "UPSLast")
        self.assertEqual(results(p)["UPSLast"]["method_evidence_status"], "fail")
        device["network_neutral"] = "none"
        rebind(p, "UPSLast")
        self.assertEqual(results(p)["UPSLast"]["method_evidence_status"], "pending")
        device["network_neutral"] = "N"
        rebind(p, "UPSLast")
        self.assertEqual(results(p)["UPSLast"]["status"], "pass")
        source["earthing"] = "TT"
        rebind(p, "UPSLast")
        self.assertEqual(results(p)["UPSLast"]["method_evidence_status"], "pending")

    def test_cascaded_direct_ups_bypasses_check_all_active_inputs(self):
        p = twin_feed()
        p["settings"]["scenario"] = "Bypass"
        p["settings"]["scenarios"]["Bypass"]["UPS2"] = "ups_bypass"
        p["nodes"][2]["data"].update(earthing="TN-S", network_ground="neutral")
        p["nodes"][-1]["data"].update(metal())
        first_ups = p["nodes"][-2]["data"]
        first_ups["output_earthing"] = "TT"
        second_ups = node("UPS2", "ups", **first_ups)
        second_ups["data"].update(ups_rectifier_feed_id="QAux", ups_bypass_feed_id="QSecond")
        p["nodes"].extend((node("QAux", "breaker", rating=63), node("QSecond", "breaker", rating=63),
                           node("Aux", "source", system="AC3", voltage=400, frequency=50), second_ups))
        c = p["edges"][-1]
        c["source"] = "UPS2"
        c["data"].update(ads(), **pe())
        c["data"].update(shock_ads_device_id="QBypass", shock_ads_source_id="Bypass", shock_ads_case="Bypass")
        p["edges"].extend((edge("AuxIn", "Aux", "QAux", "wire"), edge("AuxUPS2", "QAux", "UPS2", "wire"),
                           edge("UPSSecond", "UPS", "QSecond", "wire"), edge("DirectUPS2", "QSecond", "UPS2", "wire")))
        rebind(p, "UPSLast")
        row = results(p)["UPSLast"]
        self.assertEqual(row["method_evidence_status"], "pending")
        self.assertIn("UPS", row["detail"])
        first_ups["output_earthing"] = "TN-S"
        second_ups["data"]["output_earthing"] = "TN-S"
        rebind(p, "UPSLast")
        self.assertEqual(results(p)["UPSLast"]["status"], "pass")
        first_ups.pop("output_earthing")
        second_ups["data"].pop("output_earthing")
        rebind(p, "UPSLast")
        self.assertEqual(results(p)["UPSLast"]["status"], "pass")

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
