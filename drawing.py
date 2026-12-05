"""Native single-line editor. Geometry is stored in drawing units, independent of zoom."""

import itertools
import math
import re
import tkinter as tk
from collections import defaultdict
from tkinter import font as tkfont

from engineering import SWITCHES, state_of
from report import conductor_path
from diagram_symbols import SYMBOL_KINDS, draw_symbol_tk, equipment_symbol
from equipment_types import DRAW_TOOLS as KINDS, source_caption, ups_input_offsets

INK = "#213d4c"
WIRE = "#42616d"
PAPER = "#fafbf9"
GRID = "#d5dcd8"
ACCENT = "#ab5723"
GRID_STEP = 10
PORT_Y = 24
MIN_ZOOM, MAX_ZOOM = 0.12, 3.0


class Drawing(tk.Canvas):
    """The host owns project mutations, identity, history and persistence."""

    def __init__(self, master, on_select, on_change, on_add, on_connect, on_message):
        super().__init__(
            master,
            background=PAPER,
            highlightthickness=0,
            takefocus=True,
            borderwidth=0,
            width=480,
            height=360,
        )
        self.on_select = on_select
        self.on_change = on_change
        self.on_add = on_add
        self.on_connect = on_connect
        self.on_message = on_message
        self.project = {"nodes": [], "edges": []}
        self.selection = None
        self.selected = set()
        self.selection_order = []
        self.on_multi_select = None
        self.on_move_group = None
        self.on_equipment_guide = None
        self._region_callback = None
        self._box = None
        self._preview = {}
        self.tool = "select"
        self.zoom = 1.0
        self.offset = (50.0, 40.0)
        self._nodes = {}
        self._parallel_lanes = {}
        self._ups_offsets = {}
        self._outgoing = set()
        self._ups_terminals = {}
        self._board_checks = {}
        self._socket_checks = {}
        self._hover = None
        self._pointer = None
        self._gesture = None
        self._wire_start = None
        self._start_is_port = False
        self._pending_fit = False
        self._queued = None
        self._painted_extent = (0, 0)
        self._caption_tag = None
        self._objects = {}
        self._font_family = tkfont.nametofont("TkDefaultFont").actual("family")
        self.bind("<Configure>", self._resize)
        self.bind("<Destroy>", self._destroyed)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Motion>", self._motion)
        self.bind("<Double-Button-1>", self._double_click)
        self.bind("<Leave>", self._leave)
        for button in (2, 3):
            self.bind(f"<ButtonPress-{button}>", self._start_pan)
            self.bind(f"<B{button}-Motion>", self._drag)
            self.bind(f"<ButtonRelease-{button}>", self._finish_pan)
        self.bind("<MouseWheel>", self._wheel)
        self.bind("<Button-4>", self._wheel)
        self.bind("<Button-5>", self._wheel)
        self.bind("<Escape>", self._escape)
        self.bind("<Key-plus>", lambda _e: self.zoom_by(1.2))
        self.bind("<Key-minus>", lambda _e: self.zoom_by(1 / 1.2))

    def set_model(self, project, selection=None, selected_items=None):
        self.project = project
        self.set_selected(
            selected_items if selected_items is not None else ([selection] if selection else [])
        )
        self._nodes = {node["id"]: node for node in project["nodes"]}
        groups = defaultdict(list)
        self._ups_offsets = ups_input_offsets(project["nodes"], project["edges"])
        self._ups_terminals = defaultdict(list)
        self._outgoing = {edge["source"] for edge in project["edges"]}
        for edge in project["edges"]:
            if edge["id"] in self._ups_offsets:
                self._ups_terminals[edge["target"]].append(self._ups_offsets[edge["id"]])
            groups[tuple(sorted((edge["source"], edge["target"])))].append(edge["id"])
        self._parallel_lanes = {uid: i for ids in groups.values() for i, uid in enumerate(ids) if i}
        if self._wire_start and self._wire_start[0] not in self._nodes:
            self._wire_start = None
        self._schedule()

    def set_selected(self, items):
        self.selection_order = list(dict.fromkeys(items))
        self.selection = self.selection_order[-1] if self.selection_order else None
        self.selected = set(self.selection_order)
        self._schedule()

    def _double_click(self, event):
        if self.tool != "select" or self._region_callback or event.state & 5:
            self._press(event)
            return
        hit = self._hit(event.x, event.y)
        if hit and hit[0] in ("node", "edge") and self.on_equipment_guide:
            self._gesture = None
            if self._select_many([hit[:2]]):
                self.on_equipment_guide()
            return "break"
        self._press(event)

    def begin_report_region(self, callback):
        self._clear_gesture()
        self._region_callback = callback
        self.configure(cursor="crosshair")
        self.focus_set()
        self.on_message("Dra en ramme rundt rapportområdet. Esc avbryter.")

    def _select_many(self, items):
        if self.on_multi_select:
            if self.on_multi_select(items) is False:
                return False
        else:
            self.on_select(items[-1] if items else None)
        self.set_selected(items)
        return True

    def reveal(self, item, *, focus=False):
        """Reveal a selection; a search result is centred at a readable scale."""
        if not item:
            return
        scope, uid = item
        if scope == "node" and uid in self._nodes:
            x, y = self._position(self._nodes[uid])
        elif scope == "edge":
            edge = next((e for e in self.project["edges"] if e["id"] == uid), None)
            if not edge or edge["source"] not in self._nodes or edge["target"] not in self._nodes:
                return
            a, b = max(
                itertools.pairwise(self._edge_route(edge)),
                key=lambda seg: math.dist(*seg),
            )
            x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        else:
            return
        w, h = self.winfo_width(), self.winfo_height()
        if focus and w > 5 and h > 5:
            self.zoom = max(self.zoom, 0.9)
            self.offset = (w / 2 - x * self.zoom, h / 2 - y * self.zoom)
            self._schedule()
            self.event_generate("<<DrawingZoom>>")
            return
        px, py = self._screen(x, y)
        if w > 5 and h > 5 and not (18 <= px <= w - 18 and 18 <= py <= h - 18):
            self.offset = (self.offset[0] + w / 2 - px, self.offset[1] + h / 2 - py)
            self._schedule()

    def set_checks(self, results):
        """Supply a fresh analysis after edits, or pass an empty sequence for drawing mode."""
        self._board_checks = {}
        self._socket_checks = {}
        for row in results or ():
            node = self._nodes.get(row["id"])
            if row["scope"] != "node" or not node:
                continue
            if node["kind"] == "socket" and row.get("key") == "extension":
                self._socket_checks[node["id"]] = row
            if node["kind"] != "board":
                continue
            if row.get("key") == "capacity":
                self._board_checks[row["id"]] = row
            elif row.get("key") == "topology" and row["status"] == "pending":
                self._board_checks.setdefault(row["id"], row)
        self._schedule()

    def set_tool(self, tool):
        if tool not in (*KINDS, "select", "connect", "pan"):
            raise ValueError(f"Ukjent tegneverktøy {tool}")
        self.tool = tool
        self._clear_gesture()
        self._set_cursor()
        self._schedule()

    def _clear_gesture(self):
        self._gesture = None
        self._wire_start = None
        self._preview.clear()
        self._box = None
        callback, self._region_callback = self._region_callback, None
        if callback:
            callback(None, [])

    def _escape(self, _event):
        self._clear_gesture()
        self._schedule()
        self._set_cursor()
        self.on_message("Pågående tegneoperasjon avbrutt.")
        return "break"

    def _schedule(self):
        if self._queued is None:
            self._queued = self.after_idle(self._paint)

    def _destroyed(self, _event):
        if self._queued is not None:
            self.after_cancel(self._queued)
            self._queued = None

    def _resize(self, event):
        if self._pending_fit:
            self.fit()
        elif event.width > self._painted_extent[0] or event.height > self._painted_extent[1]:
            self._schedule()

    def _screen(self, x, y):
        return (x * self.zoom + self.offset[0], y * self.zoom + self.offset[1])

    def _world(self, x, y):
        return ((x - self.offset[0]) / self.zoom, (y - self.offset[1]) / self.zoom)

    def _position(self, node):
        return self._preview.get(node["id"], (node["x"], node["y"]))

    def _port(self, node_id, side):
        node = self._nodes[node_id]
        x, y = self._position(node)
        if node["kind"] == "bus_tie":
            return x + (-PORT_Y if side == "in" else PORT_Y), y
        return x, y + (-PORT_Y if side == "in" else PORT_Y)

    def zoom_by(self, factor, anchor=None):
        if not math.isfinite(factor) or factor <= 0:
            return
        if anchor is None:
            anchor = (self.winfo_width() / 2, self.winfo_height() / 2)
        wx, wy = self._world(*anchor)
        self.zoom = min(MAX_ZOOM, max(MIN_ZOOM, self.zoom * factor))
        self.offset = (anchor[0] - wx * self.zoom, anchor[1] - wy * self.zoom)
        self._schedule()
        self.event_generate("<<DrawingZoom>>")

    def fit(self):
        w, h = self.winfo_width(), self.winfo_height()
        if min(w, h) < 4:
            self._pending_fit = True
            return
        self._pending_fit = False
        if self._nodes:
            x = [n["x"] for n in self._nodes.values()]
            y = [n["y"] for n in self._nodes.values()]
            left, top, right, bottom = min(x) - 52, min(y) - 40, max(x) + 177, max(y) + 40
            self.zoom = max(MIN_ZOOM, min((w - 48) / (right - left), (h - 54) / (bottom - top), 1.45))
            self.offset = (
                w / 2 - (left + right) * self.zoom / 2,
                h / 2 - (top + bottom) * self.zoom / 2,
            )
        else:
            self.zoom = 1.0
            self.offset = (w / 2, h / 2)
        self._schedule()
        self.event_generate("<<DrawingZoom>>")

    def _wheel(self, event):
        up = getattr(event, "num", None) == 4 or getattr(event, "delta", 0) > 0
        self.zoom_by(1.17 if up else 1 / 1.17, (event.x, event.y))
        return "break"

    def _snap(self, value):
        return round(value / GRID_STEP) * GRID_STEP

    def add_at_screen(self, kind, x_root, y_root):
        """Place a palette drop only if it falls within this canvas."""
        px, py = x_root - self.winfo_rootx(), y_root - self.winfo_rooty()
        if kind not in KINDS or not (0 <= px < self.winfo_width() and 0 <= py < self.winfo_height()):
            return False
        wx, wy = self._world(px, py)
        self.on_add(kind, self._snap(wx), self._snap(wy))
        return True

    def _hit(self, px, py, radius=4):
        # Pick the topmost tagged object. Grid, preview wires and rulers are transparent.
        for item in reversed(self.find_overlapping(px - radius, py - radius, px + radius, py + radius)):
            if item in self._objects:
                return self._objects[item]
        return None

    def _set_cursor(self):
        if self.tool == "pan":
            cursor = "fleur"
        elif self.tool in KINDS or self.tool == "connect" or self._wire_start:
            cursor = "crosshair"
        else:
            cursor = "arrow"
        self.configure(cursor=cursor)

    def _start_pan(self, event):
        self._gesture = ("pan", event.x, event.y, self.offset)
        self.configure(cursor="fleur")

    def _finish_pan(self, event):
        self._gesture = None
        self._set_cursor()

    def _press(self, event):
        self.focus_set()
        self._pointer = (event.x, event.y)
        if self._region_callback:
            self._gesture = ("region", event.x, event.y, False)
            self._box = (event.x, event.y, event.x, event.y)
            return
        if self.tool == "pan":
            self._start_pan(event)
            return
        if self.tool in KINDS:
            wx, wy = self._world(event.x, event.y)
            self.on_add(self.tool, self._snap(wx), self._snap(wy))
            return
        hit = self._hit(event.x, event.y)
        if self._wire_start:
            if hit and hit[0] in ("node", "port"):
                self._finish_wire(hit)
            else:
                self._clear_gesture()
                self.on_message("Forbindelsen ble avbrutt.")
            self._schedule()
            return
        modify = bool(event.state & 5)
        if self.tool == "select" and modify and hit:
            obj = ("node", hit[1]) if hit[0] == "port" else hit[:2]
            group = [i for i in self.selection_order if i != obj]
            if obj not in self.selected:
                group.append(obj)
            self._select_many(group)
            return
        if hit and (hit[0] == "port" or self.tool == "connect" and hit[0] == "node"):
            self._begin_wire(hit, event)
            return
        if self.tool == "connect":
            self.on_message("Velg et symbol som startpunkt for forbindelsen.")
            return
        if hit is None:
            self._gesture = ("marquee", event.x, event.y, modify)
            self._box = (event.x, event.y, event.x, event.y)
            return
        obj = hit[:2]
        if obj not in self.selected and not self._select_many([obj]):
            return
        if obj[0] == "node":
            n = self._nodes[obj[1]]
            self._gesture = ("move", obj[1], event.x, event.y, n["x"], n["y"])
        elif len(self.selected) > 1:
            self._select_many([obj])

    def _begin_wire(self, hit, event):
        nid = hit[1]
        if hit[0] == "port":
            side = hit[2]
        else:
            side = "in" if self._nodes[nid]["kind"] in ("load", "lamp", "motor", "socket") else "out"
        self._wire_start = (nid, side)
        self._start_is_port = hit[0] == "port"
        self._gesture = ("wire", event.x, event.y)
        self.on_message("Velg symbolet i den andre enden. Esc avbryter.")
        self._set_cursor()
        self._schedule()

    def _finish_wire(self, hit):
        start_id, side = self._wire_start
        end_id = hit[1]
        if not self._start_is_port:
            if hit[0] == "port":
                side = "out" if hit[2] == "in" else "in"
            elif self._nodes[start_id]["kind"] in ("load", "lamp", "socket") and self._nodes[end_id][
                "kind"
            ] in ("load", "lamp", "socket", "motor"):
                side = "out"
        self._clear_gesture()
        if start_id == end_id:
            self.on_message("Velg to forskjellige symboler.")
        elif (hit[0] == "port" and hit[2] == side
              and not all(self._nodes[key]["kind"] == "source" for key in (start_id, end_id))):
            self.on_message("Koble en utgang til en inngang.")
        else:
            upstream, downstream = (end_id, start_id) if side == "in" else (start_id, end_id)
            self.on_connect(upstream, downstream)
        self._set_cursor()
        self._schedule()

    def _motion(self, event):
        self._pointer = (event.x, event.y)
        hit = self._hit(event.x, event.y)
        hover = hit[1] if hit and hit[0] in ("node", "port") else None
        if self._wire_start or hover != self._hover:
            self._hover = hover
            self._schedule()

    def _leave(self, _event):
        self._hover = None
        self._schedule()

    def _drag(self, event):
        self._pointer = (event.x, event.y)
        if not self._gesture:
            return
        if self._gesture[0] == "pan":
            _, px, py, (ox, oy) = self._gesture
            self.offset = (ox + event.x - px, oy + event.y - py)
        elif self._gesture[0] == "move":
            _, _nid, px, py, wx, wy = self._gesture
            if math.hypot(event.x - px, event.y - py) > 3:
                dx = self._snap(wx + (event.x - px) / self.zoom) - wx
                dy = self._snap(wy + (event.y - py) / self.zoom) - wy
                self._preview = {
                    uid: (self._nodes[uid]["x"] + dx, self._nodes[uid]["y"] + dy)
                    for kind, uid in self.selected
                    if kind == "node" and uid in self._nodes
                }
        elif self._gesture[0] in ("marquee", "region"):
            self._box = (self._gesture[1], self._gesture[2], event.x, event.y)
        self._schedule()

    def _release(self, event):
        gesture = self._gesture
        self._gesture = None
        if not gesture:
            return
        if gesture[0] in ("region", "marquee"):
            x0, y0 = self._world(gesture[1], gesture[2])
            x1, y1 = self._world(event.x, event.y)
            bounds = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
            is_box = max(abs(event.x - gesture[1]), abs(event.y - gesture[2])) > 4
            items = self._within_box(bounds) if is_box else []
            self._box = None
            if gesture[0] == "region":
                callback = self._region_callback
                self._region_callback = None
                self._set_cursor()
                self._schedule()
                if callback:
                    callback(bounds if is_box else None, items)
                if not is_box:
                    self.on_message("Rapportområdet ble ikke valgt.")
                return
            if gesture[3]:
                picked = set(items)
                items = [s for s in self.selection_order if s not in picked] + [
                    s for s in items if s not in self.selected
                ]
            self._select_many(items)
        elif gesture[0] == "move":
            final, self._preview = self._preview, {}
            if final and self.on_move_group:
                self.on_move_group(final)
            elif final:
                self.on_change(gesture[1], *final[gesture[1]])
            elif len(self.selected) > 1:
                self._select_many([("node", gesture[1])])
        elif (
            gesture[0] == "wire"
            and self._wire_start
            and math.hypot(event.x - gesture[1], event.y - gesture[2]) > 5
        ):
            hit = self._hit(event.x, event.y)
            if hit and hit[0] in ("node", "port"):
                self._finish_wire(hit)
            else:
                self._clear_gesture()
                self.on_message("Slipp forbindelsen på et symbol eller koblingspunkt.")
        self._set_cursor()
        self._schedule()

    def _within_box(self, bounds):
        left, top, right, bottom = bounds
        items = []
        for edge in self.project["edges"]:
            if edge["source"] not in self._nodes or edge["target"] not in self._nodes:
                continue
            route = self._edge_route(edge)
            # Orthogonal segment bounding boxes give exact segment/rectangle intersections.
            if any(
                max(ax, bx) >= left
                and min(ax, bx) <= right
                and max(ay, by) >= top
                and min(ay, by) <= bottom
                for (ax, ay), (bx, by) in itertools.pairwise(route)
            ):
                items.append(("edge", edge["id"]))
        items.extend(
            ("node", n["id"])
            for n in self.project["nodes"]
            if left <= n["x"] <= right and top <= n["y"] <= bottom
        )
        return items

    def _line(self, points, color=WIRE, width=1.8, **kw):
        xy = [v for x, y in points for v in self._screen(x, y)]
        return self.create_line(
            *xy, fill=color, width=max(1.1, width * self.zoom), joinstyle="round", capstyle="round", **kw
        )

    def _rect(self, x1, y1, x2, y2, **kw):
        return self.create_rectangle(*self._screen(x1, y1), *self._screen(x2, y2), **kw)

    def _circle(self, x, y, radius, **kw):
        return self.create_oval(
            *self._screen(x - radius, y - radius), *self._screen(x + radius, y + radius), **kw
        )

    def _text(self, x, y, text, size, color, bold=False, **kw):
        return self.create_text(
            *self._screen(x, y),
            tags=(self._caption_tag,) if self._caption_tag else (),
            text=text,
            fill=color,
            font=(self._font_family, -max(5, round(size * self.zoom)), "bold" if bold else "normal"),
            **kw,
        )

    def _grid(self, w, h):
        spacing = round(GRID_STEP * 2 * self.zoom)
        while spacing < max(13, h / 120):
            spacing *= 2
        # A dotted stroke per row keeps redraw cheap when panning a large workspace.
        ox = round(self.offset[0]) % spacing
        oy = round(self.offset[1]) % spacing
        for y in range(oy, h, spacing):
            self.create_line(ox, y, w, y, fill=GRID, width=1, dash=(1, max(1, spacing - 1)))

    def _route(self, start, end):
        x1, y1 = start
        x2, y2 = end
        if y2 >= y1 + 12:
            turn = (y1 + y2) / 2
            return [start, (x1, turn), (x2, turn), end]
        # Backward connections loop beside the symbols, with separate vertical stubs.
        if abs(x2 - x1) < 115:
            track = min(x1, x2) - 58
        else:
            track = (x1 + x2) / 2
        return [start, (x1, y1 + 12), (track, y1 + 12), (track, y2 - 12), (x2, y2 - 12), end]

    def _edge_route(self, edge):
        source, target = self._nodes[edge["source"]], self._nodes[edge["target"]]
        return conductor_path(
            self._position(source), self._position(target), source["kind"], target["kind"],
            self._parallel_lanes.get(edge["id"], 0), self._ups_offsets.get(edge["id"]),
        )

    def _draw_edge(self, edge, selected):
        s, t = edge["source"], edge["target"]
        if s not in self._nodes or t not in self._nodes:
            return
        points = self._edge_route(edge)
        ink = ACCENT if selected else WIRE
        item = self._line(points, ink, 2.8 if selected else 1.7, tags=("conductor",))
        ident = ("edge", edge["id"])
        self._objects[item] = ident
        a, b = points[-2:]
        if abs(a[1] - b[1]) < 23:
            a, b = max(itertools.pairwise(points), key=lambda seg: math.dist(*seg))
        caption_x, caption_y = (a[0] + b[0]) / 2 + 7, (a[1] + b[1]) / 2
        if a[1] == b[1]:
            caption_y -= 8
        if self.zoom >= 0.4 or selected:
            self._wire_captions.append((edge, caption_x, caption_y, ink))
        if selected:
            for x, y in (points[0], points[-1]):
                self._objects[self._rect(x - 3, y - 3, x + 3, y + 3, outline=ink, fill=PAPER,
                                         tags=("handles",))] = ident

    def _wire_caption(self, edge, x, y, ink):
        data = edge.get("data", {})
        ident = ("edge", edge["id"])
        caption = []
        if data.get("kind", "cable") == "cable" or data.get("tag"):
            caption.append(str(data.get("tag") or edge.get("name") or edge["id"]))
            for key, unit in (("area", "mm²"), ("length", "m")):
                if data.get(key) not in (None, ""):
                    caption.append(f"{data[key]} {unit}")
            self._objects[self._text(x, y, "  ·  ".join(caption), 10, ink, anchor="w")] = ident
        self._earth_labels(data.get("earth_roles"), x, y + (13 if caption else 0), ident)

    def _earth_labels(self, roles, x, y, obj):
        if not roles:
            return
        if isinstance(roles, str):
            roles = re.split(r"[\s,;+/|]+", roles)
        if not isinstance(roles, (list, tuple)):
            return
        colors = {"PE": "#196746", "IS": "#116599", "IE": "#6b4b8c", "FE": "#805b2b"}
        for role in dict.fromkeys(r.strip().upper() for r in roles if isinstance(r, str)):
            if role in colors:
                self._objects[self._text(x, y, role, 9.7, colors[role], True, anchor="w")] = obj
                x += 20

    def _extension_label(self, node_id, x, y):
        row = self._socket_checks.get(node_id)
        if not row or row.get("status") == "skipped":
            return
        length, area = row.get("max_length_m"), row.get("ext_area_mm2")
        if length is not None and area is not None:
            # Round a maximum downward. Never advertise extra length through formatting.
            limit = math.floor(length * 10) / 10 if abs(length) < 1e14 else length
            size = (str(row["ext_cores"]) + " × " if row.get("ext_cores") else "") + f"{area:g} mm²"
            label = f"{row.get('criterion_label', 'ΔU')}: maks. {limit:g} m · {size}".replace(
                ".", ","
            ).replace("maks,", "maks.")
        else:
            label = "Skjøteledning: uavklart"
        color = "#903a29" if row.get("status") == "fail" else "#3a5869"
        self._objects[self._text(x, y, label, 10.4, color, True, anchor="w")] = ("node", node_id)

    def _capacity_badge(self, node_id, x, y):
        result = self._board_checks.get(node_id)
        if not result:
            return
        status = result["status"]
        colors = {
            "pass": ("#195a46", "#e5f3eb"),
            "fail": ("#8b3028", "#fbe8e4"),
            "pending": ("#73521a", "#fbf0d7"),
            "skipped": ("#52616a", "#eaf0f1"),
        }
        ink, fill = colors[status]
        summary = {
            "pending": "Kapasitet uavklart",
            "skipped": "Kapasitet utelatt",
            "pass": "Kapasitet innenfor",
            "fail": "Kapasitet overskredet",
        }[status]
        if status in ("pass", "fail") and "current_a" in result and "margin_a" in result:
            current = f"{result['current_a']:.2f}".rstrip("0").rstrip(".").replace(".", ",")
            margin = f"{abs(result['margin_a']):.2f}".rstrip("0").rstrip(".").replace(".", ",")
            label = "ledig" if status == "pass" else "over grensen"
            summary = f"{current} A last  ·  {margin} A {label}"
        text = self._text(x + 4, y, summary, 10.4, ink, True, anchor="w")
        left, top, right, bottom = self.bbox(text)
        pad = max(2, self.zoom * 3)
        bg = self.create_rectangle(left - pad, top - 1, right + pad, bottom + 1, width=0, fill=fill,
                                   tags=(self._caption_tag,))
        self.tag_lower(bg, text)
        self._objects[text] = self._objects[bg] = ("node", node_id)

    def _symbol(self, n):
        x, y = self._position(n)
        name, kind = str(n.get("name") or n["id"]), n["kind"]
        obj = ("node", n["id"])
        selected = obj in self.selected
        data = n.get("data", {})
        label = source_caption(data) if kind == "source" else KINDS.get(kind, kind)
        switch_state = state_of(self.project, n) if kind in SWITCHES else None
        if switch_state and (kind != "source" or switch_state != "closed"):
            label += " · " + {"open": "Åpen", "closed": "Lukket"}.get(switch_state, "Ukjent stilling")
        suffix_key, unit = {
            "source": ("voltage", "V"),
            "board": ("capacity", "A"),
            "breaker": ("rating", "A"),
            "load": ("kw", "kW"),
            "motor": ("kw", "kW"),
            "socket": ("rating", "A"),
            "lamp": ("kw", "kW"),
            "transformer": ("kva", "kVA"),
            "ups": ("kva", "kVA"),
        }.get(kind, ("rating", "A"))
        if data.get(suffix_key) not in (None, ""):
            label += f"  ·  {data[suffix_key]} {unit}"
        if data.get("tag"):
            tag = str(data["tag"])
            if tag != name:
                label = name + "  ·  " + label
            name = tag
        half_width = 42 if kind == "board" else 19
        if selected:
            self._objects[self._rect(x - half_width, y - 20, x + half_width, y + 20,
                                     outline=ACCENT, dash=(4, 3), fill="")] = obj
        items = []
        color = INK
        size = max(1.15, self.zoom * 1.8)
        feed_in = kind != "source"
        feed_out = kind != "motor"
        if feed_in and kind not in SYMBOL_KINDS:
            for dx in self._ups_terminals.get(n["id"], (0,)):
                items.append(self._line([(x + dx, y - PORT_Y), (x + dx, y - 12)], color))
        if feed_out and kind not in SYMBOL_KINDS:
            items.append(self._line([(x, y + 12), (x, y + PORT_Y)], color))
        if kind == "board":
            items.extend(
                [
                    self._line([(x, y - 12), (x, y + 12)], color),
                    self._line([(x - 37, y), (x + 37, y)], color, 4.4),
                ]
            )
        elif kind == "load":
            items.append(self._rect(x - 11, y - 12, x + 11, y + 12, outline=color, fill=PAPER, width=size))
            items.append(self._line([(x - 10, y + 11), (x + 10, y - 11)], color, 1.8))
        elif kind == "junction_box":
            items.append(
                self._rect(x - 11, y - 12, x + 11, y + 12, outline=color, fill=PAPER, width=size)
            )
            items.append(self._line([(x, y - 12), (x, y + 12)], color, 1.3))
            items.append(self._line([(x, y), (x + 11, y)], color, 1.3))
            items.append(self._circle(x, y, 2.4, outline=color, fill=color))
        elif kind == "transformer":
            items.append(self._circle(x, y - 6, 8.6, outline=color, fill=PAPER, width=size))
            items.append(self._circle(x, y + 6, 8.6, outline=color, width=size))
        elif kind in ("vfd", "ups", "inverter"):
            items.append(
                self._rect(x - 13, y - 13, x + 13, y + 13, outline=color, fill=PAPER, width=size)
            )
            if kind == "ups":
                items.append(self._text(x, y, "UPS", 8, color, True))
            else:
                items.append(self._line([(x - 12, y + 12), (x + 12, y - 12)], color, 1.25))
                items.append(self._text(x - 6, y - 6, "~" if kind == "vfd" else "=", 9, color, True))
                items.append(self._text(x + 6, y + 6, "ƒ" if kind == "vfd" else "~", 9, color, True))
        elif kind in SYMBOL_KINDS:
            symbol = equipment_symbol(kind, data, state=switch_state, onward=n["id"] in self._outgoing,
                                      horizontal=kind == "bus_tie")
            items.extend(draw_symbol_tk(self, symbol, *self._screen(x, y), self.zoom, color, PAPER))
        elif kind == "junction":
            items.append(self._line([(x, y - 12), (x, y + 12)], color))
            items.append(self._circle(x, y, 4.5, outline=color, fill=color))
        for item in items:
            self._objects[item] = obj
            self.addtag_withtag("glyph", item)
        text_x = x + half_width + 4
        text_y = y + 28 if kind == "bus_tie" else y
        # At whole-installation scale the font floor would turn labels into overlapping
        # blocks. A hovered or selected component still identifies itself at that scale.
        if self.zoom >= 0.4 or selected or self._hover == n["id"]:
            self._node_captions.append((n, name, label, text_x, text_y, x))
        if selected or self._hover == n["id"] or self.tool == "connect" or self._wire_start:
            for side, allowed in (("in", feed_in), ("out", feed_out)):
                if allowed:
                    px, py = self._port(n["id"], side)
                    offsets = self._ups_terminals.get(n["id"], (0,)) if side == "in" else (0,)
                    for dx in offsets:
                        marker = self._circle(
                            px + dx, py, max(3.3, 3.7 / self.zoom), outline=ACCENT, fill="#fff9f1", width=1.3
                        )
                        self._objects[marker] = ("port", n["id"], side)
                        self.addtag_withtag("handles", marker)

    def _node_caption(self, node, name, label, x, y):
        uid = node["id"]
        obj = ("node", uid)
        short = name if len(name) <= 20 else name[:19] + "…"
        self._objects[self._text(x, y - 7, short, 12.4, INK, True, anchor="w")] = obj
        self._objects[self._text(x, y + 9, label, 10.3, "#586b72", anchor="w")] = obj
        if node["kind"] == "board":
            self._capacity_badge(uid, x, y + 27)
        if node["kind"] == "socket":
            self._extension_label(uid, x, y + 27)
        has_status = uid in self._board_checks or uid in self._socket_checks
        self._earth_labels(node["data"].get("earth_roles"), x, y + (43 if has_status else 27), obj)

    def _place_caption(self, index, center_x, draw, *args):
        # Test actual font bounds against the wires, glyphs and labels already on the sheet.
        # Near the edge of a dense diagram the conductor always has drawing priority.
        tag = f"caption-{index}"
        self._caption_tag = tag
        draw(*args)
        self._caption_tag = None
        bounds = self.bbox(tag)
        if bounds is None:
            return
        left, top, right, bottom = bounds
        own = set(self.find_withtag(tag))
        mirror = 2 * self._screen(center_x, 0)[0] - left - right
        gap = bottom - top + 4
        best_score, best = None, (0, 0)
        for dy in (0, -gap, gap, -2 * gap, 2 * gap):
            for dx in (0, mirror):
                hits = self.find_overlapping(left + dx - 2, top + dy - 2, right + dx + 2, bottom + dy + 2)
                conflicts = sum(item in self._objects and item not in own for item in hits)
                if best_score is None or conflicts < best_score:
                    best_score, best = conflicts, (dx, dy)
                if not conflicts:
                    break
            if best_score == 0:
                break
        if best != (0, 0):
            self.move(tag, *best)

    def _paint(self):
        self._queued = None
        self.delete("all")
        self._objects.clear()
        self._wire_captions, self._node_captions = [], []
        # Canvas clips retained items natively. Drawing slightly ahead only on expansion
        # avoids destroying and rebuilding the electrical diagram for each resize pixel.
        width, height = (256 * math.ceil(max(1, size) / 256)
                         for size in (self.winfo_width(), self.winfo_height()))
        self._painted_extent = (width, height)
        self._grid(width, height)
        left, top = self._world(0, 0)
        right, bottom = self._world(width, height)
        for edge in self.project["edges"]:
            if edge["source"] not in self._nodes or edge["target"] not in self._nodes:
                continue
            a = self._position(self._nodes[edge["source"]])
            b = self._position(self._nodes[edge["target"]])
            if (
                max(a[0], b[0]) + 225 < left
                or min(a[0], b[0]) - 65 > right
                or max(a[1], b[1]) + 42 < top
                or min(a[1], b[1]) - 42 > bottom
            ):
                continue
            self._draw_edge(edge, ("edge", edge["id"]) in self.selected)
        if self._wire_start and self._pointer:
            start = self._port(*self._wire_start)
            end = self._world(*self._pointer)
            self._line(
                self._route(start, end) if self._wire_start[1] == "out" else self._route(end, start),
                ACCENT,
                1.8,
                dash=(6, 4), tags=("conductor",),
            )
        for node in self.project["nodes"]:
            x, y = self._position(node)
            if left - 245 <= x <= right + 48 and top - 46 <= y <= bottom + 46:
                self._symbol(node)
        for index, (node, name, label, x, y, axis) in enumerate(self._node_captions):
            self._place_caption(index, axis, self._node_caption, node, name, label, x, y)
        for index, (edge, x, y, ink) in enumerate(self._wire_captions, len(self._node_captions)):
            self._place_caption(index, x - 7, self._wire_caption, edge, x, y, ink)
        self.tag_raise("conductor")
        self.tag_raise("glyph")
        self.tag_raise("handles")
        if self._box:
            self.create_rectangle(*self._box, outline=ACCENT, width=1.4, dash=(5, 3))
