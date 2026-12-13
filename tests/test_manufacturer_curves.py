from copy import deepcopy
import unittest

from equipment_library import apply_equipment, supplied_profiles, validate_profile
from manufacturer_curves import graphical_mcb_profiles
from protection_curves import curve_evidence, margin_at
from protection_picker import Screening, characteristic_data
from test_protection_picker import fixture
from time_current import resolve_device


class ManufacturerCurveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles = {p["id"]: p for p in supplied_profiles()}

    def test_part_numbers_sources_and_samples(self):
        profiles = list(graphical_mcb_profiles())
        self.assertEqual(len(set(p["id"] for p in profiles)), 108)
        self.assertEqual(sum(p["data"]["manufacturer"] == "Siemens" for p in profiles), 68)
        for p in profiles:
            data = validate_profile(p)["data"]
            self.assertIn(p["id"], self.profiles)
            curve = curve_evidence(data, "AC3" if data["poles"] == 3 else "AC1")
            self.assertTrue(curve.bands and curve.thresholds)
            self.assertFalse(curve.limits)
            self.assertIn("#page=", curve.bands[0].reference)
            for field in ("trip_ref", "bound_ref", "time_device_id", "ac_breaking_ka"):
                self.assertNotIn(field, data)
        cases = (
            ("Siemens-5SL6316-7", 2.55, (7.2, 49), "trip"),
            ("Siemens-5SL6110-6", 2.55, (6.3, 46), "trip"),
            ("Siemens-5SL6216-7", 2.55, (7.2, 49), "trip"),
            ("Siemens-5SL6214-7", 2.55, (7.2, 49), "trip"),
            ("ABB-S203-D16", 6, (.46, 9.2), "trip"),
            ("SE-A9F74116", 2, (6.2, 140), "clearing"),
            ("Schneider Electric-A9F85370", 2, (12, 78), "clearing"),
            ("Schneider Electric-A9F94316", 2, (6.2, 140), "clearing"),
            ("Schneider Electric-A9N18389", 2, (12, 220), "clearing"),
        )
        for sku, multiple, times, kind in cases:
            with self.subTest(sku=sku):
                d = self.profiles[sku]["data"]
                c = curve_evidence(d, "AC")
                self.assertEqual(c.band_at(round(d["rating"] * multiple, 4)), times)
                self.assertEqual(c.bands[0].kind, kind)
                self.assertIsNone(c.band_at(1.25 * d["rating"]))
                self.assertIsNone(c.band_at(20 * d["rating"]))
        self.assertEqual(self.profiles["ABB-S203-D16"]["data"]["order_code"], "2CDS253001R0161")

    def test_graph_boundaries_and_circuit_domain(self):
        for letter, last, lo, hi in (("B", 6, 3, 5), ("C", 7, 5, 10)):
            data = self.profiles[f"Siemens-5SL6316-{last}"]["data"]
            node = {"kind": "breaker", "data": data}
            stored, _ = resolve_device(node, self.profiles.values())
            c = curve_evidence(stored, "AC3")
            self.assertEqual(len(c.transitions), 2)
            head, magnetic = c.transitions
            self.assertEqual(head.kind, "graphic")
            self.assertEqual(head.points[0][0], 1.13 * 16)
            self.assertEqual(max(p[2] for p in head.points), 3600)
            self.assertEqual(magnetic.points[0], c.bands[0].points[-1])
            self.assertEqual(head.points[-1], c.bands[0].points[0])
            self.assertEqual(min(p[1] for p in magnetic.points), .01)
            self.assertGreater(magnetic.points[-1][0], hi * 16)
            sample = (lo + hi) * 8
            self.assertIsNone(c.band_at(sample))
            self.assertEqual(margin_at(c, c, sample).status, "unavailable")
            self.assertFalse(c.limits)
            for system, volts, hz in (("DC", 400, 50), ("AC3", 690, 50), ("AC3", 400, 400)):
                ctx = {"system": system, "voltage_v": volts, "frequency_hz": hz}
                incompatible = curve_evidence(characteristic_data(stored, ctx), system)
                self.assertFalse(incompatible.bands)
                self.assertFalse(incompatible.transitions)
            self.assertFalse(curve_evidence(dict(data, curve_invalidated_by=["Ir"]), "AC3").transitions)
            self.assertFalse(curve_evidence(dict(data, curve_ref=" "), "AC3").transitions)

    def test_picker_does_not_verify_total_time_or_motor_start_from_graphic_region(self):
        p, q, cable, _, _ = fixture()
        cable.pop("time_device_id")
        m = p["nodes"][-1]
        data = self.profiles["Siemens-5SL6316-7"]
        m["data"].update(start_current_a=3 * 16, start_duration_s=2)
        time, start, _ = Screening(p, q).assess(data)
        self.assertEqual(time.label, "Uavklart")
        self.assertEqual(start.label, "Under bånd")
        self.assertIn("Grafisk sammenligning", start.reason)
        m["data"]["start_current_a"] = 7 * 16
        time, start, _ = Screening(p, q).assess(data)
        self.assertEqual(time.label, "Uavklart")
        self.assertEqual(start.label, "Ved magn. terskel")
        self.assertIn("dokumenteres", start.reason)

    def test_bad_graphics_rejected_and_foreign_device_evidence_removed(self):
        example = deepcopy(self.profiles["Siemens-5SL6316-7"])
        for points in ([], [[1, .01, .1]], [[1, 2, 1], [2, 1, 3]], [[2, 1, 3], [1, 1, 3]]):
            p = deepcopy(example)
            p["data"]["curve_graphics"][0]["points"] = points
            with self.assertRaises(ValueError):
                validate_profile(p)
        q = {"kind": "breaker", "data": example["data"]}
        self.assertNotIn("curve_graphics", apply_equipment(q, self.profiles["ABB-S203-D16"]))


if __name__ == "__main__":
    unittest.main()
