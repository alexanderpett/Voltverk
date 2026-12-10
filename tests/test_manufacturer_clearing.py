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
        self.assertEqual(len(documented), 94)
        multipole = [d for d in documented if d["poles"] >= 3]
        self.assertEqual(len(multipole), 50)
        for device in multipole:
            with self.subTest(article=device["order_code"]):
                amps = device["rating"]
                pickup = (5 if device["characteristic"] == "B" else 10) * amps
                bounds, = clearing_domains(device, self.ac3)
                self.assertEqual((bounds.low_a, bounds.high_a), (nextafter(pickup, inf), 20 * amps))
                for current in (bounds.low_a, bounds.high_a):
                    result = assess_fault(device, self.ac3, current, "3P", .01)
                    self.assertEqual((result.time_kind, result.upper_s, result.requirement),
                                     ("total_clearing", .01, "met"))
                    self.assertTrue(result.reference.endswith("#page=1"))
                    self.assertEqual(result.pickup_a, pickup)
                for outside in (pickup, nextafter(20 * amps, inf)):
                    self.assertNotEqual(assess_fault(device, self.ac3, outside, "3P").time_kind, "total_clearing")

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
