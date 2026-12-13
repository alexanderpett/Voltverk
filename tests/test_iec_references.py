"""IEC chart aids must never become actual product or fault-time evidence."""
from copy import deepcopy
from pathlib import Path
import tkinter as tk
import unittest

from coordination_ui import CoordinationWindow
from fault_trip_evidence import assess_fault
from mcb_characteristic import test_points as declared_points
from overload import conventional_trip
from project import load_project
from protection_curves import comparison_currents, curve_evidence, margin_at
from protection_picker import characteristic_data
from time_current import resolve_device
from vern_reference import display_points, point_title, reference_profiles


PROFILES = {r["id"]: r for r in reference_profiles()}


class ReferenceGates(unittest.TestCase):
    def test_full_reference_catalogue_has_only_visual_intervals(self):
        self.assertEqual(len(PROFILES), 65)
        for uid, row in PROFILES.items():
            with self.subTest(uid=uid):
                data = row["data"]
                curve = curve_evidence(data, "AC1")
                self.assertEqual(len(curve.reference_windows), 3)
                self.assertFalse(curve.thresholds or curve.bands or curve.limits or curve.transitions)
                self.assertFalse(declared_points(data))
                self.assertFalse(comparison_currents(curve, curve))
                self.assertEqual(margin_at(curve, curve, 150).status, "unavailable")
                for point in curve.mcb_tests:
                    self.assertIsNone(curve.band_at(point.current_a))
                context = dict(system="AC1", voltage_v=230, frequency_hz=50)
                self.assertIsNone(assess_fault(data, context, data["rating"] * 10, "LN").upper_s)
                self.assertIsNone(conventional_trip(data, **context).current_a)
                self.assertFalse(curve_evidence(data, "DC").mcb_tests)
                self.assertFalse(display_points(dict(data, curve_invalidated_by=["rating"])))

    def test_gg_fuse_conventional_and_short_time_gates(self):
        curve = curve_evidence(PROFILES["IEC-gG-16"]["data"], "AC3")
        self.assertEqual([(p.current_a, p.lower_s, p.upper_s) for p in curve.mcb_tests],
                         [(20, 3600, None), (25.6, None, 3600), (33, 10, None), (65, None, 5),
                          (85, .1, None), (150, None, .1)])
        self.assertEqual(curve.reference_windows, ((20, 65, 10, 3600), (33, 65, 5, 10), (33, 150, .1, 5)))
        for rating, hours in ((63, 1), (80, 2), (160, 2), (200, 3), (400, 3), (500, 4)):
            self.assertEqual(display_points(PROFILES[f"IEC-gG-{rating}"]["data"])[0].lower_s, hours * 3600)

    def test_c16_cold_screening_omits_warm_current_from_hatching(self):
        data = PROFILES["IEC-MCB-C16"]["data"]
        curve = curve_evidence(data)
        self.assertEqual([(p.current_a, p.lower_s, p.upper_s) for p in curve.mcb_tests[-2:]],
                         [(80, .1, None), (160, None, .1)])
        self.assertEqual(curve.reference_windows,
                         ((18.08, 40.8, 60, 3600), (18.08, 160, 1, 60), (40.8, 160, .1, 1)))
        self.assertIn("Varmt", curve.mcb_tests[1].condition)
        for context in (dict(voltage_v=690, frequency_hz=50), dict(voltage_v=400, frequency_hz=400)):
            scoped = characteristic_data(data, dict(context, system="AC3"))
            self.assertFalse(curve_evidence(scoped, "AC3").mcb_tests)

    def test_sparse_mcb_is_hypothetical_and_cannot_override_other_products(self):
        bare = dict(device_class="Automatsikring", rating=16, characteristic="C", operating_system="AC")
        before = deepcopy(bare)
        curve = curve_evidence(bare, "AC1")
        self.assertEqual(point_title(curve.mcb_tests), "Antatt IEC-referanse")
        self.assertTrue(curve.reference_windows)
        self.assertEqual(bare, before)
        self.assertFalse(declared_points(bare))
        for incompatible in (dict(device_class="Jordfeilautomat"), dict(device_class="Effektbryter"),
                             dict(product_standard="IEC 60947-2"), dict(icn_standard="EN 61009-1"),
                             dict(adjustable_ir=True), dict(operating_system="DC"), dict(rating=160),
                             dict(_curve_warning="Ugyldig"), dict(curve_invalidated_by=["rating"])):
            self.assertFalse(display_points(dict(bare, **incompatible), "AC1"))
        saved, _ = resolve_device(PROFILES["IEC-gG-16"], [])
        self.assertEqual(len(display_points(saved)), 6)


class ReferenceViewer(unittest.TestCase):
    def setUp(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.root = root
        self.addCleanup(root.destroy)

    def test_fuse_and_c16_viewer_displays_gates_without_interpolating(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "Automatsikring-C16.voltverk"
        for uid, label, upper, probe in (("IEC-gG-16", "G4", "150", "92"),
                                         ("IEC-MCB-C16", "I5", "160", "130")):
            model = load_project(path)
            node = next(n for n in model["nodes"] if n["id"] == "Q1")
            node["data"] = deepcopy(PROFILES[uid]["data"])
            w = CoordinationWindow(self.root, model, ("node", "Q1"), [])
            self.root.update()
            w._draw()
            self.assertTrue(w.canvas.find_withtag("iec-reference"))
            self.assertTrue(w.canvas.find_withtag("iec-notice"))
            self.assertFalse(w.canvas.find_withtag("band-fill"))
            self.assertEqual(w.test_table.set(label, "amp"), upper)
            w.cut.set(probe)
            w._probe_update()
            w._draw()
            self.assertIn("ingen dokumentert brytetid", w.probe_result.get())
            w.cancel()

    def test_dc_thresholds_and_typical_values_remain_discrete(self):
        from vern_electronic import electronic_profiles

        items = list(electronic_profiles())
        for uid, label, probe in (("phoenix-2905744-4A", "SC", "5,2"),
                                  ("abb-2CDE601102R0110-4A", "T1", "4,2"),
                                  ("abb-2CDE601101R2004", "OL", "4,4")):
            model = load_project(Path(__file__).resolve().parents[1] / "examples" / "Automatsikring-C16.voltverk")
            node = next(n for n in model["nodes"] if n["id"] == "Q1")
            profile = next(r for r in items if r["id"] == uid)
            node["data"] = dict(profile["data"], tag="Q1")
            model["nodes"][0]["data"] = dict(tag="S1", voltage=24, system="DC", source_type="dc")
            model["nodes"][1]["data"] = dict(tag="T1", capacity=24, existing_a=0)
            model["nodes"][-1].update(name="Styrestrøm", kind="load", data=dict(tag="L1", kw=.048))
            model["edges"][-1]["data"] = dict(kind="cable", area=2.5, iz=20, length=10)
            model["settings"] = dict(defaults=dict(system="DC", voltage=24))
            w = CoordinationWindow(self.root, model, ("node", node["id"]), items)
            self.root.update()
            w._draw()
            w.cut.set(probe)
            w._probe_update()
            w._draw()
            self.assertFalse(w.canvas.find_withtag("band-fill") or w.canvas.find_withtag("iec-reference"))
            if label == "T1":
                # A custom label on a DC threshold must not enable IEC shading.
                first = deepcopy(node["data"])
                first["dc_trip_points"][0]["label"] = "I1"
                curve = curve_evidence(first, "DC")
                self.assertFalse(curve.reference_windows)
                self.assertIn("DC", point_title(curve.mcb_tests, curve.system))
            if label == "OL":
                self.assertIn("Typisk overlasttid · 3 s", w.probe_result.get())
                self.assertEqual(w.test_table.set(label, "time"), "3")
            else:
                self.assertIn("først over", w.probe_result.get())
                self.assertEqual(w.test_table.set(label, "amp"), "> " + probe)
                self.assertTrue(w.canvas.find_withtag("above-threshold"))
                self.assertIn("kanalens", w.setting_hint.cget("text"))
            w.cancel()
