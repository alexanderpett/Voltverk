import os
import tkinter as tk
import unittest
from copy import deepcopy
from tkinter import ttk
from time import monotonic

from circuit_fields import (
    CircuitFields,
    board_summary,
    feed_choices,
    groups_for,
    installed_cable_summary,
)
from engineering import evaluate
from equipment_types import NAMES
from project import example_project, validate_project


class CircuitFieldValues(unittest.TestCase):
    def test_fields_are_unique_and_typed_for_each_symbol(self):
        p = example_project()
        obj = p["nodes"][0]
        for kind in NAMES:
            obj["kind"] = kind
            tabs = groups_for(p, "node", obj)
            fields = [
                f.key for _, groups in tabs for _, fields, _ in groups for f in fields
            ]
            self.assertEqual(len(fields), len(set(fields)), kind)
        tabs = dict(groups_for(p, "edge", dict(p["edges"][0], data={"kind": "cable"})))
        self.assertIn("Kabelkontroll", tabs)

    def test_board_shows_power_and_reserve_only_from_selected_engine_result(self):
        p = example_project()
        p["nodes"][0]["data"]["existing_a"] = 0
        p["edges"].append(
            {"id": "F2", "source": "Q1", "target": "M1", "data": {"kind": "wire"}}
        )
        rows = [r for r in evaluate(p) if (r["scope"], r["id"]) == ("node", "T1")]
        view = dict(board_summary(rows, {"system": "AC3"}))
        self.assertEqual(view["Aktiv effekt P"], "22 kW")
        self.assertEqual(view["Tilsynelatende effekt S"], "24,4444 kVA")
        self.assertIn("214,", view["Strømreserve"])
        partial = {
            "key": "capacity",
            "status": "pending",
            "modeled_phase_currents_a": {"L1": 25, "L2": 0, "L3": 0, "N": 25},
        }
        view = dict(board_summary([partial], {"system": "AC3"}))
        self.assertIn("L1  25 A", view["Tegnet last alene"])
        self.assertEqual(view["Aktiv effekt P"], "Uavklart")

    def test_first_cable_tab_hides_manual_impedance_and_blocks_stale_iz(self):
        p = example_project()
        obj = p["edges"][0]
        data = obj["data"] = {
            "kind": "cable",
            "area": 6,
            "iz": 48,
            "length": 22,
            "cable_basis": {
                "name": "BFOU 3×6",
                "area": 6,
                "ampacity": 48,
                "temperature": 45,
                "method": "B4",
            },
        }
        groups = dict(groups_for(p, "edge", obj))
        first_fields = {f.key for _, fields, _ in groups["Kabel"] for f in fields}
        manual_fields = {
            f.key for _, fields, _ in groups["Manuelle kabeldata"] for f in fields
        }
        self.assertNotIn("rho", first_fields)
        self.assertIn("rho", manual_fields)
        self.assertNotIn("length", manual_fields)
        self.assertTrue({"length", "ambient_temp", "installation", "cable_grouping", "cable_extra_factor"} <= first_fields)
        self.assertIn("cable_factor", manual_fields)
        self.assertNotIn("cable_factor", first_fields)
        summary = dict(installed_cable_summary(data, {"ambient_temp": "90,0"}))
        self.assertEqual(summary["Omgivelsestemperatur"], "90 °C")
        self.assertEqual(summary["Korrigert Iz ved aktuell temperatur"], "Uavklart")
        good = dict(installed_cable_summary(data, {"ambient_temp": 45}))
        self.assertEqual(good["Korrigert Iz ved aktuell temperatur"], "48 A")

    def test_changing_manual_ambient_requires_new_phase_and_neutral_ampacities(self):
        from inspector import review_input_change

        original = {"kind": "cable", "ambient_temp": "45,0", "iz": 51, "neutral_iz": 42}
        for edited, expected in [
            ({"ambient_temp": 90}, {}),
            ({"ambient_temp": 90, "iz": 24}, {"iz": 24}),
            (
                {"ambient_temp": 90, "iz": 24, "neutral_iz": 17},
                {"iz": 24, "neutral_iz": 17},
            ),
            ({"ambient_temp": 45.0}, {"iz": 51, "neutral_iz": 42}),
        ]:
            values = dict(original, **edited)
            review_input_change("edge", original, values, set(edited))
            self.assertEqual(
                {k: values[k] for k in ("iz", "neutral_iz") if k in values}, expected
            )

    def test_manual_ampacities_follow_method_e_layout_edits(self):
        from cable_catalog import GENERAL
        from cable_method_e import CLEARANCE
        from inspector import review_input_change

        ratings = {"iz": 40, "neutral_iz": 24}
        original = dict(ratings, installation="E", cable_e_trays=2, cable_e_clearance=CLEARANCE)
        for method, patch, expected in (
            ("E", {"cable_e_clearance": None}, {}),
            (None, {"cable_e_clearance": None, "iz": 32}, {"iz": 32}),
            ("E", {"cable_e_trays": 2}, ratings),
            (GENERAL, {"cable_e_trays": 3}, ratings),
        ):
            with self.subTest(method=method, patch=patch):
                before = dict(original, installation=method)
                values = dict(before, **patch)
                review_input_change("edge", before, values, set(patch))
                self.assertEqual({k: values[k] for k in ratings if k in values}, expected)

    def test_feed_references_survive_renaming_or_removal(self):
        p = example_project()
        self.assertIn("T1", dict(feed_choices(p, "Q1", None)))
        self.assertNotIn("Q1", dict(feed_choices(p, "Q1", None)))
        self.assertTrue(
            dict(feed_choices(p, "Q1", "MISSING"))["MISSING"].startswith(
                "Slettet referanse"
            )
        )


@unittest.skipUnless(os.name == "nt" or os.environ.get("DISPLAY"), "Krever Tk-skjerm")
class NativeCircuitTabTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.p = example_project()
        obj = self.p["nodes"][1]
        obj.update(
            kind="ups", data={"ups_static_i2t": 2e5, "unknown_field": {"kept": True}}
        )
        self.book = ttk.Notebook(self.root)
        self.book.pack()
        self.original = deepcopy(self.p)
        self.form = CircuitFields(
            self.book, self.p, ("node", obj["id"]), results=evaluate(self.p)
        )

    def test_advanced_cable_controls_preserve_scopes_and_legacy_e_inputs(self):
        from pathlib import Path
        from cable_catalog import GENERAL
        from circuit_editor import CircuitEditor
        from project import load_project

        p = load_project(Path(__file__).resolve().parents[1] / "examples" / "Febdok-referanse-230V-IT.voltverk")
        edge = next(e for e in p["edges"] if e["id"] == "W1")
        edge["data"]["local_only_settings"].append("future_scope")
        edge["data"]["future_metadata"] = {"keep": 1}
        editor = CircuitEditor(self.root, p, ("edge", "W1"))
        form = editor.fields
        self.assertEqual(form.variables["cable_e_circuits"].get(), "8")
        self.assertEqual(form.values(), {})
        method = form.fields["installation"]
        form.variables["cable_e_circuits"].set("2,5")
        with self.assertRaisesRegex(ValueError, "helt antall"):
            form.values(focus_error=False)
        form.variables["installation"].set(method.display(GENERAL))
        self.assertNotIn("cable_e_circuits", form.values())
        form.variables["installation"].set(method.display("E"))
        self.assertEqual(form.variables["cable_e_circuits"].get(), "2,5")
        form.variables["cable_e_circuits"].set("8")
        form.open_section("Kontrollvalg og referanser")
        form.widgets["skip_adiabatic"].invoke()
        form.scope_choices["drop_limit"].set(True)
        editor.norms.choice.set(editor.norms.labels["custom"])
        editor.norms._choose()
        editor.norms.draft_standard.set("IEC 60364")
        editor.norms.scope.current(1)
        editor.accept()
        saved = next(e["data"] for e in editor.answer["edges"] if e["id"] == "W1")
        self.assertTrue(saved["skip_adiabatic"])
        self.assertEqual(saved["future_metadata"], {"keep": 1})
        self.assertCountEqual(saved["local_only_settings"], ["ambient_temp", "installation",
                              "future_scope", "drop_limit", "standard_profile", "standard"])
        self.assertNotIn("skip_adiabatic", edge["data"])

    def test_cable_overload_preset_and_product_time_fields_are_editable(self):
        from field_guidance import IEC_OVERLOAD_RULE
        from pathlib import Path
        from project import load_project
        model = load_project(Path(__file__).resolve().parents[1] / "examples" / "Automatsikring-C16.voltverk")
        model["settings"].pop("defaults", None)
        before = deepcopy(model)
        cable_form = CircuitFields(ttk.Notebook(self.root), model, ("edge", "W1"))
        page = cable_form.pages["Kabelkontroll"]
        self.assertIs(cable_form.page_of["i2_rule_ref"], page)
        stack = [page]
        while stack:
            control = stack.pop()
            stack.extend(control.winfo_children())
            if isinstance(control, ttk.Button) and control["text"] == "Bruk generelt IEC-krav (1,45 × Iz)":
                control.invoke()
                break
        self.assertEqual(cable_form.values(), dict(i2_rule_ref=IEC_OVERLOAD_RULE, i2_factor=1.45))
        self.assertEqual(model, before)
        device = next(n for n in model["nodes"] if n["id"] == "Q1")
        device["data"]["adjustable_ir"] = True
        breaker_form = CircuitFields(ttk.Notebook(self.root), model, ("node", "Q1"))
        for key in ("i2_a", "i2_ref", "i2_setting_a", "i2_time_s"):
            self.assertIs(breaker_form.page_of[key], breaker_form.pages["Utløsedata"])

    def test_ups_edit_null_decimal_reference_and_cancel(self):
        form = self.form
        self.assertEqual(form.values(), {})
        self.assertIn("Bypass og feildata", form.pages)
        form.variables["ups_static_i2t"].set("")
        form.variables["ups_short_duration_s"].set("0,125")
        options = dict(form.fields["ups_rectifier_feed_id"].choices)
        form.variables["ups_rectifier_feed_id"].set(options["T1"])
        self.assertEqual(
            form.values(),
            {
                "ups_static_i2t": None,
                "ups_short_duration_s": 0.125,
                "ups_rectifier_feed_id": "T1",
            },
        )
        self.assertEqual(self.p, self.original)

    def test_ups_stops_reconfiguring_after_window_resize(self):
        self.book.pack(fill="both", expand=True)
        self.root.deiconify()
        page = self.form.pages["UPS"]
        stable_since = None

        def resized(_event):
            nonlocal stable_since
            stable_since = None

        for group in page.blocks:
            group.bind("<Configure>", resized, add=True)

        def layout_reached(width):
            if self.root.winfo_width() != width or self.book.winfo_width() != width:
                return False
            viewport = page.view.winfo_width()
            columns = 2 if viewport >= page.minimum_pair_width else 1
            if page.columns != columns or page.content.winfo_width() != viewport:
                return False
            # Grid uses symmetric horizontal padding. Check that the visible first
            # row actually fills the new width, including after a delayed WM resize.
            left, right = page.blocks[0], page.blocks[columns - 1]
            right_margin = viewport - right.winfo_x() - right.winfo_width()
            return left.winfo_ismapped() and abs(left.winfo_x() - right_margin) <= 1

        # The window manager clamps requests wider than the available desktop.
        wide = min(1180, self.root.winfo_screenwidth() - 64)
        widths = (wide, min(780, round(wide * .72)), min(1000, round(wide * .94)))
        for width in widths:
            stable_since = None
            settled = False
            deadline = monotonic() + 5
            self.root.geometry(f"{width}x650")

            def poll():
                nonlocal stable_since, settled
                now = monotonic()
                if now >= deadline:
                    self.root.quit()
                    return
                if layout_reached(width):
                    if stable_since is None:
                        stable_since = now
                    elif now - stable_since >= 0.4:
                        settled = True
                        self.root.quit()
                        return
                else:
                    stable_since = None
                self.root.after(25, poll)

            # Timers keep running during geometry churn. An unbounded call to
            # update_idletasks() could hang on exactly the regression under test.
            self.root.after(0, poll)
            self.root.mainloop()
            self.assertTrue(settled, f"UPS-layouten stabiliserte seg ikke ved {width} px "
                            f"(visningsbredde {page.view.winfo_width()} px, {page.columns} kolonner).")

    def test_numeric_validation_moves_to_the_correct_tab(self):
        self.form.variables["ups_short_duration_s"].set("inf")
        with self.assertRaisesRegex(ValueError, "endelig tall"):
            self.form.values()
        self.assertEqual(self.book.select(), str(self.form.pages["Bypass og feildata"]))
        self.form.variables["ups_short_duration_s"].set("0,4")
        self.form.refresh_results(evaluate(self.p))
        self.root.update_idletasks()
        self.assertEqual(self.form.values(), {"ups_short_duration_s": 0.4})
        validate_project(self.p)


class AdviceForInputTests(unittest.TestCase):
    def test_active_power_accepts_watts_or_kilowatts_and_preserves_constraints(self):
        from inspector import LOAD
        for text, wanted in (("18 W", .018), ("0,018 kW", .018), ("0.018", .018),
                             ("500W", .5), ("0 W", 0), ("", None)):
            self.assertEqual(LOAD.read(text), wanted)
        for invalid in ("18 kWh", "12 V", "-1 W", "nan kW", "W"):
            with self.assertRaises(ValueError):
                LOAD.read(invalid)

    def test_numerical_proposals_require_matching_equipment_and_coherent_data(self):
        from field_guidance import advice_for
        data = {"source_type": "generator", "generator_kw": 80, "generator_pf": 0.8}
        result = advice_for("rated_kva", kind="source", data=data)
        self.assertEqual(result.suggestions, ("100",))
        self.assertIn("Pn / cos φ", result.help)
        self.assertFalse(advice_for("rated_kva", kind="ups", data=data).suggestions)
        self.assertFalse(advice_for("rated_kva", kind="source", data={**data, "generator_pf": 1.5}).suggestions)
        result = advice_for("transformer_ux_pct", kind="transformer",
                            data={"transformer_uk_pct": "5", "transformer_ur_pct": 3})
        self.assertEqual(result.suggestions, ("4",))
        self.assertIn("%", result.prompt)
        for uk, ur, wanted in ((6, 0, "6"), (6, 6, "0")):
            self.assertEqual(advice_for("transformer_ux_pct", kind="transformer",
                                        data={"transformer_uk_pct": uk,
                                              "transformer_ur_pct": ur}).suggestions, (wanted,))
        self.assertFalse(advice_for("transformer_ux_pct", kind="transformer",
                                    data={"transformer_uk_pct": 2, "transformer_ur_pct": 3}).suggestions)


@unittest.skipUnless(os.name == "nt" or os.environ.get("DISPLAY"), "Krever Tk-skjerm")
class GuidedNativeInputTests(unittest.TestCase):
    def setUp(self):
        from project import new_project
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.p = new_project()
        self.p["settings"]["defaults"] = {"frequency": 60, "drop_limit": 0, "system": "AC3"}
        self.p["nodes"] = [dict(id="T", kind="board", x=0, y=0, name="Hovedtavle",
                                data={"voltage": 690, "state": "closed"}),
                           dict(id="B", kind="board", x=10, y=100, name="Underfordeling", data={})]
        self.p["edges"] = [dict(id="F", source="T", target="B", data={"kind": "wire"})]
        self.book = ttk.Notebook(self.root)
        self.book.pack(fill="both", expand=True)
        self.root.geometry("850x600")

    def test_ghost_is_read_only_until_chosen_and_custom_values_are_allowed(self):
        form = CircuitFields(self.book, self.p, ("node", "B"))
        self.root.update()
        item = form.widgets["voltage"]
        self.assertEqual(item.get(), "")
        self.assertIn("690 V", item.prompt_widget.cget("text"))
        self.assertIn("Hovedtavle", item.field_advice().help)
        self.assertIn("Prosjekt", form.widgets["frequency"].field_advice().help)
        self.assertIn("trefase", form.widgets["system"].prompt_widget.cget("text"))
        self.assertEqual(form.values(), {})
        item.set("487,5")
        self.assertEqual(form.values(), {"voltage": 487.5})
        item.set("")
        self.assertEqual(form.values(), {})
        frequency = form.widgets["frequency"]
        frequency.current(frequency.cget("values").index("60"))
        self.assertEqual(form.values(), {"frequency": 60})
        self.assertEqual(self.p["nodes"][-1]["data"], {})
        from field_guidance import advice_for
        self.assertIn("0 %", advice_for("drop_limit", effective=form.input_context).prompt)

    def test_socket_product_rating_is_a_separate_optional_field(self):
        self.p["nodes"][-1]["kind"] = "socket"
        form = CircuitFields(self.book, self.p, ("node", "B"))
        field = form.widgets["rating"]
        self.assertIn("16", field.cget("values"))
        self.assertEqual(form.values(), {})
        field.set("16")
        self.assertEqual(form.values(), {"rating": 16})
        self.assertEqual(form.variables["kw"].get(), "")
        form.variables["kw"].set("18 W")
        self.assertEqual(form.values(), {"rating": 16, "kw": .018})

    def test_new_nameplate_values_offer_calculated_value_without_committing_it(self):
        self.p["nodes"][-1].update(kind="source", data={"source_type": "generator"})
        form = CircuitFields(self.book, self.p, ("node", "B"))
        self.root.update()
        form.variables["generator_kw"].set("72,0")
        form.variables["generator_pf"].set("0,8")
        proposal = form.widgets["rated_kva"]
        self.assertEqual(proposal.prompt_widget.cget("text"), "Forslag · 90 kVA")
        self.assertEqual(proposal.get(), "")
        self.assertNotIn("rated_kva", form.values())
        self.root.tk.call(proposal.cget("postcommand"))
        proposal.current(0)
        self.assertEqual(form.values()["rated_kva"], 90)
        self.assertNotIn("rated_kva", self.p["nodes"][-1]["data"])

    def test_all_inputs_show_help_and_preserve_unknown_imported_choices(self):
        self.p["nodes"][-1]["data"] = {"system": "IMPORT_CUST", "manufacturer": "Tidligere fabrikat"}
        form = CircuitFields(self.book, self.p, ("node", "B"))
        self.root.update()
        self.assertEqual(form.widgets["system"].get(), "IMPORT_CUST")
        self.assertEqual(form.values(), {})
        for key, widget in form.widgets.items():
            self.assertTrue(widget.field_advice().help, key)
            self.assertTrue(widget.bind("<F1>"), key)
            if not widget.get():
                self.assertTrue(widget.prompt_widget.cget("text"), key)
        widget = form.widgets["capacity"]
        form.focus_field("capacity")
        widget.focus_force()
        self.root.update()
        widget.event_generate("<F1>")
        self.root.update()
        self.assertIn("tavlebyggeren", form.page_of["capacity"].help_text.get())
        self.assertEqual(form.values(), {})

    def test_narrow_prompt_fits_and_full_guidance_remains_available(self):
        from field_guidance import guided_input
        self.book.pack_forget()
        var = tk.StringVar(self.root)
        entry = guided_input(self.root, var, "certificate", width=7)
        entry.pack()
        self.root.update()
        prompt = entry.prompt_widget
        self.assertTrue(prompt.cget("text").endswith("…"))
        self.assertLessEqual(
            int(self.root.tk.call("font", "measure", prompt.cget("font"), prompt.cget("text"))),
            prompt.winfo_width())
        self.assertEqual(entry.field_advice().prompt, "Fra sertifikatet")
        entry.focus_force()
        self.root.update()
        entry.event_generate("<F1>")
        self.root.update()
        bubble = next(w for w in entry.winfo_children() if isinstance(w, tk.Toplevel))
        self.assertIn("Fra sertifikatet", bubble.winfo_children()[0].cget("text"))
        self.assertEqual(var.get(), "")
