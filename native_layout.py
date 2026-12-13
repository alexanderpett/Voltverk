"""Width- and font-aware layout for the local Tk editor."""
import sys
from tkinter import Canvas, Toplevel, font, ttk


def _working_area(parent):
    """Use the parent window's monitor, including monitors left of the primary display."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class MonitorInfo(ctypes.Structure):
            _fields_ = [
                ("size", wintypes.DWORD),
                ("monitor", wintypes.RECT),
                ("work", wintypes.RECT),
                ("flags", wintypes.DWORD),
            ]

        user = ctypes.windll.user32
        monitor_from_window = user.MonitorFromWindow
        monitor_from_window.argtypes = [wintypes.HWND, wintypes.DWORD]
        monitor_from_window.restype = wintypes.HANDLE
        get_info = user.GetMonitorInfoW
        get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
        info = MonitorInfo()
        info.size = ctypes.sizeof(info)
        monitor = monitor_from_window(parent.winfo_id(), 2)
        if monitor and get_info(monitor, ctypes.byref(info)):
            box = info.work
            return (box.left, box.top, box.right, box.bottom)
    x, y = parent.winfo_vrootx(), parent.winfo_vrooty()
    return (x, y, x + parent.winfo_vrootwidth(), y + parent.winfo_vrootheight())


def place_dialog(window, parent, preferred, minimum=(460, 350)):
    """Keep both the Windows title bar and the client area inside the parent's monitor."""
    parent = parent.winfo_toplevel()
    left, top, right, bottom = _working_area(parent)
    # geometry() specifies a client size and an outer-window position. The
    # enclosing nonclient frame is DPI-dependent and includes the title bar.
    frame_w, frame_h = 20, 48
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        if ctypes.windll.user32.AdjustWindowRectEx(ctypes.byref(rect), 0x00CF0000, False, 0):
            frame_w = max(frame_w, rect.right - rect.left)
            frame_h = max(frame_h, rect.bottom - rect.top + 8)
    w = max(1, min(preferred[0], right - left - frame_w - 16))
    h = max(1, min(preferred[1], bottom - top - frame_h - 16))
    x = max(left + 8, min(parent.winfo_rootx() + (parent.winfo_width() - w - frame_w) // 2,
                          right - w - frame_w - 8))
    y = max(top + 8, min(parent.winfo_rooty() + (parent.winfo_height() - h - frame_h) // 2,
                         bottom - h - frame_h - 8))
    window.minsize(min(w, minimum[0]), min(h, minimum[1]))
    window.geometry(f"{w}x{h}+{x}+{y}")


def ui_font(widget, style="TLabel"):
    selected = ttk.Style(widget).lookup(style, "font") or "TkDefaultFont"
    return font.Font(root=widget, font=selected)


def field_label_width(widget, text, minimum=165):
    metrics = ui_font(widget)
    return max([minimum] + [metrics.measure(word) + 3 for word in str(text).split()])


def wrap_at_width(label, viewport, fraction=1, allowance=0):
    """Wrap against an externally allocated width, avoiding self-resize feedback."""
    last = None

    def fit(event):
        nonlocal last
        width = max(40, int(event.width * fraction) - allowance)
        if last != width:
            last = width
            label.configure(wraplength=width)

    viewport.bind("<Configure>", fit, add="+")


def filter_grid(frame, controls, columns, min_width):
    """Arrange label/input pairs in fewer columns when text needs more room."""
    previous = 0

    def fit(width):
        nonlocal previous
        count = min(columns, max(1, (width - 8) // min_width))
        if previous == count:
            return
        previous = count
        for idx in range(columns):
            frame.columnconfigure(idx, weight=int(idx < count), uniform="filter" if idx < count else "")
        for index, (label, entry) in enumerate(controls):
            row, col = divmod(index, count)
            label.grid(row=row * 2, column=col, sticky="w", padx=3)
            entry.grid(row=row * 2 + 1, column=col, sticky="ew", padx=3, pady=(0, 3))

    fit(max(200, frame.winfo_toplevel().winfo_screenwidth() - 70))
    frame.bind("<Configure>", lambda event: fit(event.width), add="+")


class ScrollableForm(ttk.Frame):
    """A form viewport with keyboard focus tracking and scrollbars on overflow."""

    def __init__(self, parent, *, horizontal=True):
        super().__init__(parent)
        self.horizontal = horizontal
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas = Canvas(self, borderwidth=0, highlightthickness=0, takefocus=False,
                             background=ttk.Style(self).lookup("TFrame", "background") or "white")
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.yscroll = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.xscroll = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.yscroll.set, xscrollcommand=self.xscroll.set)
        self.content = ttk.Frame(self.canvas)
        self.window = self.canvas.create_window(0, 0, window=self.content, anchor="nw")
        self.canvas.bind("<Configure>", self._fit)
        self.content.bind("<Configure>", self._fit)
        self.shape = None

    def _fit(self, _event):
        c = self.canvas
        width, height = c.winfo_width(), c.winfo_height()
        if min(width, height) < 2:
            return
        required = self.content.winfo_reqwidth(), self.content.winfo_reqheight()
        shape = width, height, *required
        if self.shape == shape:
            return
        self.shape = shape
        # Whether bars fit is determined by the OUTER frame to avoid bar add/remove oscillation.
        avail_w, avail_h = self.winfo_width(), self.winfo_height()
        need_y = required[1] > avail_h
        need_x = self.horizontal and required[0] > avail_w - (self.yscroll.winfo_reqwidth() if need_y else 0)
        if need_x and required[1] > avail_h - self.xscroll.winfo_reqheight():
            need_y = True
        if need_x:
            self.xscroll.grid(row=1, column=0, sticky="ew")
        else:
            self.xscroll.grid_remove()
        if need_y:
            self.yscroll.grid(row=0, column=1, sticky="ns")
        else:
            self.yscroll.grid_remove()
        span = max(width, required[0]) if self.horizontal else width
        # Let Tk track the form's requested height. A fixed window height
        # suppresses <Configure> when sections expand or collapse.
        c.itemconfigure(self.window, width=span)
        c.configure(scrollregion=(0, 0, span, max(height, required[1])))

    def bind_fields(self):
        def ensure_visible(event):
            widget = event.widget
            if not widget.winfo_ismapped():
                return
            for axis in ("x", "y"):
                c = self.canvas
                origin = c.canvasx(0) if axis == "x" else c.canvasy(0)
                if axis == "x":
                    pos = widget.winfo_rootx() - self.content.winfo_rootx()
                    extent, visible, full = widget.winfo_width(), c.winfo_width(), self.content.winfo_width()
                    move = c.xview_moveto
                else:
                    pos = widget.winfo_rooty() - self.content.winfo_rooty()
                    extent, visible, full = widget.winfo_height(), c.winfo_height(), self.content.winfo_height()
                    move = c.yview_moveto
                if pos < origin:
                    move(max(0, pos - 3) / max(1, full))
                elif pos + extent > origin + visible:
                    move((pos + extent + 3 - visible) / max(1, full))

        def wheel(event):
            if self.canvas.yview() == (0., 1.):
                return
            upwards = event.num == 4 or (event.num != 5 and event.delta > 0)
            self.canvas.yview_scroll(-3 if upwards else 3, "units")
            return "break"

        def bind(widget):
            if not getattr(widget, "_form_scroll_bound", False):
                widget._form_scroll_bound = True
                widget.bind("<FocusIn>", ensure_visible, add="+")
                if widget.winfo_class() not in ("Text", "Treeview"):
                    for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                        widget.bind(sequence, wheel, add="+")
            for child in widget.winfo_children():
                bind(child)
        bind(self.content)


def show_tree_labels(tree, enabled):
    """Show the full name of a tree row on hover, including deeply nested rows."""
    row, timer, tip = "", None, None

    def hide(_event=None):
        nonlocal row, timer, tip
        if timer:
            tree.after_cancel(timer)
        if tip:
            tip.destroy()
        row, timer, tip = "", None, None

    def motion(event):
        nonlocal row, timer
        item = tree.identify_row(event.y)
        if item == row:
            return
        hide()
        if not item or not enabled():
            return
        row = item
        def display():
            nonlocal timer, tip
            timer = None
            if not tree.exists(item) or not enabled():
                return
            tip = Toplevel(tree)
            tip.wm_overrideredirect(True)
            text = tree.item(item, "text")
            ttk.Label(tip, text=text, wraplength=370, padding=5, relief="solid").pack()
            tip.update_idletasks()
            left, top, right, bottom = _working_area(tree.winfo_toplevel())
            px = min(right - tip.winfo_reqwidth() - 3, event.x_root + 14)
            py = min(bottom - tip.winfo_reqheight() - 4, event.y_root + 19)
            tip.geometry(f"+{max(left, px)}+{max(top, py)}")
        timer = tree.after(575, display)

    tree.bind("<Motion>", motion, add="+")
    for seq in ("<Leave>", "<ButtonPress>", "<KeyPress>", "<Destroy>"):
        tree.bind(seq, hide, add="+")
