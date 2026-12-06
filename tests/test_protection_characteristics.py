"""Published ComPacT NS MicroLogic 5.0 settings and operation limits."""
import unittest

from equipment_library import apply_equipment, supplied_profiles
from protection_characteristics import (
    GUIDE, PRODUCTS, apply_setting, discrete_ir_steps, setting_characteristic, setting_defaults, setting_options,
)


def sample(amps=1000):
    return next(p for p in supplied_profiles()
                if p["data"].get("protection_model") and p["data"]["rating"] == amps)


class TripUnitTests(unittest.TestCase):
    def test_identifiers_and_documentation(self):
        for code, (_, amps) in PRODUCTS.items():
            d = sample(amps)["data"]
            self.assertEqual((d["order_code"], d["poles"], d["rating_plug"]), (code, 3, "C33542"))
            self.assertEqual(d["icu_ka"], 50)
            self.assertIn({"min_v": 660, "max_v": 690, "ka": 30}, d["icu_ratings"])
            self.assertEqual(d["icu_frequencies_hz"], [50, 60])
            self.assertIn(code, d["equipment_ref"])
            self.assertIn(GUIDE, d["curve_ref"])
            self.assertNotIn("ir_a", d)
            self.assertEqual(setting_characteristic(d, "AC3")["bands"], [])
            self.assertEqual(setting_options(d, "DC"), {})
            self.assertIsNone(setting_characteristic({**d, "rating_plug": "C33543"}, "AC3"))
            self.assertFalse(setting_options({**d, "poles": 4}))

    def test_actual_positions_and_relative_short_time_pickup(self):
        d = sample()["data"]
        self.assertFalse(setting_options(d)["isd_a"])
        self.assertNotIn(870, discrete_ir_steps(d))
        d = {**d, **setting_defaults(d)}
        self.assertEqual(setting_options(d)["isd_a"][-1], 10000)
        changed = apply_setting(d, "ir_a", "800")
        self.assertEqual(changed["isd_a"], 4000)
        self.assertEqual(changed["ii_a"], 10000)
        self.assertEqual(d["ir_a"], 1000)
        self.assertEqual(apply_setting(d, "ii_a", "off")["ii_a"], "off")
        with self.assertRaises(ValueError):
            apply_setting(d, "ir_a", 870)
        self.assertNotIn("short_delay_s", apply_setting({**d, "short_delay_s": 0}, "short_i2t", "on"))
        with self.assertRaises(ValueError):
            apply_setting({**d, "short_i2t": "on"}, "short_delay_s", 0)

    def test_thermal_cold_time_guide_page17_and_special_half_second_delay(self):
        d = sample()["data"]
        d = {**d, **setting_defaults(d), "tr_s": .5, "isd_a": 10000, "ii_a":"off"}
        bands = setting_characteristic(d, "AC3")["bands"]
        self.assertEqual(bands[0]["kind"], "trip")
        for a, low, high in zip(bands[0]["points"], (.7 * 12.5, .42, .28), (12.5, .7, .7)):
            self.assertAlmostEqual(a[1], low)
            self.assertAlmostEqual(a[2], high)
        self.assertEqual(bands[0]["anchor_currents_a"], [1500, 6000, 7200])
        self.assertTrue(bands[0]["interpolated"])
        d["tr_s"] = 16
        thermal = setting_characteristic(d, "AC3")["bands"][0]["points"]
        self.assertEqual(thermal[0], (1500, 280, 400))

    def test_tolerance_gaps_and_absolute_limits(self):
        d = sample()["data"]
        d = {**d, **setting_defaults(d), "short_delay_s": .3}
        result = setting_characteristic(d, "AC3")
        thermal, short, inst = result["bands"]
        self.assertLess(thermal["points"][-1][0], 4500)
        self.assertGreater(short["points"][0][0], 5500)
        self.assertLess(short["points"][-1][0], 9000)
        self.assertEqual(short["points"][0][1:], (.230, .320))
        self.assertGreater(inst["points"][0][0], 11000)
        self.assertEqual(inst["points"][-1], (19200, .020, .080))
        self.assertEqual(short["kind"], "trip_to_clearing")
        self.assertTrue(inst["absolute_lower_bound"])
        on = {**d, "short_i2t":"on", "ii_a":"off"}
        self.assertEqual(setting_characteristic(on)["bands"][1]["points"][0][0], 10000)
        self.assertFalse(setting_characteristic(d, "DC")["bands"])
        self.assertFalse(setting_characteristic({**d, "frequency":400}, "AC3")["bands"])
        self.assertFalse(setting_characteristic({**d, "ir_a":True})["bands"])

    def test_replace_profile_and_reselect_same_breaker(self):
        p = sample()
        q = {"kind":"breaker", "data": {"tag":"CB1"}}
        q["data"] = apply_equipment(q, p)
        q["data"].update(setting_defaults(q["data"]))
        settings = dict(q["data"])
        self.assertEqual(apply_equipment(q, p), settings)
        q["data"]["ir_a"] = "1000"
        self.assertEqual(apply_equipment(q, p)["ir_a"], 1000)
        q["data"]["ir_a"] = "ukjent"
        self.assertNotIn("ir_a", apply_equipment(q, p))
        self.assertNotIn("isd_a", apply_equipment(q, p))
        q["data"]["ir_a"] = settings["ir_a"]
        other = apply_equipment(q, sample(800))
        self.assertEqual(other["rating"], 800)
        self.assertEqual(other["tag"], "CB1")
        for key in ("tr_s", "isd_a", "short_delay_s", "short_i2t", "ii_a", "ir_a"):
            self.assertNotIn(key, other)

    def test_pickup_without_other_dials_has_current_bounds_only(self):
        d = {**sample()["data"], "ir_a": 800}
        result = setting_characteristic(d, "AC3")
        self.assertEqual(result["bands"], [])
        self.assertEqual(result["transitions"], [])
        self.assertEqual(len(result["thresholds"]), 1)
        threshold = result["thresholds"][0]
        self.assertEqual((threshold["name"], threshold["lo_a"], threshold["hi_a"]), ("Ir", 840, 960))
        self.assertIn("SCDOC1689", threshold["reference"])
        self.assertNotIn(5000, setting_options(d)["ii_a"])
        self.assertFalse(setting_characteristic({**d, "frequency": 25}, "AC3")["thresholds"])

    def test_qualitative_l_bend_and_separate_stage_transitions(self):
        p = sample()["data"]
        d = {**p, **setting_defaults(p)}
        result = setting_characteristic(d, "AC3")
        bend, ls, si = result["transitions"]
        self.assertEqual(bend["points"][0], (1050, 10000, 10000))
        self.assertEqual(bend["points"][-1], result["bands"][0]["points"][0])
        self.assertTrue(all(a < b for (a, *_), (b, *_) in zip(bend["points"], bend["points"][1:])))
        self.assertEqual((ls["points"][0][0], ls["points"][-1][0]), (4500, 5500))
        self.assertEqual((si["points"][0][0], si["points"][-1][0]), (9000, 11000))
        self.assertTrue(all(row["conditions"] and "#page=33" in row["reference"]
                            for row in result["transitions"]))
        for a in (1150, 1300, 5000, 10000):
            self.assertFalse(any(b["points"][0][0] <= a <= b["points"][-1][0] for b in result["bands"]))
        self.assertEqual(setting_characteristic({**d, "tr_s": 4}, "AC3")["transitions"][0]
                         ["points"][-1], (1500, 70, 100))

    def test_transition_stops_at_first_active_stage_and_preserves_unknown_regions(self):
        p = sample()["data"]
        d = {**p, **setting_defaults(p), "isd_a": 1500, "ii_a": "off"}
        cut = setting_characteristic(d, "AC3")
        self.assertEqual(cut["transitions"][0]["points"][-1][0], 1350)
        self.assertEqual(len(cut["transitions"]), 2)
        self.assertFalse(any(row["kind"] == "trip" for row in cut["bands"]))
        # The thermal table ends at 7.2 Ir, leaving a gap before Isd=10 Ir.
        out = setting_characteristic({**d, "isd_a": 10000}, "AC3")
        self.assertEqual(len(out["transitions"]), 1)
        with_early_i = setting_characteristic({**d, "isd_a": 8000, "ii_a": 2000}, "AC3")
        self.assertEqual(with_early_i["transitions"][-1]["name"], "L → I · terskelområde")
        with_overlap = setting_characteristic({**d, "isd_a": 2000, "ii_a": 2000}, "AC3")
        self.assertEqual(len(with_overlap["transitions"]), 1)

    def test_inverse_short_time_sketch_stops_at_knee_or_instantaneous_pickup(self):
        p = sample()["data"]
        d = {**p, **setting_defaults(p), "short_i2t": "on", "ii_a": "off", "isd_a": 2000}
        result = setting_characteristic(d, "AC3")
        inverse = next(t for t in result["transitions"] if "I²t" in t["name"])
        short = result["bands"][1]
        self.assertEqual(inverse["points"][-1], short["points"][0])
        self.assertEqual(inverse["points"][-1], (10000, .08, .14))
        self.assertGreater(inverse["points"][0][1], .08)
        self.assertFalse(any(b["points"][0][0] <= 5000 <= b["points"][-1][0] for b in result["bands"]))
        early = setting_characteristic({**d, "ii_a": 6000}, "AC3")
        inverse = next(t for t in early["transitions"] if "I²t" in t["name"])
        self.assertLess(inverse["points"][-1][0], 5400)
        self.assertTrue(any("S → I" in row["name"] for row in early["transitions"]))
        self.assertFalse(any(row["name"].startswith("S") for row in early["bands"]))

    def test_continuous_ir_is_not_turned_into_a_stepped_validation(self):
        d = next(p["data"] for p in supplied_profiles() if p["data"].get("order_code")=="259077")
        self.assertFalse(discrete_ir_steps(d))
        self.assertEqual(setting_options(d)["magnetic_setting_a"], (378, 630))
        self.assertIsNone(setting_characteristic(d, "AC3"))

    def test_abb_xt1_product_records_distinguish_frame_and_fixed_magnetic_setting(self):
        from mcb_characteristic import test_points
        from protective_catalog import ABB_XT1_TRIPS

        catalogue = {p["data"].get("order_code"): p for p in supplied_profiles()}
        self.assertEqual(len(ABB_XT1_TRIPS), 8)
        for sku, (rating, pickup) in ABB_XT1_TRIPS.items():
            p = catalogue[sku]
            d = apply_equipment({"kind": "breaker", "data": {}}, p)
            self.assertEqual((d["manufacturer"], d["trip_unit"], d["device_class"]),
                             ("ABB", "TMD", "Effektbryter"))
            self.assertEqual((d["rating"], d["frame_iu_a"], d["magnetic_setting_a"]),
                             (rating, 160, pickup))
            self.assertIn(sku, d["equipment_ref"])
            self.assertEqual((d["icu_ka"], d["icu_standard"]), (36, "IEC 60947-2"))
            self.assertIn({"min_v": 690, "max_v": 690, "ka": 6}, d["icu_ratings"])
            self.assertEqual(d["curve_setting_a"], rating)
            self.assertNotIn("ir_a", d)
            self.assertNotIn("instantaneous_a", d)
            self.assertFalse(test_points(d))

    def test_abb_xt1_thermal_band_requires_matching_reference_setting(self):
        from protection_curves import curve_evidence

        profiles = {p["data"].get("order_code"): p["data"] for p in supplied_profiles()}
        for sku, expected in (("1SDA067414R1", (34, 130)), ("1SDA067416R1", (35, 150))):
            d = profiles[sku]
            rated = d["rating"]
            marks = setting_options(d, "AC3")["ir_a"]
            self.assertEqual(marks, tuple(round(rated * f, 6) for f in (.7, .85, 1)))
            self.assertFalse(curve_evidence(d, "AC3").bands)
            self.assertFalse(curve_evidence(apply_setting(d, "ir_a", marks[1]), "AC3").bands)
            configured = apply_setting(d, "ir_a", rated)
            curve = curve_evidence(configured, "AC3")
            self.assertEqual(curve.band_at(2 * rated), expected)
            self.assertFalse(curve.band_at(d["magnetic_setting_a"]))
            self.assertFalse(curve_evidence(configured, "AC1").bands)
            self.assertFalse(curve_evidence(configured, "DC").bands)
            self.assertEqual(setting_defaults(d), {"ir_a": rated})
            self.assertEqual(setting_options({**d, "order_code": "annen"}), {})
