"""Compare evaluated public models with formulas and declared Febdok observations."""
from cmath import rect
from copy import deepcopy
from math import hypot, pi, sqrt
from pathlib import Path
import unittest

from cable_catalog import BUNCHED, GENERAL, standard_rows
from cable_screening import CableScreening
from cable_table import cable_network, select_installed_cable
from engineering import evaluate
from field_guidance import advice_for
from project import load_project

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "Febdok-referanse-230V-IT.voltverk"

# Draka Oil & Gas 2016 p. 62. Each entry is one conductor, in ohm/km at
# 90 °C and 60 Hz respectively, then B.4 reference ampacity at 45 °C.
CATALOG = {
    2.5: (9.64, .129, 26),
    6: (3.97, .112, 44),
}
# Febdok readouts are observations only. The far-end values are never used
# to manufacture inputs for the model or the independent calculations.
OBSERVED = {
    2.5: dict(cable_pct=10.72, iz_a=18.8, end_a=72, total_pct=12, end_v=202.4),
    6: dict(cable_pct=4.46, iz_a=32.9, end_a=172, total_pct=5.74, end_v=216.8),
}


def node(uid, kind, **data):
    return dict(id=uid, name=uid, kind=kind, x=0, y=0, data=data)


def edge(uid, source, target, kind="wire", **data):
    return dict(id=uid, source=source, target=target, data=dict(kind=kind, **data))


def pick(rows, uid, key, **criteria):
    matches = [r for r in rows if r["id"] == uid and r["key"] == key
               and all(r.get(k) == v for k, v in criteria.items())]
    if len(matches) != 1:
        raise AssertionError((uid, key, criteria, matches))
    return matches[0]


def trial_cable(project, area, *, proxy_rating=False, document_loop=True):
    cable = next(e for e in project["edges"] if e["id"] == "W1")
    electrical = cable_network(project, cable)
    name = f"BFOU 2x{area:g}/6 0,6/1 kV"
    raw = next(r for r in standard_rows() if r["name"] == name)
    changes = {}
    if proxy_rating:
        changes.update(installation=GENERAL, cable_grouping=BUNCHED, cable_extra_factor=.70)
    after = select_installed_cable(dict(cable["data"], **changes), raw, electrical)
    if document_loop:
        after.update(loop_kind="LL", loop_r_cold=2 * raw["r20"], loop_r_hot=2 * raw["r90"],
                     loop_x=2 * raw["x60"], loop_ref="Øvingsantakelse: to Draka-ledere, R20/R90 og X60.")
    return raw, after


def independent_secondary_loop():
    # Reported primary minimum LL is a boundary observation. With assumed
    # cmin=0.95 it sets the primary driving-point impedance for this scenario.
    # Refer by the squared line-voltage ratio and add two transformer legs.
    z_primary = .95 * 690 / 21400 * complex(.38, sqrt(1 - .38**2))
    transformer_leg = (230**2 / 100000) / 100 * complex(1, sqrt(3**2 - 1**2))
    return z_primary * (230 / 690)**2 + 2 * transformer_leg


class FebdokReference(unittest.TestCase):
    def test_690_v_balanced_power_at_both_rating_currents(self):
        # Prescribe a load from real current, voltage and PF using a hand
        # calculation, then recover terminal current through the real engine.
        # The Febdok kW and kVA readouts are used only for decimal checks.
        for amps, ref_kw, ref_kva, kw_rounding, kva_rounding in (
            (2500, 2689, 2987.8, .5, .05),
            (63, 67.76, 75.29, .005, .005),
        ):
            with self.subTest(amps=amps):
                watts = 3 * (690 / sqrt(3)) * amps * .9
                p = dict(settings={}, nodes=[
                    node("G", "source", system="AC3", voltage=690, frequency=60,
                         earthing="IT", network_neutral="none"),
                    node("Q", "breaker", poles=3, rating=amps + 1),
                    node("L", "load", kw=watts / 1000, pf=.9),
                ], edges=[edge("F1", "G", "Q"), edge("F2", "Q", "L")])
                rows = evaluate(p)
                self.assertAlmostEqual(pick(rows, "Q", "rating")["current_a"], amps, places=10)
                self.assertAlmostEqual(pick(rows, "Q", "rating")["active_kw"], ref_kw, delta=kw_rounding)
                self.assertAlmostEqual(pick(rows, "Q", "rating")["apparent_kva"], ref_kva, delta=kva_rounding)

    def test_boundary_studies_remain_distinct_and_partial(self):
        p = load_project(EXAMPLE)
        rows = evaluate(p)
        source = p["nodes"][0]["data"]
        for kind, bound, aa in (("3P", "max", 38000), ("LL", "min", 21400)):
            with self.subTest(fault=kind):
                case = source["source_studies"][kind][bound]
                self.assertEqual(case["mode"], "ik")
                self.assertAlmostEqual(case["ik"] * 1000, aa)
        self.assertEqual(pick(rows, "Q2500", "ac_fault")["fault_bounds_a"], {"min": None, "max": 38000})
        self.assertAlmostEqual(pick(rows, "Q2500", "loop_fault", bound="min.")["actual"], 21400)
        self.assertEqual(pick(rows, "Q2500", "loop_fault", bound="maks.")["status"], "pending")
        self.assertEqual(pick(rows, "Q2500", "ac_fault")["status"], "pending")  # Breaking rating unavailable.
        z3 = 1.10 * 690 / (sqrt(3) * 38000)
        self.assertAlmostEqual(hypot(source["ac_r_min"], source["ac_x_min"]), z3, places=12)
        self.assertAlmostEqual(source["ac_r_min"] / z3, .4, places=12)
        self.assertAlmostEqual(source["loop_r_max"] / hypot(source["loop_r_max"], source["loop_x_max"]),
                               .38, places=12)

    def test_transformer_nameplate_suggestion_and_explicit_secondary_equivalent(self):
        p = load_project(EXAMPLE)
        d = next(n["data"] for n in p["nodes"] if n["kind"] == "transformer")
        suggestion = advice_for("transformer_ux_pct", kind="transformer", data=d).suggestions
        self.assertAlmostEqual(float(suggestion[0].replace(",", ".")), sqrt(8), places=8)
        self.assertAlmostEqual(float(suggestion[0].replace(",", ".")), 2.828, delta=.0005)
        z = independent_secondary_loop()
        self.assertAlmostEqual(d["loop_r_max"], z.real, places=12)
        self.assertAlmostEqual(d["loop_x_max"], z.imag, places=12)
        rows = evaluate(p)
        self.assertEqual(pick(rows, "TR1", "conversion")["status"], "pending")
        self.assertAlmostEqual(pick(rows, "TR1", "loop_fault", bound="min.")["actual"], .95 * 230 / abs(z))
        self.assertEqual(pick(rows, "TR1", "loop_fault", bound="maks.")["status"], "pending")

    def test_230_v_cable_drop_fault_and_rating_against_independent_formulas(self):
        a = 2000 / 230
        for area, (r90, x60, base_iz) in CATALOG.items():
            with self.subTest(area=area):
                p = load_project(EXAMPLE)
                original = deepcopy(p)
                raw, cable = trial_cable(p, area)
                self.assertEqual(p, original)
                self.assertEqual((raw["r90"], raw["x60"], raw["ampacity"]), (r90, x60, base_iz))
                p["edges"][-1]["data"] = cable
                rows = evaluate(p)
                load = pick(rows, "L1", "load")
                self.assertAlmostEqual(load["actual"], a, places=9)
                self.assertAlmostEqual(load["phase_currents_a"]["L1"], a, places=9)
                self.assertAlmostEqual(load["phase_currents_a"]["L2"], a, places=9)
                self.assertEqual((load["phase_currents_a"]["L3"], load["neutral_a"]), (0, 0))
                self.assertAlmostEqual(load["actual"], 8.696, delta=.0005)
                self.assertEqual(pick(rows, "W1", "protection")["overload_context"],
                                 dict(system="AC1", voltage_v=230, frequency_hz=60))
                drop = pick(rows, "W1", "drop")
                hand_v = a * (2 * r90 * .150)
                self.assertAlmostEqual(drop["segment_drop_v"], hand_v, places=9)
                self.assertAlmostEqual(drop["total_drop_pct"], 100 * hand_v / 230, places=9)
                self.assertAlmostEqual(drop["end_voltage_v"], 230 - hand_v, places=9)
                self.assertEqual((drop["status"], drop["governing_phase"]), ("pending", "L1-L2"))
                end = pick(rows, "W1", "endpoint_protection")
                z = independent_secondary_loop() + 2 * .150 * complex(r90, x60)
                self.assertAlmostEqual(end["ik_min_a"], .95 * 230 / abs(z), places=9)
                self.assertEqual((end["fault_type"], end["connection_confirmed"]), ("LL", True))
                self.assertEqual((end["time_status"], end["pickup_status"], end["upper_s"]),
                                 ("pending", "pending", None))
                self.assertEqual(pick(rows, "W1", "ac_fault")["status"], "skipped")
                self.assertFalse(any(r["key"] == "neutral_ampacity" and r["id"] == "W1" for r in rows))
                expected_e = {2.5: 36, 6: 63}[area] * .96 * .78 * .70
                self.assertEqual(pick(rows, "W1", "ampacity")["status"], "pass")
                self.assertAlmostEqual(pick(rows, "W1", "ampacity")["limit"], expected_e)
                self.assertAlmostEqual(pick(rows, "W1", "protection")["iz_a"], expected_e)
                p["edges"][-1]["data"] = trial_cable(p, area, proxy_rating=True)[1]
                proxy = evaluate(p)
                iz = pick(proxy, "W1", "ampacity")["limit"]
                self.assertAlmostEqual(iz, base_iz * 1.10 * .85 * .70, places=9)
                self.assertIsNone(pick(proxy, "W1", "i2")["i2_a"])
                # The real differences are deliberately visible and bounded by
                # the documented proxy scenario, not adopted as parity tolerances.
                ref = OBSERVED[area]
                self.assertGreater(drop["segment_drop_pct"] - ref["cable_pct"], 0)
                self.assertLess(drop["segment_drop_pct"] - ref["cable_pct"], .22)
                self.assertGreater(end["ik_min_a"] - ref["end_a"], 0)
                self.assertLess(end["ik_min_a"] / ref["end_a"], 1.06)
                self.assertGreater(ref["iz_a"] - iz, 1.7)

    def test_no_fault_or_candidate_claim_with_missing_evidence(self):
        p = load_project(EXAMPLE)
        cable = p["edges"][-1]
        raw, proposed = trial_cable(p, 6, document_loop=False)
        screen = CableScreening(p, cable, cable_network(p, cable))
        self.assertFalse(screen.indication(raw, proposed).qualifies)
        for key in ("loop_r_hot", "loop_ref", "ac_cable_ref"):
            self.assertNotIn(key, proposed)
        cable["data"] = proposed
        rows = evaluate(p)
        self.assertIsNotNone(pick(rows, "W1", "drop").get("segment_drop_pct"))
        self.assertIsNone(pick(rows, "W1", "endpoint_protection")["ik_min_a"])
        self.assertEqual(pick(rows, "W1", "endpoint_protection")["time_status"], "pending")
        # Keep the fault source study but omit the conductor identity required
        # to assign and aggregate the load on a three-phase board.
        p["nodes"][-2]["data"].pop("phase")
        cable["data"]["phase"] = "LL"
        rows = evaluate(p)
        self.assertEqual(pick(rows, "L1", "load")["status"], "pending")
        self.assertIsNone(pick(rows, "W1", "drop").get("segment_drop_pct"))
        cable["data"]["phase"] = "L1-N"
        rows = evaluate(p)
        self.assertEqual(pick(rows, "L1", "load")["status"], "pending")
        self.assertIsNone(pick(rows, "W1", "endpoint_protection")["ik_min_a"])
        cable["data"]["phase"] = "L1-L2"
        p["nodes"][-1]["data"].update(kw=1.5e308, pf=.7)
        rows = evaluate(p)
        self.assertEqual(pick(rows, "L1", "load")["status"], "pending")
        self.assertIsNone(pick(rows, "W1", "protection")["ib_a"])

    def test_mixed_pairs_use_phasors_and_own_pair_voltage_on_shared_feeder(self):
        p = dict(settings={}, nodes=[
            node("G", "source", system="AC3", voltage=230, frequency=60,
                 earthing="IT", network_neutral="none"),
            node("T", "board", capacity=100, existing_a=0),
            node("L12", "load", phase="L1-L2", kw=2.3, pf=.8),
            node("L23", "load", phase="L2-L3", kw=1.38, pf=1),
        ], edges=[
            edge("feed", "G", "T", "cable", length=100, area=10, rho=.02, x_ohm_km=.1),
            edge("tail", "T", "L12", "cable", length=100, area=10, rho=.02, x_ohm_km=.2),
            edge("wire", "T", "L23"),
        ])
        i12 = rect(1, pi / 6) * complex(10, -7.5)
        i23 = -6j
        total_i = (i12, -i12 + i23, -i23)
        rows = evaluate(p)
        board = pick(rows, "T", "capacity")
        for i, phase in zip(total_i, ("L1", "L2", "L3")):
            self.assertAlmostEqual(board["phase_currents_a"][phase], abs(i))
        self.assertEqual(board["neutral_a"], 0)
        self.assertAlmostEqual(board["active_kw"], 3.68)
        self.assertAlmostEqual(board["apparent_kva"], hypot(3.68, 1.725))
        drop = pick(rows, "tail", "drop")
        hand_tail = (2 * i12 * complex(.2, .02) / rect(1, pi / 6)).real
        hand_feed = ((total_i[0] - total_i[1]) * complex(.2, .01) / rect(1, pi / 6)).real
        self.assertAlmostEqual(drop["segment_drop_v"], hand_tail)
        self.assertAlmostEqual(drop["total_drop_v"], hand_tail + hand_feed)
        del p["edges"][0]["data"]["x_ohm_km"]
        self.assertNotIn("total_drop_v", pick(evaluate(p), "tail", "drop"))
        p["edges"][1]["data"]["phase"] = "L2-L3"
        self.assertEqual(pick(evaluate(p), "L12", "load")["status"], "pending")
        self.assertEqual(pick(evaluate(p), "tail", "endpoint_protection")["fault_type"], "ukjent")

    def test_four_wire_feeder_governs_by_worst_percentage_across_ll_and_ln(self):
        p = dict(settings={}, nodes=[
            node("G", "source", system="AC3", voltage=400, frequency=60,
                 earthing="TN-S", network_secondary="Y", network_neutral="N"),
            node("T", "board", capacity=100, existing_a=0),
            node("L12", "load", phase="L1-L2", kw=4, pf=1),
            node("L3N", "load", phase="L3-N", kw=.23, pf=1),
        ], edges=[
            edge("feed", "G", "T", "cable", length=100, area=10, rho=.02, x_ohm_km=0,
                 neutral_same=True, drop_limit=.92, drop_ref="Øvingskrav"),
            edge("line", "T", "L12"), edge("neutral", "T", "L3N"),
        ])
        drop = pick(evaluate(p), "feed", "drop")
        self.assertEqual((drop["status"], drop["governing_phase"]), ("fail", "L1-L2"))
        self.assertAlmostEqual(drop["total_drop_pct"], 1)
        self.assertAlmostEqual(drop["per_phase_total_v"]["L1-L2"], 4)
        p["nodes"][-1]["data"]["kw"] = 5
        drop = pick(evaluate(p), "feed", "drop")
        self.assertEqual((drop["status"], drop["governing_phase"]), ("fail", "L3-N"))
        self.assertAlmostEqual(drop["total_drop_pct"], 100 * (2 * .2 * 5000) / (400**2 / 3))

    def test_one_two_pole_device_cannot_supply_conflicting_pairs(self):
        p = dict(settings={}, nodes=[
            node("G", "source", system="AC3", voltage=400, frequency=60,
                 earthing="TN-S", network_secondary="Y", network_neutral="N"),
            node("Q", "breaker", rating=16, poles=2),
            node("T", "board", capacity=100, existing_a=0),
            node("A", "load", phase="L1-N", kw=1, pf=1),
            node("B", "load", phase="L2-L3", kw=2, pf=1),
        ], edges=[
            edge("lead", "G", "Q"),
            edge("feed", "Q", "T"),
            edge("A-cable", "T", "A", "cable", length=20, area=6, rho=.02, iz=20, neutral_same=True),
            edge("B-cable", "T", "B", "cable", length=20, area=6, rho=.02, iz=20, neutral_same=True),
        ])
        rows = evaluate(p)
        self.assertEqual(pick(rows, "Q", "rating")["status"], "pending")
        for uid in ("A-cable", "B-cable"):
            self.assertEqual(pick(rows, uid, "drop")["status"], "pending")
            self.assertIsNone(pick(rows, uid, "protection")["ib_a"])
            self.assertFalse(pick(rows, uid, "endpoint_protection")["connection_confirmed"])
        p["nodes"][-1]["data"]["phase"] = "L1-N"
        rows = evaluate(p)
        self.assertEqual(pick(rows, "Q", "rating")["status"], "pass")
        self.assertAlmostEqual(pick(rows, "Q", "rating")["current_a"], 3000 / (400/sqrt(3)))
        for uid in ("A-cable", "B-cable"):
            self.assertIn("total_drop_pct", pick(rows, uid, "drop"))
            self.assertTrue(pick(rows, uid, "endpoint_protection")["connection_confirmed"])

    def test_line_pair_requires_two_breaker_poles_on_an_ac3_route(self):
        p = load_project(EXAMPLE)
        p["nodes"][-2]["data"]["poles"] = 1
        p["nodes"].append(node("Q2", "breaker", poles=2, rating=16))
        p["edges"][-1]["source"] = "Q2"
        p["edges"].append(edge("pole-feed", "Q16", "Q2"))
        rows = evaluate(p)
        self.assertEqual(pick(rows, "L1", "load")["status"], "pending")
        self.assertIsNone(pick(rows, "W1", "protection")["ib_a"])
        end = pick(rows, "W1", "endpoint_protection")
        self.assertFalse(end["connection_confirmed"])
        self.assertIsNone(end["ik_min_a"])


if __name__ == "__main__":
    unittest.main()
