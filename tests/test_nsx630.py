from pathlib import Path
import unittest

from engine import protection_current
from equipment_library import apply_equipment, supplied_profiles
from nsx630_characteristic import GUIDE
from project import load_project
from protection_characteristics import apply_setting, setting_characteristic, setting_options
from protection_curves import curve_evidence, margin_at
from protection_picker import characteristic_data
from protection_study import study_context


class NSX630(unittest.TestCase):
    def setUp(self):
        example = Path(__file__).resolve().parents[1] / "examples" / "NSX630N.voltverk"
        self.project = load_project(example)
        self.context = study_context(self.project, ("node", "Q3"))
        self.data = self.context["chain"][0]["data"]

    def test_same_device_and_physical_dials_as_reference(self):
        self.assertEqual(self.data["order_code"], "C63N32D630")
        self.assertEqual((self.data["ir_a"], self.data["isd_a"], self.data["ii_a"]), (630, 3150, 6930))
        self.assertEqual(self.context["voltage_v"], 400)
        application = characteristic_data(self.data, dict(self.context, voltage_v=690))
        self.assertNotIn("_curve_warning", application)
        self.assertEqual(next(t["ka"] for t in application["icu_ratings"] if t["max_v"] == 690), 10)
        self.assertIn("_curve_warning", characteristic_data(self.data, dict(self.context, voltage_v=750)))
        self.assertEqual(self.context["frequency_hz"], 50)
        self.assertEqual(set(setting_options(self.data)), {"ir_a", "isd_a"})
        new = apply_setting(self.data, "ir_a", 500)
        self.assertEqual(new["isd_a"], 2500)
        self.assertEqual(new["ii_a"], 6930)
        self.assertIsNone(protection_current(dict(new, ir_a=511.1)))
        with self.assertRaises(ValueError):
            apply_setting(self.data, "ii_a", 8000)

    def test_replacing_manually_imported_breaker_discards_old_curve_graphic(self):
        imported = {"kind": "breaker", "data": {"tag": "Q3", "curve_time_kind": "clearing",
                    "curve_graphics": [{"name": "Gammelt produkt", "points": [[16, 1, 2]]}]}}
        p = next(row for row in supplied_profiles() if row["data"].get("order_code") == "C63N32D630")
        installed = apply_equipment(imported, p)
        self.assertNotIn("curve_graphics", installed)
        self.assertNotIn("curve_time_kind", installed)
        self.assertEqual(installed["tag"], "Q3")

    def test_illustration_and_one_sided_bounds_never_supply_time_margin(self):
        d = characteristic_data(self.data, self.context)
        evidence = curve_evidence(d, "AC3")
        low, high = evidence.band_at(5000)
        self.assertAlmostEqual(low, .020)
        self.assertAlmostEqual(high, .080)
        for current in (630, 945, 3150, 6930, 9000):
            self.assertIsNone(evidence.band_at(current))
            self.assertIsNone(margin_at(evidence, evidence, current).delta_s)
        result = setting_characteristic(d, "AC3")
        self.assertTrue(all(row["reference"].startswith(GUIDE) for row in result["transitions"]))
        self.assertTrue(any(lo["max_s"] == .050 and lo["low_a"] > 6930 for lo in result["limits"]))
        self.assertFalse(setting_characteristic(dict(d, frequency=400), "AC3")["transitions"])
        self.assertFalse(setting_characteristic(dict(d, ii_a=12000), "AC3")["transitions"])
        base = next(x["data"] for x in supplied_profiles() if x["data"].get("order_code") == "C63N32D630")
        self.assertFalse(setting_characteristic(base, "AC3")["bands"])
