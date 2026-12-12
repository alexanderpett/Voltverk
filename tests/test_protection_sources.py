import tkinter as tk
from unittest import TestCase
from unittest.mock import patch

from equipment_library import SourceText


class SourceLinksTests(TestCase):
    def test_document_links_follow_current_selection(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        view = SourceText(root, width=30, height=6, wrap="char")
        view.pack()
        first = "https://example.org/old.pdf#page=3"
        second = "https://example.org/new.pdf?a=1&b=2#page=9"
        view.set_content("Kilde " + first)
        view.set_content("Ny kurve " + second + ". Flere opplysninger.")
        root.update()
        ranges = view.tag_ranges("source")
        self.assertEqual(len(ranges), 2)
        self.assertEqual(view.get(*ranges), second)

        def click(index):
            x, y, w, h = view.bbox(index)
            for event in ("<ButtonPress-1>", "<ButtonRelease-1>"):
                view.event_generate(event, x=x + w // 2, y=y + h // 2)
            root.update()

        with patch("equipment_library.webbrowser.open") as browser:
            # The last hover may be outside the link, e.g. after a selection change.
            x, y, w, h = view.bbox("1.0")
            view.event_generate("<Motion>", x=x + w // 2, y=y + h // 2)
            click(ranges[0])
            click(ranges[1])  # The trailing period is outside the link.
            browser.assert_called_once_with(second)
            view.set_content("Prosjektdokument uten lenke")
            root.update()
            self.assertFalse(view.tag_ranges("source"))
            click(ranges[0])
            browser.assert_called_once_with(second)
