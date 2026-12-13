"""Verify the ribbon artwork at real display sizes, without a graphics package."""

from itertools import product
import tkinter as tk
from types import SimpleNamespace
import unittest
import zlib

from localization import LANGUAGES, get_language, set_language
from ribbon import ACTIVE, LABELS, TEAL, Ribbon
from ribbon_icons import _glyph, _png, icon, icon_size


def alpha_rows(key, size):
    # The ribbon emits a single IDAT chunk of unfiltered RGBA rows.
    png = _png(size, bytes.fromhex(TEAL[1:]), tuple(_glyph(key).shapes))
    pixels = zlib.decompress(png.split(b"IDAT", 1)[1])
    stride = 1 + 4 * size
    return tuple(pixels[i+4:i+stride:4] for i in range(0, len(pixels), stride))


class Artwork(unittest.TestCase):
    def test_distinct_symbols_have_coverage_and_clear_margins(self):
        seen = {}
        for key in LABELS:
            with self.subTest(tool=key):
                rows = alpha_rows(key, 24)
                self.assertEqual(len(rows), 24)
                self.assertFalse(any(rows[0] + rows[-1]))
                self.assertFalse(any(row[0] or row[-1] for row in rows))
                levels = set(b"".join(rows))
                self.assertGreater(max(levels), 160)
                self.assertGreater(len(levels), 2)
                self.assertIsNone(seen.get(rows), f"{key} duplicates {seen.get(rows)}")
                seen[rows] = key

    def test_diagonal_pointer_edges_have_partial_alpha_at_each_scale(self):
        for pixels in (24, 30, 36, 42, 48, 60, 72):
            with self.subTest(pixels=pixels):
                rows = alpha_rows("select", pixels)
                self.assertEqual(len(rows), pixels)
                # The upper diagonal crosses several rows. An aliased outline
                # or nearest-neighbour scaling has no intermediate coverage.
                edges = b"".join(row[pixels//3:] for row in rows[pixels//6:pixels//2])
                self.assertGreater(len(set(edges)), 8)
                self.assertTrue(any(0 < alpha < 80 for alpha in edges))
                self.assertTrue(any(160 < alpha < 255 for alpha in edges))


class CanvasArtwork(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        # Windows Tk can share a display between successive interpreters.
        self.addCleanup(self.root.tk.call, "tk", "scaling", self.root.tk.call("tk", "scaling"))

    def test_native_tk_renders_at_screen_dpi_and_preserves_hover_background(self):
        root = self.root
        for dpi, expected in ((96, 24), (120, 30), (144, 36), (192, 48)):
            with self.subTest(dpi=dpi):
                root.tk.call("tk", "scaling", dpi / 72)
                size = icon_size(root)
                self.assertEqual(size, expected)
                canvas = tk.Canvas(root, width=size, height=size, highlightthickness=0, bg="white")
                icon(canvas, "select", TEAL)
                canvas.configure(bg=ACTIVE)
                self.assertEqual(canvas.bbox("all"), (0, 0, size, size))
                self.assertTrue(canvas._ribbon_icon.transparency_get(0, 0))
                self.assertFalse(canvas._ribbon_icon.transparency_get(size // 6, size // 2))
                canvas.destroy()

    def test_large_text_keeps_tabs_and_scenario_controls_accessible(self):
        root = self.root
        root.tk.call("tk", "scaling", 192 / 72)
        self.addCleanup(set_language, get_language())
        app = SimpleNamespace(root=root, logo=tk.PhotoImage(master=root, width=32, height=32),
                              project={"settings": {}}, is_reader=lambda: False,
                              scenarios=lambda: None, save_view_preferences=lambda: None,
                              tool="select", tool_buttons={}, arc_window=None)
        ribbon = Ribbon(app, {}, icon)
        buttons = [button for button, _ in ribbon.tabs.values()]
        controls = [*buttons, ribbon.custom_button, ribbon.toggle_button, ribbon.scenario, ribbon.config_button]
        for language, width in product(LANGUAGES, (920, 1600, 920)):
            set_language(language)
            ribbon.refresh("Test")
            root.geometry(f"{width}x600+0+0")
            root.update()
            ribbon.tabs["AI"][0].invoke()
            self.assertIn("agent_config", ribbon.buttons)
            for collapsed in (True, False):
                ribbon.toggle_button.invoke()
                root.update()
                self.assertEqual(ribbon.collapsed, collapsed)
                for widget in controls:
                    with self.subTest(language=language, width=width, collapsed=collapsed, widget=str(widget)):
                        self.assertTrue(widget.winfo_ismapped())
                        self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth())
                        left = widget.winfo_rootx() - ribbon.winfo_rootx()
                        self.assertGreaterEqual(left, 0)
                        self.assertLessEqual(left + widget.winfo_width(), ribbon.winfo_width())
