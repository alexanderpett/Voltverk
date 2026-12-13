import os
import tempfile
import unittest
from copy import deepcopy
from math import sqrt
from pathlib import Path
from unittest.mock import patch

from equipment_library import (
    EquipmentDialog,
    PROTECTIVE_KINDS,
    curve_bases,
    curve_basis_text,
    Library,
    apply_equipment,
    filter_profiles,
    supplied_profiles,
)
from protection_picker import Screening, invalidate_replaced_time_bindings
from test_ac_fault import network
from time_current import circuit_context


def fixture():
    p = network()
    q = p["nodes"][1]
    profiles = {r["id"]: r for r in supplied_profiles()}
    q["data"] = apply_equipment(q, profiles["ABB-S203-C40"])
    p["nodes"][0]["data"]["frequency"] = 50
    m = p["nodes"][-1]
    p["nodes"] = [p["nodes"][0], q, m]
    p["edges"] = p["edges"][:2]
    p["edges"][1]["target"] = m["id"]
    m["kind"] = "motor"
    m["data"].update(
        kw=10,
        pf=0.9,
        start_ref="Måling",
        start_case="Normal",
        start_current_a=100,
        start_duration_s=2,
    )
    cable = p["edges"][1]["data"]
    cable.update(
        time=0.08,
        time_ref="Dok. total tid",
        time_limit=0.1,
        time_rule_ref="Prosjekt",
        time_fault_kind="external",
        time_device_id=q["id"],
        time_case="Normal",
    )
    installed = dict(
        id="@mounted", kind=q["kind"], name=q["name"], data=q["data"], installed=True
    )
    return p, q, cable, installed, profiles


def labels(results):
    return tuple(v.label for v in results)


class CandidateTests(unittest.TestCase):
    def test_catalogue_filters_and_selected_scenario(self):
        p, q, c, installed, profiles = fixture()
        rows = filter_profiles(
            profiles.values(),
            kind="breaker",
            poles="3",
            curve="C",
            make="ABB",
            rating="40",
            model="S203-C40",
        )
        self.assertEqual([r["id"] for r in rows], ["ABB-S203-C40"])
        screen = Screening(p, q)
        self.assertAlmostEqual(screen.context["load_a"], 10000 / (sqrt(3) * 400 * 0.9))
        self.assertEqual(
            labels(screen.assess(installed)),
            ("Uavklart", "Under bånd", "Innen grense"),
        )
        replacement = profiles["ABB-S203-C6"]
        self.assertEqual(
            labels(screen.assess(replacement)),
            ("Uavklart", "Over magn. terskel", "For liten"),
        )
        p["settings"]["scenario"] = "Reserve"
        self.assertEqual(
            labels(Screening(p, q).assess(installed)),
            ("Uavklart", "Mangler start", "Innen grense"),
        )

    def test_endpoint_requires_all_active_conductor_fault_types(self):
        p, q, _, _, _ = fixture()
        screen = Screening(p, q)
        cable = p["edges"][1]["id"]
        common = dict(scope="edge", id=cable, key="endpoint_protection", status="pass",
                      time_status="pass", device_id=q["id"], connection_confirmed=True,
                      required_fault_types=["LL", "3P"], detail="Oppfylt ved kabelende.")
        rows = [dict(common, fault_type=k) for k in ("LL", "3P")]
        screen.endpoint_rows = rows
        self.assertEqual(screen._endpoint_summary(rows).label, "Innen krav")
        self.assertEqual(screen._endpoint_summary(rows[:1]).label, "Uavklart")
        self.assertEqual(screen._endpoint_summary([rows[0], dict(rows[1], device_id="annet")]).label, "Uavklart")
        self.assertEqual(screen._endpoint_summary([rows[0], dict(rows[1], connection_confirmed=False)]).label, "Uavklart")
        self.assertEqual(screen._endpoint_summary([rows[0], dict(rows[1], status="fail")]).label, "Avvik")
        screen.endpoint_rows = rows[:1]
        self.assertEqual(screen._endpoint_summary(rows[:1]).label, "Uavklart")

    def test_curve_basis_distinguishes_models_bands_and_type_test_points(self):
        _, _, _, _, profiles = fixture()
        row = profiles["ABB-S203-C40"]
        self.assertEqual(curve_bases(row["data"])[0], "Produktkurve")
        self.assertIn("Prøvepunkter I1–I5", curve_bases(row["data"]))
        self.assertEqual([row], filter_profiles([row], basis="Prøvepunkter I1–I5"))
        text = curve_basis_text(row["data"])
        self.assertTrue(all(mark in text for mark in ("I1", "I2", "I3", "I4", "I5", "Kilder", " A", " s")))
        model = profiles["Schneider Electric-C063N350FM"]["data"]
        self.assertEqual(curve_bases(model)[0], "Innstillingsmodell")
        self.assertNotIn("Innstillingsmodell", curve_bases(dict(model, order_code="UKJENT")))
        undocumented = dict(curve_points=[[2, 1, 5], [4, .4, 1]], curve_ref=" ", rating=5)
        self.assertEqual(curve_bases(undocumented), ("Uavklart",))

    def test_replacement_clears_archived_curve_definition_even_without_profile_field_list(self):
        from protection_curves import curve_evidence
        _, node, _, _, profiles = fixture()
        # Older drawings may lack the record of fields inherited from a product profile.
        node["data"] = {**profiles["SE-A9F74116"]["data"], "tag": "Q51",
                        "i5_a": 156, "i5_ref": "Prøvebevis for tidligere vern"}
        self.assertEqual(node["data"]["curve_time_kind"], "clearing")
        data = apply_equipment(node, profiles["ABB-S203-C40"])
        self.assertEqual(data["tag"], "Q51")
        self.assertNotIn("i5_ref", data)
        self.assertEqual(data.get("product_standard"), profiles["ABB-S203-C40"]["data"].get("product_standard"))
        self.assertEqual(curve_evidence(data, "AC3").bands[0].kind, "trip")

    def test_replacement_requires_its_own_confirmation_of_dc_pole_wiring(self):
        _, q, _, _, profiles = fixture()
        dc = deepcopy(next(r for r in profiles.values() if r["data"].get("operating_system") == "DC"))
        q["data"].update(dc_trip_voltage=24, dc_connection_ref="Forrige tavle", dc_trip_max_a=500)
        dc["data"].update(dc_connection_ref="Polkobling på et annet anlegg")
        result = apply_equipment(q, dc)
        self.assertNotIn("dc_connection_ref", result)
        self.assertNotIn("dc_trip_max_a", result)
        self.assertNotIn("dc_trip_voltage", result)

    def test_distinct_sources_for_rcbo_residual_dc_and_standard_references(self):
        _, _, _, _, profiles = fixture()
        rcbo = profiles["Schneider Electric-A9D32616"]
        rcd = profiles["Schneider Electric-A9R51240"]
        abb = profiles["ABB-2CSR256140R1164"]
        self.assertEqual(curve_bases(rcbo["data"]), ("Jordfeilprøver", "Utløseterskler"))
        self.assertEqual(curve_bases(rcd["data"]), ("Jordfeilprøver",))
        self.assertEqual(curve_bases(abb["data"]), ("Produktkurve", "Utløseterskler"))
        self.assertEqual([rcbo, rcd], filter_profiles([rcbo, rcd, abb], basis="Jordfeilprøver"))
        self.assertEqual([rcbo, abb], filter_profiles([rcbo, rcd, abb], basis="Utløseterskler"))
        text = curve_basis_text(rcbo["data"])
        self.assertIn("30 mA", text)
        self.assertIn("0,3 s", text)
        self.assertIn(rcbo["data"]["residual_ref"], text)
        dc = filter_profiles(profiles.values(), basis="Elektronisk utkobling")
        self.assertEqual(len(dc), 75)
        self.assertTrue(all(p["data"]["operating_system"] == "DC" for p in dc))
        refs = filter_profiles(profiles.values(), basis="IEC-referanse")
        self.assertEqual(len(refs), 65)
        self.assertEqual({p["data"]["characteristic"] for p in refs}, {"B", "C", "D", "gG"})

    def test_published_coverage_matches_supplied_profiles(self):
        from collections import Counter, defaultdict
        from equipment_library import device_class
        counts = defaultdict(Counter)
        with tempfile.TemporaryDirectory() as tmp:
            rows = supplied_profiles(Path(tmp) / "fresh.sqlite")
        for row in rows:
            if row["kind"] not in PROTECTIVE_KINDS:
                continue
            bases = curve_bases(row["data"])
            total = counts[row["data"]["manufacturer"], device_class(row)]
            total["profiles"] += 1
            total[bases[0]] += 1
            total["tests"] += int("Prøvepunkter I1–I5" in bases)
        fields = ("profiles", "Produktkurve", "Innstillingsmodell", "Prøvepunkter I1–I5",
                  "Jordfeilprøver", "Elektronisk utkobling", "IEC-referanse", "tests")
        for count in counts.values():
            self.assertEqual(count["profiles"], sum(count[key] for key in fields[1:-1]))
        counts["Sum", ""] = sum(counts.values(), Counter())
        expected = {family: tuple(count[k] for k in fields) for family, count in counts.items()}
        guide = (Path(__file__).resolve().parents[1] / "docs" / "verndekning.md").read_text(encoding="utf-8")
        published = {}
        for line in guide.splitlines():
            if line.startswith("| "):
                make, family, *values = (cell.strip().strip("*") for cell in line.strip("|").split("|"))
                if make != "Fabrikat":
                    published[make, family] = tuple(map(int, values))
        self.assertEqual(published, expected)

    def test_original_and_stricter_criteria_and_invalidation(self):
        p, q, c, installed, profiles = fixture()
        c.update(time_override=0.05, time_reason="Personell")
        screen = Screening(p, q)
        self.assertEqual(screen.documented_time(installed, q["data"]).label, "Overskrider")
        self.assertEqual(screen.assess(installed)[0].label, "Uavklart")
        invalidate_replaced_time_bindings(
            p, q, dict(q["data"], description="Kommentar")
        )
        self.assertEqual(c["time_device_id"], q["id"])
        changed = apply_equipment(q, profiles["ABB-S203-C6"])
        invalidate_replaced_time_bindings(p, q, changed)
        self.assertNotIn("time_device_id", c)
        self.assertEqual(c["time_ref"], "Dok. total tid")
        q["data"] = changed
        self.assertEqual(Screening(p, q).assess(installed)[0].label, "Uavklart")

    def test_unverified_application_and_changed_setting(self):
        p, q, c, installed, profiles = fixture()
        candidate = deepcopy(profiles["ABB-S203-C40"])
        candidate.update(id="dc")
        candidate["data"]["operating_system"] = "DC"
        self.assertEqual(
            set(labels(Screening(p, q).assess(candidate))), {"Feil system"}
        )
        self.assertEqual(
            set(labels(Screening(p, q).assess(profiles["ABB-S201-C40"]))), {"Polavvik"}
        )
        q["data"].update(adjustable_ir=True, ir_a=40)
        invalidate_replaced_time_bindings(p, q, dict(q["data"], ir_a=32))
        self.assertNotIn("time_device_id", c)

    def test_documented_candidate_is_lazy_conditional_and_nonmutating(self):
        p, q, c, installed, profiles = fixture()
        c.update(
            time_method="certified_range",
            time_source_ref="Kontinuerlig område",
            time_fault_kind="3P",
        )
        candidate = deepcopy(profiles["ABB-S203-C40"])
        candidate["id"] = "test-dokument"
        candidate["data"].update(
            bound_fault_kind="3P",
            bound_system="AC3",
            bound_setting_a=40,
            bound_voltage=400,
            bound_hz=50,
            bound_i_min=1000,
            bound_i_max=5500,
            bound_t_s=0.07,
            bound_ref="Dok. 1",
            bound_conditions="Kurve ved 50 Hz",
        )
        before = deepcopy(p)
        screen = Screening(p, q)
        self.assertEqual(screen.assess(candidate, full=False)[0].label, "Beregner…")
        self.assertEqual(screen.documented_time(candidate, screen.candidate(candidate)).label, "Betinget")
        self.assertEqual(screen.assess(candidate)[0].label, "Uavklart")
        self.assertEqual(p, before)
        other = deepcopy(candidate)
        other["id"] = "annen-Ir"
        other["data"]["bound_setting_a"] = 32
        self.assertEqual(screen.assess(other)[0].label, "Uavklart")

    def test_parallel_feeds_and_unexpected_oriented_cycle_are_bounded(self):
        p, q, c, installed, profiles = fixture()
        p["edges"].append(
            dict(id="tie", source="s", target="load", data=dict(kind="wire"))
        )
        ctx = circuit_context(p, ("node", q["id"]))
        self.assertTrue(ctx["coupled"])
        self.assertEqual(
            set(labels(Screening(p, q).assess(installed))), {"Koblet nett"}
        )
        # The real scenario traversal must terminate safely on an oriented cycle.
        p["edges"][-1].update(source="load", target="q")
        self.assertTrue(circuit_context(p, ("node", "q"), rows=[])["coupled"])
        self.assertEqual(Screening(p, q, rows=[]).assess(installed)[0].label, "Koblet nett")


    def test_breaking_capacity_matches_conditions_and_fault_type(self):
        from protection_picker import capacity_applies
        self.assertTrue(capacity_applies("380–415 V AC, 50/60 Hz", 400, "AC3", 60, 3))
        self.assertFalse(capacity_applies("380–415 V AC, 50/60 Hz", 400, "AC3", None, 3))
        self.assertTrue(capacity_applies("230/400 V AC", 230, "AC1", 50, 1))
        self.assertFalse(capacity_applies("230/400 V AC", 400, "AC1", 50, 1))
        self.assertFalse(capacity_applies("250 V DC, kobling iht. s. 66", 250, "DC", None, 2))
        p, q, _, installed, _ = fixture()
        screen = Screening(p, q)
        screen.context.update(ik_max_for_breaking=True, ik_max_a=6000, voltage_v=400)
        self.assertEqual(screen.breaking(installed).label, "6 kA · OK")
        screen.context["ik_max_a"] = 7000
        self.assertEqual(screen.breaking(installed).label, "6 kA · for lav")
        electronic = next(r for r in supplied_profiles() if r["data"].get("order_code") == "C063N350FM")
        screen.context.update(ik_max_a=33000, voltage_v=690, frequency_hz=60)
        self.assertEqual(screen.breaking(electronic).label, "30 kA · for lav")
        screen.context["voltage_v"] = 400
        self.assertEqual(screen.breaking(electronic).label, "50 kA · OK")
        screen.context["frequency_hz"] = 400
        self.assertEqual(screen.breaking(electronic).label, "Sjekk vilkår")
        screen.context["ik_max_for_breaking"] = False
        self.assertEqual(screen.breaking(installed).label, "Mangler Ik")

    def test_breaking_checks_each_terminal_fault_against_its_own_rating(self):
        from test_endpoint_protection import circuit

        # Ik3 = 3.834 kA. Vary the loop impedance so the largest current
        # is sometimes within duty while the smaller current exceeds it.
        for loop, r, x, icn, icn1, largest, expected in (
            ("LN", .10, .05, 6, 1, "3P", "1 kA · for lav"),
            ("LN", .04, .02, 3, 6, "LN", "3 kA · for lav"),
            ("LPE", .10, .05, 6, 1, "3P", "1 kA · for lav"),
            ("LN", .10, .05, 6, None, "3P", "Uavklart"),
            ("LN", .10, .05, 6, 3, "3P", "OK"),
        ):
            with self.subTest(loop=loop, largest=largest, icn=icn, icn1=icn1):
                p = circuit("AC3")
                source, q = p["nodes"][:2]
                source["data"].update(loop_kind=loop, loop_r_min=r, loop_x_min=x)
                q["data"] = dict(poles=3, operating_system="AC", rating=16,
                                 icn_ka=icn, icn_standard="EN 60898-1", icn_voltage="400 V AC",
                                 icn_ref="Synthetic 3P test", icn1_ka=icn1,
                                 icn1_voltage="230 V AC", icn1_ref="Synthetic per-pole test")
                screen = Screening(p, q)
                self.assertEqual(screen.context["ik_max_kind"], largest)
                result = screen.breaking({"installed": True})
                if expected == "OK":
                    self.assertTrue(result.label.endswith("· OK"))
                else:
                    self.assertEqual(result.label, expected)
                self.assertIn("3P", result.reason)
                self.assertIn(loop, result.reason)

    def test_catalogue_conditions_and_sources_for_screening(self):
        p, q, _, installed, _ = fixture()
        for hz, volts, operating, expected in (
            (400, 400, "AC", "Sjekk vilkår"), (50, 690, "AC", "Sjekk vilkår"),
            (50, 400, "AC1", "Feil system"), (50, 400, "?", "Uavklart"),
        ):
            screen = Screening(p, q)
            q["data"]["operating_system"] = operating
            screen.context.update(system="AC3", frequency_hz=hz, voltage_v=volts, ik_max_a=5000, ik_max_for_breaking=True)
            self.assertEqual(screen.assess(installed)[1].label, expected)
            self.assertEqual(screen.breaking(installed).label, expected)
        q["data"].update(operating_system="AC", icn_ref="  ", curve_ref="  ")
        screen = Screening(p, q)
        screen.context.update(ik_max_a=5000, ik_max_for_breaking=True)
        self.assertEqual(screen.breaking(installed).label, "Uavklart")
        self.assertEqual(screen.assess(installed)[1].label, "Uavklart")

    def test_two_pole_alternative_needs_confirmation_and_correct_per_pole_duty(self):
        p, q, _, _, profiles = fixture()
        source = profiles["ABB-S201-B16"]
        q["data"] = apply_equipment(q, source)
        screen = Screening(p, q)
        screen.context.update(system="AC1", fault_type="LN", voltage_v=400/sqrt(3), ik_max_a=5000,
                              frequency_hz=50, ik_max_for_breaking=True)
        candidate = profiles["ABB-S202-B16"]
        breaking = screen.breaking(candidate)
        self.assertIn("Icn1", breaking.reason)
        self.assertIn("avklar", breaking.label)
        self.assertEqual(screen.suitability(candidate, screen.assess(candidate), breaking).label, "Bekreft kobling")
        screen.context["ik_max_a"] = 7000
        self.assertIn("for lav", screen.breaking(candidate).label)

    def test_candidate_overload_covers_every_protected_cable_and_uses_proposed_device(self):
        p, q, c, mounted, profiles = fixture()
        c.update(area=6, iz=50, i2_factor=1.45, i2_rule_ref="Krav A")
        p["nodes"].append(dict(id="last2", name="Last 2", kind="load", x=0, y=0, data=dict(kw=1, pf=.9)))
        p["edges"].append(dict(id="W2", source=q["id"], target="last2", name="Lysavgang",
                               data=dict(kind="cable", area=6, iz=50, i2_factor=1, i2_rule_ref="Strengere lyskrav")))
        before = deepcopy(p)
        screen = Screening(p, q)
        actual = screen.assess_with_overload(mounted)[3]
        self.assertEqual(actual.label, "Avvik")
        self.assertIn("Lysavgang", actual.reason.splitlines()[0])
        self.assertIn("I₂ 58 A · tillatt I₂ 50 A", actual.reason)
        self.assertIn("Strengere lyskrav", actual.reason)
        proposed = profiles["ABB-S203-C32"]
        self.assertEqual(screen.assess_with_overload(proposed, full=False)[3].label, "Beregner…")
        self.assertEqual(screen.assess_with_overload(proposed)[3].label, "Innen krav")
        self.assertIn("I₂ 46,4 A", screen.assess_with_overload(proposed)[3].reason)
        self.assertEqual(p, before)
        del c["i2_rule_ref"]
        self.assertEqual(Screening(p, q).assess_with_overload(proposed)[3].label, "Uavklart")
        c.update(i2_rule_ref="Krav A", skip_i2=True)
        self.assertEqual(Screening(p, q).assess_with_overload(proposed)[3].label, "Uavklart")

    def test_product_change_keeps_the_installations_standard_including_legacy_profiles(self):
        p, q, cable, _, profiles = fixture()
        p["settings"]["defaults"] = {"standard_profile": "offshore"}
        local = dict(standard_profile="quarters", i2_factor=1, i2_rule_ref="BK 2.1", i2_standard="NEK 400")
        q["data"].update(**local, equipment_profile_fields=["standard_profile", "i2_factor", "i2_rule_ref"])
        cable.update(area=6, iz=42)
        candidate = deepcopy(profiles["ABB-S203-C32"])
        candidate["data"].update(standard_profile="offshore", i2_factor=2, i2_rule_ref="Annet anlegg",
                                 i2_standard="IEC 61892", skip_i2=True)
        data = apply_equipment(q, candidate)
        self.assertEqual({k: data[k] for k in local}, local)
        self.assertFalse(set(local).intersection(data["equipment_profile_fields"]))
        self.assertNotIn("skip_i2", data)
        self.assertEqual(data["icn_standard"], candidate["data"]["icn_standard"])
        result = Screening(p, q).assess_with_overload(candidate)[3]
        self.assertEqual(result.label, "Avvik")
        self.assertIn("BK 2.1", result.reason)
        self.assertNotIn("Annet anlegg", result.reason)
        self.assertIn("NEK 400", result.reason)
        bare = apply_equipment({"kind":"breaker", "data":{}}, candidate)
        self.assertFalse(set(local).intersection(bare))

    def test_replacement_and_manual_rating_edit_invalidate_product_i2(self):
        p, q, _, _, profiles = fixture()
        q["data"].update(i2_a=55, i2_ref="Prøve av dette apparatet", i2_setting_a=40, i2_time_s=3600)
        replaced = apply_equipment(q, profiles["ABB-S203-C32"])
        for key in ("i2_a", "i2_ref", "i2_setting_a", "i2_time_s"):
            self.assertNotIn(key, replaced)
        altered = dict(q["data"], rating=32)
        invalidate_replaced_time_bindings(p, q, altered)
        self.assertNotIn("i2_a", altered)
        self.assertEqual(altered["previous_i2_evidence"]["i2_a"], 55)
        documented = dict(q["data"], ir_a=32, i2_setting_a=32, i2_ref="Prøve ved 32 A")
        invalidate_replaced_time_bindings(p, q, documented)
        self.assertEqual(documented["i2_a"], 55)

    def test_delay_change_detaches_old_time_evidence(self):
        p, q, cable, installed, _ = fixture()
        q["data"].update(tr_s=1, trip_a=300, trip_s=0.2, trip_ref="DC-prøve", bound_device_id=q["id"],
                         bound_ref="Tid ved innstilling én", bound_t_s=.2)
        p["nodes"][-1]["data"]["ex_protection_id"] = q["id"]
        changed = dict(q["data"], tr_s=4)
        invalidate_replaced_time_bindings(p, q, changed)
        self.assertNotIn("bound_device_id", changed)
        self.assertIn("bound_invalidated_by", changed)
        rebound = {**changed, "bound_device_id": q["id"]}
        invalidate_replaced_time_bindings(p, {**q, "data": changed}, rebound)
        self.assertNotIn("bound_invalidated_by", rebound)
        self.assertNotIn("trip_s", changed)
        self.assertEqual(changed["previous_trip_evidence"]["trip_ref"], "DC-prøve")
        self.assertNotIn("ex_protection_id", p["nodes"][-1]["data"])
        self.assertNotIn("time_device_id", cable)

@unittest.skipUnless(
    os.name == "nt" or os.environ.get("DISPLAY"), "native Tk display required"
)
class PickerViewTests(unittest.TestCase):
    def test_archived_device_and_local_profile_remain_selectable_after_catalogue_cleanup(self):
        import tkinter as tk

        root = tk.Tk()
        self.addCleanup(root.destroy)
        project, node, _, _, _ = fixture()
        retired_id = "Siemens-5SU1326-6FP06"
        node["data"] = {
            "manufacturer": "Siemens", "model": "5SU1326-6FP06", "order_code": "5SU1326-6FP06",
            "equipment_profile_id": retired_id, "equipment_ref": "Arkivert referanse",
            "operating_system": "AC", "device_class": "Jordfeilautomat", "poles": 2, "rating": 6,
        }
        before = deepcopy(project)
        with tempfile.TemporaryDirectory() as tmp:
            library = Library(Path(tmp) / "test.sqlite")
            local = library.save(dict(id="user-q1", kind="breaker", name="Prosjektvern Q1",
                                      data=dict(node["data"], manufacturer="Lokalt", model="Prosjektvern Q1")))
            ui = EquipmentDialog(root, library, "breaker", node, None, True, project)
            ui.filters["model"].set("5SU1326-6FP06")
            root.update()
            mounted = ui.current()
            self.assertTrue(mounted["installed"])
            self.assertNotIn(retired_id, ui.rows)
            self.assertEqual(mounted["data"]["equipment_ref"], "Arkivert referanse")
            self.assertEqual(ui.tree.set(mounted["id"], "basis"), "Merkedata")
            ui.filters["model"].set("Prosjektvern Q1")
            root.update()
            self.assertEqual(list(ui.rows), [local["id"]])
            ui.use()
            self.assertEqual(ui.result["id"], local["id"])
            self.assertEqual(project, before)

    def test_filter_select_and_inspect_without_changing_project(self):
        import tkinter as tk

        root = tk.Tk()
        self.addCleanup(root.destroy)
        p, q, c, installed, profiles = fixture()
        before = deepcopy(p)
        with tempfile.TemporaryDirectory() as tmp:
            ui = EquipmentDialog(
                root, Library(Path(tmp) / "test.sqlite"), "breaker", q, None, True, p
            )
            root.update()
            ui.win.geometry("1200x585")
            root.update()
            self.assertGreaterEqual(ui.use_button.winfo_height(), ui.use_button.winfo_reqheight())
            self.assertEqual(
                tuple(ui.tree["columns"]),
                ("fit", "basis", "make", "class", "unit", "poles", "amp", "drift", "overload", "motor", "time", "breaking")
            )
            self.assertEqual(ui.tree.set(ui.current()["id"], "time"), "Uavklart")
            ui.detail_mode.set("Overlastbeskyttelse")
            ui.details()
            self.assertIn("I₂ 58 A", ui.info.get("1.0", "end"))
            self.assertEqual(ui.tree.set(ui.current()["id"], "overload"), "Uavklart")
            ui.detail_mode.set("Registrert tidsgrunnlag")
            ui.details()
            self.assertIn("Innen krav", ui.info.get("1.0", "end"))
            ui.detail_mode.set("Alle kriterier")
            ui.filters["poles"].set("3")
            ui.filters["curve"].set("C")
            ui.filters["rating"].set("6")
            ui.filters["make"].set("ABB")
            ui.filters["model"].set("S203-C6")
            root.update()
            self.assertEqual(list(ui.rows), ["ABB-S203-C6"])
            self.assertEqual(ui.tree.set(ui.current()["id"], "drift"), "For liten")
            self.assertIn("16", ui.info.get("1.0", "end"))
            ui.filters["basis"].set("Prøvepunkter I1–I5")
            ui.pages.select(2)
            root.update()
            self.assertEqual(list(ui.rows), ["ABB-S203-C6"])
            self.assertEqual(ui.tree.set("ABB-S203-C6", "basis"), "Produktkurve")
            self.assertEqual(len(ui.test_table.get_children()), 5)
            ui.test_table.selection_set(ui.test_table.get_children()[-1])
            root.update()
            self.assertIn("I5", ui.basis_view.get("1.0", "end"))
            self.assertEqual(ui.tree.set("ABB-S203-C6", "fit"), "Avvik")
            ui.fit_filter.set("Innen viste krav")
            ui._show_fit_rows()
            self.assertEqual(ui.tree.get_children(), ())
            ui.fit_filter.set("Avvik")
            ui._show_fit_rows()
            self.assertEqual(ui.tree.get_children(), ("ABB-S203-C6",))
            ui.use()
            self.assertEqual(ui.result["id"], "ABB-S203-C6")
            self.assertEqual(p, before)

    def test_cascading_filters_and_cancellable_coordination_draft(self):
        import tkinter as tk
        root = tk.Tk()
        self.addCleanup(root.destroy)
        p, q, _, _, _ = fixture()
        before = deepcopy(p)
        with tempfile.TemporaryDirectory() as tmp:
            ui = EquipmentDialog(root, Library(Path(tmp) / "test.sqlite"), "breaker", q, None, True, p)
            ui.filters["device_class"].set("Automatsikring DC")
            self.assertEqual(tuple(ui.facet_widgets["make"]["values"]), ("Alle", "Eaton"))
            ui.reset_filters()
            ui.filters["make"].set("ABB")
            ui.filters["model"].set("S203-C6")
            root.update()
            candidate = ui.current()
            self.assertEqual(candidate["id"], "ABB-S203-C6")
            preview = ui.candidate_project(candidate)
            self.assertEqual(preview["nodes"][1]["data"]["rating"], 6)
            preview["nodes"][1]["data"]["description"] = "Nytt utkast"
            with patch("time_current.edit_coordination", return_value=preview):
                ui.coordinate()
            self.assertEqual(p, before)
            ui.win.destroy()
            self.assertIsNone(ui.project_result)
            self.assertEqual(p, before)

    def test_course_cancel_and_desktop_undo_restore_upstream_adjustment(self):
        import tkinter as tk
        from coordination_ui import CoordinationWindow
        from circuit_editor import CircuitEditor
        from main import App
        from project import load_project

        root = tk.Tk()
        self.addCleanup(root.destroy)
        project = load_project(Path(__file__).resolve().parents[1] / "examples" / "Selektivitet.voltverk")
        app = App(root)
        app.switch(deepcopy(project))
        app.select(("node", "Q3"))
        editor = CircuitEditor(root, app.project, ("node", "Q3"))
        root.update()
        def set_upstream(parent):
            dialog = next(w for w in parent.winfo_children() if isinstance(w, CoordinationWindow))
            try:
                dialog._focus_index(1)
                dialog.change_setting("short_delay_s", 0)
                dialog.accept()
            finally:
                if dialog.winfo_exists():
                    dialog.cancel()
        def tsd(p):
            return next(n for n in p["nodes"] if n["id"] == "Q2")["data"]["short_delay_s"]
        root.after(80, lambda: set_upstream(editor))
        editor.adjust_protection()
        self.assertEqual(tsd(editor.session.project), 0)
        editor.cancel()
        self.assertEqual(app.project, project)
        root.after(80, lambda: set_upstream(root))
        app.current_chart()
        self.assertEqual(tsd(app.project), 0)
        self.assertEqual(len(app.history), 1)
        app.undo()
        self.assertEqual(app.project, project)

    def test_documented_rows_update_without_selection_and_cancel_on_filter_close(self):
        import time
        import tkinter as tk
        from threading import Event

        root = tk.Tk()
        self.addCleanup(root.destroy)
        p, q, c, installed, profiles = fixture()
        c.update(
            time_method="certified_range",
            time_source_ref="Kontinuerlig område",
            time_fault_kind="3P",
        )
        before = deepcopy(p)
        with tempfile.TemporaryDirectory() as tmp:
            lib = Library(Path(tmp) / "test.sqlite")
            for name in ("A", "B", "C"):
                row = deepcopy(profiles["ABB-S203-C40"])
                row.update(id=name, name=f"Dokumentert {name}")
                row["data"].update(
                    bound_fault_kind="3P",
                    bound_system="AC3",
                    bound_setting_a=40,
                    bound_voltage=400,
                    bound_hz=50,
                    bound_i_min=1000,
                    bound_i_max=5500,
                    bound_t_s=0.07,
                    bound_ref="Kilde",
                    bound_conditions="Kurve ved 50 Hz",
                )
                lib.save(row)
            ui = EquipmentDialog(root, lib, "breaker", q, None, True, p)

            def drive_until(predicate):
                deadline = time.monotonic() + 3
                while not predicate() and time.monotonic() < deadline:
                    root.update()
                    time.sleep(0.004)
                self.assertTrue(predicate())

            drive_until(
                lambda: all(
                    ui.tree.set(i, "time") == "Uavklart" for i in ("A", "B", "C")
                )
            )
            self.assertTrue(ui.current()["installed"])
            self.assertEqual(p, before)

            # Stop while another batch runs, mimicking a slow real fault study.
            release, started = Event(), Event()
            original = ui.screening.calculate_candidate

            def blocked(row):
                started.set()
                release.wait(2)
                return original(row)

            try:
                with patch.object(
                    ui.screening, "calculate_candidate", side_effect=blocked
                ):
                    ui.reload_catalogue()
                    drive_until(started.is_set)
                    ui.filters["model"].set("finnes ikke")
                    root.update()
                    self.assertEqual(ui.tree.get_children(), ())
                    ui.win.destroy()
                    self.assertIsNone(ui._screening_timer)
                    self.assertIsNone(ui._executor)
            finally:
                release.set()
            self.assertEqual(p, before)
