"""Editing wire geometry must leave the circuit ends and equipment data intact."""

from pathlib import Path
from types import SimpleNamespace
import tkinter as tk
import unittest
from unittest.mock import Mock

from drawing import Drawing
from project import load_project
from report import drawing_routes


class FreeDrawing(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.root.destroy)
        self.root.geometry("780x560")
        self.connect = Mock()
        self.route = Mock()
        self.board = Drawing(self.root, Mock(), Mock(), Mock(), self.connect, Mock())
        self.board.on_route = self.route
        self.board.on_rotate = Mock()
        self.board.pack(fill="both", expand=True)
        self.a = dict(id="a", kind="breaker", name="Vern 1", x=100, y=120, data={})
        self.b = dict(id="b", kind="breaker", name="Vern 2", x=380, y=300, data={})
        self.project = {"nodes": [self.a, self.b], "edges": [], "settings": {}}
        self.board.set_model(self.project)
        self.root.update()

    def event(self, x, y, state=0):
        px, py = self.board._screen(x, y)
        return SimpleNamespace(x=px, y=py, state=state)

    def click(self, point, state=0):
        event = self.event(*point, state)
        self.board._press(event)
        self.board._release(event)
        self.root.update()

    def test_waypoints_reverse_with_drag_direction_and_escape_discards_preview(self):
        canvas = self.board
        canvas.set_tool("connect")
        self.root.update()
        self.click(canvas._port("b", "in"))
        self.click((333, 245))
        self.click((253, 170))
        canvas._backtrack(None)
        self.click((210, 160))
        self.click(canvas._port("a", "out"))
        self.connect.assert_called_once_with("a", "b", waypoints=[[210, 160], [330, 240]], routing="direct")
        self.click(canvas._port("a", "in"))
        self.click((50, 80))
        canvas._escape(None)
        self.assertFalse(canvas._bends)
        self.assertIsNone(canvas._wire_start)
        self.assertFalse(self.project["edges"])

    def test_same_terminal_and_temporary_direct_connection(self):
        canvas = self.board
        canvas.set_tool("connect")
        self.root.update()
        self.click(canvas._port("a", "in"))
        self.click(canvas._port("b", "in"))
        self.connect.assert_called_with("a", "b", source_port="in", target_port="in")
        self.click(canvas._port("a", "out"), state=8)
        self.click(canvas._port("b", "in"))
        self.connect.assert_called_with("a", "b", waypoints=[], routing="direct")
        self.click(canvas._port("a", "out"))
        self.click(canvas._port("b", "in"))
        self.connect.assert_called_with("a", "b")
        self.project["nodes"].append(dict(id="joint", kind="junction", name="Felles tilkobling",
                                          terminal_group="in", x=220, y=210, data={}))
        canvas.set_model(self.project)
        self.root.update()
        self.click(canvas._port("a", "out"))
        self.click((220, 210))
        self.connect.assert_called_with("a", "joint")
        self.click((220, 210))
        self.click(canvas._port("b", "in"))
        self.connect.assert_called_with("joint", "b")

    def test_drag_add_remove_bends_and_marquee_uses_actual_diagonal(self):
        canvas = self.board
        edge = dict(id="line", source="a", target="b", routing="direct", data={"kind": "wire"})
        self.project["edges"].append(edge)
        canvas.set_model(self.project, ("edge", "line"))
        self.root.update()
        self.assertEqual([], canvas._within_box((180, 240, 210, 260)))
        self.assertEqual([("edge", "line")], canvas._within_box((230, 200, 250, 220)))
        canvas._press(self.event(240, 210))
        canvas._drag(self.event(200, 320))
        self.root.update()
        self.assertEqual((200, 320), canvas._edge_route(edge)[1])
        self.assertNotIn("waypoints", edge)
        canvas._release(self.event(200, 320))
        self.route.assert_called_once_with("line", [[200, 320]], "direct")
        edge["waypoints"] = [[200, 320]]
        canvas.set_model(self.project, ("edge", "line"))
        self.root.update()
        canvas._press(self.event(200, 320))
        canvas._drag(self.event(240, 340))
        canvas._release(self.event(240, 340))
        self.route.assert_called_with("line", [[240, 340]], "direct")
        self.root.update()
        canvas._double_click(self.event(200, 320))
        self.route.assert_called_with("line", [], "direct")
        canvas.reset_route()
        self.route.assert_called_with("line", [], "orthogonal")

    def test_scroll_zoom_pan_and_switchable_grid(self):
        canvas = self.board
        pointer = (100, 135)
        start = canvas.offset
        event = SimpleNamespace(x=pointer[0], y=pointer[1], delta=120, state=0)
        canvas._wheel(event)
        self.assertEqual(canvas.zoom, 1)
        self.assertGreater(canvas.offset[1], start[1])
        anchor = canvas._world(*pointer)
        event.state = 4
        canvas._wheel(event)
        self.assertGreater(canvas.zoom, 1)
        self.assertAlmostEqual(anchor[0], canvas._world(*pointer)[0])
        self.assertAlmostEqual(anchor[1], canvas._world(*pointer)[1])
        canvas.preferences = {"wheel_zoom": True, "snap": False}
        self.assertEqual(canvas._snap(123.5), 123.5)
        zoom = canvas.zoom
        canvas._wheel(event)
        self.assertEqual(canvas.zoom, zoom)
        x, y = canvas.offset
        canvas.event_generate("<ButtonPress-2>", x=91, y=82)
        canvas.event_generate("<B2-Motion>", x=119, y=136)
        canvas.event_generate("<ButtonRelease-2>", x=119, y=136)
        self.assertAlmostEqual(canvas.offset[0], x + 28)
        self.assertAlmostEqual(canvas.offset[1], y + 54)

    def test_fit_accounts_for_labels_on_both_sides_of_the_diagram(self):
        canvas = self.board
        example = Path(__file__).resolve().parents[1] / "examples" / "Automatsikring-C16.voltverk"
        canvas.set_model(load_project(example))
        canvas.fit()
        self.root.update()
        left, top, right, bottom = canvas.bbox("caption")
        self.assertGreaterEqual(min(left, top), 0)
        self.assertLessEqual(right, canvas.winfo_width())
        self.assertLessEqual(bottom, canvas.winfo_height())
        text = " ".join(canvas.itemcget(i, "text") for i in canvas.find_withtag("caption"))
        self.assertIn("T1", text)
        self.assertIn("Q1", text)
        self.assertEqual(text.count("Foranliggende nett"), 1)

    def test_rotated_terminals_match_report_and_preview_preserves_original(self):
        canvas = self.board
        self.a["rotation"] = 90
        self.b.update(kind="board", rotation=37)
        edge = dict(id="line", source="a", target="b", data={"kind": "wire"})
        self.project["edges"].append(edge)
        canvas.set_model(self.project, ("node", "a"))
        self.root.update()
        self.assertEqual((76, 120), canvas._port("a", "out"))
        self.assertEqual(canvas._edge_route(edge), drawing_routes(self.project)[0]["line"])
        self.assertEqual(canvas._edge_route(edge)[-1], canvas._port("b", "in"))
        knob = next(i for i, hit in canvas._objects.items() if hit == ("rotate", "a"))
        x1, y1, x2, y2 = canvas.coords(knob)
        x, y = canvas._world((x1 + x2) / 2, (y1 + y2) / 2)
        canvas._press(self.event(x, y))
        canvas._drag(self.event(100 - (y - 120), 120 + (x - 100)))
        self.root.update()
        self.assertEqual(canvas._port("a", "out"), (100, 96))
        self.assertEqual(self.a["rotation"], 90)
        canvas._release(self.event(0, 0))
        canvas.on_rotate.assert_called_once_with(90)
