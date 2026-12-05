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

    def test_continuous_ir_is_not_turned_into_a_stepped_validation(self):
        d = next(p["data"] for p in supplied_profiles() if p["data"].get("order_code")=="259077")
        self.assertFalse(discrete_ir_steps(d))
        self.assertEqual(setting_options(d)["magnetic_setting_a"], (378, 630))
        self.assertIsNone(setting_characteristic(d, "AC3"))
