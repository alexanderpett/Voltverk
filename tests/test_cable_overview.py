"""Cable window results at the receiving end of one selected electrical section."""
import unittest
from copy import deepcopy
from math import sqrt

from cable_catalog import standard_rows
from cable_overview import cable_overview
from cable_table import select_installed_cable
from engineering import evaluate


def node(uid, kind, **data):
    return dict(id=uid, name=uid, kind=kind, x=0, y=0, data=data)


def cable(uid, source, target, length):
    return dict(id=uid, source=source, target=target, data=dict(
        kind="cable", length=length, area=10, rho=.02, iz=40,
        x_ohm_km=0, drop_limit=4, drop_ref="Syntetisk prosjektkrav",
    ))


def network(system="AC3"):
    return dict(settings={}, nodes=[
        node("G", "source", system=system, voltage=400, frequency=50),
        node("T", "board", existing_a=0, capacity=80), node("L", "load", kw=4, pf=1),
    ], edges=[cable("feed", "G", "T", 50), cable("end", "T", "L", 100)])


class CableOverview(unittest.TestCase):
    def test_conductor_limit_follows_selected_product_and_survives_legacy_snapshots(self):
        p = network("AC1")
        e = p["edges"][1]
        products = standard_rows()
        bfou = next(row for row in products if row["name"] == "BFOU 2x6/6 0,6/1 kV")
        supply = {"system": "AC1", "frequency": 50}
        for ambient in (35, 45, 90):
            for method in ("E", None):
                with self.subTest(ambient=ambient, method=method):
                    course = dict(cable("end", "T", "L", 100)["data"], ambient_temp=ambient)
                    if method:
                        course["installation"] = method
                    e["data"] = select_installed_cable(course, bfou, supply)
                    view = cable_overview(p, e)
                    self.assertEqual(view["conductor_limit_c"], 90)
                    self.assertIsNone(view["conductor_temp_c"])
                    # 10 A in a 100 m two-conductor circuit at 3.97 ohm/km, tabulated at 90 °C.
                    self.assertAlmostEqual(view["loss_kw"], 2 * 10**2 * .1 * 3.97 / 1000)
                    self.assertAlmostEqual(view["segment_drop_pct"], 2 * 10 * .1 * 3.97 / 400 * 100)
                    self.assertNotIn("loop_r_hot", e["data"])
                    self.assertNotIn("ac_r_hot", e["data"])
                    if method == "E" or ambient == 90:
                        self.assertIsNone(view["iz_a"])
        old = dict(bfou)
        del old["conductor_limit"]
        for family, expected in (("PN", 70), ("RK", 70), ("RK 90", 90), ("RKK", 70), ("ToughCat", None)):
            e["data"]["cable_product"] = next(row for row in products if row["family"] == family)
            self.assertEqual(cable_overview(p, e, [])["conductor_limit_c"], expected)
        del e["data"]["cable_product"]
        for product, expected in ((old, 90), (dict(old, reference="Syntetisk datablad"), None),
                                  (dict(old, conductor_limit="105,5"), 105.5), (dict(old, conductor_limit="x"), None)):
            e["data"]["cable_basis"] = product
            self.assertEqual(cable_overview(p, e, [])["conductor_limit_c"], expected)

    def test_section_upstream_and_total_follow_cable_length_and_cited_limit(self):
        p = network("AC1")
        edge = p["edges"][1]
        snap = deepcopy(p)
        view = cable_overview(p, edge)
        self.assertEqual(p, snap)
        # 10 A in two 0.2 Ω conductors, with another 2 V over the feeder.
        self.assertEqual((view["ib_a"], view["iz_a"]), (10, 40))
        self.assertEqual((view["segment_drop_pct"], view["upstream_drop_pct"], view["total_drop_pct"]), (1, .5, 1.5))
        self.assertAlmostEqual(view["loss_kw"], .04)
        self.assertEqual(view["voltages"], {"Enfase": 394})
        self.assertEqual(view["max_drop_length_m"], 350)
        edge["data"].update(length=300, drop_override=2, drop_reason="Syntetisk grense")
        view = cable_overview(p, edge)
        self.assertEqual(view["max_drop_length_m"], 150)
        self.assertEqual(view["voltages"], {"Enfase": 386})
        edge["data"].pop("drop_reason")
        self.assertIsNone(cable_overview(p, edge)["max_drop_length_m"])

    def test_balanced_ac_and_confirmed_dc_return(self):
        p = network()
        e = p["edges"][0]
        amps = 4000 / (sqrt(3) * 400)
        initial = cable_overview(p, e)
        self.assertAlmostEqual(initial["loss_kw"], 3 * amps * amps * .1 / 1000)
        self.assertAlmostEqual(initial["voltages"]["L–L (balansert)"], 399)
        p = network("DC")
        e = p["edges"][1]
        self.assertIsNone(cable_overview(p, e)["loss_kw"])
        e["data"]["dc_return_path"] = "equal"
        confirmed = cable_overview(p, e)
        self.assertEqual(confirmed["voltages"], {"+/−": 394})
        self.assertAlmostEqual(confirmed["loss_kw"], .04)
        e["data"]["dc_return_path"] = "other"
        self.assertIsNone(cable_overview(p, e)["loss_kw"])

    def test_phase_and_neutral_use_the_actual_pair_voltage_and_return_resistance(self):
        p = network()
        e = p["edges"][0]
        p["nodes"][0]["data"].update(network_secondary="Y", network_neutral="N", ln_voltage=230)
        p["nodes"][-1]["data"].update(phase="L2-N", kw=2.3)
        p["edges"][1]["data"].update(phase="L2-N", neutral_same=True)
        e["data"].update(neutral_area=5, neutral_rho=.02, neutral_x_ohm_km=0)
        view = cable_overview(p, e)
        # I_L2 = I_N = 10 A. R_L2 = 0.1 Ω and R_N = 0.2 Ω.
        self.assertEqual(view["ib_a"], 10)
        self.assertAlmostEqual(view["loss_kw"], .03)
        self.assertAlmostEqual(view["voltages"]["L2-N"], 227)
        self.assertEqual(len(view["voltages"]), 6)
        self.assertEqual(view["nominal_v"], 230)
        self.assertAlmostEqual(view["max_drop_length_m"], 50 * (.04 * 230) / 3)
        del e["data"]["neutral_rho"]
        partial = cable_overview(p, e)
        self.assertIsNone(partial["loss_kw"])
        self.assertIsNone(partial["max_drop_length_m"])
        self.assertNotIn("L2-N", partial["voltages"])
        self.assertIn("L1-L2", partial["voltages"])

        # Another conductor pair can govern the permissible length after extending
        # this section, even when the present worst total drop is on L1-L2.
        results = [dict(scope="edge", id=e["id"], key="drop", status="pass", limit=4,
                        per_phase_nominal_v={"L1-L2": 400, "L2-L3": 400},
                        per_phase_segment_v={"L1-L2": .4, "L2-L3": 4},
                        per_phase_total_v={"L1-L2": 14.8, "L2-L3": 4.4},
                        governing_phase="L1-L2", segment_drop_pct=.1, total_drop_pct=3.7)]
        limited = cable_overview(p, e, results)
        self.assertAlmostEqual(limited["max_drop_length_m"], 50 * (4 - .1) / 1)

    def test_inactive_and_multisource_paths_never_reuse_other_edges(self):
        p = network()
        e = p["edges"][1]
        p["nodes"][1] = node("T", "breaker", rating=40, state="open")
        for change in ("open", "parallel"):
            with self.subTest(change=change):
                if change == "parallel":
                    p["nodes"][1]["data"]["state"] = "closed"
                    p["nodes"].append(node("G2", "source", system="AC3", voltage=400, frequency=50))
                    p["edges"].append(cable("other", "G2", "T", 50))
                view = cable_overview(p, e)
                for key in ("ib_a", "iz_a", "total_drop_pct", "loss_kw", "max_drop_length_m"):
                    self.assertIsNone(view[key])
                self.assertEqual(view["voltages"], {})
        p["settings"].update(scenario="reserve", scenarios={"reserve": {"G": "open"}})
        restored = cable_overview(p, e)
        self.assertAlmostEqual(restored["ib_a"], 4000 / (sqrt(3) * 400))
        self.assertAlmostEqual(restored["upstream_drop_pct"], .25)

    def test_missing_data_preserve_independently_calculated_values(self):
        p = network("AC1")
        e = p["edges"][1]
        p["edges"][0]["data"].pop("rho")
        partial = cable_overview(p, e)
        self.assertEqual(partial["nominal_v"], 400)
        self.assertEqual(partial["segment_drop_pct"], 1)
        self.assertAlmostEqual(partial["loss_kw"], .04)
        self.assertIsNone(partial["total_drop_pct"])
        self.assertIsNone(partial["max_drop_length_m"])
        self.assertEqual(partial["voltages"], {})
        p["nodes"][-1]["data"].pop("kw")
        p["settings"]["disabled_checks"] = ["drop"]
        view = cable_overview(p, e, evaluate(p))
        self.assertIsNone(view["ib_a"])
        self.assertEqual(view["iz_a"], 40)
        self.assertIsNone(view["nominal_v"])
        self.assertIsNone(view["conductor_temp_c"])
