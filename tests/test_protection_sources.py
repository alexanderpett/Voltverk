import tkinter as tk
from unittest import TestCase
from unittest.mock import patch

from equipment_library import SourceText


class SourceLinksTests(TestCase):
    def test_document_links_follow_current_selection(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        view = SourceText(root, width=80)
        view.pack()
        first = "https://example.org/old.pdf#page=3"
        second = "https://example.org/new.pdf?a=1&b=2#page=9"
        view.set_content("Kilde " + first)
        view.set_content("Ny kurve " + second + ". Flere opplysninger.")
        root.update()
        ranges = view.tag_ranges("source")
        self.assertEqual(len(ranges), 2)
        self.assertEqual(view.get(*ranges), second)
        x, y, w, h = view.bbox(ranges[0])
        with patch("equipment_library.webbrowser.open") as browser:
            for event in ("<Motion>", "<Button-1>"):
                view.event_generate(event, x=x + w // 2, y=y + h // 2)
                root.update()
            browser.assert_called_once_with(second)
        view.set_content("Prosjektdokument uten lenke")
        self.assertFalse(view.tag_ranges("source"))
