import unittest

from equipment_library import validate_profile
from manufacturer_clearing import clearing_source
from mcb_characteristic import test_points as standard_tests
from time_current import band_at
from vern_additions import additional_profiles


class ResidualDevices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(additional_profiles())
        cls.by_code = {row["data"]["order_code"]: row["data"] for row in cls.rows}

    def test_unique_articles_and_limits(self):
        self.assertEqual(len(self.rows), 329)
        self.assertEqual(len(self.by_code), 329)
        self.assertEqual(len({r["id"] for r in self.rows}), 329)
        self.assertEqual(sum(r["kind"] == "rcd" for r in self.rows), 95)
        for row in self.rows:
            d = row["data"]
            with self.subTest(article=d["order_code"]):
                validate_profile(row)
                self.assertIn("#page=", d["equipment_ref"])
                self.assertFalse(standard_tests(d))
                self.assertFalse(clearing_source(d))

    def test_abb_breaking_capacities_and_cold_trip_only(self):
        for code, icn, icu in (("2CSR246140R1164", 4.5, 6), ("2CSR256140R1164", 6, 10)):
            d = self.by_code[code]
            self.assertEqual(d["pole_configuration"], "3P+N")
            self.assertEqual((d["icn_ka"], d["icu_ka"]), (icn, icu))
            self.assertEqual(d["instantaneous_a"], [80, 160])
            self.assertEqual(d["curve_time_kind"], "trip")
            self.assertIn("30 °C", d["curve_conditions"])
            self.assertEqual(band_at(d, 32), (7.3, 330))
            self.assertIsNone(band_at(d, 80))
            self.assertIsNone(band_at(d, 160))
            self.assertNotIn("residual_tests", d)

    def test_k_release_has_its_own_reference_temperature(self):
        k = self.by_code["2CSR256140R1167"]
        self.assertIn("20 °C", k["curve_conditions"])
        self.assertEqual(k["instantaneous_a"], [160, 224])
        self.assertEqual(band_at(k, 32), (5.9, 200))
        self.assertIsNone(band_at(k, 96))

    def test_idpn_single_protected_pole(self):
        for code, icn in (("A9D32616", 6), ("A9D37616", 10)):
            d = self.by_code[code]
            self.assertEqual(d["pole_configuration"], "1P+N")
            self.assertEqual(d["icn_ka"], icn)
            self.assertEqual(d["instantaneous_a"], [80, 160])
            self.assertEqual(d["residual_tests"][0], {"current_ma": 15, "outcome": "no_trip"})
            self.assertEqual([t["upper_s"] for t in d["residual_tests"][1:]], [.3, .15, .04])
            self.assertIsNone(band_at(d, 160))

    def test_iid_separate_residual_table(self):
        a = self.by_code["A9R51240"]
        self.assertEqual((a["rating"], a["residual_ma"], a["rcd_type"]), (40, 30, "A"))
        self.assertNotIn("icn_ka", a)
        self.assertNotIn("instantaneous_a", a)
        s = self.by_code["A9R25463"]
        tests = s["residual_tests"]
        self.assertEqual([t["current_ma"] for t in tests], [150, 300, 600, 1500, 500000])
        self.assertEqual([(t["lower_s"], t["upper_s"]) for t in tests[1:]],
                         [(.13, .5), (.06, .2), (.05, .15), (.04, .15)])
        self.assertIsNone(band_at(s, 500))
