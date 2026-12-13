"""Exercise the native ribbon with real editor tools and isolated user preferences."""

import json
import os
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from equipment_types import GEAR_GROUPS
from localization import get_language, set_language, tr
from main import App
from ribbon import FAVORITES, LABELS, SYMBOLS, TABS, TOOL_LABELS, _layout


class RibbonLayout(unittest.TestCase):
    def test_corrupt_preferences_do_not_add_commands_or_hide_tools(self):
        saved = _layout({})
        saved[FAVORITES]["Mine valg"] = ["save", "close", "delete", "delete", {}]
        saved[SYMBOLS]["Vern"] = ["switch", "mcb", "not-a-tool"]
        saved["AI"] = None
        restored = _layout(saved)
        self.assertEqual(restored[FAVORITES]["Mine valg"], ["delete"])
        self.assertCountEqual(restored[SYMBOLS]["Vern"], GEAR_GROUPS["Vern"])
        self.assertEqual(restored["AI"], _layout({})["AI"])


class DesktopRibbon(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, LOCALAPPDATA=folder.name, XDG_DATA_HOME=folder.name)
        env.start()
        self.addCleanup(env.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        self.app = App(self.root)
        self.ribbon = self.app.ribbon
        self.root.update()

    def drag(self, key, destination):
        widget = self.ribbon.buttons[key][1][2]
        dx = destination.winfo_rootx() + 10 - widget.winfo_rootx()
        dy = destination.winfo_rooty() + 10 - widget.winfo_rooty()
        widget.event_generate("<ButtonPress-1>", x=3, y=3)
        widget.event_generate("<B1-Motion>", x=dx, y=dy)
        widget.event_generate("<ButtonRelease-1>", x=dx, y=dy)
        self.root.update()

    def test_symbol_drag_places_one_component_but_toolbar_drag_reorders(self):
        bar = self.ribbon
        bar.tabs[SYMBOLS][0].invoke()
        self.root.update()
        bar.palette.set("Vern")
        bar.palette.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.drag("mcb", bar.buttons["breaker"][1][2])
        self.assertEqual(bar.groups[SYMBOLS]["Vern"][0], "mcb")
        self.assertEqual(self.app.project["nodes"], [])
        self.drag("mcb", self.app.drawing)
        self.assertEqual(len(self.app.project["nodes"]), 1)
        self.assertEqual(self.app.item()["data"]["device_class"], "Automatsikring")
        self.assertEqual(self.app.tool, "select")
        self.app.undo()
        self.assertEqual(self.app.project["nodes"], [])

    @patch.object(tk.Menu, "tk_popup")
    def test_pin_reorder_across_groups_and_restore_preferences(self, post):
        bar = self.ribbon
        bar.show("AI")
        self.root.update()
        bar.buttons["agent_config"][1][2].event_generate("<Button-3>", x=8, y=5)
        post.assert_called_once()
        context = bar._popup_menu
        context.invoke("Legg til i Favoritter")
        bar.show(FAVORITES)
        self.root.update()
        self.assertIn("agent_config", bar.buttons)
        self.drag("redo", bar.buttons["select"][1][2])
        self.assertEqual(bar.groups[FAVORITES]["Tegning"][:2], ["select", "redo"])
        bar.custom_button.invoke()
        self.assertFalse(context.winfo_exists())
        menu = bar._popup_menu
        ai = menu.nametowidget(menu.entrycget("AI", "menu"))
        checked = ai.entrycget(LABELS["agent_config"], "variable")
        self.assertTrue(self.root.getboolean(self.root.getvar(checked)))
        ai.invoke(LABELS["agent_config"])
        self.assertNotIn("agent_config", bar.buttons)
        bar.toggle_button.invoke()
        self.root.update()
        saved = json.loads(self.app.preference_file.read_text(encoding="utf-8"))["ribbon"]
        self.assertEqual(_layout(saved), bar.groups)
        self.assertTrue(saved["collapsed"])
        self.assertFalse(bar.body.winfo_ismapped())
        bar.tabs[FAVORITES][0].invoke()
        self.root.update()
        self.assertTrue(bar.body.winfo_ismapped())
        bar.custom_button.invoke()
        bar._popup_menu.invoke("Tilbakestill Favoritter")
        self.assertEqual(bar.groups[FAVORITES], _layout({})[FAVORITES])
        self.assertEqual(self.app.history, [])

    def test_scenario_in_collapsed_header_and_undo(self):
        bar = self.ribbon
        bar.toggle()
        self.app.project["settings"]["scenarios"] = {"Reserve": {}}
        self.app.update_title()
        self.root.update()
        self.assertTrue(bar.scenario.winfo_ismapped())
        self.assertEqual(bar.scenario.get(), "Grunnstilling")
        bar.scenario.current(1)
        bar.scenario.event_generate("<<ComboboxSelected>>")
        self.assertEqual(self.app.project["settings"]["scenario"], "Reserve")
        self.assertTrue(self.app.checking)
        bar.scenario.current(0)
        bar.scenario.event_generate("<<ComboboxSelected>>")
        self.assertEqual(self.app.project["settings"]["scenario"], "")
        self.app.undo()
        self.assertEqual(bar.scenario.get(), "Reserve")
        with patch.object(self.app, "is_reader", return_value=True):
            self.app.update_title()
            self.assertTrue(bar.scenario.instate(["disabled"]))

    @patch.object(tk.Menu, "tk_popup")
    def test_translated_ui_preserves_symbol_favorite_and_scenario_ids(self, _post):
        self.addCleanup(set_language, get_language())
        bar = self.ribbon
        set_language("en")
        base_name = tr("Grunnstilling")
        self.app.project["settings"]["scenarios"] = {base_name: {}, "Lagre": {}}
        bar.refresh("Lagre")
        self.root.update()
        self.assertEqual(bar.project.cget("text"), "Lagre")
        self.assertNotEqual(bar.scenario.get(), base_name)
        with patch.object(self.app, "choose_scenario") as choose:
            for index, expected in [(1, base_name), (0, ""), (2, "Lagre")]:
                bar.scenario.current(index)
                bar.scenario.event_generate("<<ComboboxSelected>>")
                choose.assert_called_with(expected)

        self.assertNotEqual(bar.tabs[SYMBOLS][0].cget("text"), SYMBOLS)
        bar.tabs[SYMBOLS][0].invoke()
        bar.palette.set(tr("Vern"))
        bar.palette.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(bar.symbol_group, "Vern")
        self.assertEqual(bar.buttons["mcb"][1][2].cget("text"), tr("Automatsikring"))
        bar.custom_button.invoke()
        menu = bar._popup_menu
        symbols = menu.nametowidget(menu.entrycget(tr(SYMBOLS), "menu"))
        devices = symbols.nametowidget(symbols.entrycget(tr("Vern"), "menu"))
        devices.invoke(tr("Automatsikring"))
        saved = json.loads(self.app.preference_file.read_text(encoding="utf-8"))["ribbon"]
        self.assertEqual(saved[FAVORITES]["Mine valg"], ["mcb"])

        set_language("nb")
        bar.refresh("Lagre")
        self.assertEqual(bar.palette.get(), "Vern")
        self.assertEqual(bar.groups, _layout(saved))
        bar.show(FAVORITES)
        self.assertEqual(bar.buttons["mcb"][1][2].cget("text"), "Automatsikring")

    def test_tabs_reach_real_actions_and_allow_scrolling(self):
        bar = self.ribbon
        self.root.geometry("920x640+0+0")
        for tab in TABS:
            bar.show(tab)
            self.root.update()
            self.assertTrue(bar.buttons, tab)
        for action in LABELS:
            if action not in TOOL_LABELS and not action.startswith("febdok_"):
                owner = self.app.drawing if action in {"fit", "reset_route", "straighten_route"} else self.app
                self.assertTrue(callable(getattr(owner, action)), action)
        with patch.object(self.app, "review_proposal") as review:
            bar.invoke("review_proposal")
            review.assert_called_once()
        with patch.object(self.app, "import_febdok") as load:
            bar.invoke("febdok_merge")
            load.assert_called_once_with("merge")
        for key in LABELS:
            bar._favorite(key)
        bar.show(FAVORITES)
        self.root.update()
        self.assertTrue(bar.next.winfo_ismapped())
        bar.next.invoke()
        self.root.update()
        self.assertGreater(bar.scroller.xview()[0], 0)
        bar.show("AI")
        self.root.update()
        self.assertFalse(bar.next.winfo_ismapped())


if __name__ == "__main__":
    unittest.main()
