"""Untrusted data, replacement, device snapshots and the catalogue dialogue."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import tkinter as tk
from unittest import TestCase
from unittest.mock import patch

from equipment_library import Library, apply_equipment, bundled_devices
from fault_trip_evidence import assess_fault
from vern_exchange import BUNDLED_VERSION, archive, create_files, read_archive, validate_device
from vern_store import current, install, prepare, restore
from vern_updates import CatalogueWindow


class CatalogueUpdates(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = bundled_devices()
        cls.base = create_files(cls.original, BUNDLED_VERSION)
        year, month, patch_nr = BUNDLED_VERSION.split(".")
        cls.future = f"{year}.{month}.{int(patch_nr)+1}"
        changed = deepcopy(cls.original)
        changed[0]["data"]["description"] = "Revidert referanse i testutgave"
        changed.pop(1)
        cls.test_id = "Test-device-122"
        extra = deepcopy(changed[0])
        extra.update(id=cls.test_id, name="Testutstyr")
        extra["data"].update(manufacturer="TEST", order_code="122", model="Test")
        changed.append(extra)
        cls.changed = changed
        cls.package = archive(create_files(changed, cls.future))

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib = Library(Path(tmp.name) / "test.sqlite3")

    def test_current_github_zip_is_a_noop(self):
        raw = archive({"Voltverk-verndata/" + k: v for k, v in self.base.items()})
        plan = prepare(self.lib, raw)
        self.assertEqual((plan.count, plan.changes), (len(self.original), ()))
        with self.assertRaises(ValueError):
            install(self.lib, plan)
        self.assertEqual(current(self.lib.path)[0], BUNDLED_VERSION)

    def test_atomic_install_pins_existing_equipment_and_protects_local_profiles(self):
        local = self.lib.save(dict(self.original[0], id="LOCAL-1"))
        node = dict(kind="breaker", data={"tag": "Q1"})
        node["data"] = apply_equipment(node, self.lib.all()[0])
        before = deepcopy(node)
        self.assertEqual(node["data"]["catalogue_version"], BUNDLED_VERSION)
        plan = prepare(self.lib, self.package)
        self.assertCountEqual([x[0] for x in plan.changes], ["Ny","Utgår","Endret"])
        self.assertEqual(current(self.lib.path)[0], BUNDLED_VERSION)
        install(self.lib, plan)
        self.assertEqual(node, before)
        renewed = {x["id"]: x for x in Library(self.lib.path).all()}
        self.assertIn(self.test_id, renewed)
        self.assertNotIn(self.original[1]["id"], renewed)
        self.assertIn("IEC-MCB-C16", renewed)
        self.assertEqual(renewed["LOCAL-1"], local)
        node["data"] = apply_equipment(node, renewed[self.original[0]["id"]])
        self.assertEqual(node["data"]["catalogue_version"], self.future)
        self.assertEqual(node["data"]["description"], self.changed[0]["data"]["description"])
        with self.assertRaises(ValueError):
            install(self.lib, plan)
        with self.assertRaises(ValueError):
            prepare(self.lib, archive(self.base))
        restore(self.lib)
        self.assertEqual(current(self.lib.path)[0], BUNDLED_VERSION)
        self.assertIn(local, self.lib.all())
        self.assertEqual(node["data"]["catalogue_version"], self.future)

    def test_no_collision_even_if_local_save_after_preview(self):
        plan = prepare(self.lib, self.package)
        self.lib.save(dict(self.original[0], id=self.test_id.lower()))
        with self.assertRaisesRegex(ValueError, "lokale"):
            install(self.lib, plan)
        self.assertEqual(current(self.lib.path)[0], BUNDLED_VERSION)

    def test_rejects_forged_or_malformed_records(self):
        row = self.original[0]
        files = create_files([row], self.future)
        path = next(k for k in files if k.startswith("devices/"))
        for addition in ({path: files[path]+b" "}, {"devices/missing.json":b"{}"},
                         {"../rogue": b"bad"}, {"index.json":b'{"devices":[],"devices":[]}'}):
            with self.assertRaises(ValueError):
                read_archive(archive({**files, **addition}))
        for changes in ({"rating":True}, {"rating":0}, {"curve_points":[[3,3,1],[4,1,2]]},
                        {"instantaneous_a":[5,1]}, {"curve_conditions":""},
                        {"bound_t_s":0.001}, {"equipment_ref":"file:"}):
            with self.assertRaises(ValueError):
                validate_device(dict(row, data={**row["data"], **changes}))
        dc = deepcopy(next(r for r in self.original if "dc_trip_points" in r["data"]))
        dc["data"]["dc_trip_points"] *= 2
        with self.assertRaises(ValueError):
            validate_device(dc)

    def test_rejects_reused_identifiers_and_untrusted_trip_models(self):
        model = deepcopy(next(r for r in self.original if "protection_model" in r["data"]))
        model["id"] = "new-model"
        for row in (model, dict(self.original[0], data=dict(self.original[0]["data"], rating=20)),
                    dict(self.original[0], id="OT40F3")):
            with self.assertRaises(ValueError):
                prepare(self.lib, archive(create_files([row], self.future)))
        with self.assertRaises(ValueError):
            prepare(self.lib, archive(create_files(self.changed, BUNDLED_VERSION)))

    def test_no_expanded_icu_or_repeated_article_in_arc_report(self):
        from arc_flash_catalog import _one
        item = next(r for r in self.original if r["data"]["order_code"] == "C63N32D630")
        extended = dict(item, data=dict(item["data"], icu_ratings=[dict(min_v=800,max_v=2000,ka=45)]))
        with self.assertRaisesRegex(ValueError, "innstillingsmodellen"):
            prepare(self.lib, archive(create_files([extended], self.future)))
        original = next(r for r in self.original if r["data"]["order_code"] == "A9F74316")
        duplicate = dict(original, id="New", data=dict(original["data"], poles=1, rating=1))
        with self.assertRaisesRegex(ValueError, "Duplisert"):
            create_files([original, duplicate], self.future)
        ctx = dict(system="AC3", voltage_v=400, frequency_hz=50)
        result = _one(duplicate, original["data"], ctx, 5000, [("Min",2,.25)])
        self.assertFalse(result["mounted"])
        self.assertFalse(result["times"])

    def test_changed_curve_cannot_reuse_a_reviewed_clearing_time(self):
        original = next(r["data"] for r in self.original if r["data"]["order_code"] == "A9F74316")
        ctx = dict(system="AC3", voltage_v=400, frequency_hz=50)
        self.assertEqual(assess_fault(original, ctx, 250, "3P", .1).upper_s, .01)
        for update in ({"instantaneous_a": None}, {"curve_points":[[150,3,5],[300,2,4]]},
                       {"curve_time_kind":"trip"}, {"curve_ref":"Annen kilde"}):
            data = dict(original, **update)
            if not data.get("instantaneous_a"):
                data.pop("instantaneous_a")
            self.assertNotEqual(assess_fault(data, ctx, 250, "3P", .1).time_kind, "total_clearing")

    def test_preview_search_install_and_return_to_bundled(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        window = CatalogueWindow(root, self.lib)
        window.find.set("2905744")
        self.assertEqual(len(window.table.get_children()), 6)
        self.assertIn("10 A", window.table.item(window.table.get_children()[-1], "values")[-1])
        with patch("vern_updates.download", return_value=self.package):
            window.fetch.invoke()
            deadline = time.monotonic() + 20
            while window.job and time.monotonic() < deadline:
                root.update()
                time.sleep(.02)
        self.assertIsNotNone(window.update_plan, window.message.cget("text"))
        self.assertEqual(len(window.table.get_children()), 3)
        window.find.set("Testutstyr")
        self.assertEqual(len(window.table.get_children()), 1)
        window.apply.invoke()
        self.assertEqual(current(self.lib.path)[0], self.future)
        with patch("vern_updates.messagebox.askyesno",return_value=True):
            window.revert.invoke()
        self.assertEqual(current(self.lib.path)[0], BUNDLED_VERSION)
