import tkinter as tk
import unittest
from copy import deepcopy
from unittest.mock import patch

from circuit_editor import CircuitDraft, CircuitEditor, CircuitStrip, edit_circuit
from project import example_project
from equipment_types import NAMES


def fixture():
    project = example_project()
    project["edges"].append(
        {"id": "W1", "source": "Q1", "target": "M1", "data": {"kind": "cable"}}
    )
    project["nodes"][-1]["data"]["private_metadata"] = {"original": [1, 2]}
    return project


class Transaction(unittest.TestCase):
    def test_replacing_rating_and_cable_inputs_only_invalidates_changed_draft(self):
        project = fixture()
        project["nodes"][1]["data"].update(curve_ref="old", manufacturer="ABB")
        project["edges"][1]["data"].update(
            area=16,
            iz=80,
            time=0.1,
            time_ref="curve",
            cable_basis={"name": "A", "iz": 80},
        )
        original = deepcopy(project)
        working = CircuitDraft(project)
        self.assertIsNone(working.result())
        working.apply_fields(("edge", "W1"), {"area": 10}, "")
        self.assertNotIn("iz", working.items["edge", "W1"]["data"])
        self.assertNotIn("time_ref", working.items["edge", "W1"]["data"])
        working.apply_fields(("node", "Q1"), {"rating": 32}, "Q1")
        self.assertNotIn("curve_ref", working.items["node", "Q1"]["data"])
        self.assertEqual(project, original)
        self.assertNotIn("name", working.items["edge", "W1"])

    def test_multiple_inputs_and_cycle_show_actual_links(self):
        project = fixture()
        project["edges"].append(
            {
                "id": "alternate",
                "source": "T1",
                "target": "M1",
                "data": {"kind": "wire"},
            }
        )
        project["edges"].append(
            {"id": "return", "source": "M1", "target": "T1", "data": {"kind": "wire"}}
        )
        draft = CircuitDraft(project)
        ranks, links = draft.local(("node", "M1"))
        self.assertEqual(set(ranks), {"T1", "M1", "Q1"})
        self.assertEqual({e["id"] for e in links}, {"alternate", "F1", "return", "W1"})
        self.assertEqual(len(draft.incoming_boards(("node", "M1"))), 1)


class Modal(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("No graphical display")
        self.root.geometry("900x650")
        self.root.update()
        self.addCleanup(self.root.destroy)

    def test_endpoint_fields_source_shortcut_and_draft_cancel(self):
        from circuit_fields import ENDPOINT_TAB
        from project import load_project
        from pathlib import Path
        model = load_project(Path(__file__).resolve().parents[1] / "examples" / "Selektivitet.voltverk")
        old = deepcopy(model)
        editor = CircuitEditor(self.root, model, ("edge", "W3"))
        editor._select_tab(ENDPOINT_TAB)
        self.root.update()
        self.assertEqual(editor.book.tab(editor.book.select(), "text"), "Avansert")
        form = editor.fields
        self.assertFalse(form.variables["endpoint_time_limit"].get())
        form.variables["phase"].set("L1–N")
        form.variables["endpoint_time_limit"].set("0,27")
        form.variables["endpoint_time_ref"].set("Krav for øvingskurs §2")
        editor._open_endpoint_source(("node", "S1"))
        self.assertEqual(editor._tab(), "Kortslutningsdata")
        self.assertEqual(editor.fields.fault_inputs.kind, "LN")
        editor._return_from_source()
        self.assertEqual(editor.book.tab(editor.book.select(), "text"), "Avansert")
        self.assertEqual(editor.key, ("edge", "W3"))
        data = editor.session.items[editor.key]["data"]
        self.assertEqual(data["phase"], "L1-N")
        self.assertEqual(data["endpoint_time_limit"], .27)
        self.assertNotIn("time_limit", data)
        editor.cancel()
        self.assertEqual(model, old)

    def test_two_ups_inputs_have_separate_wire_routes_and_terminal_symbols(self):
        p = {
            "version": 2,
            "name": "UPS",
            "settings": {},
            "nodes": [
                {
                    "id": uid,
                    "kind": kind,
                    "name": uid,
                    "x": 100 * i,
                    "y": 100 * i,
                    "data": {},
                }
                for i, (uid, kind) in enumerate(
                    (
                        ("QB", "breaker"),
                        ("QR", "breaker"),
                        ("US", "ups"),
                        ("T", "board"),
                    )
                )
            ],
            "edges": [
                {"id": eid, "source": src, "target": dst, "data": {"kind": "cable"}}
                for eid, src, dst in (
                    ("bypass", "QB", "US"),
                    ("rectifier", "QR", "US"),
                    ("out", "US", "T"),
                )
            ],
        }
        p["nodes"][2]["data"].update(
            ups_rectifier_feed_id="QR", ups_bypass_feed_id="QB"
        )
        strip = CircuitStrip(self.root, CircuitDraft(p), lambda _: None)
        strip.pack(fill="x")
        strip.choose(("node", "US"))
        self.root.update()
        canvas = strip.canvas

        def items(key, typ):
            tag = next(t for t, o in strip.tags.items() if o == key)
            return [i for i in canvas.find_withtag(tag) if canvas.type(i) == typ]

        rect = canvas.coords(items(("edge", "rectifier"), "line")[0])
        bypass = canvas.coords(items(("edge", "bypass"), "line")[0])
        self.assertEqual(rect[-2], bypass[-2])
        self.assertLess(rect[-1], bypass[-1])
        self.assertNotEqual(rect[2], bypass[2])  # Distinct vertical bends, too.
        self.assertLess(max(rect[1::2]), min(bypass[1::2]))
        ports = items(("node", "US"), "oval")
        self.assertEqual(len(ports), 2)
        port_centres = sorted(
            (canvas.coords(i)[1] + canvas.coords(i)[3]) / 2 for i in ports
        )
        for center, terminal_y in zip(port_centres, [rect[-1], bypass[-1]], strict=True):
            self.assertAlmostEqual(center, terminal_y)
        # Selecting either incoming edge does not collapse the UPS to a single port.
        strip.choose(("edge", "bypass"))
        self.root.update()
        self.assertEqual(len(items(("node", "US"), "oval")), 2)
        self.assertEqual(p["nodes"][2]["data"]["ups_rectifier_feed_id"], "QR")

    def test_load_type_dropdown_preserves_typed_edits_and_cancel(self):
        project = fixture()
        for accept in (False, True):
            win = CircuitEditor(self.root, project, ("node", "M1"))
            self.root.update()
            self.assertTrue(win.load_kind.winfo_viewable())
            self.assertEqual(win.load_kind.get(), NAMES["load"])
            win.fields.variables["kw"].set("ikke et tall")
            win.load_kind.current(1)
            win.load_kind.event_generate("<<ComboboxSelected>>")
            self.root.update()
            self.assertEqual(win.obj["kind"], "load")
            self.assertEqual(win.load_kind.get(), NAMES["load"])
            win.fields.variables["kw"].set("1,8")
            win.tag.set("L-01")
            win.load_kind.current(1)
            win.load_kind.event_generate("<<ComboboxSelected>>")
            self.root.update()
            self.assertEqual(win.obj["kind"], "socket")
            self.assertEqual(win.obj["data"]["kw"], 1.8)
            self.assertEqual(win.obj["data"]["tag"], "L-01")
            self.assertIn("ext_length", win.fields.variables)
            win.fields.variables["ext_length"].set("35")
            win.load_kind.current(2)
            win.load_kind.event_generate("<<ComboboxSelected>>")
            self.root.update()
            self.assertEqual(win.obj["kind"], "lamp")
            self.assertNotIn("ext_length", win.fields.variables)
            self.assertEqual(win.obj["inactive_load_data"]["socket"]["ext_length"], 35)
            self.assertTrue(win.navigate(("edge","W1")))
            self.root.update()
            self.assertFalse(win.load_kind.winfo_viewable())
            if accept:
                win.ok_button.invoke()
                self.assertEqual(win.answer["nodes"][-1]["kind"], "lamp")
            else:
                win.cancel_button.invoke()
                self.assertIsNone(win.answer)
            self.assertEqual(project["nodes"][-1]["kind"], "load")
            self.assertEqual(project["nodes"][-1]["data"]["kw"], 22)

    def test_sparse_navigation_cancel_and_ok_are_single_transaction(self):
        project = fixture()
        before = deepcopy(project)
        for accept in (False, True):
            win = CircuitEditor(self.root, project, ("node", "M1"))
            win.grab_set()
            self.root.update()
            win.name.set("Ny last")
            win.fields.variables["kw"].set("20,0")
            self.assertTrue(win.navigate(("edge", "W1")))
            self.assertEqual(win.session.items["node", "M1"]["data"]["kw"], 20)
            self.assertEqual(
                win.session.items["node", "M1"]["data"]["private_metadata"],
                {"original": [1, 2]},
            )
            with patch(
                "cable_table.choose_cable",
                return_value=([{"name": "test"}], {"kind": "cable", "area": 6}),
            ):
                win.pick_cable()
            self.assertEqual(win.session.items["edge", "W1"]["data"]["area"], 6)
            self.assertIs(win.grab_current(), win)
            self.assertEqual(project, before)
            win.calculate()
            self.assertEqual(win._tab(), "Kabel")
            win._select_tab("Kontroller")
            self.root.update()
            self.assertEqual(win.book.tab(win.book.select(), "text"), "Avansert")
            self.assertTrue(win.tree.get_children())
            win.accept() if accept else win.cancel()
            if accept:
                self.assertEqual(win.answer["nodes"][-1]["name"], "Ny last")
                self.assertIn("cable_table", win.answer["settings"])
            else:
                self.assertIsNone(win.answer)
        self.assertEqual(project, before)

    def test_result_recalculation_and_revert_edit(self):
        project = fixture()
        win = CircuitEditor(self.root, project, ("node", "M1"))
        self.root.update()
        win.fields.variables["kw"].set("44")
        win.calculate()
        self.root.update()
        self.assertEqual(win.obj["data"]["kw"], 44)
        win.fields.variables["kw"].set("22")
        win.accept()
        self.assertIsNone(win.answer)

    def test_invalid_draft_retained_original_on_cancel(self):
        project = fixture()
        win = CircuitEditor(self.root, project, ("node", "M1"))
        self.root.update()
        win.fields.variables["kw"].set("hei")
        self.assertFalse(win.navigate(("node", "Q1")))
        self.assertEqual(win.key, ("node", "M1"))
        win.cancel()
        self.assertEqual(project["nodes"][-1]["data"]["kw"], 22)

    def test_real_modal_untouched_returns_none(self):
        project = fixture()

        def finish():
            win = next(
                w for w in self.root.winfo_children() if isinstance(w, CircuitEditor)
            )
            win.accept()

        self.root.after(70, finish)
        self.assertIsNone(edit_circuit(self.root, project, ("node", "Q1")))


if __name__ == "__main__":
    unittest.main()


class LoadConversion(unittest.TestCase):
    def test_connected_load_keeps_identity_demand_and_documented_metadata(self):
        from engineering import evaluate
        from project import load_project, save_project
        from pathlib import Path
        from tempfile import TemporaryDirectory

        project = fixture()
        point = project["nodes"][-1]
        point["name"] = "Lys ved trapp"
        point["data"].update(tag="L-402", manufacturer="Fabrikat", description="Plan 2")
        project["nodes"].append(dict(id="next", kind="lamp", name="Neste", x=270, y=430,
                                     data={"kw": .2, "pf": .85}))
        project["edges"].append(dict(id="loop", source="M1", target="next", data={"kind":"wire"}))
        key = ("node", point["id"])
        draft = CircuitDraft(project)
        original = deepcopy(draft.project)
        baseline = next(r for r in evaluate(project) if r["id"] == "T1" and r["key"]=="capacity")
        for kind in ("socket", "lamp", "load"):
            draft.change_load_type(key, kind)
            current = draft.items[key]
            self.assertEqual({k:v for k,v in current.items() if k not in ("kind","data")},
                             {k:v for k,v in point.items() if k not in ("kind","data")})
            self.assertEqual(current["data"], point["data"])
            rows = evaluate(draft.project)
            self.assertEqual(any(r["id"] == "M1" and r["key"] == "extension" for r in rows),
                             kind == "socket")
            capacity = next(r for r in rows if r["id"] == "T1" and r["key"]=="capacity")
            self.assertAlmostEqual(capacity["current_a"], baseline["current_a"])
        self.assertIsNone(draft.result())
        self.assertEqual(original, project)

        draft.change_load_type(key, "socket")
        obj = draft.items[key]
        area_basis = {"standard_profile": "quarters", "i2_factor": 1, "i2_rule_ref": "Krav BK-01"}
        obj["data"].update(area_basis)
        obj["name"] = "X3 · Stikkontakt"
        obj["data"].update(ext_length=17.5, ext_fault_protection_id="Q1",
                           model="S16", equipment_profile_id="SO16",
                           equipment_profile_fields=["kw", "pf", "model", *area_basis])
        draft.change_load_type(key, "lamp")
        self.assertEqual(obj["name"], "X3 · " + NAMES["lamp"])
        self.assertEqual(obj["data"]["kw"], point["data"]["kw"])
        self.assertEqual({k: obj["data"][k] for k in area_basis}, area_basis)
        for k in ("ext_length", "equipment_profile_id", "model"):
            self.assertNotIn(k, obj["data"])
            self.assertIn(k, obj["inactive_load_data"]["socket"])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "last.voltverk"
            save_project(draft.project, path)
            reopened = CircuitDraft(load_project(path))
        reopened.apply_fields(key, {"kw": 23.1, "description": "Plan 3"}, "X3 · " + NAMES["lamp"])
        reopened.change_load_type(key, "socket")
        after = reopened.items[key]
        self.assertNotIn("inactive_load_data", after)
        self.assertEqual(after["data"]["model"], "S16")
        self.assertEqual(after["data"]["equipment_profile_id"], "SO16")
        self.assertEqual(after["data"]["ext_length"], 17.5)
        self.assertEqual(after["data"]["description"], "Plan 3")
        self.assertEqual(after["data"]["kw"], 23.1)

    def test_manual_model_does_not_overwrite_a_different_types_library_product(self):
        draft = CircuitDraft(fixture())
        key = ("node", "M1")
        draft.change_load_type(key, "socket")
        draft.items[key]["data"].update(model="SO16", equipment_profile_id="socket-profile",
                                         equipment_profile_fields=["kw", "model"])
        draft.change_load_type(key, "lamp")
        draft.items[key]["data"]["model"] = "Armatur A"
        draft.change_load_type(key, "socket")
        self.assertEqual(draft.items[key]["data"]["model"], "SO16")
        self.assertEqual(draft.items[key]["data"]["equipment_profile_id"], "socket-profile")
        draft.change_load_type(key, "lamp")
        self.assertNotIn("equipment_profile_id", draft.items[key]["data"])
        self.assertEqual(draft.items[key]["data"]["model"], "Armatur A")

    def test_copy_preserves_only_valid_bound_references_in_archived_socket(self):
        from editor_actions import graph_fragment, paste_fragment
        from project import new_project

        p = fixture()
        draft = CircuitDraft(p)
        key = ("node","M1")
        draft.change_load_type(key, "socket")
        draft.items[key]["data"].update(ext_fault_protection_id="Q1", ext_fault_trip_ref="Dokument A")
        draft.change_load_type(key, "lamp")
        for include_device in (False, True):
            selection = [key]
            if include_device:
                selection.append(("node","Q1"))
            target = new_project()
            paste_fragment(target, graph_fragment(draft.project, selection))
            lamp = next(n for n in target["nodes"] if n["kind"] == "lamp")
            record = lamp["inactive_load_data"]["socket"]
            self.assertEqual(record["ext_fault_trip_ref"], "Dokument A")
            if include_device:
                self.assertEqual(record["ext_fault_protection_id"],
                                 next(n["id"] for n in target["nodes"] if n["kind"] == "breaker"))
            else:
                self.assertNotIn("ext_fault_protection_id", record)
        draft.change_data(("node", "Q1"), {"rating": 10})
        draft.change_load_type(key, "socket")
        self.assertNotIn("ext_fault_protection_id", draft.items[key]["data"])

    def test_invalid_type_or_archive_is_rejected(self):
        from project import validate_project
        p = fixture()
        d = CircuitDraft(p)
        for key, kind in [(("edge", "W1"),"load"), (("node","Q1"),"socket"),
                          (("node","M1"),"breaker")]:
            with self.assertRaises(ValueError):
                d.change_load_type(key, kind)
        self.assertIsNone(d.result())
        for value in ([], {"lamp": []}, {"board":{}},
                      {"socket":{"equipment_profile_fields": False}}):
            p["nodes"][-1]["inactive_load_data"] = value
            with self.assertRaises(ValueError):
                validate_project(p)
