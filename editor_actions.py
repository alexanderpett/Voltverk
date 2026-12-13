"""Selection, graph fragments, and project-tree commands for the native editor."""

import json
import re
import tkinter as tk
from collections import defaultdict
from copy import deepcopy
from math import ceil
from tkinter import messagebox, ttk
from uuid import uuid4

from localization import tr
from native_layout import ui_font
from project import new_project, validate_project
from equipment_types import NAMES, component_caption, remap_node_references
from febdok_network import import_records, remap_imports, update_import_links

CLIP_FORMAT = "voltverk/utvalg-1"
# Both installation terminology and familiar equipment names are searchable.
SEARCH_ALIASES = {
    "board": ("tavle", "fordelingstavle"),
    "inverter": ("inverter",),
    "lamp": ("lampe", "lysarmatur"),
    "source": ("oppstrømsnett", "forsyning"),
    "transformer": ("trafo",),
    "ups": ("avbruddsfri strømforsyning",),
}


def shift_route(edge, dx, dy):
    if edge.get("waypoints"):
        edge["waypoints"] = [[x + dx, y + dy] for x, y in edge["waypoints"]]


def next_course_number(project, board_id):
    """Continue the local outgoing numbering, including its prefix and padding."""
    children = defaultdict(list)
    for edge in project["edges"]:
        children[edge["source"]].append(edge)
    nodes = {n["id"]: n for n in project["nodes"]}
    series = {}
    pending = [board_id]
    visited = set()
    while pending:
        owner = pending.pop()
        if owner in visited:
            continue
        visited.add(owner)
        for edge in children[owner]:
            node = nodes[edge["target"]]
            if node.get("terminal_group") == "in":
                pending.append(node["id"])
                continue
            value = (edge["data"].get("course_no") or node["data"].get("course_no")
                     or node["data"].get("tag") or node["name"].split(" · ")[0])
            match = re.fullmatch(r"(.*?)([0-9]{1,12})", str(value).strip())
            if match:
                prefix, digits = match.groups()
                if not any(obj["data"].get("course_no") for obj in (edge, node)) and not prefix.startswith("-"):
                    continue
                series.setdefault(prefix, []).append(digits)
    if not series:
        return "-F01"
    prefix = max(series, key=lambda group: len(series[group]))
    digits = max(series[prefix], key=int)
    return prefix + str(int(digits) + 1).zfill(len(digits))


def graph_fragment(project, selection):
    """Edges are never copied with dangling references, even when copied alone."""
    picked = set(selection)
    node_ids = {uid for kind, uid in picked if kind == "node"}
    for e in project["edges"]:
        if ("edge", e["id"]) in picked:
            node_ids.update((e["source"], e["target"]))
    fragment = {
        "format": CLIP_FORMAT,
        "scenarios": {
            name: {uid: state for uid, state in states.items() if uid in node_ids}
            for name, states in project.get("settings", {}).get("scenarios", {}).items()
            if any(uid in node_ids for uid in states)
        },
        "branches": {
            uid: deepcopy(cfg)
            for uid, cfg in project.get("settings", {}).get("branches", {}).items()
            if uid in node_ids
        },
        "nodes": [deepcopy(n) for n in project["nodes"] if n["id"] in node_ids],
        "edges": [
            deepcopy(e) for e in project["edges"] if e["source"] in node_ids and e["target"] in node_ids
        ],
    }
    imports = remap_imports(project, {uid: uid for uid in node_ids}, clipboard=True)
    if imports:
        fragment["febdok_imports"] = imports
    return fragment


def paste_fragment(project, fragment, offset=(50, 50)):
    """Validate/remap the entire fragment before updating either collection."""
    if not isinstance(fragment, dict) or fragment.get("format") != CLIP_FORMAT:
        raise ValueError("Utklippstavlen inneholder ikke et Voltverk-utvalg.")
    p = new_project()
    p.update(nodes=deepcopy(fragment.get("nodes")), edges=deepcopy(fragment.get("edges")))
    validate_project(p)
    if not p["nodes"]:
        raise ValueError("Utvalget inneholder ingen symboler.")
    ids = {n["id"]: n["kind"] + "-" + uuid4().hex[:12] for n in p["nodes"]}
    cases = fragment.get("scenarios", {})
    if not isinstance(cases, dict) or any(
        not isinstance(name, str)
        or not isinstance(states, dict)
        or any(uid not in ids for uid in states)
        for name, states in cases.items()
    ):
        raise ValueError("Ugyldig driftsbilde i utvalget.")
    p["settings"]["scenarios"] = deepcopy(cases)
    validate_project(p)
    branches = fragment.get("branches", {})
    if not isinstance(branches, dict) or any(
        uid not in ids or not isinstance(values, dict) for uid, values in branches.items()
    ):
        raise ValueError("Ugyldig grunnlag for gren.")
    p["settings"]["febdok_imports"] = fragment.get("febdok_imports", {})
    imports = remap_imports(p, ids, clipboard=True)
    if imports:
        import_records(project)
    for obj in p["nodes"] + p["edges"]:
        remap_node_references(obj, ids, keep_external=False)
    if branches:
        project["settings"].setdefault("branches", {}).update(
            {ids[uid]: vals for uid, vals in branches.items()}
        )
    for n in p["nodes"]:
        n.update(id=ids[n["id"]], x=n["x"] + offset[0], y=n["y"] + offset[1])
    for e in p["edges"]:
        shift_route(e, *offset)
        e.update(id="e-" + uuid4().hex[:12], source=ids[e["source"]], target=ids[e["target"]])
    for name, states in cases.items():
        project["settings"].setdefault("scenarios", {}).setdefault(name, {}).update(
            {ids[uid]: state for uid, state in states.items()}
        )
    project["nodes"].extend(p["nodes"])
    project["edges"].extend(p["edges"])
    update_import_links(project, imports)
    return [("edge", e["id"]) for e in p["edges"]] + [("node", n["id"]) for n in p["nodes"]]


def adjacent_paste_offset(existing, inserted):
    """Keep the copied group's layout intact and move it to the next free column."""
    if not existing or not inserted:
        return 0, 0
    left = min(n["x"] for n in inserted)
    right = max(n["x"] for n in inserted)
    top = min(n["y"] for n in inserted)
    bottom = max(n["y"] for n in inserted)
    # Reserve the normal caption to the right of each symbol as well as its terminals.
    clearance, row_height = 200, 70
    occupied = sorted(n["x"] for n in existing if top - row_height < n["y"] < bottom + row_height)
    dx = 0
    for x in occupied:
        if x <= left + dx - clearance:
            continue
        if x >= right + dx + clearance:
            break
        dx = ceil((x + clearance - left) / 10) * 10
    return dx, 0


def tree_structure(project):
    """Yield parent before child; crosslinks, isolated nodes and rings remain selectable."""
    children = defaultdict(list)
    nodes = {n["id"]: n for n in project["nodes"]}
    incoming = set()
    for e in project["edges"]:
        children[e["source"]].append(e)
        incoming.add(e["target"])
    visited = set()
    for start in [k for k in nodes if k not in incoming] + list(nodes):
        stack = [("", "node", start)]
        while stack:
            parent, scope, obj = stack.pop()
            if scope == "node":
                if obj in visited:
                    continue
                visited.add(obj)
                item = nodes[obj]
            else:
                item = obj
            uid = item["id"]
            iid = scope + ":" + uid
            tag = item.get("data", {}).get("tag") or item.get("tag")
            label = item.get("name") or uid
            if tag and str(tag) != label:
                label = f"{tag} · {label}"
            yield parent, iid, label
            if scope == "node":
                stack.extend((iid, "edge", e) for e in reversed(children[uid]))
            elif item["target"] in nodes:
                stack.append((iid, "node", item["target"]))


def find_object(master, project, *, roots=None):
    """Find objects by identifiers or description, with their distribution for context."""
    dialog = tk.Toplevel(master)
    dialog.title(tr("Velg foranliggende nett") if roots is not None else tr("Finn objekt eller kurs"))
    dialog.transient(master)
    dialog.geometry("760x420")
    content = ttk.Frame(dialog, padding=12)
    content.pack(fill="both", expand=True)
    query = tk.StringVar(dialog)
    ttk.Label(content, text=tr("Søk etter type, tag, kursnummer, navn eller fordeling")).pack(anchor="w")
    entry = ttk.Entry(content, textvariable=query)
    entry.pack(fill="x", pady=(3, 8))
    pane = ttk.Frame(content)
    pane.pack(expand=True, fill="both")
    tree = ttk.Treeview(pane, columns=("type", "tag", "name", "board"), show="headings", selectmode="browse")
    for key, heading, width in (("type", "Type", 158), ("tag", "Tag / ID", 155),
                                ("name", "Navn", 220), ("board", "Fordeling", 155)):
        tree.heading(key, text=tr(heading))
        tree.column(key, width=width, minwidth=60)
    scroll = ttk.Scrollbar(pane, command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    tree.pack(fill="both", expand=True)
    permitted = {n["id"] for n in roots} if roots is not None else None
    lookup = {scope + ":" + obj["id"]: obj for scope, collection in
              (("node", project["nodes"]), ("edge", project["edges"])) for obj in collection}
    boards, records = {}, []
    for parent, iid, label in tree_structure(project):
        obj = lookup[iid]
        board = boards.get(parent, "")
        data = obj["data"]
        boards[iid] = (data.get("tag") or obj["name"]) if obj.get("kind") == "board" else board
        if permitted is not None and (not iid.startswith("node:") or obj["id"] not in permitted):
            continue
        kind = NAMES.get(obj.get("kind")) or ("Intern forbindelse" if data.get("kind") == "wire" else "Kabel")
        caption = component_caption(obj["kind"], data) if obj.get("kind") in NAMES else kind
        values = (tr(caption), data.get("tag") or obj["id"], obj.get("name") or label, board)
        aliases = SEARCH_ALIASES.get(obj.get("kind"), ())
        # Old searches still work when a different UI language is selected.
        terms = (*values, caption, kind, tr(kind), *aliases, obj["id"], data.get("course_no", ""),
                 data.get("description", ""), data.get("model", ""))
        records.append((iid, values, " ".join(map(str, terms)).casefold()))
    result = []
    status = tk.StringVar(dialog)
    buttons = ttk.Frame(content)
    buttons.pack(fill="x", pady=(8, 0))
    ttk.Label(buttons, textvariable=status).pack(side="left")

    def accept(_event=None):
        current = tree.selection()
        if current:
            result.append(tuple(current[0].split(":", 1)))
            dialog.destroy()
        return "break"

    def filter_list(*_):
        words = query.get().casefold().split()
        tree.delete(*tree.get_children())
        for iid, values, terms in records:
            if all(word in terms for word in words):
                tree.insert("", "end", iid=iid, values=values)
        matches = tree.get_children()
        if matches:
            tree.selection_set(matches[0])
            tree.focus(matches[0])
        status.set(tr("{count} treff", count=len(matches)))
        choose.configure(state="normal" if matches else "disabled")

    choose = ttk.Button(buttons, text=tr("Velg") if roots is not None else tr("Vis i tegning"), command=accept)
    choose.pack(side="right")
    ttk.Button(buttons, text=tr("Avbryt"), command=dialog.destroy).pack(side="right", padx=6)
    query.trace_add("write", filter_list)
    filter_list()
    dialog.bind("<Escape>", lambda e: dialog.destroy())
    entry.bind("<Down>", lambda e: (tree.focus_set(), "break")[1])
    entry.bind("<Return>", accept)
    tree.bind("<Double-Button-1>", accept)
    tree.bind("<Return>", accept)
    dialog.grab_set()
    entry.focus_set()
    master.wait_window(dialog)
    return result[0] if result else None


class EditorMixin:
    def open_circuit(self):
        guide = getattr(self, "equipment_guide", None)
        if guide:
            return guide()

    def refresh_inspector(self):
        self.inspector.show(self.project, self.selection, self.results)

    def init_editor(self):
        self.selected_items = [self.selection] if self.selection else []
        self._primary_at_refresh = self.selection
        self._tree_rows = []
        self._paste_held = False
        self._paste_release_time = None
        self.drawing.on_equipment_guide = self.open_circuit
        self.drawing.on_multi_select = self.editor_select_many
        self.drawing.on_move_group = self.editor_move_group
        self.objects.configure(selectmode="extended")
        self.objects.bind("<<TreeviewSelect>>", self.editor_tree_selected)
        self.objects.bind("<Button-3>", self.editor_object_menu)
        self.drawing.bind("<Button-3>", self.drawing_menu)
        self.objects.bind("<Double-Button-1>", self.editor_open_tree)
        for surface in (self.objects, self.drawing):
            surface.bind("<Return>", lambda _e: (self.open_circuit(), "break")[1])
            surface.bind("<KP_Enter>", lambda _e: (self.open_circuit(), "break")[1])
        for seq, action in (
            ("<Control-x>", self.editor_cut),
            ("<Control-c>", self.editor_copy),
            ("<Control-a>", self.editor_select_all),
        ):

            def run(e, fn=action):
                if getattr(self, "arc_window", None):
                    return
                if e.widget.winfo_class() in (
                    "Entry",
                    "TEntry",
                    "Text",
                    "TCombobox",
                    "Spinbox",
                    "TSpinbox",
                ):
                    return
                fn()
                return "break"

            self.root.bind(seq, run)

        self.root.bind("<Control-v>", self._paste_key)
        self.root.bind("<KeyRelease-v>", self._release_paste, add="+")
        self.root.bind("<FocusOut>", self._release_paste, add="+")

    def _release_paste(self, event):
        self._paste_held = False
        self._paste_release_time = event.time if event.type == tk.EventType.KeyRelease else None

    def _paste_key(self, event):
        if getattr(self, "arc_window", None):
            return
        if event.widget.winfo_class() in ("Entry", "TEntry", "Text", "TCombobox", "Spinbox", "TSpinbox"):
            return
        # Windows repeats KeyPress without releasing V. X11 sends a release/press
        # pair with the identical timestamp for an automatically repeated stroke.
        auto_repeat = event.time and event.time == self._paste_release_time
        if not self._paste_held and not auto_repeat:
            self.editor_paste()
        self._paste_held = True
        return "break"

    def refresh_editor(self):
        valid = {
            (kind, item["id"])
            for kind, collection in (("node", "nodes"), ("edge", "edges"))
            for item in self.project[collection]
        }
        if self.selection != self._primary_at_refresh or self.selection is None:
            self.selected_items = [self.selection] if self.selection else []
        self.selected_items = [item for item in self.selected_items if item in valid]
        self.selection = self.selected_items[-1] if self.selected_items else None
        self._primary_at_refresh = self.selection
        self.drawing.set_model(self.project, self.selection, self.selected_items)
        rows = list(tree_structure(self.project))
        if self._tree_rows != rows:
            structure = [(p, iid) for p, iid, _ in rows]
            old = [(p, iid) for p, iid, _ in self._tree_rows]
            if structure == old:
                for (_, iid, text), old_row in zip(rows, self._tree_rows):
                    if text != old_row[2]:
                        self.objects.item(iid, text=text)
            else:
                closed = {
                    iid
                    for _, iid, _ in self._tree_rows
                    if self.objects.exists(iid) and not self.objects.item(iid, "open")
                }
                view = self.objects.yview()
                self.objects.delete(*self.objects.get_children())
                for parent, iid, label in rows:
                    tags = ("connection",) if iid.startswith("edge:") else ()
                    self.objects.insert(parent, "end", iid=iid, text=label, open=iid not in closed, tags=tags)
                if view:
                    self.objects.yview_moveto(view[0])
            depths = {}
            font = ui_font(self.objects, "Project.Treeview")
            indent = int(ttk.Style(self.objects).lookup("Project.Treeview", "indent") or 20)
            width = 145
            for parent, iid, text in rows:
                depths[iid] = depths.get(parent, -1) + 1
                width = max(width, 38 + depths[iid] * indent + font.measure(text))
            self.objects.column("#0", width=width, minwidth=width)
            self._tree_rows = rows
        self.editor_sync_tree()

    def editor_sync_tree(self):
        ids = tuple(k + ":" + uid for k, uid in self.selected_items if self.objects.exists(k + ":" + uid))
        if set(self.objects.selection()) != set(ids):
            self.objects.selection_set(ids)
        if ids and self.objects.focus() != ids[-1]:
            self.objects.focus(ids[-1])
            self.objects.see(ids[-1])

    def editor_tree_selected(self, _event=None):
        ids = self.objects.selection()
        items = [tuple(iid.split(":", 1)) for iid in ids]
        if set(items) == set(self.selected_items):
            return
        focus = self.objects.focus()
        if focus in ids:
            primary = tuple(focus.split(":", 1))
            items.remove(primary)
            items.append(primary)
        if self.editor_select_many(items):
            self.drawing.reveal(self.selection)

    def editor_select(self, selection):
        return self.editor_select_many([selection] if selection else [])

    def editor_select_many(self, items):
        items = list(dict.fromkeys(items))
        if items == self.selected_items:
            return True
        if not self.inspector.flush():
            self.editor_sync_tree()
            self.drawing.set_selected(self.selected_items)
            return False
        self.selected_items = items
        self.selection = items[-1] if items else None
        self._primary_at_refresh = self.selection
        self.drawing.set_selected(items)
        self.editor_sync_tree()
        self.refresh_inspector()
        if len(items) > 1:
            self.note(tr("{count} objekter valgt.", count=len(items)))
        return True

    def editor_select_all(self):
        self.editor_select_many(
            [("edge", e["id"]) for e in self.project["edges"]]
            + [("node", n["id"]) for n in self.project["nodes"]]
        )

    def editor_open_tree(self, event):
        element = self.objects.identify_element(event.x, event.y)
        iid = self.objects.identify_row(event.y)
        if iid and element and "indicator" not in element and not event.state & 5:
            if self.editor_select(tuple(iid.split(":", 1))):
                self.open_circuit()
            return "break"

    def editor_object_menu(self, event):
        iid = self.objects.identify_row(event.y)
        if (
            iid
            and iid not in self.objects.selection()
            and not self.editor_select(tuple(iid.split(":", 1)))
        ):
            return "break"
        menu = tk.Menu(self.root, tearoff=False)
        if iid and len(self.selected_items) == 1:
            menu.add_command(label=tr("Åpne kurs…"), command=self.open_circuit)
            if self.item().get("kind") in ("load", "motor", "lamp", "socket"):
                menu.add_command(label=tr("Koble last til ledig avgang…"), command=self.connect_spare)
            menu.add_separator()
        for text, fn in (
            ("Klipp ut", self.editor_cut),
            ("Kopier", self.editor_copy),
            ("Lim inn", self.editor_paste),
            ("Dupliser utvalg", self.editor_duplicate),
            ("Slett utvalg…", self.editor_delete),
        ):
            menu.add_command(label=tr(text), command=fn)
        if getattr(self, "_object_popup", None):
            self._object_popup.destroy()
        self._object_popup = menu
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    def drawing_menu(self, event):
        if self.drawing._wire_start:
            return self.drawing._escape(event)
        hit = self.drawing._hit(event.x, event.y)
        if hit:
            key = ("edge" if hit[0] in ("edge", "bend") else "node", hit[1])
            if key not in self.selected_items and not self.select(key):
                return "break"
        anchor = self.drawing._world(event.x, event.y)
        if getattr(self, "_drawing_popup", None):
            self._drawing_popup.destroy()
        menu = self._drawing_popup = tk.Menu(self.root, tearoff=False)
        if hit and len(self.selected_items) == 1:
            menu.add_command(label=tr("Åpne kurs…"), command=self.open_circuit)
        if self.selected_items:
            menu.add_command(label=tr("Kopier"), command=self.editor_copy, accelerator="Ctrl+C")
        if not self.is_reader():
            if self.selected_items:
                menu.add_command(label=tr("Klipp ut"), command=self.editor_cut, accelerator="Ctrl+X")
                if any(kind == "node" for kind, _ in self.selected_items):
                    menu.add_command(label=tr("Roter 90°"), command=self.rotate_selection, accelerator="R")
                elif len(self.selected_items) == 1:
                    menu.add_command(label=tr("Rett linje"), command=self.drawing.straighten_route)
                    menu.add_command(label=tr("Automatisk linjeføring"), command=self.drawing.reset_route)
            menu.add_command(label=tr("Lim inn her"), command=lambda: self.editor_paste(anchor))
        menu.add_command(label=tr("Tilpass tegning"), command=self.drawing.fit, accelerator="F")
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    def editor_cut(self):
        if not self.is_reader() and self.editor_copy(cutting=True):
            self.editor_delete(cutting=True)

    def _confirm_partial_cut(self, fragment):
        # Deleting a node also deletes all incident edges. Copying an edge adds its endpoints.
        nodes = {uid for kind, uid in self.selected_items if kind == "node"}
        copied = {edge["id"] for edge in fragment["edges"]}
        lost = sum(edge["id"] not in copied and (edge["source"] in nodes or edge["target"] in nodes)
                   for edge in self.project["edges"])
        extra = sum(node["id"] not in nodes for node in fragment["nodes"])
        warnings = []
        if lost:
            if lost == 1:
                warnings.append(tr("1 forbindelse med tilhørende kabeldata slettes og blir borte ved innliming."))
            else:
                warnings.append(tr("{count} forbindelser med tilhørende kabeldata slettes og blir borte ved innliming.",
                                   count=lost))
        if extra:
            if extra == 1:
                warnings.append(tr("Innliming lager kopier av 1 symbol utenfor utvalget."))
            else:
                warnings.append(tr("Innliming lager kopier av {count} symboler utenfor utvalget.", count=extra))
        if not warnings:
            return True
        warnings.extend((tr("Dra utvalget for å flytte det med forbindelsene i behold."), "", tr("Klippe ut likevel?")))
        return messagebox.askyesno(tr("Klipp ut deler av en kurs"), "\n".join(warnings),
                                   icon="warning", default="no", parent=self.root)

    def editor_copy(self, *, cutting=False):
        if not self.inspector.flush() or not self.selected_items:
            return
        try:
            fragment = graph_fragment(self.project, self.selected_items)
        except ValueError as error:
            self.note(str(error))
            return
        if cutting and not self._confirm_partial_cut(fragment):
            return
        text = json.dumps(fragment, ensure_ascii=False, allow_nan=False)
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        except tk.TclError:
            self.note(tr("Utklippstavlen er utilgjengelig."))
            return
        self.note(tr("Kopierte {nodes} symboler og {edges} forbindelser.",
                     nodes=len(fragment["nodes"]), edges=len(fragment["edges"])))
        return True

    def _insert_fragment(self, fragment, anchor=None):
        # Stage through a temporary model so a rejected clipboard never changes undo history.
        model = new_project()
        items = paste_fragment(model, fragment, (0, 0))
        if model["settings"].get("febdok_imports"):
            import_records(self.project)
        if anchor is None:
            dx, dy = adjacent_paste_offset(self.project["nodes"], model["nodes"])
        else:
            dx, dy = (self.drawing._snap(v) - min(n[axis] for n in model["nodes"])
                      for axis, v in zip(("x", "y"), anchor))
        for edge in model["edges"]:
            shift_route(edge, dx, dy)
        for node in model["nodes"]:
            node["x"] += dx
            node["y"] += dy
        if self.record() is False:
            return False
        self.project["nodes"].extend(model["nodes"])
        self.project["edges"].extend(model["edges"])
        cfg = self.project["settings"]
        for name, states in model["settings"].get("scenarios", {}).items():
            cfg.setdefault("scenarios", {}).setdefault(name, {}).update(states)
        if model["settings"].get("branches"):
            cfg.setdefault("branches", {}).update(model["settings"]["branches"])
        update_import_links(self.project, model["settings"].get("febdok_imports"))
        self.selected_items = items
        self.selection = self._primary_at_refresh = items[-1]
        self.update_all()
        self.drawing.reveal(self.selection)

    def editor_paste(self, anchor=None):
        if not self.inspector.flush():
            return
        try:
            text = self.root.clipboard_get()
            fragment = json.loads(text)
            if self._insert_fragment(fragment, anchor) is False:
                return
        except (tk.TclError, ValueError, TypeError, OverflowError, RecursionError):
            self.note(tr("Utklippstavlen inneholder ikke et gyldig Voltverk-utvalg."))
            return
        self.note(tr("Utvalget er limt inn. Dra et valgt symbol for å flytte gruppen."))

    def editor_duplicate(self):
        if self.selected_items and self.inspector.flush():
            try:
                self._insert_fragment(graph_fragment(self.project, self.selected_items))
            except ValueError as error:
                self.note(str(error))

    def editor_move_group(self, positions):
        if not self.inspector.flush() or not positions:
            return
        updates = [
            (n, positions[n["id"]])
            for n in self.project["nodes"]
            if n["id"] in positions and (n["x"], n["y"]) != positions[n["id"]]
        ]
        if updates:
            if self.record() is False:
                return False
            offsets = {n["id"]: (x - n["x"], y - n["y"]) for n, (x, y) in updates}
            for edge in self.project["edges"]:
                delta = offsets.get(edge["source"])
                if delta and delta == offsets.get(edge["target"]):
                    shift_route(edge, *delta)
            for n, (x, y) in updates:
                n.update(x=x, y=y)
            self.update_all()

    def editor_delete(self, *, cutting=False):
        if not self.selected_items or not self.inspector.flush():
            return
        nodes = {uid for kind, uid in self.selected_items if kind == "node"}
        edges = {uid for kind, uid in self.selected_items if kind == "edge"}
        edges.update(
            e["id"] for e in self.project["edges"] if e["source"] in nodes or e["target"] in nodes
        )
        if not cutting and not messagebox.askyesno(
            tr("Slett utvalg"),
            tr("Slette {nodes} symboler og {edges} forbindelser?", nodes=len(nodes), edges=len(edges)),
            parent=self.root,
        ):
            return
        if self.record() is False:
            return False
        self.project["nodes"] = [n for n in self.project["nodes"] if n["id"] not in nodes]
        self.project["edges"] = [e for e in self.project["edges"] if e["id"] not in edges]
        update_import_links(self.project)
        for obj in self.project["nodes"] + self.project["edges"]:
            if obj["data"].get("starter_contactor_id") in nodes:
                obj["data"].pop("starter_contactor_id")
        for uid in nodes:
            self.project["settings"].get("branches", {}).pop(uid, None)
        for states in self.project.get("settings", {}).get("scenarios", {}).values():
            for uid in nodes:
                states.pop(uid, None)
        self.selection = self._primary_at_refresh = None
        self.selected_items = []
        self.update_all()
