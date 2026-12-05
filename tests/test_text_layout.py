"""Layout regressions for compact PC displays and large text."""
import os
import tkinter as tk
from tkinter import ttk
import unittest

from native_layout import ScrollableForm, field_label_width, filter_grid, place_dialog, ui_font


@unittest.skipUnless(os.name == "nt" or os.environ.get("DISPLAY"), "Krever Tk-skjerm")
class TextLayoutTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.root.geometry("650x490+8+8")
        self.root.update()

    def test_filter_controls_reflow_without_losing_text_or_focus_values(self):
        root = self.root
        area = ttk.Frame(root)
        area.pack(fill="x")
        controls = [(ttk.Label(area, text=label), ttk.Entry(area))
                    for label in ("Fabrikat", "Modell", "Poltall", "Karakteristikk")]
        controls[3][1].insert(0, "B")
        filter_grid(area, controls, 4, 160)
        for width, columns in ((650, 4), (510, 3), (355, 2), (810, 4)):
            root.geometry(f"{width}x500")
            root.update()
            for index, (cap, entry) in enumerate(controls):
                row, col = divmod(index, columns)
                self.assertEqual(int(cap.grid_info()["row"]), row * 2)
                self.assertEqual(int(entry.grid_info()["column"]), col)
                self.assertLessEqual(entry.winfo_x() + entry.winfo_width(), area.winfo_width())
        self.assertEqual(controls[3][1].get(), "B")

    def test_long_form_scrolls_to_focused_input_with_stationary_actions(self):
        root = self.root
        footer = ttk.Frame(root)
        footer.pack(side="bottom", fill="x")
        button = ttk.Button(footer, text="Bruk nettdata")
        button.pack(side="right")
        form = ScrollableForm(root)
        form.pack(expand=True, fill="both")
        for i in range(40):
            ttk.Label(form.content, text=f"Felt {i}").grid(row=i, column=0)
            entry = ttk.Entry(form.content)
            entry.grid(row=i, column=1)
        form.bind_fields()
        root.update()
        button_position = button.winfo_rooty()
        self.assertTrue(form.yscroll.winfo_ismapped())
        entry.focus_force()
        root.update()
        self.assertGreater(form.canvas.yview()[0], 0)
        y = entry.winfo_rooty() - form.canvas.winfo_rooty()
        self.assertGreaterEqual(y, 0)
        self.assertLessEqual(y + entry.winfo_height(), form.canvas.winfo_height())
        self.assertEqual(button_position, button.winfo_rooty())

    def test_dialog_client_fits_screen_and_words_fit_label_column(self):
        window = tk.Toplevel(self.root)
        place_dialog(window, self.root, (2000, 1600))
        window.update()
        self.assertLessEqual(window.winfo_rootx()+window.winfo_width(), self.root.winfo_screenwidth())
        self.assertLessEqual(window.winfo_rooty()+window.winfo_height(), self.root.winfo_screenheight())
        text = "Omgivelsestemperatur"
        self.assertGreaterEqual(field_label_width(window, text), ui_font(window).measure(text))
