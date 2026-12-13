from copy import deepcopy
from math import nextafter, inf, sqrt
import unittest

from arc_flash import all_scenarios, config_for_scenario, ppe_band, save_site_config, study
from engineering import evaluate
from project import new_project


def network():
    p = new_project("Syntetisk lysbuested")
    p["settings"].update(arc_flash={"enabled": True, "limit_cal_cm2": 8}, scenarios={"Reserve": {}})
    src = dict(voltage=400., frequency=50., system="AC3", source_type="network",
               ac_fault_mode="single_source", ac_fault_ref="Syntetisk statisk nettstudie",
               ac_r_min=.014, ac_x_min=.021, ac_r_max=.029, ac_x_max=.033,
               ac_cmin=.95, ac_cmax=1.05)
    cfg = dict(electrode="VCB", gap_mm=32., working_distance_mm=457.2,
               height_mm=508., width_mm=508., depth_mm=508.)
    for uid, kind, data in (("S", "source", src), ("QU", "breaker", {"poles": 3}),
                            ("QL", "breaker", {"poles": 3}), ("B", "board", {"arc_flash": cfg})):
        p["nodes"].append(dict(id=uid, name=uid, kind=kind, data=data, x=0, y=0))
    for a, b in (("S", "QU"), ("QU", "QL"), ("QL", "B")):
        p["edges"].append(dict(id=f"{a}-{b}", source=a, target=b, data={"kind": "wire"}))
    return p


def manual_cfg(project, uid="B"):
    config = config_for_scenario(project, uid)
    return dict(config, time_mode="manual", time_ref="T2. Øvre total brytetid inkl. apparatets åpning.",
                min_full_s=.1, min_reduced_s=.9, max_full_s=.05, max_reduced_s=.15)


def store(project, cfg, uid="B", confirm=True):
    node = next(n for n in project["nodes"] if n["id"] == uid)
    node["data"]["arc_flash"] = save_site_config(project, uid, cfg, confirm)


def site(project, uid="B"):
    return next(s for s in study(project)["sites"] if s["id"] == uid)


class ArcFlashStudyTests(unittest.TestCase):
    def test_optional_module_leaves_project_and_regular_checks_unchanged(self):
        p = network()
        del p["settings"]["arc_flash"]
        before = deepcopy(p)
        self.assertEqual(study(p)["status"], "disabled")
        self.assertEqual(all_scenarios(p)["scenarios"], [])
        self.assertFalse(any(r["id"] == "B" and r["key"] == "ac_fault" for r in evaluate(p)))
        self.assertEqual(p, before)

    def test_ppe_inclusive_and_limit_uses_unrounded_governing_energy(self):
        for level, cutoff in enumerate((1.2, 4, 8, 25, 40)):
            self.assertEqual(ppe_band(cutoff), f"PPE {level}")
            new_band = f"PPE {level + 1}" if level < 4 else "Over PPE 4"
            self.assertEqual(ppe_band(nextafter(cutoff, inf)), new_band)
        self.assertIsNone(ppe_band(float("nan")))
        p = network()
        store(p, manual_cfg(p))
        row = site(p)
        self.assertEqual(row["worst_case"], "min_reduced")
        self.assertEqual(row["device_id"], "QL")
        self.assertEqual(len(row["cases"]), 4)
        self.assertEqual(row["boundary_mm"], max(c["boundary_mm"] for c in row["cases"]))
        e = row["energy_cal_cm2"]
        p["settings"]["arc_flash"]["limit_cal_cm2"] = e
        self.assertEqual(site(p)["status"], "pass")
        p["settings"]["arc_flash"]["limit_cal_cm2"] = nextafter(e, 0)
        self.assertEqual(site(p)["status"], "fail")
        p["settings"]["arc_flash"]["limit_cal_cm2"] = "ingen tallverdi"
        self.assertEqual(site(p)["status"], "pending")
        del p["settings"]["arc_flash"]["limit_cal_cm2"]
        self.assertEqual(site(p)["status"], "calculated")

    def test_partial_manual_points_only_prove_identified_exceedances(self):
        p = network()
        cfg = manual_cfg(p)
        del cfg["max_reduced_s"]
        store(p, cfg)
        row = site(p)
        self.assertFalse(row["complete"])
        self.assertIsNone(row["energy_cal_cm2"])
        self.assertIsNone(row["ppe"])
        self.assertGreater(row["known_energy_cal_cm2"], 0)
        p["settings"]["arc_flash"]["limit_cal_cm2"] = 1e3
        self.assertEqual(study(p)["status"], "pending")
        p["settings"]["arc_flash"]["limit_cal_cm2"] = 0.001
        self.assertEqual(study(p)["status"], "fail")
        del p["nodes"][0]["data"]["ac_r_max"]
        store(p, manual_cfg(p))
        row = site(p)
        self.assertIsNone(row["ik_min_ka"])
        self.assertGreater(row["ik_max_ka"], 0)
        self.assertFalse(row["complete"])
        self.assertEqual(row["status"], "fail")  # The calculable maximum-current case alone exceeds.
        self.assertIsNone(row["ppe"])

    def test_additional_current_and_its_own_times_can_govern(self):
        p = network()
        cfg = dict(manual_cfg(p), extra_bolted_ka=6, extra_full_s=5, extra_reduced_s=7)
        store(p, cfg)
        row = site(p)
        self.assertTrue(row["worst_case"].startswith("extra"))
        self.assertEqual(len(row["cases"]), 6)
        self.assertEqual({c["bolted_ka"] for c in row["cases"] if c["id"].startswith("extra")}, {6})
        store(p, dict(cfg, extra_bolted_ka=200))
        self.assertEqual(site(p)["status"], "pending")

    def test_nonmonotone_energy_with_equal_documented_manual_times(self):
        p = network()
        source = p["nodes"][0]["data"]
        source.update(voltage=208, ac_cmin=1, ac_cmax=1,
                      ac_r_min=208 / (sqrt(3) * 80000), ac_x_min=0.,
                      ac_r_max=208 / (sqrt(3) * 45000), ac_x_max=0.)
        cfg = dict(manual_cfg(p), electrode="VCBB", gap_mm=6.35, height_mm=900, width_mm=1100,
                   depth_mm=500, working_distance_mm=457.2,
                   min_full_s=.1905, min_reduced_s=.1905, max_full_s=.1905, max_reduced_s=.1905)
        store(p, cfg)
        end = site(p)
        self.assertLess(end["energy_cal_cm2"], 8)  # Four discrete documented times only.
        self.assertIn("undersøkte strømmer", end["scope"])
        store(p, dict(cfg, extra_bolted_ka=61.69, extra_full_s=.1905, extra_reduced_s=.1905))
        with_middle = site(p)
        self.assertGreater(with_middle["energy_cal_cm2"], 8.02)
        self.assertEqual(with_middle["status"], "fail")
        self.assertEqual(with_middle["worst_case"], "extra_full")

    def test_manual_binding_retains_other_scenarios_and_expires_on_electrical_changes(self):
        p = network()
        cfg_a = manual_cfg(p)
        store(p, cfg_a)
        original = site(p)["energy_cal_cm2"]
        p["settings"]["scenario"] = "Reserve"
        self.assertIsNone(site(p)["energy_cal_cm2"])
        cfg_b = dict(manual_cfg(p), min_reduced_s=.05)
        store(p, cfg_b)
        from project import decode_project
        import json
        p = decode_project(json.dumps(p, allow_nan=False))
        self.assertNotEqual(site(p)["energy_cal_cm2"], original)
        self.assertIsNotNone(all_scenarios(p)["energy_cal_cm2"])
        self.assertEqual(p["settings"]["scenario"], "Reserve")
        p["settings"]["scenario"] = ""
        self.assertEqual(site(p)["energy_cal_cm2"], original)
        self.assertEqual(config_for_scenario(p, "B")["min_reduced_s"], .9)
        p["nodes"][0]["data"]["ac_fault_ref"] = "Revidert, numerisk lik studie"
        self.assertIsNone(site(p)["energy_cal_cm2"])
        store(p, cfg_a)
        self.assertEqual(site(p)["energy_cal_cm2"], original)
        p["edges"][0]["id"] = "equal-impedance-new-feeder"
        self.assertIsNone(site(p)["energy_cal_cm2"])
        store(p, cfg_a)
        p["nodes"][2]["data"]["ir_a"] = 125
        self.assertIsNone(site(p)["energy_cal_cm2"])
        store(p, cfg_a)
        store(p, dict(cfg_a, min_full_s=.001), confirm=False)
        self.assertIsNone(site(p)["energy_cal_cm2"])

    def test_incoming_and_load_side_select_different_breakers(self):
        p = network()
        cfg = dict(manual_cfg(p), side="line")
        store(p, cfg, uid="QL")
        self.assertEqual(site(p, "QL")["device_id"], "QU")
        store(p, dict(cfg, side="load"), uid="QL")
        self.assertEqual(site(p, "QL")["device_id"], "QL")
        store(p, cfg, uid="QL")
        p["nodes"][2]["data"]["state"] = "open"
        self.assertEqual(site(p, "QL")["status"], "pending")
        self.assertEqual(site(p)["status"], "offline")

    def test_conflicting_voltage_cores_mesh_and_suppressed_fault_are_unavailable(self):
        for label in ("two-pole", "dc", "60-to-50", "disabled", "device-disabled", "parallel", "underduty"):
            p = network()
            q = p["nodes"][2]
            if label == "two-pole":
                q["data"]["poles"] = 2
            elif label == "dc":
                p["nodes"][0]["data"]["system"] = "DC"
            elif label == "60-to-50":
                p["nodes"][2]["data"]["frequency"] = 60
            elif label == "disabled":
                p["settings"]["disabled_checks"] = ["ac_fault"]
            elif label == "device-disabled":
                p["nodes"][-1]["data"]["skip_ac_fault"] = True
            elif label == "underduty":
                q["data"].update(ac_breaking_ka=.5, ac_breaking_ref="Syntetisk bryteevne")
            else:
                p["edges"].append(dict(p["edges"][0], id="parallel"))
            with self.subTest(label=label):
                self.assertEqual(site(p)["status"], "pending")
                with self.assertRaises(ValueError):
                    store(p, manual_cfg(p))

    def test_open_sibling_motor_and_dynamic_supply_boundaries(self):
        p = network()
        p["nodes"].append(dict(id="M", name="M", kind="motor", data={}, x=0, y=0))
        p["edges"].append(dict(id="Mfeed", source="QU", target="M", data={"kind": "wire"}))
        self.assertIn("motorbidrag", site(p)["reason"])
        p["nodes"][-1]["data"]["mesh_motor_ref"] = "Neglisjerbart bidrag i disse tilfellene"
        store(p, manual_cfg(p))
        self.assertTrue(site(p)["complete"])
        p["nodes"][0]["data"]["source_type"] = "generator"
        self.assertIn("generator", site(p)["reason"])

    def test_curve_lookup_does_not_substitute_trip_threshold_or_unconfirmed_time(self):
        p = network()
        q = p["nodes"][2]["data"]
        q.update(instantaneous_a=10, curve_ref="Kun magnetisk innslag", trip_time=.01)
        row = site(p)
        self.assertIsNone(row["energy_cal_cm2"])
        self.assertEqual(len(row["cases"]), 4)
        self.assertTrue(all(c["arcing_ka"] > 0 and c["duration_s"] is None for c in row["cases"]))

        from equipment_library import supplied_profiles
        from protection_characteristics import setting_defaults
        product = next(x["data"] for x in supplied_profiles() if x["data"].get("order_code") == "C100N350FM")
        q.clear()
        q.update(product, **dict(setting_defaults(product), isd_a=2000, ii_a=8000, short_delay_s=.3))
        source = p["nodes"][0]["data"]
        source.update(ac_cmin=1, ac_cmax=1, ac_r_min=400 / (sqrt(3) * 18000), ac_x_min=0.,
                      ac_r_max=400 / (sqrt(3) * 6000), ac_x_max=0.)
        p["nodes"][-1]["data"]["arc_flash"]["working_distance_mm"] = 305
        row = site(p)
        endpoints = [c for c in row["cases"] if c["id"].startswith(("min", "max"))]
        self.assertTrue(all(c["energy_cal_cm2"] < 8 for c in endpoints))
        self.assertGreater(row["known_energy_cal_cm2"], 10)
        self.assertEqual(row["status"], "fail")
        self.assertFalse(row["complete"])  # No guaranteed total time in a pickup-tolerance gap.
        self.assertTrue(any(c["id"].startswith("transition_") and c["duration_s"] is None for c in row["cases"]))
