from math import inf, nextafter
from unittest import TestCase

from equipment_library import supplied_profiles
from fault_trip_evidence import assess_fault
from manufacturer_clearing import clearing_domains, clearing_source


class ManufacturerClearingTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.devices = {row["data"].get("order_code"): row["data"] for row in supplied_profiles()}
        cls.ac3 = {"system": "AC3", "voltage_v": 400, "frequency_hz": 50}

    def test_article_coverage_and_open_magnetic_threshold(self):
        documented = [d for d in self.devices.values() if clearing_source(d)]
        self.assertEqual(len(documented), 531)
        multipole = [d for d in documented if d["poles"] >= 3]
        self.assertEqual(len(multipole), 264)
        for device in documented:
            with self.subTest(article=device["order_code"]):
                poles = device["poles"]
                fault = "LN" if poles == 1 else "LL" if poles == 2 else "3P"
                reference = dict(self.ac3, board_temperature_c=30)
                if poles < 3:
                    reference.update(system="AC1", voltage_v=230 if poles == 1 else 400)
                amps = device["rating"]
                d_limit = 14 if device["order_code"].startswith("A9N") else 14.4
                pickup = round({"B": 5, "C": 10, "D": d_limit}[device["characteristic"]] * amps, 4)
                bounds, = clearing_domains(device, reference, fault)
                self.assertEqual((bounds.low_a, bounds.high_a), (nextafter(pickup, inf), 20 * amps))
                for current in (bounds.low_a, bounds.high_a):
                    result = assess_fault(device, reference, current, fault, .01)
                    self.assertEqual((result.time_kind, result.upper_s, result.requirement),
                                     ("total_clearing", .01, "met"))
                    self.assertTrue(result.reference.endswith("#page=1"))
                    self.assertEqual(result.pickup_a, pickup)
                for outside in (pickup, nextafter(20 * amps, inf)):
                    self.assertNotEqual(assess_fault(device, reference, outside, fault).time_kind, "total_clearing")

    def test_acti9_product_limits_and_order_list_exceptions(self):
        for absent in ("A9F74470", "A9F84270", "A9F84402", "A9F84403", "A9F84404",
                       "A9F95316", "A9N18366", "A9N18368"):
            self.assertNotIn(absent, self.devices)
        ic60l = self.devices["A9F94316"]
        self.assertFalse(clearing_domains(ic60l, self.ac3))
        self.assertIn("30 °C", assess_fault(ic60l, self.ac3, 170, "3P").reason)
        for temperature in (25, 30, 35):
            context = dict(self.ac3, board_temperature_c=temperature, prospective_max_a=15000)
            self.assertEqual(bool(clearing_domains(ic60l, context)), temperature == 30)
            self.assertFalse(clearing_domains(ic60l, dict(context, voltage_v=690)))
        d16 = self.devices["A9F75316"]
        self.assertNotEqual(assess_fault(d16, self.ac3, 230.4, "3P").time_kind, "total_clearing")
        self.assertEqual(assess_fault(d16, self.ac3, 231, "3P").upper_s, .010)
        d125 = self.devices["A9N18389"]
        self.assertEqual(assess_fault(d125, self.ac3, 2500, "3P").upper_s, .010)
        for change in ({"board_temperature_c": -31}, {"prospective_max_a": 10001}):
            self.assertFalse(clearing_domains(d125, {**self.ac3, **change}))
        self.assertTrue(clearing_domains(d125, dict(self.ac3, board_temperature_c=-30, prospective_max_a=10000)))

    def test_reduced_current_installed_settings_and_prospective_duty(self):
        original = self.devices["A9F84363"]
        self.assertEqual(assess_fault(original, self.ac3, 700, "3P").upper_s, .010)
        self.assertNotEqual(assess_fault(original, self.ac3, 610, "3P").time_kind, "total_clearing")
        for change in ({"order_code": "Ukjent"}, {"model": "iC60 annet vern"}, {"rating": 40},
                       {"characteristic": "B"}, {"poles": 2}, {"ii_a": 500}, {"ir_a": 50},
                       {"instantaneous_a": [800, 1000]}, {"trip_unit": "annen utløser"},
                       {"tr_s": 20}, {"short_i2t": True}, {"curve_invalidated_by": "Endret vern"}):
            self.assertFalse(clearing_source({**original, **change}))
        for change in ({"system": "DC"}, {"voltage_v": 690}, {"operating_voltage_v": 690},
                       {"frequency_hz": 400}, {"operating_voltage_v": "ukjent"}, {"board_temperature_c": 71},
                       {"board_temperature_c": -36}, {"board_temperature_c": "ukjent"}, {"prospective_max_a": 10001}, {"sustained": False}):
            self.assertEqual(clearing_domains(original, {**self.ac3, **change}), ())
        self.assertTrue(clearing_domains(original, {**self.ac3, "prospective_max_a": 10000}))
        for ambient in (-35, 0, 70):
            self.assertTrue(clearing_domains(original, dict(self.ac3, board_temperature_c=ambient)))
        self.assertFalse(clearing_domains(dict(original, board_temperature_c=85), self.ac3))
        self.assertFalse(clearing_domains(dict(original, icn_ka=.5), self.ac3))
        self.assertFalse(clearing_domains(dict(original, icn_ref=""), self.ac3))

    def test_overheated_switchboard_explains_missing_time(self):
        device = self.devices["A9F84363"]
        context = dict(self.ac3, board_temperature_c=80)
        result = assess_fault(device, context, 700, "3P", .010)
        self.assertEqual((result.time_kind, result.status, result.requirement), ("unknown", "pending", "pending"))
        self.assertIsNone(result.upper_s)
        self.assertIn("80 °C", result.reason)
        self.assertIn("-35 til +70 °C", result.reason)
        self.assertEqual(assess_fault(device, dict(context, board_temperature_c=70), 700, "3P").upper_s, .010)

    def test_identified_current_path_and_voltage(self):
        two_pole = self.devices["A9F84216"]
        self.assertFalse(clearing_domains(two_pole, self.ac3, "3P"))
        self.assertTrue(clearing_domains(two_pole, self.ac3, "LL"))
        for volts, applies in ((230, True), (400, False)):
            ctx = {"system": "AC1", "voltage_v": volts, "frequency_hz": 60}
            self.assertEqual(bool(clearing_domains(two_pole, ctx, "LN")), applies)
        for unrelated in ("2CDS272001R0164", "5SL6316-7", "259077"):
            self.assertFalse(clearing_source(self.devices[unrelated]))
