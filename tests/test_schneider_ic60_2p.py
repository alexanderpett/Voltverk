from unittest import TestCase

from equipment_library import apply_equipment, filter_profiles, supplied_profiles
from fault_trip_evidence import assess_fault
from mcb_characteristic import test_points as mcb_tests
from protection_curves import curve_evidence


class SchneiderTwoPoleTests(TestCase):
    def test_picker_reaches_verified_articles_and_published_curve(self):
        rows = filter_profiles(supplied_profiles(), kind="breaker", make="Schneider Electric", model="iC60N", poles="2")
        self.assertEqual(len(rows), 43)
        for letter, prefix, page in (("B", "A9F732", 8), ("C", "A9F742", 10)):
            series = {row["data"]["rating"]: row for row in rows if row["data"]["characteristic"] == letter}
            self.assertEqual(set(series), {.5, 1, 2, 3, 4, 6, 10, 13, 16, 20, 25, 32, 40, 50, 63})
            for amps, row in series.items():
                device = apply_equipment({"kind": "breaker", "data": {}}, row)
                self.assertEqual(device["order_code"], prefix + ("70" if amps == .5 else f"{amps:02}"))
                source_page = page if 6 <= amps <= 32 else 8
                self.assertTrue(device["equipment_ref"].endswith(f"page={source_page}"))
                points = mcb_tests(device, "AC1")
                self.assertEqual(len(points), 5)
                self.assertEqual(points[3].upper_s, (45 if letter == "B" else 15) * (2 if amps > 32 else 1))
                plot = curve_evidence(device, "AC1")
                self.assertEqual(plot.bands[0].kind, "clearing")
                self.assertEqual(plot.band_at(2 * amps), (12, 78) if amps <= 4 else (6.2, 140))
                self.assertIsNone(plot.band_at(1.25 * amps))
                self.assertIsNone(plot.band_at(4 * amps))
                self.assertFalse(curve_evidence(device, "DC").bands)

    def test_capacity_is_scoped_to_voltage_fault_and_number_of_poles(self):
        rows = filter_profiles(supplied_profiles(), kind="breaker", make="Schneider Electric", model="iC60N",
                               poles="2", rating="16", curve="C")
        device = rows[0]["data"]
        for voltage, fault, duty_applies in ((400, "LL", True), (230, "LN", True),
                                             (230, "LL", False), (690, "LL", False), (400, "3P", False)):
            ctx = dict(system="AC1", voltage_v=voltage, frequency_hz=50)
            # Exactly the standard I5 point. No interpolation into the manufacturer's magnet zone.
            result = assess_fault(device, ctx, 160, fault)
            self.assertEqual(result.upper_s, .1 if duty_applies else None)
            self.assertIsNone(assess_fault(device, ctx, 6001, fault).upper_s)
