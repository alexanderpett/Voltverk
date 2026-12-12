import csv
from copy import deepcopy
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from arc_flash import study
from arc_flash_catalog import audit_site, write_csv
from engineering import evaluate
from equipment_library import supplied_profiles
from project import load_project


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "Lysbuestudie-8-cal.voltverk"


class ArcCatalogueTests(TestCase):
    def test_every_sku_uses_its_own_data_and_the_actual_site_currents(self):
        project = load_project(EXAMPLE)
        original = deepcopy(project)
        audit = audit_site(project, "T1")
        # IEC references have no article number. A DC channel's overload
        # response and a standalone RCCB's residual time cannot clear a 3P fault.
        expected = {p["data"]["order_code"] for p in supplied_profiles()
                    if p["kind"] in ("breaker", "motor_protection") and p["data"].get("order_code")
                    and p["data"].get("device_class") != "Elektronisk vern DC"}
        self.assertEqual({r["article"] for r in audit.rows}, expected)
        self.assertEqual(len(audit.rows), 1185)
        devices = {r["article"]: r for r in audit.rows}
        mounted = devices["C100N350FM"]
        self.assertTrue(mounted["mounted"])
        site = next(s for s in study(project)["sites"] if s["id"] == "T1")
        for label, ik, arc in audit.points:
            case = next(c for c in site["cases"] if c["id"] ==
                        {"Min normal": "min_full", "Min redusert": "min_reduced",
                         "Maks normal": "max_full", "Maks redusert": "max_reduced"}[label])
            self.assertAlmostEqual(arc, case["arcing_ka"])
            self.assertEqual(mounted["times"][label], case["duration_s"])
            self.assertAlmostEqual(ik, case["bolted_ka"])
        self.assertEqual(set(mounted["times"].values()), {.2})
        self.assertIn("DOCA0217EN", mounted["timing_source"])
        self.assertFalse(devices["C063N350FM"]["times"])  # Other SKU, no inherited dials.
        self.assertFalse(devices["A9F84316"]["times"])  # 10 kA cannot clear 20 kA at the breaker.
        self.assertEqual(sum(bool(r["catalogue_source"]) for r in audit.rows), 537)
        self.assertEqual(sum(bool(r["catalogue_source"]) and r["poles"] in (3, 4) for r in audit.rows), 270)
        self.assertEqual([r["article"] for r in audit.rows if r["times"]], ["C100N350FM"])
        for article in ("A9F84316", "A9F94316", "A9N18389"):
            self.assertIn("CA908024E", devices[article]["catalogue_source"])
            self.assertFalse(devices[article]["timing_source"])
        rcbo = [r for r in audit.rows if "iDPN" in r["model"] or "DS203NC" in r["model"]]
        self.assertEqual(len(rcbo), 234)
        self.assertFalse(any(r["catalogue_source"] for r in rcbo))
        self.assertEqual(project, original)

    def test_site_change_dials_and_source_changes_are_reassessed(self):
        project = load_project(EXAMPLE)
        def installed(site):
            return next(r for r in audit_site(project, site).rows if r["mounted"])
        self.assertEqual(set(installed("T2")["times"].values()), {.32})
        device = next(n for n in project["nodes"] if n["id"] == "Q2")["data"]
        device["short_delay_s"] = .2
        self.assertEqual(set(installed("T2")["times"].values()), {.2})
        del device["isd_a"]
        self.assertFalse(installed("T2")["times"])
        project["settings"]["scenario"] = "Felt B frakoblet"
        with self.assertRaises(ValueError):
            audit_site(project, "T2")

    def test_csv_contains_traceable_scoped_results_for_each_article(self):
        audit = audit_site(load_project(EXAMPLE), "T1")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "study.csv"
            write_csv(path, audit)
            with path.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream, delimiter=";"))
        self.assertEqual(len(rows), 1185)
        row = next(r for r in rows if r["Artikkelnummer"] == "C100N350FM")
        self.assertEqual(row["Ik3p maks ved vernet [kA]"], "20")
        self.assertEqual(row["Innstillingsgrunnlag"], "Montert i dette feltet")
        self.assertTrue(all(row[key] == "0,2" for key in row if "total brytetid maks [s]" in key))
        self.assertIn("DOCA0217EN", row["Kilde til anvendt brytetid"])

    def test_fixed_mcb_full_reduced_and_interior_currents_are_reassessed(self):
        project = load_project(EXAMPLE)
        board = next(n["data"]["arc_flash"] for n in project["nodes"] if n["id"] == "T1")
        board.update(electrode="VCB", gap_mm=32)
        device = next(n for n in project["nodes"] if n["id"] == "Q1")
        device["data"] = next(dict(r["data"]) for r in supplied_profiles()
                              if r["data"].get("order_code") == "A9F84363")
        source = next(n["data"] for n in project["nodes"] if n["kind"] == "source")

        def at(low_a, high_a):
            source.update(ac_cmin=1, ac_cmax=1, ac_x_min=0, ac_x_max=0,
                          ac_r_min=400 / (sqrt(3) * high_a), ac_r_max=400 / (sqrt(3) * low_a))
            return next(s for s in study(project)["sites"] if s["id"] == "T1")

        inside = at(1200, 2000)
        self.assertTrue(inside["complete"])
        self.assertEqual({c["duration_s"] for c in inside["cases"]}, {.01})
        self.assertTrue(all("CA908024E" in c["time_ref"] for c in inside["cases"]))
        partial = at(1100, 2000)
        self.assertIsNone(partial["energy_cal_cm2"])
        times = {c["id"]: c["duration_s"] for c in partial["cases"]}
        self.assertEqual(times["min_full"], .01)
        self.assertIsNone(times["min_reduced"])
        crosses = at(850, 2400)
        self.assertFalse(crosses["complete"])
        for c in crosses["cases"]:
            if 630 < c["arcing_ka"] * 1000 <= 1260:
                self.assertEqual(c["duration_s"], .01)
            else:
                self.assertIsNone(c["duration_s"])
        self.assertTrue(any(c["duration_s"] and c["id"].startswith("transition_") for c in crosses["cases"]))

    def test_690_volt_xt4v_reference_has_no_device_total_at_either_current_variant(self):
        project = load_project(EXAMPLE.with_name("Lysbuestudie-690V.voltverk"))
        audit = audit_site(project, "T1")
        self.assertAlmostEqual(audit.terminal_amps, 38000)
        self.assertEqual([round(ik, 3) for _, ik, _ in audit.points], [1.453, 1.453, 2.178, 2.178])
        self.assertEqual([round(a, 3) for _, _, a in audit.points], [.914, .820, 1.391, 1.248])
        mounted = next(r for r in audit.rows if r["mounted"])
        self.assertEqual(mounted["article"], "1SDA100261R1 + 1SDA100270R1")
        self.assertEqual(mounted["duty_ka"], 50)
        self.assertFalse(mounted["times"])
        self.assertFalse(any(r["times"] for r in audit.rows))
        field = next(s for s in study(project)["sites"] if s["id"] == "T1")
        self.assertFalse(field["complete"])
        self.assertTrue(all(c["duration_s"] is None for c in field["cases"]))

    def test_missing_network_or_breaker_duty_never_uses_site_or_project_as_fallback(self):
        project = load_project(EXAMPLE)
        rows = [r for r in evaluate(project) if (r["id"], r["key"]) != ("Q1", "ac_fault")]
        with self.assertRaises(ValueError):
            audit_site(project, "T1", rows=rows)
        field = next(s for s in study(project, rows=rows)["sites"] if s["id"] == "T1")
        self.assertFalse(field["complete"])
        self.assertTrue(all(c["duration_s"] is None for c in field["cases"]))
        del project["nodes"][0]["data"]["ac_r_max"]
        with self.assertRaises(ValueError):
            audit_site(project, "T1")
        project = load_project(EXAMPLE)
        project["edges"].append(dict(project["edges"][0], id="parallel"))
        with self.assertRaises(ValueError):
            audit_site(project, "T1")

    def test_temperature_belongs_to_the_breaker_board_in_the_study_and_catalogue(self):
        project = load_project(EXAMPLE)
        nodes = {n["id"]: n for n in project["nodes"]}
        nodes["S1"]["data"].update(ac_cmin=1, ac_cmax=1, ac_x_min=0, ac_x_max=0,
                                   ac_r_min=400 / (sqrt(3) * 2000), ac_r_max=400 / (sqrt(3) * 1100))
        nodes["Q1"]["data"] = next(dict(r["data"]) for r in supplied_profiles()
                                   if r["data"].get("order_code") == "A9F84363")
        remote = nodes["T1"]["data"]
        remote["arc_flash"].update(electrode="VCB", gap_mm=32)
        remote["board_temperature_c"] = 90
        upstream = dict(id="T0", kind="board", name="Avgangsfelt", x=120, y=100,
                        data={"board_temperature_c": 25})
        project["nodes"].append(upstream)
        to_breaker = next(e for e in project["edges"] if e["target"] == "Q1")
        to_breaker["source"] = "T0"
        project["edges"].append(dict(id="internal", source="S1", target="T0", data={"kind": "wire"}))
        cable = next(e for e in project["edges"] if e["target"] == "T1")
        cable["data"].update(kind="cable", length=1, x_ohm_km=0, ac_r_hot=.1, ac_r_cold=.09,
                             ac_cable_ref="Syntetisk prøvestrekning", ambient_temp=90, conductor_temperature=105)

        def read():
            result = next(s for s in study(project)["sites"] if s["id"] == "T1")
            audit = audit_site(project, "T1")
            return result["cases"], audit

        cases, audit = read()
        self.assertEqual(audit.board_temperature, 25)
        self.assertTrue(any(c["id"].startswith("transition_") and c["duration_s"] == .01 for c in cases))
        qualifies = [r["article"] for r in audit.rows if r["times"] and "CA908024E" in r["catalogue_source"]]
        self.assertIn("A9F84363", qualifies)
        self.assertGreater(len(qualifies), 1)
        upstream["data"]["board_temperature_c"] = 80
        cases, audit = read()
        self.assertTrue(all(c["duration_s"] is None for c in cases))
        self.assertFalse(any(c["id"].startswith("transition_") for c in cases))
        self.assertEqual(audit.board_temperature, 80)
        self.assertFalse(any(r["times"] for r in audit.rows if r["article"] in qualifies))

        # A feeder to the breaker separates it from the upstream switchboard.
        to_breaker["data"] = dict(cable["data"])
        cases, audit = read()
        self.assertIsNone(audit.board_temperature)
        self.assertTrue(any(c["duration_s"] == .01 for c in cases))
        self.assertTrue(next(r["times"] for r in audit.rows if r["mounted"]))
