import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from equipment_library import Library, curve_bases, supplied_profiles
from fault_trip_evidence import assess_fault, documented_ac_breaking_capacity
from protection_picker import Screening, characteristic_data
from test_protection_picker import fixture
from time_current import band_at, resolve_device


class SuppliedCatalogTests(unittest.TestCase):
    def test_breaking_capacity_uses_faulted_pole_and_loop_voltage(self):
        rows = {p["data"].get("model"): p["data"] for p in supplied_profiles()}
        multipole = dict(rows["S203-C16"], icu_ka=15, icu_standard="IEC 60947-2",
                         icu_ref="Synthetic multipole test", icu_voltage="400 V AC")
        single = rows["S201-B16"]
        ctx = dict(system="AC1", voltage_v=400, frequency_hz=50)
        for kind in ("LN", "LPE"):
            with self.subTest(kind=kind):
                self.assertIsNone(documented_ac_breaking_capacity(multipole, ctx, kind))
                self.assertIsNone(assess_fault(multipole, ctx, 200, kind).upper_s)
                self.assertEqual(documented_ac_breaking_capacity(single, dict(ctx, voltage_v=230), kind), 6000)
                individual = dict(multipole, icn1_ka=3, icn1_voltage="230 V AC", icn1_ref="Single-pole test")
                self.assertEqual(documented_ac_breaking_capacity(individual, dict(ctx, voltage_v=230), kind), 3000)
                self.assertNotIn("_curve_warning", characteristic_data(individual, dict(ctx, voltage_v=230, fault_type=kind)))
                self.assertIsNone(documented_ac_breaking_capacity(individual, ctx, kind))
                three_phase = dict(ctx, system="AC3", fault_voltage_v=400 / 3**.5)
                self.assertEqual(documented_ac_breaking_capacity(individual, three_phase, kind), 3000)
                self.assertIsNone(documented_ac_breaking_capacity(individual, dict(three_phase, voltage_v=690,
                                                                                fault_voltage_v=400), kind))
                self.assertIsNone(documented_ac_breaking_capacity(individual, dict(three_phase, fault_voltage_v=None), kind))
        self.assertEqual(documented_ac_breaking_capacity(multipole, dict(ctx, system="AC3"), "LL"), 15000)
        self.assertEqual(documented_ac_breaking_capacity(multipole, dict(ctx, system="AC3"), "3P"), 15000)

    def test_picker_changes_duty_when_switching_faulted_conductors(self):
        project, node, _, installed, _ = fixture()
        screen = Screening(project, node)
        screen.context.update(system="AC1", voltage_v=400, frequency_hz=50, ik_max_a=5000, ik_max_for_breaking=True)
        for kind, label in (("LL", "6 kA · OK"), ("LN", "Uavklart"), ("LPE", "Uavklart")):
            screen.context["fault_type"] = kind
            self.assertEqual(screen.breaking(installed).label, label)
        node["data"].update(icn1_ka=3, icn1_voltage="230 V AC", icn1_ref="Synthetic per-pole test")
        self.assertEqual(screen.breaking(installed).label, "Sjekk vilkår")
        screen.context["voltage_v"] = 230
        self.assertEqual(screen.breaking(installed).label, "3 kA · for lav")
        screen.context["ik_max_a"] = 2000
        self.assertEqual(screen.breaking(installed).label, "3 kA · OK")

    def test_every_supplied_protection_device_has_timing_evidence(self):
        valid = {"Produktkurve", "Innstillingsmodell", "Prøvepunkter I1–I5", "Dokumentert tidsgrense"}
        rows = [r for r in supplied_profiles() if r["kind"] in ("breaker", "motor_protection")]
        self.assertTrue(rows)
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        for row in rows:
            with self.subTest(profile=row["id"]):
                self.assertTrue(valid.intersection(curve_bases(row["data"])))
                self.assertTrue(row["data"]["equipment_ref"])

    def test_european_faz_c_three_pole_trip_band_and_limits(self):
        rows = {p["id"]: p["data"] for p in supplied_profiles()}
        for amps, article in ((6, "278867"), (10, "278869"), (16, "278873"),
                              (20, "278874"), (25, "278875"), (32, "278876")):
            with self.subTest(article=article):
                data = rows["Eaton-" + article]
                self.assertEqual(band_at(data, 2 * amps), (23, 91))
                self.assertEqual(band_at(data, 4 * amps), (2.4, 9.5))
                self.assertIsNone(band_at(data, 1.4 * amps))
                self.assertIsNone(band_at(data, 5 * amps))
                self.assertEqual(data["instantaneous_a"], [5 * amps, 10 * amps])
                self.assertEqual(data["curve_time_kind"], "trip")
                self.assertTrue(data["curve_ref"].endswith("#page=21"))

    def test_retired_catalogue_entries_preserve_local_rows_and_installed_snapshot(self):
        sku = "3VL3720-1AE36-0AA0"
        old_id = "Siemens-" + sku
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "utstyr.sqlite3"
            # Previous versions stored private profiles in SQLite and installed data in drawings.
            local = Library(db).save({"id": "user-study", "name": "Lokalt vern", "kind": "breaker",
                                      "data": {"manufacturer": "Siemens", "order_code": sku, "rating": 200}})
            installed = {"kind": "breaker", "data": {"equipment_profile_id": old_id, "manufacturer": "Siemens",
                         "order_code": sku, "model": "3VL250N ETU20", "rating": 200, "ir_a": 125,
                         "curve_ref": "Prosjektets prøverapport", "curve_points": [[300, 6, 10], [450, 2, 4]]}}
            snapshot = deepcopy(installed)
            reopened = Library(db).all()
            ids = {row["id"] for row in reopened}
            self.assertFalse(ids.intersection({old_id, "Siemens-5SU1326-7FP16", "Schneider Electric-GV2ME14"}))
            self.assertIn(local, reopened)
            data, source = resolve_device(installed, reopened)
            self.assertEqual(band_at(data, 300), (6, 10))
            self.assertEqual(data["ir_a"], 125)
            self.assertIn("Prosjektets lagrede", source)
            self.assertEqual(installed, snapshot)
