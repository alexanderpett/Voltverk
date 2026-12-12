"""Shared product controls. The hosting editor owns the uncommitted equipment data."""
from tkinter import ttk

from native_layout import field_label_width, wrap_at_width
from vern_settings import product_fields, product_notes


def channel_readouts(data, *, editable=True):
    """Avoid repeating the nominal current when a selector is shown."""
    from vern_electronic import channel_details

    adjustable = bool(product_fields(data)) and len(data["dc_settings_a"]) > 1
    return channel_details(data, include_rating=not editable or not adjustable)


class ProductSettings(ttk.Frame):
    """Render only choices provided by this product, retaining raw values in the model.

    on_change(key, raw_value) can replace the entire parent view, return the
    updated data for an in-place refresh, or reject an edit with False/ValueError.
    """
    def __init__(self, parent, data, on_change, *, compact=False, read_only=False, on_help=None):
        super().__init__(parent)
        self.on_change = on_change
        self.on_help = on_help
        self.read_only = read_only
        self.compact = compact
        self.widgets = {}
        self.columnconfigure(0, weight=1)
        self.inputs = ttk.Frame(self)
        self.inputs.grid(row=0, column=0, sticky="ew")
        self.inputs.columnconfigure(0 if compact else 1, weight=1)
        self.details = ttk.Label(self, foreground="#365766", justify="left", wraplength=200)
        self.details.grid(row=1, column=0, sticky="ew", pady=(5, 2))
        wrap_at_width(self.details, self, allowance=4)
        self.refresh(data)

    def _controls(self, data):
        return product_fields(data), product_notes(data)

    def refresh(self, data):
        fields, notes = self._controls(data)
        self.fields = {field.key: field for field in fields}
        if tuple(self.fields) != tuple(self.widgets):
            for child in self.inputs.winfo_children():
                child.destroy()
            self.widgets.clear()
            for i, (key, field) in enumerate(self.fields.items()):
                caption = ttk.Label(self.inputs, text=field.label, justify="left",
                                    wraplength=field_label_width(self.inputs, field.label))
                combo = ttk.Combobox(self.inputs, width=1, state="disabled" if self.read_only else "readonly")
                if self.compact:
                    caption.grid(row=i*2, column=0, sticky="w", pady=(4, 1))
                    combo.grid(row=i*2+1, column=0, sticky="ew", pady=(0, 3))
                else:
                    caption.grid(row=i, column=0, sticky="w", padx=(0, 8), pady=3)
                    combo.grid(row=i, column=1, sticky="ew", pady=3)
                combo.bind("<<ComboboxSelected>>", lambda _, k=key: self._select(k))
                for event in ("<FocusIn>", "<F1>"):
                    combo.bind(event, lambda _, k=key: self._help(k))
                self.widgets[key] = combo
        for key, field in self.fields.items():
            self.widgets[key].configure(values=field.labels)
            self.widgets[key].set(field.text)
        self.notes = "\n".join(notes)
        battery = "dc_battery_buffer" in self.fields and data.get("dc_battery_buffer") == "yes"
        self.note_color = "#9d331d" if battery else "#365766"
        self.details.configure(text=self.notes, foreground=self.note_color)

    def _help(self, key):
        text = self.fields[key].help
        if self.on_help:
            self.on_help(text)
        elif text:
            self.details.configure(text="\n".join(filter(None, (text, self.notes))), foreground=self.note_color)
        return "break"

    def _select(self, key):
        combo = self.widgets[key]
        field = self.fields[key]
        i = combo.current()
        if combo.instate(["disabled"]) or not 0 <= i < len(field.values) or field.values[i] == field.current:
            combo.set(field.text)
            return
        try:
            updated = self.on_change(key, field.values[i])
        except ValueError as exc:
            combo.set(field.text)
            self.details.configure(text=str(exc), foreground="#9d331d")
            return
        if self.winfo_exists():
            if updated is False:
                combo.set(field.text)
            elif isinstance(updated, dict):
                self.refresh(updated)


class TripSettings(ProductSettings):
    """Discrete AC dials, with the same units and labels as the coordination plot."""

    def _controls(self, data):
        from coordination_ui import SETTING_LABELS, setting_label
        from protection_characteristics import setting_options
        from vern_settings import Field

        fields = []
        notes = []
        for key, choices in setting_options(data).items():
            values = (None, *choices)
            labels = tuple(setting_label(key, value) for value in values)
            if not choices:
                notes.append("Velg Ir før du angir Isd.")
            current = data.get(key)
            if current not in values:
                notes.append(f"{SETTING_LABELS[key]} er utenfor de dokumenterte trinnene.")
            fields.append(Field(key, SETTING_LABELS[key], values, labels, current,
                                "Velg avlest innstilling. «Ikke angitt» fjerner verdien fra prosjektet."))
        return fields, notes

    def refresh(self, data):
        from component_forms import _mark_missing

        super().refresh(data)
        for key, field in self.fields.items():
            widget = self.widgets[key]
            widget.configure(state="disabled" if self.read_only or len(field.values) == 1 else "readonly")
            _mark_missing(widget, field.current is None or field.current not in field.values)
        if not self.notes and self.on_help:
            self.details.grid_remove()
        else:
            self.details.grid()
