"""Localized choices, navigation and readouts must never change calculation inputs."""

from copy import deepcopy
import tkinter as tk
import unittest
from unittest.mock import patch

from board_overview import board_summary
from circuit_editor import CircuitEditor
from inspector import CRITERIA, NEUTRAL, SYSTEM, Field, Inspector
from localization import LANGUAGES, get_language, set_language, tr
from project import new_project


def sample():
    project = new_project("Kabel")
    project["nodes"] = [
        dict(id="A", kind="source", name="Vern", x=80, y=80,
             data=dict(system="AC3", voltage=230, frequency=50, earthing="IT")),
        dict(id="B", kind="board", name="Fordeling", x=240, y=80,
             data=dict(description="Avansert", existing_a=0, capacity=80)),
        dict(id="C", kind="breaker", name="Kabel", x=420, y=80, data=dict(rating=16)),
    ]
    project["edges"] = [
        dict(id="W", source="A", target="B", data=dict(kind="cable", length=20)),
        dict(id="L", source="B", target="C", data=dict(kind="wire")),
    ]
    return project


class DialogLabels(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, get_language())

    def test_enums_use_stable_keys_and_references_keep_their_names(self):
        for language in LANGUAGES:
            set_language(language)
            system = SYSTEM.for_display()
            self.assertEqual(system.read(tr("DC · likestrøm")), "DC")
            self.assertEqual(system.read(tr("AC · trefase")), "AC3")
            self.assertIsNone(system.read(tr("Uspesifisert")))
            neutral = NEUTRAL[0].for_display()
            for value in (None, True, False):
                self.assertIs(neutral.read(neutral.display(value)), value)
            ref = Field("time_case", "Driftsbilde").for_display((("", "Ikke angitt"), ("Kabel", "Kabel")))
            self.assertEqual(ref.display("Kabel"), "Kabel")
            self.assertEqual(ref.read("Kabel"), "Kabel")
            self.assertEqual(SYSTEM.label, "Strømart og faseantall")
            self.assertEqual(SYSTEM.display("AC3"), "AC · trefase")

    def test_ambiguous_translations_do_not_merge_two_choices(self):
        with patch("inspector.tr", return_value="same"):
            field = SYSTEM.for_display()
        self.assertEqual(field.read(field.display("AC3")), "AC3")
        self.assertEqual(field.read(field.display("DC")), "DC")

    def test_check_and_board_readouts_are_display_only(self):
        set_language("en")
        self.assertTrue(all(tr(name) != name for name in CRITERIA.values()))
        rows = [dict(key="capacity", status="pass", current_a=10, active_kw=2.2, margin_a=20)]
        self.assertEqual(dict(board_summary(rows, {"system": "DC"}))["Load current Ib"], "10 A")
        set_language("nb")
        self.assertEqual(dict(board_summary(rows, {"system": "DC"}))["Belastningsstrøm Ib"], "10 A")


class LocalizedDialogs(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, get_language())
        set_language("en")
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        self.project = sample()
        self.before = deepcopy(self.project)

    def test_board_tabs_inheritance_and_live_system_changes(self):
        window = CircuitEditor(self.root, self.project, ("node", "B"))
        self.root.update()
        form = window.fields
        self.assertEqual(window.name.get(), "Fordeling")
        self.assertEqual(window._tab(), "Fordeling")
        self.assertEqual(window.book.tab(0, "text"), tr("Fordeling"))
        self.assertEqual(window.book.tab(1, "text"), "Advanced")
        self.assertEqual(form.variables["description"].get(), "Avansert")
        self.assertTrue(form.widgets["system"].field_advice().prompt.startswith("Inherited"))
        self.assertFalse(form.values())
        form.variables["system"].set("DC · direct current")
        self.assertTrue({"phase", "frequency"} <= form.inactive)
        self.assertEqual(form.values(), {"system": "DC"})
        form.variables["system"].set(tr("Uspesifisert"))
        self.assertNotIn("frequency", form.inactive)
        form.variables["board_operator"].set(tr("Sakkyndig eller instruert person"))
        chooser = window.book.chooser
        chooser.current(tuple(chooser["values"]).index(tr("Dokumentasjon")))
        chooser.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(window._tab(), "Dokumentasjon")
        window.calculate()
        self.assertEqual(window._tab(), "Kontroller")
        self.assertEqual(window.book.chooser.get(), tr("Kontroller"))
        window.accept()
        expected = deepcopy(self.before)
        expected["nodes"][1]["data"]["board_operator"] = "skilled"
        self.assertEqual(window.answer, expected)
        self.assertEqual(self.project, self.before)

    def test_cable_route_and_advanced_section_survive_recalculation(self):
        set_language("de")
        window = CircuitEditor(self.root, self.project, ("edge", "W"))
        window._select_tab("Manuelle kabeldata")
        self.assertEqual(window._tab(), "Manuelle kabeldata")
        self.assertEqual(window.book.tab(1, "text"), tr("Avansert"))
        window._select_tab("Kabel")
        form = window.fields
        form.variables["installation"].set(tr("E · Flerleder i luft (inkl. stige)"))
        self.assertTrue(window.cable.route_active("cable_e_spacing"))
        form.variables["cable_e_spacing"].set(tr("Uten avstand"))
        self.assertEqual(form.values()["installation"], "E")
        self.assertEqual(form.values()["cable_e_spacing"], "Uten avstand")
        window._select_tab("Kontroller")
        window.calculate()
        self.assertEqual(window._tab(), "Kontroller")
        window.cancel()
        self.assertEqual(self.project, self.before)

    def test_inspector_switch_and_protection_type_store_native_values(self):
        saved = []
        ui = Inspector(self.root, lambda *args: saved.append(args), self.fail)
        ui.pack()
        ui.show(self.project, ("node", "C"), [])
        self.assertEqual(ui.title["text"], "Properties")
        ui._fields["state"][1].set(tr("Åpen"))
        self.assertTrue(ui.flush())
        self.assertEqual(saved[0][1], "Kabel")
        self.assertEqual(saved[0][2], {"rating": 16, "state": "open"})
        window = CircuitEditor(self.root, self.project, ("node", "C"))
        window.gear_kind.current(tuple(window.gear_kind["values"]).index(tr("Jordfeilautomat")))
        window.gear_kind.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(window.obj["data"]["device_class"], "Jordfeilautomat")
        window.cancel()
        self.assertEqual(self.project, self.before)
