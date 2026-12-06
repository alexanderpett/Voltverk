import copy
import unittest

from engineering import evaluate
from protection_study import study_context
from test_ac_fault import network


def node(uid, kind, **d):
    return {"id": uid, "name": uid, "kind": kind, "x": 0, "y": 0, "data": d}


def wire(uid, parent, child):
    return {"id": uid, "source": parent, "target": child, "data": {"kind": "wire"}}


def chain(ctx):
    return [n["id"] for n in ctx["chain"]]


class ProtectionStudyTests(unittest.TestCase):
    def test_incompatible_breaker_fails_ac_duty_but_fault_current_survives_for_replacement(self):
        p = network()
        installed = p["nodes"][1]["data"]
        installed.update(ac_breaking_ka=25, equipment_ref="Produktblad")
        for system in ("DC", "AC1", "AC", "AC3"):
            with self.subTest(system=system):
                installed["operating_system"] = system
                rows = evaluate(p)
                duty = next(r for r in rows if r["key"] == "ac_fault" and r["id"] == "q")
                self.assertEqual(duty["status"], "fail" if system in ("DC", "AC1") else "pass")
                ctx = study_context(p, ("node", "q"), rows)
                self.assertTrue(ctx["ik_max_for_breaking"])
                self.assertAlmostEqual(ctx["ik_max_a"], 5080.682368869, places=6)

    def test_whole_chain_same_level_no_sibling_and_device_fault_before_product_selected(self):
        p = network()
        p["nodes"].insert(1, node("Q0", "breaker"))
        p["nodes"].append(node("FL", "breaker"))
        p["edges"][0]["source"] = "Q0"
        p["edges"] += [wire("entry", "s", "Q0"), wire("branch", "Q0", "FL")]
        del p["nodes"][3]["data"]["ac_breaking_ref"]
        p["nodes"][0]["data"]["frequency"] = 60
        p["nodes"][-2]["data"].update(kw=4, pf=1)
        p["edges"][2]["data"].update(area=2.5, iz=24)
        before = copy.deepcopy(p)
        ctx = study_context(p, ("node", "load"))
        self.assertEqual(chain(ctx), ["q2", "q", "Q0"])
        self.assertEqual(chain(study_context(p, ("edge", "b"))), chain(ctx))
        self.assertAlmostEqual(ctx["ik_max_a"], 3522.819383712, places=6)
        self.assertAlmostEqual(ctx["ik_min_a"], 1404.520414814, places=6)
        self.assertEqual((ctx["ik_min_id"], ctx["ik_max_kind"], ctx["voltage_v"], ctx["frequency_hz"]), ("b", "3P", 400, 60))
        self.assertEqual(ctx["iz_a"], 24)
        self.assertTrue(ctx["ik_max_for_breaking"])
        terminal = ctx["terminal_by_device"]
        self.assertAlmostEqual(terminal["q"]["ik_max_a"], 5080.682368869, places=6)
        self.assertGreater(terminal["q"]["ik_max_a"], terminal["q2"]["ik_max_a"])
        self.assertEqual(terminal["q2"]["ik_max_a"], ctx["ik_max_a"])
        self.assertEqual(before, p)

    def test_breaker_zone_stops_at_next_protection_and_uses_lowest_complete_cable_limit(self):
        p = network()
        p["nodes"].append(node("L2", "load", kw=.1, pf=1))
        fork = copy.deepcopy(p["edges"][1])
        fork.update(id="C2", target="L2")
        fork["data"].update(iz=30, area=10, length=200)
        p["edges"].append(fork)
        p["edges"][1]["data"].update(iz=35, area=10)
        p["edges"][2]["data"].update(iz=10, area=1.5)
        ctx = study_context(p, ("node", "q"))
        self.assertEqual(set(ctx["protected_cables"]), {"C2", "a"})
        self.assertEqual(ctx["iz_a"], 30)
        self.assertEqual(ctx["ik_min_id"], "C2")
        del fork["data"]["iz"], fork["data"]["ac_r_hot"]
        ctx = study_context(p, ("node", "q"))
        self.assertIsNone(ctx["ik_min_a"])
        self.assertIsNone(ctx["iz_a"])
        self.assertTrue(any(v["id"] == "a" and v["min_a"] for v in ctx["fault_points"]))

    def test_ambiguous_unknown_open_and_changed_scenario_do_not_cross_feeds(self):
        p = network()
        p["nodes"].extend((node("s2", "source", system="AC3", voltage=400),
                           node("q3", "breaker")))
        p["edges"].extend((wire("w2", "s2", "q3"), wire("w3", "q3", "q2")))
        ctx = study_context(p, ("node", "q2"))
        self.assertTrue(ctx["coupled"])
        self.assertEqual(chain(ctx), [])
        p["settings"].update(scenario="Reserve", scenarios={"Reserve": {"q":"open"}})
        ctx = study_context(p, ("node", "q2"))
        self.assertTrue(ctx["active"])
        self.assertEqual(chain(ctx), ["q2", "q3"])
        self.assertFalse(ctx["coupled"])
        p["settings"]["scenarios"]["Reserve"]["q2"] = "open"
        ctx = study_context(p, ("node", "q2"))
        self.assertFalse(ctx["active"])
        self.assertEqual(chain(ctx), [])
        self.assertEqual(ctx["device"]["id"], "q2")
        p["settings"]["scenarios"]["Reserve"]["q2"] = "unknown"
        self.assertFalse(study_context(p, ("node", "q2"))["active"])

    def test_conversion_and_voltage_barriers(self):
        p = network()
        for kind in ("transformer", "ups", "vfd", "inverter"):
            tr = node("TR", kind, output_system="AC3", output_voltage=230, output_ref="D1")
            p["nodes"].append(tr)
            p["edges"][1]["target"] = "TR"
            p["edges"].append(wire("secondary", "TR", "q2"))
            ctx = study_context(p, ("node", "q2"))
            self.assertEqual(chain(ctx), ["q2"])
            self.assertEqual(ctx["voltage_v"], 230)
            self.assertTrue(any("TR" in s for s in ctx["notes"]))
            self.assertIsNone(ctx["ik_max_a"])
            p["nodes"].pop()
            p["edges"].pop()
        p["edges"][1]["target"] = "q2"
        p["nodes"][2]["data"]["voltage"] = 230
        self.assertNotIn("q", chain(study_context(p, ("node", "q2"), rows=[])))
        self.assertIsNone(study_context(p, ("node", "q2"))["ik_max_a"])

    def test_disabled_ac_study_no_3p_or_breaking_duty_from_other_value(self):
        p = network()
        p["nodes"][0]["data"]["frequency"] = 50
        p["settings"]["disabled_checks"] = ["ac_fault"]
        rows = evaluate(p)
        rows.append({"scope":"node", "id":"q2", "key":"loop_fault", "status":"calculated",
                     "actual":250, "bound":"maks.", "fault_type":"LPE"})
        ctx = study_context(p, ("node","q2"), rows)
        self.assertEqual((ctx["ik_max_kind"],ctx["ik_max_a"]), ("LPE",250))
        self.assertFalse(ctx["ik_max_for_breaking"])
        self.assertIsNone(ctx["ik_min_a"])

    def test_setting_uses_available_dial_positions_in_load_and_cable_checks(self):
        from equipment_library import supplied_profiles
        from engine import protection_current

        data = next(p["data"] for p in supplied_profiles() if p["data"].get("order_code") == "C063N350FM").copy()
        data["ir_a"] = 504
        self.assertEqual(protection_current(data), 504)
        data["ir_a"] = 505
        self.assertIsNone(protection_current(data))
        p = network()
        p["nodes"][1]["data"] = data
        self.assertTrue(any(r["key"] == "rating" and r["id"] == "q" and r["status"] == "pending"
                            for r in evaluate(p)))

    def test_dc_reference_only_supplies_minimum(self):
        p = network()
        p["nodes"][0]["data"] = dict(system="DC", voltage=110, dc_umin=100, dc_rmax=.5, dc_ref="D")
        for e in p["edges"][1:]:
            e["data"].update(length=10, area=10, dc_rho_max=.025)
        ctx = study_context(p, ("node", "q2"))
        self.assertEqual(ctx["system"],"DC")
        self.assertIsNone(ctx["frequency_hz"])
        self.assertIsNone(ctx["ik_max_a"])
        self.assertAlmostEqual(ctx["ik_min_a"],100/(.5+2*.05))
        self.assertEqual(ctx["ik_min_kind"],"DC")
        self.assertTrue(any("Returveien er ikke bekreftet" in note for note in ctx["notes"]))


if __name__ == "__main__":
    unittest.main()
