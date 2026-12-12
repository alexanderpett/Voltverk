"""Review the source and resolve equipment before committing a Febdok import."""
from collections import Counter, defaultdict
import tkinter as tk
from tkinter import messagebox, ttk

from native_layout import place_dialog


KINDS = {
    "cable": "Kabel", "breaker": "Vern", "protection": "Vern",
    "rcd": "Jordfeilbryter", "motor_protection": "Motorvern",
}
STATUSES = {
    "missing": "Mangler produkt", "source": "Produkt fra fil",
    "catalog": "Katalogtreff", "selected": "Valgt produkt", "manual": "Manuelt identifisert",
}
FILTERS = ("Mangler produkt", "Kontroller data", "Produkt fra fil", "Katalogtreff", "Mine valg", "Alt utstyr")


def scrolled_tree(master, columns, *, height=9):
    container = ttk.Frame(master)
    container.columnconfigure(0, weight=1)
    container.rowconfigure(0, weight=1)
    tree = ttk.Treeview(container, columns=[key for key, _, _ in columns], height=height,
                        show="headings", selectmode="browse")
    for key, title, width in columns:
        tree.heading(key, text=title)
        tree.column(key, width=width, minwidth=min(width, 95))
    tree.grid(row=0, column=0, sticky="nsew")
    ybar = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
    ybar.grid(row=0, column=1, sticky="ns")
    xbar = ttk.Scrollbar(container, orient="horizontal", command=tree.xview)
    xbar.grid(row=1, column=0, sticky="ew")
    tree.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
    return container, tree


class CatalogChoice(tk.Toplevel):
    """Choose a particular catalog record; filtering never makes a selection."""
    def __init__(self, parent, choices, item, group_size):
        super().__init__(parent)
        self.title("Velg produkt")
        self.transient(parent)
        place_dialog(self, parent, (800, 500), (520, 330))
        self.result = None
        self.choices = list(choices)
        self.query = tk.StringVar(self)
        self.group = tk.BooleanVar(self)
        frame = ttk.Frame(self, padding=12)
        frame.pack(expand=True, fill="both")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)
        ttk.Label(frame, text=item["source_label"] or KINDS.get(item["kind"], "Utstyr"),
                  font=("TkDefaultFont", 11, "bold")).grid(sticky="w")
        ttk.Label(frame, text=item["location"], wraplength=620).grid(sticky="w", pady=(0, 8))
        search = ttk.Frame(frame)
        search.grid(sticky="ew")
        ttk.Label(search, text="Søk etter produkt").pack(side="left", padx=(0, 8))
        entry = ttk.Entry(search, textvariable=self.query)
        entry.pack(side="left", expand=True, fill="x")
        holder, self.tree = scrolled_tree(frame, [("label", "Produkt", 460), ("id", "Katalog-ID", 210)])
        holder.grid(sticky="nsew", pady=6)
        self.count = ttk.Label(frame)
        self.count.grid(sticky="w")
        if group_size > 1:
            ttk.Checkbutton(frame, text=f"Bruk valget på alle {group_size} forekomster av samme kildeprodukt og revisjon",
                            variable=self.group).grid(sticky="w", pady=5)
        buttons = ttk.Frame(frame)
        buttons.grid(sticky="e", pady=(7, 0))
        ttk.Button(buttons, text="Avbryt", command=self.destroy).pack(side="left", padx=6)
        self.use = ttk.Button(buttons, text="Velg produkt", command=self.accept, state="disabled")
        self.use.pack(side="left")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.use.state(
            ["!disabled"] if self.tree.selection() else ["disabled"]))
        self.tree.bind("<Double-1>", lambda _e: self.accept())
        self.tree.bind("<Return>", lambda _e: self.accept())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.query.trace_add("write", self.filter)
        self.filter()
        entry.focus_set()

    def filter(self, *_):
        self.tree.delete(*self.tree.get_children())
        words = self.query.get().casefold().split()
        for index, (key, label) in enumerate(self.choices):
            if all(word in f"{label} {key}".casefold() for word in words):
                self.tree.insert("", "end", iid=str(index), values=(label, key))
        count = len(self.tree.get_children())
        self.count.configure(text=f"{count} produkter" if count else "Ingen produkter passer søket.")
        self.use.state(["disabled"])

    def accept(self):
        selected = self.tree.selection()
        if selected:
            self.result = self.choices[int(selected[0])][0], self.group.get()
            self.destroy()


def manual_identity(parent, prior):
    window = tk.Toplevel(parent)
    window.title("Oppgi produkt fra dokumentasjon")
    window.transient(parent)
    frame = ttk.Frame(window, padding=12)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(1, weight=1)
    values = {}
    result = None
    for row, (key, label) in enumerate((("manufacturer", "Fabrikat"), ("model", "Modell / typebetegnelse"),
                                        ("reference", "Kilde / dokumentreferanse"))):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 12))
        values[key] = tk.StringVar(window, value=prior.get(key, ""))
        entry = ttk.Entry(frame, textvariable=values[key])
        entry.grid(row=row, column=1, sticky="ew")
        if row == 0:
            entry.focus_set()
    ttk.Label(frame, text="Disse opplysningene identifiserer produktet i prosjektet. "
              "Elektriske egenskaper må dokumenteres separat.", wraplength=460).grid(
                  row=3, columnspan=2, sticky="w", pady=8)
    buttons = ttk.Frame(frame)
    buttons.grid(row=4, columnspan=2, sticky="e")
    ttk.Button(buttons, text="Avbryt", command=window.destroy).pack(side="left", padx=5)

    def save():
        nonlocal result
        result = {key: var.get().strip() for key, var in values.items()}
        window.destroy()

    ok = ttk.Button(buttons, text="Bruk opplysningene", command=save)
    ok.pack(side="left")

    def validate(*_):
        ok.state(["!disabled"] if all(var.get().strip() for var in values.values()) else ["disabled"])

    for var in values.values():
        var.trace_add("write", validate)
    validate()
    window.bind("<Escape>", lambda _e: window.destroy())
    place_dialog(window, parent, (530, 220), (420, 210))
    window.grab_set()
    parent.wait_window(window)
    parent.grab_set()
    return result


class ImportReview(tk.Toplevel):
    def __init__(self, parent, study, review, mode, existing=None):
        super().__init__(parent)
        self.result = None
        self.mode = mode
        self.study = study
        self.existing = existing
        self.review = review
        self.items = {item["guid"]: item for item in review.items}
        self.groups = defaultdict(list)
        self.searchable = {}
        self.resolutions = {}
        self.products = {}
        self.product_labels = {}
        for uid, item in self.items.items():
            self.searchable[uid] = " ".join((
                uid, item["location"], item["source_label"], KINDS.get(item["kind"], ""),
                *map(str, item["source_fields"].values()),
            )).casefold()
            if item["group"]:
                self.groups[(item["kind"], item["group"])].append(uid)
        self.boards = [n for n in (existing or {}).get("nodes", []) if n["kind"] == "board"]
        self.title("Importer Febdok-anlegg")
        self.transient(parent)
        place_dialog(self, parent, (1150, 720), (735, 490))
        self.bind("<Escape>", lambda _e: self.destroy())
        self.accept_missing = tk.BooleanVar(self)
        self.query = tk.StringVar(self)
        self.view = tk.StringVar(self, value=FILTERS[0] if any(i["status"] == "missing" for i in review.items) else FILTERS[-1])
        body = ttk.Frame(self, padding=12)
        body.pack(expand=True, fill="both")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(3, weight=1)
        header = ttk.Frame(body)
        header.grid(row=0, column=0, sticky="ew")
        counts = study["counts"]
        root = study["root"]["reference"] or study["root"]["description"] or "Starttavle"
        ttl = f"Legg til i «{existing['name']}»" if mode == "merge" else "Importer som nytt anlegg"
        ttk.Label(header, text=ttl, font=("TkDefaultFont", 13, "bold")).pack(anchor="w")
        boards = counts["by_element_type"].get("DistributionBoard", 0) + 1
        ttk.Label(header, text=f"Starttavle {root}  ·  {boards} tavler  ·  {counts['circuits']} kurser"
                  f"  ·  {len(self.items)} kabler og vern").pack(anchor="w", pady=(2, 5))
        if mode == "merge":
            destination = ttk.Frame(header)
            destination.pack(fill="x", pady=(1, 6))
            ttk.Label(destination, text="Tilkobling").pack(side="left", padx=(0, 8))
            self.attachment = ttk.Combobox(destination, state="readonly", width=45, values=[
                "Eget nett på tegnearket", *(f"{n['name']}  [{n['id']}]" for n in self.boards)])
            self.attachment.pack(side="left")
            self.attachment.current(0)
            self.link_info = ttk.Label(header, wraplength=680)
            self.link_info.pack(anchor="w")
            self.attachment.bind("<<ComboboxSelected>>", self.attachment_changed)
            self.attachment_changed()
        self.counts = ttk.Label(body)
        self.counts.grid(row=1, column=0, sticky="w", pady=(5, 2))

        toolbar = ttk.Frame(body)
        toolbar.grid(row=2, column=0, sticky="ew", pady=6)
        ttk.Label(toolbar, text="Vis").pack(side="left", padx=(0, 6))
        combo = ttk.Combobox(toolbar, state="readonly", textvariable=self.view, values=FILTERS, width=18)
        combo.pack(side="left")
        ttk.Label(toolbar, text="Søk etter kurs eller utstyr").pack(side="left", padx=(14, 6))
        self.search = ttk.Entry(toolbar, textvariable=self.query)
        self.search.pack(side="left", fill="x", expand=True)
        self.row_count = ttk.Label(toolbar, width=13, anchor="e")
        self.row_count.pack(side="left")
        panels = ttk.Panedwindow(body, orient="horizontal")
        panels.grid(row=3, column=0, sticky="nsew", pady=4)
        table, self.tree = scrolled_tree(panels, [("location", "Fordeling og kurs", 205),
                         ("kind", "Type", 85), ("product", "Utstyr i Febdok", 170), ("status", "Produktstatus", 125)])
        panels.add(table, weight=3)
        details = ttk.Labelframe(panels, text="Utstyrsdata", padding=8)
        details.columnconfigure(0, weight=1)
        details.rowconfigure(0, weight=1)
        panels.add(details, weight=2)
        self.detail = tk.Text(details, wrap="word", state="disabled", width=27, height=8,
                              relief="flat", font="TkDefaultFont", padx=5, pady=3)
        self.detail.grid(sticky="nsew")
        bar = ttk.Scrollbar(details, orient="vertical", command=self.detail.yview)
        bar.grid(row=0, column=1, sticky="ns")
        self.detail.configure(yscrollcommand=bar.set)
        self.catalog_button = ttk.Button(details, text="Velg produkt fra liste…", command=self.choose_product)
        self.manual_button = ttk.Button(details, text="Oppgi dokumentert produkt…", command=self.enter_manual)
        self.clear_button = ttk.Button(details, text="Tilbakestill produktvalg", command=self.reset)
        for row, button in enumerate((self.catalog_button, self.manual_button, self.clear_button), 1):
            button.grid(row=row, columnspan=2, sticky="ew", pady=(4, 0))
        self.allow = ttk.Checkbutton(body, variable=self.accept_missing, command=self.update_footer)
        self.allow.grid(row=4, sticky="w", pady=4)
        buttons = ttk.Frame(body)
        buttons.grid(row=5, column=0, sticky="e", pady=(4, 0))
        ttk.Button(buttons, text="Avbryt", command=self.destroy).pack(side="left", padx=7)
        self.commit = ttk.Button(buttons, text="Legg til i anlegget" if mode == "merge" else "Opprett nytt anlegg",
                                 command=self.finish)
        self.commit.pack(side="left")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.show_item())
        self.tree.bind("<Double-1>", lambda _e: self.choose_product())
        self.query.trace_add("write", self.refresh)
        self.view.trace_add("write", self.refresh)
        self.refresh()

    def attachment_changed(self, _event=None):
        self.link_info.configure(text="Starttavlen legges inn med egen forsyning."
            if self.attachment.current() == 0 else
            "Valgt tavle forsyner den importerte starttavlen via en intern forbindelse. "
            "Oppstrøms forsyning fra filen utelates.")

    def status(self, item):
        choice = self.resolutions.get(item["guid"])
        if choice:
            return "manual" if isinstance(choice, dict) else "selected"
        return item["status"]

    def refresh(self, *_):
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        words = self.query.get().casefold().split()
        filtered = []
        view = self.view.get()
        expected_status = {FILTERS[0]: "missing", FILTERS[2]: "source", FILTERS[3]: "catalog"}.get(view)
        for uid, item in self.items.items():
            status = self.status(item)
            if expected_status and expected_status != status:
                continue
            if view == FILTERS[1] and not item["notes"]:
                continue
            if view == FILTERS[4] and uid not in self.resolutions:
                continue
            label = item["source_label"] or KINDS.get(item["kind"], "Utstyr")
            if all(word in self.searchable[uid] for word in words):
                self.tree.insert("", "end", iid=uid, values=(item["location"], KINDS.get(item["kind"], "Utstyr"), label, STATUSES[status]))
                filtered.append(uid)
        if filtered:
            current = selected[0] if selected and self.tree.exists(selected[0]) else filtered[0]
            self.tree.selection_set(current)
            self.tree.see(current)
        self.row_count.configure(text=f"{len(filtered)} vist")
        self.show_item()
        self.update_footer()

    def selected(self):
        selected = self.tree.selection()
        return self.items.get(selected[0]) if selected else None

    def choices(self, kind):
        if kind not in self.products:
            self.products[kind] = list(self.review.choices(kind))
            self.product_labels[kind] = dict(self.products[kind])
        return self.products[kind]

    def show_item(self):
        item = self.selected()
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        if item:
            self.choices(item["kind"])
            identity = self.resolutions.get(item["guid"], item["catalog_id"])
            lines = [item["location"], item["source_label"] or KINDS.get(item["kind"], "Utstyr"), "", item["reason"]]
            if isinstance(identity, dict):
                lines.extend(("", f"Oppgitt produkt: {identity['manufacturer']} {identity['model']}",
                              f"Kilde: {identity['reference']}"))
            elif identity:
                lines.extend(("", "Produktvalg: " + self.product_labels[item["kind"]].get(identity, identity)))
            lines.extend(("", *(f"{k}: {v}" for k, v in item["source_fields"].items())))
            if item["notes"]:
                lines.extend(("", "Kontroller data", *item["notes"]))
            self.detail.insert("1.0", "\n".join(lines))
        else:
            self.detail.insert("1.0", "Ingen utstyrsrader i dette utvalget.")
        self.detail.configure(state="disabled")
        self.catalog_button.state(["!disabled"] if item and self.choices(item["kind"]) else ["disabled"])
        self.manual_button.state(["!disabled"] if item else ["disabled"])
        self.clear_button.state(["!disabled"] if item and item["guid"] in self.resolutions else ["disabled"])

    def choose_product(self):
        item = self.selected()
        if not item or not self.choices(item["kind"]):
            return
        group = self.groups.get((item["kind"], item["group"]), [])
        picker = CatalogChoice(self, self.choices(item["kind"]), item, len(group))
        picker.grab_set()
        self.wait_window(picker)
        self.grab_set()
        if picker.result:
            product, apply_group = picker.result
            for uid in (group if apply_group and group else [item["guid"]]):
                self.resolutions[uid] = product
            self.refresh()

    def enter_manual(self):
        item = self.selected()
        if item:
            prior = self.resolutions.get(item["guid"])
            answer = manual_identity(self, prior if isinstance(prior, dict) else {})
            if answer:
                self.resolutions[item["guid"]] = answer
                self.refresh()

    def reset(self):
        item = self.selected()
        if item:
            self.resolutions.pop(item["guid"], None)
            self.accept_missing.set(False)
            self.refresh()

    def update_footer(self):
        count = Counter(self.status(item) for item in self.items.values())
        gaps = count["missing"]
        self.counts.configure(text="   ·   ".join(
            f"{label}  {count[key]}" for key, label in STATUSES.items() if count[key]))
        if gaps:
            self.allow.configure(text=f"Ta med utstyr som fortsatt mangler produkt ({gaps}).")
            self.allow.grid()
        else:
            self.allow.grid_remove()
        self.commit.state(["disabled"] if gaps and not self.accept_missing.get() else ["!disabled"])

    def finish(self):
        if self.commit.instate(["disabled"]):
            return
        destination = None
        if self.mode == "merge" and self.attachment.current() > 0:
            destination = self.boards[self.attachment.current() - 1]["id"]
            from febdok_network import check_attachment
            try:
                check_attachment(self.existing, self.study, destination)
            except ValueError as exc:
                messagebox.showerror("Tilkobling til tavle", str(exc), parent=self)
                return
        self.result = {"resolutions": self.resolutions.copy(), "attach_to": destination}
        self.destroy()


def choose_febdok_import(parent, study, *, mode, existing_project=None, review=None):
    """Return staged choices for the caller to commit, or None for cancellation."""
    if mode not in ("new", "merge") or mode == "merge" and existing_project is None:
        raise ValueError("Velg et eksisterende anlegg før du importerer til det.")
    if mode == "merge":
        from febdok_network import already_imported
        if already_imported(existing_project, study):
            messagebox.showinfo("Importer Febdok-anlegg", "Dette Febdok-anlegget er allerede importert i prosjektet.",
                                parent=parent)
            return None
    if review is None:
        from febdok_equipment import inspect_equipment
        review = inspect_equipment(study, existing_project if mode == "merge" else None)
    window = ImportReview(parent, study, review, mode, existing_project)
    window.grab_set()
    parent.wait_window(window)
    return window.result
