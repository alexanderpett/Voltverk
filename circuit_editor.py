"""Modal editor of the actual connected equipment. All operations use one project draft."""

import re
import tkinter as tk
from collections import Counter, defaultdict, deque
from copy import deepcopy
from tkinter import ttk

from localization import tr

from engineering import evaluate, state_of
from native_layout import place_dialog, wrap_at_width
from equipment_types import (component_caption, DRAW_TOOLS, draw_component, GEAR_GROUPS, GEAR_TOOLS,
                             gear_type, LOAD_TYPES, NAMES, ups_input_offsets)
from diagram_symbols import SYMBOL_KINDS, draw_symbol_tk, equipment_symbol
from report import rule_lines
from result_values import quantity
from standard_basis import FIELDS as STANDARD_FIELDS

NAVY = "#163341"
PAPER = "#edf4f5"
MUTED = "#afc4ca"
ORANGE = "#ffb06f"
STATUS = {
    "pass": "Innenfor",
    "fail": "Avvik",
    "pending": "Uavklart",
    "calculated": "Beregnet",
    "skipped": "Utelatt",
}


def title_of(obj):
    data = obj["data"]
    return str(data.get("tag") or obj.get("name") or obj["id"])


def type_of(obj):
    if "source" in obj:
        return tr("Intern forbindelse" if obj["data"].get("kind") == "wire" else "Kabel")
    return tr(component_caption(obj["kind"], obj["data"]))


def gear_choices(variant):
    if variant in GEAR_GROUPS["Vern"]:
        return GEAR_GROUPS["Vern"]
    if variant in ("switch", "switch_disconnector"):
        return ("switch", "switch_disconnector")
    return ()


def _load_specific_keys(data):
    """Keep circuit demand and manually entered instance metadata active across load types."""
    shared = {
        "tag", "description", "course_no", "terminal_ref", "kw", "pf", "phase",
        "feedthrough_kw", "feedthrough_pf", "system", "voltage", "frequency",
        "earthing", "design_basis", "inherit_settings", "local_only_settings", *STANDARD_FIELDS,
    }
    product_fields = set(data.get("equipment_profile_fields", []))
    if data.get("equipment_profile_id") and not product_fields:
        # Older projects may identify an apparatus without listing every copied field.
        product_fields.update(("manufacturer", "model", "order_code", "equipment_ref",
                               "certificate", "ex_marking", "ex_type"))
    specific = product_fields.difference(shared)
    specific.update(("equipment_profile_id", "equipment_profile_fields", "rating",
                     "skip_extension", "extension_rule_ref"))
    specific.update(key for key in data if key.startswith(("ext_", "start_", "shock_")))
    return specific.intersection(data)


class CircuitDraft:
    """The original stays untouched, including nested snapshots when invoking choosers."""

    def __init__(self, original):
        self.original = original
        self.project = deepcopy(original)
        self.items = {
            (scope, obj["id"]): obj
            for scope, group in (("node", "nodes"), ("edge", "edges"))
            for obj in self.project[group]
        }
        self.parents = defaultdict(list)
        self.children = defaultdict(list)
        for edge in self.project["edges"]:
            self.parents[edge["target"]].append(edge)
            self.children[edge["source"]].append(edge)

    def result(self):
        return self.project if self.project != self.original else None

    def change_data(self, key, values):
        obj = self.items[key]
        if obj["data"] == values:
            return
        if key[0] == "node" and obj["kind"] in ("breaker", "motor_protection", "rcd"):
            from protection_picker import invalidate_replaced_time_bindings

            invalidate_replaced_time_bindings(self.project, obj, values)
        obj["data"] = values

    def change_gear_type(self, key, variant):
        obj = self.items[key]
        data = obj["data"]
        old = gear_type(obj.get("kind"), data)
        choices = gear_choices(old)
        if variant not in choices:
            raise ValueError("Velg en type i samme apparatgruppe.")
        if old == variant:
            # Legacy profiles sometimes use the generic breaker kind for a
            # dedicated device. Keep the storage kind aligned with its role.
            obj["kind"] = GEAR_TOOLS[variant][0]
            return
        # Product evidence is specific to the former apparatus. Keep it for a
        # deliberate return to that type, never as active data for another.
        shared = {"tag", "description", "state", "course_no", "terminal_ref", "phase", "starter_contactor_id",
                  "feedthrough_kw", "feedthrough_pf", "system", "voltage", "frequency",
                  "earthing", "design_basis", "inherit_settings", "local_only_settings",
                  "drop_limit", "drop_ref", "time_limit", "time_override", "time_reason", "existing_a",
                  "endpoint_time_limit", "endpoint_time_ref", "endpoint_time_override", "endpoint_time_reason",
                  *STANDARD_FIELDS}
        shared.update(k for k in data if k.startswith("skip_") or k.endswith("_rule_ref"))
        if "description" in data.get("equipment_profile_fields", ()):
            # Product text can include a channel current and voltage range.
            # Keep it with the product, unlike a user-entered course description.
            shared.discard("description")
        saved = obj.setdefault("inactive_switchgear_data", {})
        returning = saved.pop(variant, {})
        saved[old] = {k: v for k, v in data.items() if k not in shared}
        kind, preset = draw_component(variant)
        values = {k: v for k, v in data.items() if k in shared}
        values.update(preset)
        if isinstance(data.get("febdok_equipment"), dict):
            # The imported release belongs to the former device. Retain source
            # provenance without reusing those details to draw the new device.
            values["febdok_equipment"] = dict(data["febdok_equipment"], status="replaced")
        values.update(returning)
        # A restored product can reuse its curve, but the user must rebind an
        # installation-specific timing study after changing apparatus.
        values.pop("bound_device_id", None)
        self.change_data(key, values)
        if returning.get("bound_device_id") and values.get("bound_ref"):
            values["bound_invalidated_by"] = "Apparattype endret"
        obj["kind"] = kind
        ident, _, caption = obj.get("name", "").partition(" · ")
        if caption in {DRAW_TOOLS[old], NAMES[GEAR_TOOLS[old][0]]} and re.fullmatch(r"-?(?:Q|FI|F)0*[1-9][0-9]*", ident):
            obj["name"] = f"{ident} · {DRAW_TOOLS[variant]}"

    def change_load_type(self, key, kind):
        """Reclassify one drawn load while preserving its identity and inactive product data."""
        obj = self.items[key]
        previous = obj.get("kind")
        if key[0] != "node" or previous not in LOAD_TYPES or kind not in LOAD_TYPES:
            raise ValueError("Velg en last, stikkontakt eller belysningsarmatur.")
        if previous == kind:
            return ""
        data = obj["data"]
        saved = obj.get("inactive_load_data", {})
        returning = saved.pop(kind, {})
        # A model entered for the new lamp belongs with that lamp when returning to a
        # previously catalogued socket. Preserve both, together with their own references.
        keys = _load_specific_keys(data).union(data.keys() & returning.keys())
        leaving = {field: data.pop(field) for field in sorted(keys)}
        if leaving:
            saved[previous] = leaving
        data.update(returning)
        if saved:
            obj["inactive_load_data"] = saved
        else:
            obj.pop("inactive_load_data", None)
        obj["kind"] = kind
        default_labels = {NAMES[previous]}
        if previous == "lamp":
            default_labels.update(("Armatur", "Lampe", "Lysarmatur"))
        ident, _, label = obj["name"].partition(" · ")
        if label in default_labels and re.fullmatch(r"[LXE][1-9][0-9]*", ident):
            obj["name"] = f"{ident} · {NAMES[kind]}"
        if returning:
            return f"Tidligere typespesifikke data for {NAMES[kind].lower()} er hentet frem."
        if leaving:
            return f"Utstyrsdata for {NAMES[previous].lower()} er bevart under den lasttypen."
        return ""

    def apply_fields(self, key, patch, name, *, source_prepared=False, confirm_shock=False):
        from inspector import review_input_change

        obj = self.items[key]
        old = obj["data"]
        changed = {k: v for k, v in patch.items() if v != old.get(k)}
        note = ""
        if changed or confirm_shock:
            updated = deepcopy(old)
            for k, v in changed.items():
                if v is None:
                    updated.pop(k, None)
                else:
                    updated[k] = v
            if not source_prepared and key[0] == "node" and obj["kind"] in ("source", "board"):
                from upstream import archive_changed_studies

                updated = archive_changed_studies(old, updated)
            kind = "edge" if key[0] == "edge" else obj["kind"]
            note = review_input_change(kind, old, updated, set(changed))
            if kind == "edge":
                from cable_table import update_cable_route
                updated = update_cable_route(self.project, obj, old, updated, changed)
            if kind == "source" and "source_type" in changed and name == obj.get("name"):
                from upstream import source_caption
                prefix, _, caption = name.partition(" · ")
                if re.fullmatch(r"G[1-9][0-9]*", prefix) and caption == source_caption(old):
                    name = f"{prefix} · {source_caption(updated)}"
            if confirm_shock and updated.get("shock_method") == "ads":
                from shock_protection import ads_binding

                scope, ident = key
                group = "edges" if scope == "edge" else "nodes"
                model = {**self.project, group: [dict(obj, data=updated) if item is obj else item
                                                  for item in self.project[group]]}
                binding = ads_binding(model, scope, ident)
                if not binding:
                    raise ValueError("Jordfeilstudien kan knyttes til kursen når mateveien er avklart og aktiv.")
                updated["shock_ads_binding"] = binding
            self.change_data(key, updated)
        # Older edges can lack a name. Browsing must preserve that distinction.
        if name != obj.get("name", ""):
            obj["name"] = name
        return note

    def local(self, key):
        """Show immediate branches and actual adjacent devices; never invent a radial supply."""
        selected = self.items[key]
        if key[0] == "edge":
            a, b = selected["source"], selected["target"]
            ranks = {a: 0, b: 1}
        else:
            a = b = key[1]
            ranks = {a: 0}
        for origin, sign in ((a, -1), (b, 1)):
            queue = deque([(origin, 0)])
            while queue:
                uid, depth = queue.popleft()
                if depth >= 2:
                    continue
                links = self.parents[uid] if sign < 0 else self.children[uid]
                if depth and (
                    len(links) != 1
                    or self.items["node", uid]["kind"] in ("board", "source")
                ):
                    continue
                for link in links:
                    other = link["source"] if sign < 0 else link["target"]
                    if other not in ranks:
                        ranks[other] = ranks[uid] + sign
                        queue.append((other, depth + 1))
        links = [
            e
            for e in self.project["edges"]
            if e["source"] in ranks and e["target"] in ranks
        ]
        return ranks, links

    def incoming_boards(self, key, kinds=("board", "source")):
        start = self.items[key]["source"] if key[0] == "edge" else key[1]
        queue = deque([start])
        seen, boards = set(), []
        while queue:
            uid = queue.popleft()
            if uid in seen:
                continue
            seen.add(uid)
            obj = self.items["node", uid]
            if obj["kind"] in kinds:
                boards.append(title_of(obj))
            else:
                queue.extend(e["source"] for e in self.parents[uid])
        return boards


def _symbol(c, x, y, obj, color, tags, operating_state, input_ports=(), onward=False):
    """Miniature symbols in the left-to-right orientation of the circuit strip."""
    kind = obj["kind"]

    def ln(*pts, width=2):
        return c.create_line(
            *[p + (x if i % 2 == 0 else y) for i, p in enumerate(pts)],
            width=width,
            fill=color,
            tags=tags,
        )

    def circle(dx, dy, r, fill=NAVY):
        return c.create_oval(
            x + dx - r,
            y + dy - r,
            x + dx + r,
            y + dy + r,
            fill=fill,
            outline=color,
            width=2,
            tags=tags,
        )

    def box(left, top, right, bottom):
        return c.create_rectangle(
            x + left,
            y + top,
            x + right,
            y + bottom,
            fill=NAVY,
            outline=color,
            width=2,
            tags=tags,
        )

    def caption(value):
        c.create_text(
            x, y, text=value, fill=color, font=("TkDefaultFont", 10, "bold"), tags=tags
        )

    if kind in SYMBOL_KINDS:
        symbol = equipment_symbol(kind, obj["data"], state=operating_state, onward=onward, pin=29, horizontal=True)
        draw_symbol_tk(c, symbol, x, y, 1, color, NAVY, tags=tags)
        return

    if input_ports:
        for dy in input_ports:
            ln(-33, dy, -19, dy)
            circle(-29, dy, 2)
    else:
        ln(-29, 0, -13, 0)
    ln(13, 0, 29, 0)
    if kind == "board":
        ln(-29, 0, 29, 0)
        ln(0, -17, 0, 17, width=5)
        ln(0, -9, 12, -9)
        ln(0, 9, 12, 9)
    elif kind == "transformer":
        circle(-6, 0, 12)
        circle(6, 0, 12, fill="")
    elif kind == "load":
        circle(0, 0, 14)
        caption("L")
    elif kind in ("junction", "junction_box"):
        ln(-29, 0, 29, 0)
        if kind == "junction":
            circle(0, 0, 3, color)
        else:
            box(-8, -8, 8, 8)
    else:
        half_height = max(12, max((abs(v) + 4 for v in input_ports), default=0))
        box(-19, -half_height, 19, half_height)
        caption({"ups": "UPS", "vfd": "f / f", "inverter": "⎓ / ∿"}.get(kind, "·"))


class CircuitStrip(ttk.Frame):
    """Selectable real graph. Scroll crowded forks without hiding their other terminals."""

    def __init__(self, parent, draft, on_pick):
        super().__init__(parent)
        self.draft, self.on_pick = draft, on_pick
        self.canvas = tk.Canvas(
            self, bg=NAVY, height=99, highlightthickness=0, takefocus=0
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.xbar = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.ybar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(
            xscrollcommand=self.xbar.set, yscrollcommand=self.ybar.set
        )
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self._resize_job = None
        self.canvas.bind("<Configure>", self._resize_canvas)
        self.canvas.bind("<Destroy>", self._cancel_resize)
        self.canvas.bind("<Button-1>", self.click)
        self.key = None
        self.tags = {}
        self._focus_selection = False

    def _resize_canvas(self, _event):
        if self._resize_job is None:
            self._resize_job = self.canvas.after(45, self._draw_resized)

    def _draw_resized(self):
        self._resize_job = None
        self.draw()

    def _cancel_resize(self, _event):
        if self._resize_job is not None:
            self.canvas.after_cancel(self._resize_job)
            self._resize_job = None

    def choose(self, key):
        self.key = key
        ranks, _ = self.draft.local(key)
        lanes = max(Counter(ranks.values()).values())
        multi_height = 175 if self.winfo_screenheight() > 690 else 148
        self.canvas.configure(height=multi_height if lanes > 1 else 99)
        self._focus_selection = True
        self.draw()

    def click(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        for item in reversed(self.canvas.find_overlapping(x - 4, y - 4, x + 4, y + 4)):
            for tag in self.canvas.gettags(item):
                if tag in self.tags:
                    self.on_pick(self.tags[tag])
                    return

    def draw(self):
        if self.key is None:
            return
        c = self.canvas
        c.delete("all")
        self.tags.clear()
        ranks, links = self.draft.local(self.key)
        groups = defaultdict(list)
        for uid, rank in ranks.items():
            groups[rank].append(uid)
        rank_list = sorted(groups)
        max_len = max(len(g) for g in groups.values())
        width = max(350, c.winfo_width(), len(groups) * 153)
        height = max(96, c.winfo_height(), max_len * 76 + 12)
        c.configure(scrollregion=(0, 0, width, height))
        if width > c.winfo_width() + 2:
            self.xbar.grid(row=1, column=0, sticky="ew")
        else:
            self.xbar.grid_remove()
        if height > c.winfo_height() + 2:
            self.ybar.grid(row=0, column=1, sticky="ns")
        else:
            self.ybar.grid_remove()
        # Include the unseen feeders when viewing the UPS from an adjacent branch.
        offsets = {
            uid: 1.45 * offset
            for uid, offset in ups_input_offsets(
                self.draft.project["nodes"], self.draft.project["edges"]
            ).items()
        }
        port_y = defaultdict(list)
        input_order = {}
        visible = {edge["id"] for edge in links}
        for uid, offset in offsets.items():
            link = self.draft.items["edge", uid]
            port_y[link["target"]].append(offset)
            if uid in visible:
                input_order[link["source"]] = offset

        centers = {}
        left, right = 73, width - 73
        for index, rank in enumerate(rank_list):
            x = (
                left + (right - left) * index / (len(groups) - 1)
                if len(groups) > 1
                else width / 2
            )
            ids = sorted(
                groups[rank],
                key=lambda i: (
                    input_order.get(i, 0),
                    self.draft.items["node", i]["y"],
                    self.draft.items["node", i]["x"],
                    i,
                ),
            )
            for n, uid in enumerate(ids):
                centers[uid] = (x, height / 2 + (n - (len(ids) - 1) / 2) * 76 - 7)

        def newtag(key):
            tag = "object" + str(len(self.tags))
            self.tags[tag] = key
            return tag

        parallel = defaultdict(list)
        for edge in links:
            pair = tuple(sorted((edge["source"], edge["target"])))
            parallel[pair].append(edge["id"])
        for edge in links:
            pair = tuple(sorted((edge["source"], edge["target"])))
            peers = parallel[pair]
            lane = (peers.index(edge["id"]) - (len(peers) - 1) / 2) * 19
            key = ("edge", edge["id"])
            tag = newtag(key)
            color = ORANGE if key == self.key else MUTED
            x, y = centers[edge["source"]]
            tx, ty = centers[edge["target"]]
            if x < tx:
                l, r = x + 29, tx - 29
            else:
                l, r = x - 29, tx + 29
            offset = offsets.get(edge["id"])
            if offset is not None:
                r = tx - 33
                ty += offset
            mid = (l + r) / 2
            if edge["source"] == edge["target"]:
                points = (
                    x + 29,
                    y,
                    x + 42,
                    y,
                    x + 42,
                    y - 24,
                    x - 42,
                    y - 24,
                    x - 42,
                    ty,
                    r,
                    ty,
                )
            elif offset is not None:
                # Distinct right-angle bends and terminal heights keep the rectifier
                # and bypass separate all the way to the outline of the UPS.
                bend = min(mid + 1.6 * offset, r - 15)
                if x >= tx:
                    bend = r - 28 - abs(offset)
                if len(peers) > 1:
                    points = (l, y, l, y + lane, bend, y + lane, bend, ty, r, ty)
                else:
                    points = (l, y, bend, y, bend, ty, r, ty)
            elif x == tx:
                points = (l, y, x - 50, y, x - 50, ty, r, ty)
            elif len(peers) > 1:
                dx = 12 if l < r else -12
                points = (
                    l,
                    y,
                    l + dx,
                    y,
                    l + dx,
                    y + lane,
                    mid + lane,
                    y + lane,
                    mid + lane,
                    ty + lane,
                    r - dx,
                    ty + lane,
                    r - dx,
                    ty,
                    r,
                    ty,
                )
            else:
                points = (l, y, mid, y, mid, ty, r, ty)
            c.create_line(
                *points,
                fill=color,
                width=3 if key == self.key else 1.6,
                arrow="last",
                arrowshape=(6, 8, 3),
                tags=(tag,),
            )
            role = ""
            if offset is not None:
                ups = self.draft.items["node", edge["target"]]
                data = ups["data"]
                if data.get("ups_rectifier_feed_id") != data.get("ups_bypass_feed_id"):
                    names = {edge["source"], edge["id"]}
                    if data.get("ups_rectifier_feed_id") in names:
                        role = "Likeretter"
                    elif data.get("ups_bypass_feed_id") in names:
                        role = "Bypass"
            if role and edge["source"] != edge["target"] and r - bend > 94:
                c.create_text(
                    r - 7,
                    ty - 9 if offset <= 0 else ty + 10,
                    text=role,
                    anchor="e",
                    fill=color,
                    font=("TkDefaultFont", 8),
                    tags=(tag,),
                )
            elif (
                len(groups[ranks[edge["source"]]]) == 1
                and len(groups[ranks[edge["target"]]]) == 1
                and x != tx
            ):
                label = title_of(edge)
                if len(label) > 20:
                    label = label[:17] + "…"
                c.create_text(
                    mid,
                    (y + ty) / 2 + lane + (10 if lane > 0 else -12),
                    text=label,
                    fill=color,
                    font=("TkDefaultFont", 8),
                    tags=(tag,),
                )
        for uid, (x, y) in centers.items():
            key = ("node", uid)
            obj = self.draft.items[key]
            selected = key == self.key
            tag = newtag(key)
            if selected:
                c.create_rectangle(
                    x - 32,
                    y - 22,
                    x + 32,
                    y + 22,
                    fill="#284451",
                    outline=ORANGE,
                    width=1,
                    tags=(tag,),
                )
            color = ORANGE if selected else PAPER
            _symbol(
                c,
                x,
                y,
                obj,
                color,
                (tag,),
                state_of(self.draft.project, obj),
                port_y[uid],
                onward=bool(self.draft.children.get(uid)),
            )
            label = title_of(obj)
            if len(label) > 24:
                label = label[:21] + "…"
            c.create_text(
                x,
                y + 31,
                text=label,
                fill=color,
                font=("TkDefaultFont", 9, "bold" if selected else "normal"),
                tags=(tag,),
            )
        if self._focus_selection:
            obj = self.draft.items[self.key]
            ids = (
                [obj["id"]] if self.key[0] == "node" else [obj["source"], obj["target"]]
            )
            fx = sum(centers[i][0] for i in ids) / len(ids)
            fy = sum(centers[i][1] for i in ids) / len(ids)
            c.xview_moveto(max(0, (fx - c.winfo_width() / 2) / width))
            c.yview_moveto(max(0, (fy - c.winfo_height() / 2) / height))
            self._focus_selection = False


class CircuitEditor(tk.Toplevel):
    def __init__(self, master, project, selection, *, read_only=False):
        super().__init__(master)
        self.withdraw()
        self.transient(master.winfo_toplevel())
        self.read_only = read_only
        self.title(tr("Kursdata · Lesetilgang") if read_only else tr("Kursdata · Voltverk"))
        place_dialog(self, master, (1120, 790), (740, 490))
        self.session = CircuitDraft(project)
        self.endpoint_return = None
        self.key = selection
        self.answer = None
        self.cable = None
        self.cable_timer = None
        self.results = None
        self.building = False
        self.pending_message = ""
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda _: self.cancel())
        self.bind("<F5>", lambda _: self.calculate())
        self.bind("<Control-Return>", lambda _: self.accept())

        header = tk.Frame(self, bg=NAVY)
        header.pack(fill="x")
        header.columnconfigure(0, weight=2, uniform="heading")
        header.columnconfigure(1, weight=3, uniform="heading")
        self.heading = tk.Label(
            header, font=("TkDefaultFont", 14, "bold"), bg=NAVY, fg=PAPER, anchor="w"
        )
        self.heading.configure(justify="left")
        self.heading.grid(row=0, column=0, padx=(15, 8), pady=(9, 4), sticky="w")
        wrap_at_width(self.heading, header, .4, 28)
        self.context = tk.Label(header, anchor="w", bg=NAVY, fg=MUTED)
        self.context.configure(justify="left")
        self.context.grid(row=0, column=1, padx=(0, 12), pady=(9, 4), sticky="w")
        wrap_at_width(self.context, header, .6, 18)
        self.strip = CircuitStrip(self, self.session, self.navigate)
        self.strip.pack(fill="x")

        picker = ttk.Frame(self, padding=(12, 7))
        picker.pack(fill="x")
        picker.columnconfigure(1, weight=1)
        ttk.Label(picker, text=tr("Objekt i kretsen")).grid(row=0, column=0, sticky="w", padx=(0, 7))
        self.lookup = ttk.Combobox(picker, state="readonly", width=12)
        self.lookup.grid(row=0, column=1, sticky="ew")
        self.lookup.bind("<<ComboboxSelected>>", self._choose_from_list)
        self.actions = ttk.Frame(picker)
        self.actions.grid(row=0, column=2, sticky="e", padx=(7, 0))
        self.picker = picker
        picker.bind("<Configure>", lambda e: self._arrange_actions(e.width), add="+")
        self.identity = ttk.Frame(self, padding=(12, 0, 12, 8))
        self.identity.pack(fill="x")
        self.identity.columnconfigure(1, weight=3)
        self.identity.columnconfigure(3, weight=2)
        self.name = tk.StringVar(self)
        self.tag = tk.StringVar(self)
        ttk.Label(self.identity, text=tr("Navn i tegningen")).grid(
            row=0, column=0, sticky="w", padx=(0, 6)
        )
        from field_guidance import guided_input

        guided_input(self.identity, self.name, "_name", label=tr("Navn i tegningen"), width=1).grid(
            row=0, column=1, sticky="ew"
        )
        ttk.Label(self.identity, text=tr("Identifikasjon")).grid(
            row=0, column=2, sticky="w", padx=(16, 6)
        )
        guided_input(self.identity, self.tag, "tag", label=tr("Identifikasjon"), width=1).grid(
            row=0, column=3, sticky="ew"
        )
        self.load_kind_label = ttk.Label(self.identity, text=tr("Lasttype"))
        kinds = [tr("Belysningsarmatur (lampe)") if k == "lamp" else tr(NAMES[k]) for k in LOAD_TYPES]
        self.load_kind = ttk.Combobox(self.identity, state="readonly", values=kinds, width=1)
        self.load_kind_label.grid(row=1, column=0, sticky="w", padx=(0, 6), pady=(4, 0))
        self.load_kind.grid(row=1, column=1, sticky="ew", pady=(4, 0))
        self.load_kind.bind("<<ComboboxSelected>>", self._change_load_type)
        self.gear_kind_label = ttk.Label(self.identity)
        self.gear_kind = ttk.Combobox(self.identity, state="readonly", width=1)
        self.gear_kind_label.grid(row=1, column=0, sticky="w", padx=(0, 6), pady=(4, 0))
        self.gear_kind.grid(row=1, column=1, sticky="ew", pady=(4, 0))
        self.gear_kind.bind("<<ComboboxSelected>>", self._change_gear_type)
        self.bottom = ttk.Frame(self, padding=(12, 7))
        self.bottom.pack(side="bottom", fill="x")
        self.note = ttk.Label(self.bottom, foreground="#445e69", wraplength=370)
        self.note.configure(justify="left")
        self.bottom.columnconfigure(0, weight=1)
        self.note.grid(row=0, column=0, sticky="w", padx=(0, 4))
        wrap_at_width(self.note, self.bottom, .5, 40)
        self.cancel_button = ttk.Button(self.bottom, text=tr("Avbryt"), command=self.cancel)
        self.cancel_button.grid(row=0, column=3, padx=(4, 0))
        self.ok_button = ttk.Button(
            self.bottom, text="OK", command=self.accept, default="active"
        )
        self.ok_button.grid(row=0, column=2, padx=4)
        if read_only:
            self.cancel_button.configure(text=tr("Lukk"))
            self.ok_button.grid_remove()
        ttk.Button(self.bottom, text=tr("Beregn utkast · F5"), command=self.calculate).grid(
            row=0, column=1, padx=4
        )
        self.body = ttk.Frame(self, padding=(12, 0, 12, 0))
        self.body.pack(fill="both", expand=True)
        self.render()
        self.deiconify()

    @property
    def obj(self):
        return self.session.items[self.key]

    def _note(self, text="", error=False):
        self.note.configure(text=tr(text), foreground="#9c3925" if error else "#425f69")

    def _tab(self):
        if not self.cable:
            return self.book.current_title()
        if self.book.select() == str(self.fields.pages["Avansert"]):
            return self.fields.active_section or "Avansert"
        return "Kabel"

    def _endpoint_navigation(self):
        from circuit_fields import ENDPOINT_TAB
        from engineering import active_edges

        page = self.fields.advanced_block(ENDPOINT_TAB) if self.cable else self.fields.pages.get(ENDPOINT_TAB)
        if page:
            upstream = {e["target"]: e for e in active_edges(self.session.project)}
            link = next((e for e in upstream.values() if e["id"] == self.key[1]), None)
            node = self.session.items.get(("node", link["source"])) if link else None
            seen = set()
            while node and node["id"] not in seen:
                seen.add(node["id"])
                if node["kind"] in ("ups", "inverter", "vfd", "transformer"):
                    break
                previous = upstream.get(node["id"])
                if not previous:
                    if node["kind"] in ("board", "source"):
                        source_key = ("node", node["id"])
                        label = node["data"].get("tag") or node.get("name") or node["id"]
                        button = ttk.Button(page, text=tr("Kildens kortslutningsdata · {label}", label=label),
                                            command=lambda: self._open_endpoint_source(source_key))
                        button.cable_navigation = True
                        button.pack(anchor="w", padx=8, pady=(4, 0))
                    break
                node = self.session.items.get(("node", previous["source"]))
        elif self.fields.is_upstream and self.endpoint_return:
            page = self.fields.pages.get("Kortslutningsdata")
            if page:
                ttk.Button(page, text=tr("Tilbake til kabelens kursende"), command=self._return_from_source).pack(
                    before=page.view, anchor="w", padx=8, pady=(4, 0))

    def _open_endpoint_source(self, key):
        from phase_loads import LINE_PAIRS, PHASES
        from upstream import TYPES, compatible_faults
        original = self.key
        phase = self.fields.variables.get("phase")
        pairing = self.fields.fields["phase"].read(phase.get()) if phase is not None else ""
        self.endpoint_return = original
        if not self.navigate(key):
            self.endpoint_return = None
            return
        self._select_tab("Kortslutningsdata")
        panel = self.fields.fault_inputs
        fault = "LN" if pairing in ("LN", *PHASES) else "LL" if pairing in ("LL", *LINE_PAIRS) else ""
        if panel and fault in compatible_faults(panel.network):
            panel.kind_var.set(TYPES[fault])
            panel.switch_kind()

    def _return_from_source(self):
        from circuit_fields import ENDPOINT_TAB
        if self.endpoint_return and self.navigate(self.endpoint_return):
            self.endpoint_return = None
            self._select_tab(ENDPOINT_TAB)

    def _select_tab(self, title):
        if not self.cable and self.book.open_title(title):
            return
        for tab in self.book.tabs():
            if self.book.tab(tab, "text") == tr(title):
                self.book.select(tab)
                return
        if self.cable:
            self.fields.open_section(title)

    def render(self, tab=""):
        from circuit_fields import CircuitFields

        self.building = True
        try:
            self._cancel_cable_timer()
            self.cable = None
            obj = self.obj
            cable = self.key[0] == "edge" and obj["data"].get("kind", "cable") == "cable"
            if cable:
                self.identity.pack_forget()
            elif not self.identity.winfo_manager():
                self.identity.pack(before=self.body, fill="x")
            self.name.set(obj.get("name", ""))
            self.tag.set(obj["data"].get("tag", ""))
            if obj.get("kind") in LOAD_TYPES:
                self.load_kind.current(LOAD_TYPES.index(obj["kind"]))
                self.load_kind_label.grid()
                self.load_kind.grid()
            else:
                self.load_kind_label.grid_remove()
                self.load_kind.grid_remove()
            variant = gear_type(obj.get("kind"), obj["data"])
            choices = gear_choices(variant)
            if choices:
                label = "Vernetype" if variant in GEAR_GROUPS["Vern"] else "Brytertype"
                self.gear_kind_label.configure(text=tr(label))
                self.gear_kind.configure(values=[tr(DRAW_TOOLS[k]) for k in choices])
                self.gear_kind.current(choices.index(variant))
                self.gear_kind_label.grid()
                self.gear_kind.grid()
            else:
                self.gear_kind_label.grid_remove()
                self.gear_kind.grid_remove()
            self.strip.choose(self.key)
            ranks, links = self.session.local(self.key)
            self.choices = []
            ordered = sorted(
                ranks,
                key=lambda uid: (ranks[uid], self.session.items["node", uid]["y"], uid),
            )
            for uid in ordered:
                self.choices.append(("node", uid))
                self.choices.extend(
                    ("edge", e["id"]) for e in links if e["source"] == uid
                )
            labels = [self.choice_label(k) for k in self.choices]
            dup = Counter(labels)
            self.lookup.configure(
                values=[
                    f"{v}  [{k[1]}]" if dup[v] > 1 else v
                    for k, v in zip(self.choices, labels)
                ]
            )
            self.lookup.current(self.choices.index(self.key))
            boards = self.session.incoming_boards(self.key)
            devices = self.session.incoming_boards(
                self.key, ("breaker", "motor_protection")
            )
            route = " / ".join(boards)
            device = " / ".join(devices)
            self.heading.configure(text=tr("Kursdata · {route}", route=route or type_of(obj)))
            context = "   ·   ".join(
                s
                for s in (
                    device if device != route else "",
                    self.session.project["name"],
                    self.session.project["settings"].get("scenario", ""),
                )
                if s
            )
            self.context.configure(text=context)
            for child in self.actions.winfo_children():
                child.destroy()

            def action(title, callback):
                button = ttk.Button(self.actions, text=tr(title), command=callback)
                button.pack(side="left", padx=(4, 0))
                return button

            coordination = None
            if self.key[0] != "edge":
                if obj["kind"] in ("breaker", "motor_protection", "rcd"):
                    action("Velg vern…", self.pick_equipment)
                    if obj["kind"] != "rcd":
                        coordination = action("Strøm–tid / selektivitet…", self.adjust_protection)
                else:
                    action("Utstyrsbibliotek…", self.pick_equipment)
            self._arrange_actions(self.picker.winfo_width())

            for child in self.body.winfo_children():
                child.destroy()
            from component_forms import ComponentNotebook
            self.book = ttk.Notebook(self.body) if cable else ComponentNotebook(self.body, self.advanced)
            self.book.pack(fill="both", expand=True)
            if self.results is None:
                self._evaluate()
            if cable:
                from cable_editor_ui import CablePage
                self.cable = CablePage(self, self.book)
            self.fields = CircuitFields(
                self.book, self.session.project, self.key, results=self.results, cable_layout=self.cable,
                on_product_change=self._change_product_setting,
            )
            self._endpoint_navigation()
            if self.fields.is_upstream:
                for key in ("source_type", "network_profile", "system", "earthing", "network_neutral",
                            "network_ground", "network_secondary", "network_pair", "voltage"):
                    control = self.fields.widgets.get(key)
                    if control is not None:
                        control.bind("<<ComboboxSelected>>", self._network_selection, add=True)
            from native_layout import ScrollableForm
            from standard_profile_ui import ProfileEditor
            if cable:
                self.cable.finish(self.fields)
                norm_parent = self.fields.advanced_block("Normgrunnlag")
                details = self.fields.advanced_block("Dokumentasjon")
                name_line = ttk.Frame(details, padding=6)
                name_line.pack(fill="x")
                ttk.Label(name_line, text=tr("Navn i tegningen")).pack(side="left", padx=(0, 8))
                from field_guidance import guided_input
                guided_input(name_line, self.name, "_name", width=28).pack(side="left")
                actions = self.fields.advanced_block("Kortslutning ved kursende")
                ttk.Button(actions, text=tr("Bekreft I²t-grunnlag…"), command=self.confirm_energy).pack(
                    anchor="w", padx=8, pady=(4, 0))
            else:
                self.norm_page = ScrollableForm(self.book.page_parent(), horizontal=False)
                self.book.add(self.norm_page, text="Normgrunnlag")
                norm_parent = self.norm_page.content
            self.norms = ProfileEditor(norm_parent, self.session.project, self.key)
            self.norms.pack(fill="x")
            if not cable:
                self.norm_page.bind_fields()
            self._result_tab()
            self._changed_indicator = False

            def mark_edited(*_):
                if self.building:
                    return
                if self.cable:
                    self._queue_cable_preview()
                elif not self._changed_indicator:
                    self._changed_indicator = True
                    self.fields.refresh_results([])
                    self._note("Redigerer utkast. F5 oppdaterer beregnede verdier.")

            observed = list(self.fields.variables.values())
            if cable:
                observed.extend(self.fields.scope_choices.values())
                self._preview_norms = {}
                def check_norms(_event):
                    if self.cable and not self.building and self.norms.changes(check=False) != self._preview_norms:
                        self._queue_cable_preview()
                self.cable.main_page.bind("<Map>", check_norms, add="+")
                self.tree.bind("<Map>", check_norms, add="+")
                self.cable.show_results(self.session.project, obj, self.results)
            for var in observed:
                var.trace_add("write", mark_edited)
            if tab:
                self._select_tab(tab)
            self.book.bind("<<NotebookTabChanged>>", self.on_tab)
            if not cable:
                self.book.bind("<<ComponentTopicChanged>>", self.on_tab)
            if self.read_only:
                from project_history_ui import disable_inputs
                for frame in (self.identity, self.actions, self.body):
                    disable_inputs(frame)
                if cable:
                    def enable_navigation(widget):
                        if getattr(widget, "cable_navigation", False):
                            widget.state(["!disabled"])
                        for child in widget.winfo_children():
                            enable_navigation(child)
                    enable_navigation(self.body)
                else:
                    self.book.chooser.state(["!disabled", "readonly"])
                if coordination is not None:
                    coordination.state(["!disabled"])
                self._note("Lesetilgang · Viser de lagrede kursdataene som gjaldt ved åpning.")
            else:
                self._note(self.pending_message)
        finally:
            self.pending_message = ""
            self.building = False

    def _cancel_cable_timer(self):
        if self.cable_timer is not None:
            self.after_cancel(self.cable_timer)
            self.cable_timer = None

    def _queue_cable_preview(self):
        self._cancel_cable_timer()
        self.cable.show_results(self.session.project, self.obj, None)
        self.cable_timer = self.after(160, self._preview_cable)

    def _preview_cable(self):
        # Evaluate a disposable copy. Half-entered values must neither invalidate saved
        # evidence nor commit a succession of intermediate edits to the working draft.
        self.cable_timer = None
        try:
            self._preview_norms = self.norms.changes(check=False)
            patch = self.fields.values_with_norms(self.norms.changes(), focus_error=False)
            draft = CircuitDraft(self.session.project)
            draft.apply_fields(self.key, patch, self.name.get(), confirm_shock=self.fields.confirm_shock)
            rows = evaluate(draft.project)
            self.cable.show_results(draft.project, draft.items[self.key], rows)
            self._fill_results(rows)
            self._note()
        except (ValueError, ArithmeticError, RecursionError) as err:
            self.cable.show_results(self.session.project, self.obj, None)
            self._fill_results([])
            self._note(str(err), True)

    def _network_selection(self, _event):
        if self.building:
            return
        tab = self._tab()
        if self.commit_fields():
            self.render(tab)

    def _arrange_actions(self, width):
        if width <= 1:
            return
        preferred = self.actions.winfo_reqwidth() + self.lookup.winfo_reqwidth() + self.picker.grid_slaves(row=0, column=0)[-1].winfo_reqwidth() + 100
        row = 1 if width < preferred else 0
        # Only the width comes from the functional viewport. Reflow never feeds its own height back.
        if int(self.actions.grid_info()["row"]) != row:
            self.actions.grid(row=row, column=0 if row else 2, columnspan=3 if row else 1,
                              sticky="e", padx=(7, 0), pady=(4 if row else 0, 0))

    def choice_label(self, key):
        obj = self.session.items[key]
        typ, name = type_of(obj), title_of(obj)
        label = name if name.casefold() == typ.casefold() else typ + " · " + name
        if key[0] == "edge":
            label += (
                "   "
                + title_of(self.session.items["node", obj["source"]])
                + " → "
                + title_of(self.session.items["node", obj["target"]])
            )
        return label

    def _choose_from_list(self, _event):
        idx = self.lookup.current()
        if idx >= 0:
            self.navigate(self.choices[idx])

    def _change_product_setting(self, key, value):
        """Keep the selected settings and curve together in this circuit draft."""
        from inspector import affected_trip_fields, edited_setting

        if self.read_only or self.building or not self.commit_fields():
            return False
        page = self.fields.pages["Vern"]
        origin = page.view.yview()[0]
        try:
            updated = edited_setting(self.obj["data"], key, value)
        except ValueError as exc:
            self.pending_message = str(exc)
        else:
            if any(k in self.obj["data"] and k not in updated for k in affected_trip_fields({key})):
                self.pending_message = "Bekreft utløserdata på nytt etter endring av innstillingen."
            self.session.change_data(self.key, updated)
            self.results = None
        self.render()
        self.update_idletasks()
        self.fields.pages["Vern"].view.yview_moveto(origin)
        if self.fields.product_settings:
            control = self.fields.product_settings.widgets.get(key)
            if control:
                control.focus_set()

    def _change_gear_type(self, _event):
        old = gear_type(self.obj.get("kind"), self.obj["data"])
        choices = gear_choices(old)
        index = self.gear_kind.current()
        if self.building or self.read_only or index < 0 or index >= len(choices) or choices[index] == old:
            return
        if not self.commit_fields():
            self.gear_kind.current(choices.index(old))
            return
        self.session.change_gear_type(self.key, choices[index])
        self.results = None
        self.render()
        self.gear_kind.focus_set()

    def _change_load_type(self, _event):
        if self.building or self.obj.get("kind") not in LOAD_TYPES:
            return
        index = self.load_kind.current()
        if index < 0 or self.obj["kind"] == LOAD_TYPES[index]:
            return
        if not self.commit_fields():
            self.load_kind.current(LOAD_TYPES.index(self.obj["kind"]))
            return
        tab = self._tab()
        self.pending_message = self.session.change_load_type(self.key, LOAD_TYPES[index])
        self.results = None
        self.render(tab)
        self.load_kind.focus_set()

    def commit_fields(self):
        try:
            patch = (self.fields.values_with_norms(self.norms.changes()) if self.cable
                     else {**self.fields.values(), **self.norms.changes()})
            previous = self.obj["data"].get("tag", "")
            if self.tag.get() != previous:
                patch = dict(patch, tag=self.tag.get().strip() or None)
            dirty = self.fields.confirm_shock or self.name.get() != self.obj.get("name", "") or any(
                self.obj["data"].get(k) != v for k, v in patch.items()
            )
            if dirty:
                self.pending_message = self.session.apply_fields(
                    self.key, patch, self.name.get(), source_prepared=self.fields.is_upstream,
                    confirm_shock=self.fields.confirm_shock,
                )
                self.fields.confirm_shock = False
                self.results = None
            return True
        except ValueError as err:
            self._note(str(err), True)
            return False

    def navigate(self, key):
        if key == self.key:
            return True
        if not self.commit_fields():
            self.lookup.current(self.choices.index(self.key))
            return False
        self.key = key
        self.render()
        return True

    def _evaluate(self):
        try:
            self.results = evaluate(self.session.project)
        except (ValueError, ArithmeticError, RecursionError) as err:
            self.results = []
            self.pending_message = tr("Utkastet kan redigeres. Beregningen stoppet: {err}", err=err)

    def _result_tab(self):
        if self.cable:
            page = self.fields.advanced_block("Kontroller")
        else:
            page = ttk.Frame(self.book.page_parent(), padding=(9, 9))
            self.book.add(page, text="Kontroller")
        ttk.Label(
            page,
            text=type_of(self.obj) + " · " + title_of(self.obj),
            font=("TkDefaultFont", 11, "bold"),
        ).pack(anchor="w", pady=(0, 6))
        table = ttk.Frame(page)
        table.pack(fill="both", expand=True)
        cols = {
            "control": ("Kontroll", 250),
            "status": ("Resultat", 90),
            "actual": ("Verdi", 92),
            "limit": ("Grense", 95),
        }
        self.tree = ttk.Treeview(
            table, columns=tuple(cols), show="headings", height=5, selectmode="browse"
        )
        for k, (name, width) in cols.items():
            self.tree.heading(k, text=tr(name))
            self.tree.column(k, width=width, minwidth=65, stretch=k == "control")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.detail = ttk.Label(
            page, text="", anchor="nw", justify="left", wraplength=800
        )
        self.detail.pack(fill="x", pady=(8, 0))
        page.bind(
            "<Configure>",
            lambda e: self.detail.configure(wraplength=max(250, e.width - 35)),
        )
        self.tree.tag_configure("fail", foreground="#922527")
        self.tree.tag_configure("pending", foreground="#785617")
        def detail(_event=None):
            ids = self.tree.selection()
            if ids:
                row = self.rows[int(ids[0])]
                self.detail.configure(text="\n".join([tr(row["detail"]), *rule_lines(row)]))

        self.tree.bind("<<TreeviewSelect>>", detail)
        self._describe_row = detail
        self._fill_results(self.results)

    def _fill_results(self, results):
        current = self.tree.get_children()
        if current:
            self.tree.delete(*current)
        self.rows = [r for r in results if (r["scope"], r["id"]) == self.key]
        for i, r in enumerate(self.rows):
            self.tree.insert(
                "",
                "end",
                iid=str(i),
                values=(
                    tr(r["title"]),
                    tr(STATUS.get(r["status"], r["status"])),
                    quantity(r, "actual"),
                    quantity(r, "limit"),
                ),
                tags=(r["status"],),
            )

        if self.rows:
            self.tree.selection_set("0")
            self._describe_row()
        else:
            self.detail.configure(text=tr("Ingen objektkontroller i valgt driftsbilde."))

    def on_tab(self, event):
        if self.building or event.widget != self.book:
            return
        if self.cable:
            return
        if self.fields.is_upstream and self._tab() == "Kortslutningsdata":
            # Re-read typed voltages and other network fields before displaying fault inputs.
            if any(self.fields.variables[k].get() != self.fields.original[k]
                   for k in ("voltage", "frequency", "ln_voltage") if k in self.fields.variables):
                if self.commit_fields():
                    self.render("Kortslutningsdata")
                else:
                    self.book.select(0)
            return
        if self._tab() == "Normgrunnlag":
            if self.commit_fields() and self.results is None:
                self.render("Normgrunnlag")
            return
        if self._tab() != "Kontroller":
            return
        if not self.commit_fields():
            if self._tab() == "Kontroller":
                self.book.select(0)
        elif self.results is None:
            self.render("Kontroller")

    def calculate(self):
        if self.commit_fields():
            self.results = None
            self.render(self._tab() if self.cable and self.obj["data"].get("kind", "cable") == "cable" else "Kontroller")
        return "break"

    def confirm_energy(self):
        from tkinter import messagebox
        from engine import fmt
        from thermal_withstand import FIELDS, bind_energy

        if self.read_only or not self.commit_fields():
            return
        self._evaluate()
        checks = [row for row in self.results if row["scope"] == "edge" and row["id"] == self.key[1]
                  and row["key"] in FIELDS and row["status"] != "skipped"]
        available = [row for row in checks if row.get("available_energy_binding")]
        if not available:
            messagebox.showinfo(tr("I²t-grunnlag"), "\n\n".join(row["title"] + "\n" + row["detail"] for row in checks)
                                or tr("Mangler grunnlag for dette kabelstrekket."), parent=self)
            return
        for row in available:
            b = row["available_energy_binding"]
            labels = {"rating": "In", "ir_a": "Ir", "tr_s": "tr", "isd_a": "Isd", "short_delay_s": "tsd",
                      "short_i2t": "I²t", "ii_a": "Ii", "magnetic_setting_a": "Ii"}
            settings = ", ".join(f"{labels[k]} = {v}" for k, v in b["settings"].items())
            ranges = "\n".join(f"{kind}: {fmt(bound['min_a'])}–{fmt(bound['max_a'])} A ved {fmt(bound['voltage_v'])} V"
                               for kind, bound in b["ranges"].items())
            supply = (f"{b['system']} {fmt(b['voltage_v'])} V"
                      + (f" / {fmt(b['frequency_hz'])} Hz" if b.get("frequency_hz") else ""))
            conditions = "polkobling, polaritet og tidskonstant L/R" if b["system"] == "DC" else "polkobling"
            prompt = (f"{row['title']} · {b['device']} ({b['model']})\n"
                      f"{b['case']} · {supply}\n"
                      f"{settings}\n{ranges}\n\nGrunnlag: {b['energy_ref']}\n"
                      f"Dekker øvre total I²t = {fmt(b['energy'])} A²s alle feilområdene ovenfor, med denne "
                      f"verninnstillingen og dokumentert {conditions}, ved total brytetid ≤ 5 s og de oppgitte temperaturgrensene?")
            if messagebox.askyesno(tr("Bekreft I²t-grunnlag"), prompt, parent=self, default="no"):
                bind_energy(self.obj["data"], row)
        self.results = None
        self.render("Kontroller")

    def advanced(self):
        if not self.commit_fields():
            return
        from inspector import Inspector

        sub = tk.Toplevel(self)
        sub.transient(self)
        sub.title(tr("Arv og kontrollvalg · {name}", name=title_of(self.obj)))
        sub.geometry(
            f"{min(620, self.winfo_screenwidth() - 60)}x{min(700, self.winfo_screenheight() - 90)}"
        )
        draft = deepcopy(self.session.project)
        group = "nodes" if self.key[0] == "node" else "edges"
        obj = next(o for o in draft[group] if o["id"] == self.key[1])
        saved = []

        def apply(key, name, data):
            obj["data"] = data
            if obj.get("name", "") != name:
                obj["name"] = name
            return True

        buttons = ttk.Frame(sub, padding=8)
        buttons.pack(side="bottom", fill="x")
        message = ttk.Label(buttons, wraplength=280)
        message.pack(side="left", fill="x", expand=True)
        panel = Inspector(sub, apply, lambda text: message.configure(text=text))
        panel.pack(fill="both", expand=True)
        if self.results is None:
            self._evaluate()
        panel.show(draft, self.key, self.results)

        def accept():
            if panel.flush():
                saved.append((obj.get("name", ""), obj["data"]))
                sub.destroy()

        ttk.Button(buttons, text=tr("Avbryt"), command=sub.destroy).pack(side="right")
        ttk.Button(buttons, text=tr("Bruk i utkast"), command=accept).pack(
            side="right", padx=6
        )
        sub.bind("<Escape>", lambda _: sub.destroy())
        sub.grab_set()
        sub.wait_window()
        self.grab_set()
        if saved:
            name, data = saved[0]
            if (
                self.key[0] == "node"
                and self.obj["kind"] in ("source", "board")
                and data.get("network_study_archive")
                == self.obj["data"].get("network_study_archive")
            ):
                from upstream import archive_changed_studies

                data = archive_changed_studies(self.obj["data"], data)
            self.session.change_data(self.key, data)
            if name != self.obj.get("name", ""):
                self.obj["name"] = name
            self.results = None
        self.render(self._tab())

    def _picker(self, choose):
        if not self.commit_fields():
            return
        tab = self._tab()
        try:
            if self.results is None:
                self._evaluate()
            changed = choose()
            if changed:
                self.results = None
        finally:
            if self.winfo_exists():
                self.grab_set()
        self.render(tab)

    def pick_source(self):
        """Navigate the open notebook when a command requests short-circuit input."""
        self._select_tab("Kortslutningsdata")

    def cable_data(self):
        from cable_table import show_cable_data
        if self.read_only:
            show_cable_data(self, self.session.project, self.obj)
        else:
            self._picker(lambda: show_cable_data(self, self.session.project, self.obj))

    def pick_cable(self):
        from cable_table import choose_cable
        if self.read_only:
            return
        manufacturer = self.cable.manufacturer.get() if self.cable else ""
        if manufacturer in (tr("Alle fabrikater"), tr("Ikke oppgitt")):
            manufacturer = ""

        def choose():
            result = choose_cable(self, self.session.project, self.obj, manufacturer=manufacturer or None)
            if result is None:
                return False
            rows, value = result
            self.session.project["settings"]["cable_table"] = rows
            self.session.change_data(self.key, value)
            return True

        self._picker(choose)

    def adopt_protection_draft(self, project):
        if project is None or self.read_only or project == self.session.project:
            return False
        # Keep the course dialog's original checkpoint for its outer OK/Cancel.
        original = self.session.original
        self.session = CircuitDraft(project)
        self.session.original = original
        self.strip.draft = self.session
        return True

    def adjust_protection(self):
        from equipment_library import available_profiles
        from time_current import edit_coordination
        if self.read_only:
            return edit_coordination(self, self.session.project, self.key, available_profiles(), read_only=True)
        self._picker(lambda: self.adopt_protection_draft(
            edit_coordination(self, self.session.project, self.key, available_profiles(), self.results)))

    def pick_equipment(self):
        from equipment_library import apply_equipment, choose_equipment, choose_protection
        if self.obj["kind"] in ("breaker", "motor_protection", "rcd"):
            self._picker(lambda: self.adopt_protection_draft(choose_protection(self, self.session.project, self.obj)))
            return

        def choose():
            amps = next(
                (
                    r["current_a"]
                    for r in self.results
                    if (r["scope"], r["id"]) == self.key
                    and r.get("current_a") is not None
                ),
                None,
            )
            record = choose_equipment(
                self,
                kind=self.obj["kind"],
                initial=self.obj,
                load_a=amps,
                project=self.session.project,
            )
            if record is None:
                return False
            self.session.change_data(self.key, apply_equipment(self.obj, record))
            return True

        self._picker(choose)

    def destroy(self):
        self._cancel_cable_timer()
        super().destroy()

    def accept(self):
        if self.read_only:
            return self.cancel()
        if self.commit_fields():
            self.answer = self.session.result()
            self.destroy()

    def cancel(self):
        self.answer = None
        self.destroy()
        return "break"


def edit_circuit(master, project, selection, *, read_only=False, tab=""):
    """Return the new native project after OK, or None for Cancel / no changes."""
    if not selection:
        return None
    previous = master.grab_current()
    window = CircuitEditor(master, project, selection, read_only=read_only)
    if tab:
        window._select_tab(tab)
    window.grab_set()
    window.focus_set()
    master.wait_window(window)
    if previous is not None and previous.winfo_exists():
        previous.grab_set()
    return window.answer
