import unittest

from equipment_library import supplied_profiles, validate_profile
from protection_curves import curve_evidence
from protection_picker import characteristic_data
from vern_siemens_catalog import siemens_profiles


class SiemensFourPoleTests(unittest.TestCase):
    def test_catalogued_protected_poles_and_ratings(self):
        rows = [validate_profile(profile)["data"] for profile in siemens_profiles()]
        ratings = {letter: {r["rating"] for r in rows if r["characteristic"] == letter}
                   for letter in ("B", "C")}
        self.assertEqual(ratings["B"], {6, 10, 13, 16, 20, 25, 32, 40, 50, 63})
        self.assertEqual(ratings["C"], ratings["B"] | {0.3, 0.5, 1, 1.6, 2, 3, 4, 8})
        self.assertEqual(len(rows), 28)
        self.assertEqual(len({r["order_code"] for r in rows}), len(rows))
        catalog_ids = {p["id"] for p in supplied_profiles()}
        for r in rows:
            self.assertEqual(r["poles"], 4)
            self.assertTrue(r["order_code"].startswith("5SL64"))
            self.assertIn("Siemens-" + r["order_code"], catalog_ids)
            self.assertTrue(r["equipment_ref"].endswith("#page=17"))
            self.assertTrue(r["icn_ref"].endswith("#page=67"))
            self.assertEqual((r["icn_ka"], r["icn_voltage"]), (6, "400 V AC, 50/60 Hz"))
        codes = {r["order_code"]: r["rating"] for r in rows}
        self.assertEqual(codes["5SL6414-7"], 0.3)
        self.assertEqual(codes["5SL6415-7"], 1.6)

    def test_numeric_band_and_application_limits(self):
        rows = {p["id"]: p["data"] for p in siemens_profiles()}
        for sku, thermal_band, magnetic_limits in (
            ("5SL6416-6", (6.3, 46), [48, 80]),
            ("5SL6416-7", (7.2, 49), [80, 160]),
        ):
            with self.subTest(sku=sku):
                data = rows["Siemens-" + sku]
                curve = curve_evidence(data, "AC3")
                self.assertEqual(curve.band_at(40.8), thermal_band)
                self.assertEqual(curve.bands[0].kind, "trip")
                self.assertEqual(data["instantaneous_a"], magnetic_limits)
                self.assertIsNone(curve.band_at(320))
                self.assertFalse(curve.limits)
                for system, volts, hz in (("DC", 400, 50), ("AC3", 690, 50), ("AC3", 400, 400)):
                    ctx = {"system": system, "voltage_v": volts, "frequency_hz": hz}
                    self.assertFalse(curve_evidence(characteristic_data(data, ctx), system).bands)
