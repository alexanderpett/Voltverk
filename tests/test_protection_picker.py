import os
import tempfile
import unittest
from copy import deepcopy
from math import sqrt
from pathlib import Path
from unittest.mock import patch

from equipment_library import (
    EquipmentDialog,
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
        )
        self.assertEqual([r["id"] for r in rows], ["ABB-S203-C40"])
        screen = Screening(p, q)
        self.assertAlmostEqual(screen.context["load_a"], 10000 / (sqrt(3) * 400 * 0.9))
        self.assertEqual(
            labels(screen.assess(installed)),
            ("Innen krav", "Under bånd", "Innen grense"),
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

    def test_original_and_stricter_criteria_and_invalidation(self):
        p, q, c, installed, profiles = fixture()
        c.update(time_override=0.05, time_reason="Personell")
        self.assertEqual(Screening(p, q).assess(installed)[0].label, "Overskrider")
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
        self.assertEqual(screen.assess(candidate)[0].label, "Betinget")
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
        # Also guard traversal when another graph provider delivers oriented loops.
        p["edges"][-1].update(source="load", target="q")
        with (
            patch("engineering.active_edges", return_value=p["edges"]),
            patch("protection_picker.active_edges", return_value=p["edges"]),
        ):
            self.assertTrue(circuit_context(p, ("node", "q"), rows=[])["coupled"])
            self.assertEqual(
                Screening(p, q, rows=[]).assess(installed)[0].label, "Koblet nett"
            )


@unittest.skipUnless(
    os.name == "nt" or os.environ.get("DISPLAY"), "native Tk display required"
)
class PickerViewTests(unittest.TestCase):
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
            self.assertEqual(
                tuple(ui.tree["columns"]), ("make", "amp", "time", "motor", "drift")
            )
            self.assertEqual(ui.tree.set(ui.current()["id"], "time"), "Innen krav")
            ui.filters["poles"].set("3")
            ui.filters["curve"].set("C")
            ui.filters["rating"].set("6")
            ui.filters["make"].set("ABB")
            root.update()
            self.assertEqual(list(ui.rows), ["ABB-S203-C6"])
            self.assertEqual(ui.tree.set(ui.current()["id"], "drift"), "For liten")
            self.assertIn("16", ui.info.get("1.0", "end"))
            ui.use()
            self.assertEqual(ui.result["id"], "ABB-S203-C6")
            self.assertEqual(p, before)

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
                    ui.tree.set(i, "time") == "Betinget" for i in ("A", "B", "C")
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
