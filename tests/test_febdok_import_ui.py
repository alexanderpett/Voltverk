"""Exercise the staged Febdok review before changing the active Voltverk project."""
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from febdok_import_ui import CatalogChoice, FILTERS, ImportReview, choose_febdok_import


def sample(uid, status, kind="cable", group=""):
    return {"guid": uid, "status": status, "kind": kind, "group": group,
            "source_label": "Pumpe" if uid == "C1" else "Reserve",
            "location": f"Tavle A / kurs {uid}", "catalog_id": "",
            "notes": ["Lengde mangler"] if uid == "C1" else [],
            "source_fields": {"Lengde (m)": "0"}, "reason": "Kontroller valgt produkt"}


class Review:
    def __init__(self):
        self.items = [sample("C1", "missing"), sample("C2", "missing"),
                      sample("C3", "source", group="P-v1"), sample("C4", "source", group="P-v1"),
                      sample("C5", "source", group="P-v2"), sample("J1", "missing", kind="rcd")]

    def choices(self, kind):
        return [] if kind == "rcd" else [("copper-4", "Cu, 4 mm²"), ("copper-6", "Cu, 6 mm²")]


def descendants(parent, kind):
    for child in parent.winfo_children():
        if isinstance(child, kind):
            yield child
        yield from descendants(child, kind)


class TestFebdokImportWindow(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.root.destroy)
        self.root.update()
        self.study = {"root": {"reference": "Q1", "description": ""},
                      "counts": {"circuits": 4, "by_element_type": {"DistributionBoard": 2}}}
        self.review = Review()

    def modal(self, owner, kind, run, action):
        errors = []
        def interact():
            child = next(iter(descendants(owner, kind)), None)
            try:
                self.assertIsNotNone(child)
                action(child)
            except Exception as error:
                errors.append(error)
            finally:
                if child is not None and child.winfo_exists():
                    child.destroy()
        self.root.after(15, interact)
        result = run()
        if errors:
            raise errors[0]
        return result

    def test_filter_selection_and_group_scope(self):
        win = ImportReview(self.root, self.study, self.review, "new")
        self.root.update()
        self.assertCountEqual(win.tree.get_children(), ("C1", "C2", "J1"))
        self.assertTrue(win.commit.instate(["disabled"]))
        self.assertIn("Lengde mangler", win.detail.get("1.0", "end"))
        win.query.set("J1")
        self.assertEqual(win.tree.get_children(), ("J1",))
        self.assertTrue(win.catalog_button.instate(["disabled"]))
        win.query.set("")
        win.tree.selection_set("C1")
        def pick(dialog):
            self.assertFalse(dialog.group.get())
            dialog.query.set("Cu 6")
            self.assertEqual(len(dialog.tree.get_children()), 1)
            self.assertTrue(dialog.use.instate(["disabled"]))
            dialog.tree.selection_set(dialog.tree.get_children()[0])
            dialog.accept()
        self.modal(win, CatalogChoice, win.choose_product, pick)
        self.assertEqual(win.resolutions, {"C1": "copper-6"})
        self.assertCountEqual(win.tree.get_children(), ("C2", "J1"))
        win.view.set(FILTERS[2])
        def pick_group(dialog):
            dialog.tree.selection_set("0")
            dialog.group.set(True)
            dialog.accept()
        self.modal(win, CatalogChoice, win.choose_product, pick_group)
        self.assertEqual(win.resolutions, {"C1": "copper-6", "C3": "copper-4", "C4": "copper-4"})
        win.view.set(FILTERS[4])
        self.assertCountEqual(win.tree.get_children(), ("C1", "C3", "C4"))
        win.reset()
        self.assertNotIn("C1", win.resolutions)
        win.view.set(FILTERS[1])
        self.assertEqual(win.tree.get_children(), ("C1",))
        win.allow.invoke()
        win.finish()
        self.assertEqual(win.result, {"resolutions": {"C3": "copper-4", "C4": "copper-4"}, "attach_to": None})

    def test_manual_product_without_local_candidates_and_cancel(self):
        win = ImportReview(self.root, self.study, self.review, "new")
        win.query.set("J1")
        def identify(dialog):
            entries = list(descendants(dialog, ttk.Entry))
            ok = next(b for b in descendants(dialog, ttk.Button) if str(b["text"]) == "Bruk opplysningene")
            self.assertTrue(ok.instate(["disabled"]))
            for entry, value in zip(entries, ("Test", "R-30", "Utstyrsliste punkt 7")):
                entry.insert(0, value)
            ok.invoke()
        self.modal(win, tk.Toplevel, win.enter_manual, identify)
        self.assertEqual(win.resolutions["J1"], {"manufacturer": "Test", "model": "R-30", "reference": "Utstyrsliste punkt 7"})
        win.destroy()
        self.assertIsNone(win.result)

        def cancel(w):
            w.destroy()
        result = self.modal(self.root, ImportReview, lambda: choose_febdok_import(
            self.root, self.study, mode="new", review=self.review), cancel)
        self.assertIsNone(result)

    def test_merge_target_validation_preserves_review(self):
        existing = {"name": "Anlegg", "nodes": [{"id": "B1", "name": "Tavle", "kind": "board"},
                                                 {"id": "L1", "name": "Last", "kind": "load"}]}
        win = ImportReview(self.root, self.study, self.review, "merge", existing)
        self.assertEqual(win.attachment.current(), 0)
        self.assertEqual(len(win.attachment["values"]), 2)
        win.allow.invoke()
        win.attachment.current(1)
        with patch("febdok_network.check_attachment", side_effect=ValueError("Ulike spenninger")), \
                patch("febdok_import_ui.messagebox.showerror") as error:
            win.finish()
            error.assert_called_once()
            self.assertTrue(win.winfo_exists())
        with patch("febdok_network.check_attachment") as check:
            win.finish()
            check.assert_called_once_with(existing, self.study, "B1")
        self.assertEqual(win.result, {"resolutions": {}, "attach_to": "B1"})
