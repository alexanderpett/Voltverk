"""Standard laboratory tests are discrete observations, not product clearing curves."""
import unittest
from unittest.mock import patch

from mcb_characteristic import test_points as points_for
from protection_curves import comparison_currents, curve_evidence, margin_at
from time_current import resolve_device


def profile(char="C", amps=16, standard="EN 60898-1:2019", **more):
    return dict({"characteristic": char, "rating": amps, "operating_system": "AC",
                 "product_standard": standard, "equipment_ref": "Produktets samsvarserklæring"}, **more)


class TypeTests(unittest.TestCase):
    def test_factors_cold_warm_timing_and_boundaries(self):
        for char, i4, i5 in (("B", 3, 5), ("C", 5, 10), ("D", 10, 20)):
            for amps in (10, 16, 32, 33, 63, 64, 125):
                with self.subTest(char=char, amps=amps):
                    tests = points_for(profile(char, amps), "AC3")
                    self.assertEqual([p.label for p in tests], ["I1", "I2", "I3", "I4", "I5"])
                    for test, factor in zip(tests, (1.13, 1.45, 2.55, i4, i5)):
                        self.assertAlmostEqual(test.current_a, amps * factor)
                        self.assertIn("Produktgrunnlag", test.reference)
                    time = 3600 if amps <= 63 else 7200
                    self.assertEqual([(p.lower_s, p.upper_s) for p in tests[:3]],
                                     [(time, None), (None, time), (1, 60 if amps <= 32 else 120)])
                    self.assertIn("Kaldt", tests[0].condition)
                    self.assertIn("I1", tests[1].condition)
                    self.assertIn("5 s", tests[1].condition)
                    self.assertFalse(any(p.lower_inclusive or p.upper_inclusive for p in tests))
                    self.assertEqual((tests[4].lower_s, tests[4].upper_s), (None, .1))
                    end = {"B": 45, "C": 15, "D": 4}[char] * (1 if amps <= 32 else 2)
                    if char == "D" and amps <= 10:
                        end = 8
                    self.assertEqual((tests[3].lower_s, tests[3].upper_s), (.1, end))
                    self.assertIn("EN 60898-1:2019", tests[3].reference)

    def test_en_additions_require_linked_edition_and_special_iec_d(self):
        for standard in ("IEC 60898-1:2015+A1:2019", "EN 60898-1", "EN 60898-1:2003",
                         "IEC/EN 60898-1"):
            self.assertIsNone(points_for(profile(standard=standard))[3].upper_s)
        self.assertEqual(points_for(profile(standard="UNE-EN 60898-1:2019"))[3].upper_s, 15)
        self.assertEqual(len(points_for(profile("D", standard="IEC 60898-1:2015"))), 4)
        plain = profile("D", 10, "IEC 60898-1:2015", instantaneous_a=[100, 200], curve_ref="Artikkel D10")
        self.assertEqual(points_for(plain)[-1].current_a, 200)
        special = dict(plain, instantaneous_a=[100, 500])
        self.assertEqual(points_for(special)[-1].current_a, 500)
        self.assertIn("Artikkel D10", points_for(special)[-1].reference)

    def test_applicability_and_single_sided_evidence(self):
        for data, system in [(profile(), "DC"), (profile(operating_system="AC1"), "AC3"),
                             (profile(frequency=400), "AC3"), (profile(voltage_v=690), "AC3"),
                             (profile(_curve_warning="Feil spenningsområde"), "AC3"),
                             (profile("K"), "AC"), (profile(amps=126), None),
                             (profile(amps=True), None), (profile(standard="IEC 60947-2"), None),
                             (profile(standard="IEC 60898-2"), None), (profile(standard="IEC 61009-1"), None),
                             (profile(device_class="Effektbryter"), None), (profile(ir_a=8), None),
                             (profile(equipment_ref="  "), None), (profile(adjustable_ir=True), None)]:
            with self.subTest(data=data, system=system):
                self.assertEqual(points_for(data, system), ())
        data = profile()
        curve = curve_evidence(data, "AC1")
        self.assertEqual(len(curve.mcb_tests), 5)
        self.assertFalse(curve.bands or curve.limits or curve.thresholds)
        self.assertEqual(comparison_currents(curve, curve), ())
        for p in curve.mcb_tests:
            self.assertIsNone(curve.band_at(p.current_a))
            self.assertEqual(margin_at(curve, curve, p.current_a).status, "unavailable")

    def test_actual_abb_snapshot_and_conflicting_project_declaration(self):
        from equipment_library import supplied_profiles
        entry = next(row for row in supplied_profiles() if row["id"] == "ABB-S201-B16")
        old = {"model": "S201-B16", "manufacturer": "ABB", "rating": 16,
               "curve_ref": entry["data"]["curve_ref"], "curve_points": [[45, 2, 20]]}
        saved, _ = resolve_device({"kind": "breaker", "data": old}, [entry])
        points = curve_evidence(saved, "AC1").mcb_tests
        self.assertEqual(points[-1].current_a, 80)
        self.assertIsNone(points[3].upper_s)  # original certificate cites EN 60898-1:2003
        saved, _ = resolve_device({"kind": "breaker", "data": dict(old, icn_standard="EN 60898-1:2019")}, [entry])
        self.assertFalse(points_for(saved))
        self.assertFalse(points_for(resolve_device({"kind": "breaker", "data": dict(old, characteristic="D")}, [entry])[0]))

    def test_transition_and_one_sided_break_not_interpolated_as_evidence(self):
        stages = {"reference": "Utstyrsdokument A", "bands": [], "thresholds": [],
                  "limits": [{"name": "Brytetid", "low_a": 120, "high_a": 800, "max_s": .05}],
                  "transitions": [{"name": "S/I", "points": [(100, .07, .6), (120, .01, .05)],
                                   "conditions": "Kun visuell forbindelse"}]}
        with patch("protection_characteristics.setting_characteristic", return_value=stages):
            curve = curve_evidence({"operating_system": "AC"}, "AC1")
        self.assertEqual(curve.transitions[0].name, "S/I")
        self.assertEqual(curve.limits[0].max_s, .05)
        for a in (100, 110, 120, 800):
            self.assertEqual(margin_at(curve, curve, a).status, "unavailable")
            self.assertIsNone(curve.band_at(a))
        self.assertEqual(comparison_currents(curve, curve), ())


if __name__ == "__main__":
    unittest.main()
