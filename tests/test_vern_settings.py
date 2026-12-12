"""Source-aware channel switching, product controls and project snapshots."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from equipment_library import apply_equipment, bundled_devices
from project import example_project, load_project, save_project
from vern_electronic import electronic_profiles
from vern_exchange import BUNDLED_VERSION
from vern_settings import PRODUCT_KEYS, apply_product_setting, product_fields, product_notes


PROFILES = list(electronic_profiles())


def row(sku, amps):
    return next(p for p in PROFILES if p["data"]["order_code"] == sku and p["data"]["rating"] == amps)


def device(sku, amps):
    return apply_equipment(dict(kind="breaker", data={"tag": "-F03", "state": "open"}), row(sku, amps))


def fields(data):
    return {f.key: f for f in product_fields(data)}


class ChannelSettings(TestCase):
    def test_full_profile_at_every_dial_position(self):
        switches = 0
        for source in PROFILES:
            before = source["data"]
            sku, amps = before["order_code"], before["rating"]
            data = device(sku, amps)
            with self.subTest(source=source["id"]):
                ratings = before["dc_settings_a"]
                if len(ratings) == 1:
                    self.assertNotIn("rating", fields(data))
                    self.assertNotIn("dc_channel", fields(data))
                    self.assertNotIn("dc_remote_reset", fields(data))
                    continue
                self.assertEqual(fields(data)["rating"].values, tuple(ratings))
                channels = before["dc_channels"]
                data = apply_product_setting(data, "dc_channel", channels)
                self.assertEqual(fields(data)["dc_channel"].text, str(channels))
                for target in ratings:
                    canonical = row(sku, target)
                    selected = apply_product_setting(data, "rating", target, PROFILES)
                    self.assertEqual(selected["equipment_profile_id"], canonical["id"])
                    for key in canonical["data"]:
                        self.assertEqual(selected[key], canonical["data"][key], key)
                    self.assertEqual(selected["dc_channel"], channels)
                    self.assertEqual(data["rating"], amps)
                    self.assertIsNot(selected["dc_trip_points"], data["dc_trip_points"])
                    switches += 1
        self.assertEqual(switches, 588)

    def test_abb_staggered_start_and_current_limit_are_not_trip_settings(self):
        d = device("2CDE601102R0110", 6)
        d = apply_product_setting(d, "dc_remote_reset", "yes")
        d = apply_product_setting(d, "dc_battery_buffer", "yes")
        for n, reset in enumerate((5, 100, 200, 300), 1):
            selected = apply_product_setting(d, "dc_channel", n)
            notes = " ".join(product_notes(selected))
            self.assertIn(f"typ. {100*n} ms", notes)
            self.assertIn(f"typ. {reset} ms", notes)
            self.assertIn("4,8 A", notes)
            self.assertIn("uegnet", notes)
            self.assertIn("stigende", notes)
            self.assertEqual(selected["dc_trip_points"], d["dc_trip_points"])
        a4 = device("2CDE601102R0512", .5)
        self.assertIn("4 A (8 × In)", " ".join(product_notes(a4)))
        tb = apply_product_setting(device("2CDE601101R2006", 6), "dc_side_by_side", "yes")
        self.assertIn("4,8 A", " ".join(product_notes(tb)))
        self.assertNotIn("Forvarsel", " ".join(product_notes(tb)))

    def test_phoenix_signals_no_c_fixed_and_io_link_controls(self):
        cbm = device("2905744", 4)
        self.assertEqual(fields(cbm)["rating"].values, (.5, 1, 2, 4, 6, 10))
        self.assertNotIn("dc_double_feed", fields(device("2905743", 4)))
        cbm = apply_product_setting(cbm, "dc_double_feed", "no")
        cbm = apply_product_setting(cbm, "dc_remote_reset", "yes")
        self.assertIn("maks. 40 A", " ".join(product_notes(cbm)))
        self.assertIn("fallende", " ".join(product_notes(cbm)))
        no_c = device("2908716", 5)
        no_c = apply_product_setting(no_c, "dc_contact", "NO2")
        no_c = apply_product_setting(no_c, "dc_fixed", "fixed")
        self.assertNotIn("rating", fields(no_c))
        self.assertIn("5 A · FIX", " ".join(product_notes(no_c)))
        self.assertIn("Forvarsel over 4 A", " ".join(product_notes(no_c)))
        self.assertNotIn("Fabrikkvalg", " ".join(product_notes(no_c)))
        with self.assertRaises(ValueError):
            apply_product_setting(no_c, "rating", 4, PROFILES)
        adjustable = apply_product_setting(no_c, "dc_fixed", "adjustable")
        self.assertIn("rating", fields(adjustable))
        iol = device("2910411", 6)
        self.assertNotIn("dc_signal", fields(iol))
        iol = apply_product_setting(iol, "dc_startup", "off")
        for key in ("dc_channel_lock", "dc_interface_lock", "dc_parameter_lock", "dc_storage_lock"):
            iol = apply_product_setting(iol, key, "yes")
        changed = apply_product_setting(iol, "rating", 3, PROFILES)
        self.assertEqual({k: changed[k] for k in PRODUCT_KEYS if k in changed},
                         {k: iol[k] for k in PRODUCT_KEYS if k in iol})
        self.assertEqual(changed["state"], "open")

    def test_profile_change_discards_installed_timing_without_losing_project_data(self):
        d = device("2905744", 4)
        d = apply_product_setting(d, "dc_channel", 7)
        d.update(terminal_ref="X3", description="Egen beskrivelse", trip_ref="Test",
                 dc_connection_ref="Kobling", trip_s=.123, trip_a=15, bound_ref="Gammel", i2_a=8)
        d["equipment_profile_fields"].remove("description")
        old = deepcopy(d)
        selected = apply_product_setting(d, "rating", 6, PROFILES)
        for key in ("trip_ref", "trip_s", "trip_a", "dc_connection_ref", "bound_ref", "i2_a"):
            self.assertNotIn(key, selected)
        for key in ("description", "terminal_ref", "state", "tag", "dc_channel"):
            self.assertEqual(selected[key], old[key])
        self.assertNotIn("description", selected["equipment_profile_fields"])
        self.assertEqual(d, old)
        self.assertEqual(selected["dc_trip_points"][0]["current_a"], 6.6)
        project = example_project()
        project["nodes"][1]["data"] = selected
        with TemporaryDirectory() as folder:
            path = Path(folder)/"test.voltverk"
            save_project(project, path)
            self.assertEqual(load_project(path), project)
        changed = apply_equipment({"kind":"breaker", "data":selected}, row("2905743", 6))
        self.assertFalse(PRODUCT_KEYS.intersection(changed))
        self.assertNotIn("dc_channel", apply_product_setting(selected, "dc_channel", None))

    def test_reject_invalid_choices_mixed_catalogues_and_ambiguous_replacements(self):
        d = device("2905744", 4)
        for key, value in (("rating", 3), ("rating", True), ("rating", "2"), ("dc_channel", 9),
                           ("dc_channel", 1.0), ("dc_channel", False), ("dc_fixed", "fixed"),
                           ("trip_s", 0.1), ("dc_signal", "unknown")):
            with self.assertRaises(ValueError):
                apply_product_setting(d, key, value, PROFILES)
        other = row("2905744", 6)
        for profiles in ([], [other, deepcopy(other)], [row("2905743", 6)]):
            with self.assertRaises(ValueError):
                apply_product_setting(d, "rating", 6, profiles)
        d["catalogue_version"] = "2028.02.7"
        with self.assertRaises(ValueError):
            apply_product_setting(d, "rating", 6, PROFILES)
        with patch("equipment_library.supplied_profiles", return_value=[]):
            d["catalogue_version"] = BUNDLED_VERSION
            selected = apply_product_setting(d, "rating", 6)
            self.assertEqual(selected["catalogue_version"], BUNDLED_VERSION)
            self.assertEqual(selected["equipment_profile_id"], other["id"])

    def test_future_channel_product_uses_only_its_declared_options(self):
        a = device("2905744", 2)
        a.update(manufacturer="TEST", order_code="NEW", dc_settings_a=[2, 6], dc_channels=2)
        self.assertEqual(set(fields(a)), {"rating", "dc_channel"})
        self.assertEqual(fields(a)["dc_channel"].values, (None, 1, 2))
        self.assertEqual(fields(a)["rating"].values, (2, 6))
        for bad in ({"rating":True}, {"dc_channels":8.2}, {"dc_settings_a":[True, 2]},
                    {"dc_settings_a":[2,2]}, {"curve_setting_a":1}, {"curve_invalidated_by":"Endret"},
                    {"operating_system":"AC"}, {"dc_trip_points":[]}, {"curve_ref":""}):
            self.assertFalse(product_fields({**a, **bad}))

    def test_reselect_eaton_preserves_continuous_values_without_extrapolation(self):
        profile = next(p for p in bundled_devices() if p["id"] == "Eaton-259077")
        node = {"kind": "breaker", "data": {}}
        node["data"] = apply_equipment(node, profile)
        node["data"].update(ir_a=56.5, magnetic_setting_a=525)
        after = apply_equipment(node, profile)
        self.assertEqual((after["ir_a"], after["magnetic_setting_a"]), (56.5, 525))
        for invalid in (377.9, 630.1, "on", float("nan")):
            node["data"]["magnetic_setting_a"] = invalid
            self.assertNotIn("magnetic_setting_a", apply_equipment(node, profile))
