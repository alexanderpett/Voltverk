"""Native editor for a project design basis and the scope of local assignments."""
import re
import tkinter as tk
from tkinter import ttk

from engine import ref
from localization import get_language, tr
from native_layout import wrap_at_width
from standard_basis import DEFAULT_PROFILE, PROFILE_KEYS, PROFILE_LABELS, installation_bases, project_basis


INHERIT = "inherit"
STANDARDS = ("NEK 400:2026", "NEK 400:2022", "IEC 60364", "IEC 61892", "IEC 60079-14")
SCOPES = ("Dette objektet og nedstrøms kurser", "Bare dette objektet")


def names(value):
    entries = value if isinstance(value, list) else [value]
    return list(dict.fromkeys(part.strip() for item in entries if isinstance(item, str)
                              for part in re.split(r"[;\n]", item) if part.strip()))


def patched(data, patch):
    return {**{key: val for key, val in data.items() if key not in patch},
            **{key: val for key, val in patch.items() if val is not None}}


class ProfileEditor(ttk.Frame):
    def __init__(self, parent, project, selection=None, *, default_profile=DEFAULT_PROFILE):
        super().__init__(parent, padding=(10, 7))
        self.project, self.selection = project, selection
        self.default_profile = default_profile
        self.rule_preview = None
        self.group = "nodes" if selection and selection[0] == "node" else "edges"
        self.obj = next((o for o in project[self.group] if selection and o["id"] == selection[1]), None)
        self.data = self.obj["data"] if self.obj else project["settings"].get("defaults", {})
        self.local_settings = self.data.get("local_only_settings") or []
        self.entries = names(self.data.get("standard"))
        saved = ref(self.data, "standard_profile")
        self.initial = saved or ("custom" if self.entries else INHERIT if selection else DEFAULT_PROFILE)
        self.labels = {code: tr(label) for code, label in PROFILE_LABELS.items()}
        if len(set(self.labels.values())) < len(self.labels):
            self.labels = dict(PROFILE_LABELS)
        if selection:
            self.labels = {INHERIT: tr("Arv fra prosjekt og matevei"), **self.labels}
        if self.initial not in self.labels:
            self.labels[self.initial] = tr("Ukjent profil ({profile})", profile=self.initial)
        self.initial_entries = list(self.entries)
        self.previous_standards = []
        self.custom_initialized = self.initial == "custom"
        self.initial_local = any(k in self.local_settings for k in PROFILE_KEYS)
        self.columnconfigure(0, weight=1)
        self.title = ttk.Label(self, text=tr("Prosjekteringsgrunnlag"), font=("TkDefaultFont", 12, "bold"))
        self.title.grid(row=0, column=0, sticky="w", pady=(0, 7))
        choose = ttk.Frame(self)
        choose.grid(row=1, column=0, sticky="ew")
        choose.columnconfigure(1, weight=1)
        ttk.Label(choose, text=tr("Normprofil")).grid(row=0, column=0, sticky="w", padx=(0, 9))
        self.choice = ttk.Combobox(choose, state="readonly", values=list(self.labels.values()), width=18)
        self.choice.grid(row=0, column=1, sticky="ew")
        self.choice.set(self.labels[self.initial])
        self.choice.bind("<<ComboboxSelected>>", self._choose)
        self.reset = ttk.Button(choose, text=tr("Gjenoppta arv") if selection else tr("Bruk grunnvalg"), command=self._reset)
        self.reset.grid(row=0, column=2, padx=(6, 0))
        if selection:
            ttk.Label(choose, text=tr("Virkeområde")).grid(row=1, column=0, sticky="w", pady=(5, 0), padx=(0, 9))
        self.scope = ttk.Combobox(choose, values=tuple(map(tr, SCOPES)), state="readonly", width=18)
        self.scope.current(int(self.initial_local))
        if selection:
            self.scope.grid(row=1, column=1, sticky="ew", pady=(5, 0))
            self.scope.bind("<<ComboboxSelected>>", self._choose)

        summary = ttk.Frame(self, padding=(8, 5))
        summary.grid(row=2, column=0, sticky="ew", pady=6)
        summary.columnconfigure(0, weight=1)
        self.applies = ttk.Label(summary, justify="left", width=1, font=("TkDefaultFont", 10, "bold"))
        self.applies.grid(row=0, column=0, sticky="ew")
        self.origin = ttk.Label(summary, justify="left", width=1, foreground="#48606a")
        self.origin.grid(row=1, column=0, sticky="ew", pady=(3, 0))
        for label in (self.applies, self.origin):
            wrap_at_width(label, summary, 1, 18)

        self.custom = ttk.LabelFrame(self, text=tr("Egne standarder og utgaver"), padding=6)
        self.custom.columnconfigure(0, weight=1)
        self.draft_standard = tk.StringVar(self)
        self.entry = ttk.Combobox(self.custom, values=STANDARDS, width=15, textvariable=self.draft_standard)
        self.entry.grid(row=0, column=0, sticky="ew")
        self.entry.bind("<Return>", lambda _e: self.add() or "break")
        self.add_button = ttk.Button(self.custom, text=tr("Legg til"), command=self.add)
        self.add_button.grid(row=0, column=1, padx=(6, 0))
        self.listbox = tk.Listbox(self.custom, height=4, exportselection=False, selectmode="extended")
        self.listbox.grid(row=1, column=0, sticky="ew", pady=(5, 0))
        self.remove = ttk.Button(self.custom, text=tr("Fjern valgte"), command=self._remove)
        self.remove.grid(row=1, column=1, sticky="n", pady=(5, 0), padx=(6, 0))
        self.listbox.bind("<Delete>", lambda _e: self._remove())
        self.note = ttk.Label(self.custom, foreground="#475e68", text=tr("Velg fra listen eller skriv standarddel og utgave."))
        self.note.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.rule = ttk.LabelFrame(self, text=tr("Kontroll av overbelastning"), padding=7)
        self.rule.grid(row=4, column=0, sticky="ew", pady=(4, 0))
        self.rule_text = ttk.Label(self.rule, width=1, justify="left", foreground="#2b4653")
        self.rule_text.pack(fill="x")
        wrap_at_width(self.rule_text, self.rule, 1, 20)
        self.draft_standard.trace_add("write", lambda *_: self.refresh_preview())
        self._choose()

    @property
    def selected(self):
        index = self.choice.current()
        return list(self.labels)[index] if index >= 0 else self.initial

    def _reset(self):
        self.choice.set(self.labels[INHERIT if self.selection else self.default_profile])
        self.scope.current(0)
        self._choose()

    def add(self):
        new = names(self.entry.get())
        if new:
            self.entries = list(dict.fromkeys([*self.entries, *new]))
            self.entry.set("")
            self._choose()

    def _remove(self):
        marked = set(self.listbox.curselection())
        self.entries = [value for i, value in enumerate(self.entries) if i not in marked]
        self._choose()

    def changes(self, *, check=True):
        mode = self.selected
        entries = list(self.entries)
        if mode == "custom":
            # A value typed just before OK is part of the draft too.
            entries = list(dict.fromkeys([*entries, *names(self.entry.get())]))
        local = self.selection is not None and mode != INHERIT and self.scope.current() == 1
        same_scope = local == self.initial_local or not self.selection
        if mode == self.initial and same_scope and (mode != "custom" or entries == self.initial_entries):
            return {}
        if check and mode == "custom" and not entries:
            raise ValueError(tr("Velg minst én standard eller velg en annen normprofil."))
        patch = {"standard_profile": None if mode == INHERIT else mode,
                 "standard": "; ".join(entries) if mode == "custom" else None}
        if self.selection:
            others = [k for k in self.local_settings if k not in PROFILE_KEYS]
            if local:
                others.extend(PROFILE_KEYS)
            patch["local_only_settings"] = others or None
        return {k: v for k, v in patch.items() if self.data.get(k) != v}

    def _effective(self):
        delta = self.changes(check=False)
        if self.rule_preview:
            delta.update(self.rule_preview())
        if self.selection:
            objects = self.project[self.group]
            if delta:
                item = {**self.obj, "data": patched(self.data, delta)}
                objects = [item if obj is self.obj else obj for obj in objects]
            return installation_bases({**self.project, self.group: objects}).get(self.selection, {})
        cfg = self.project.get("settings", {})
        return project_basis({**self.project, "settings": {**cfg, "defaults": patched(self.data, delta)}})

    def _source_name(self, source):
        if not source:
            return tr("Uavklart")
        return " / ".join(self._origin_name(origin) for origin in source.split(" / "))

    def _origin_name(self, origin):
        branch = origin.startswith("Gren ")
        obj_id = origin[5:] if branch else origin
        for group in ("nodes", "edges"):
            for obj in self.project[group]:
                if obj["id"] == obj_id:
                    name = obj["data"].get("tag") or obj.get("name") or obj_id
                    return tr("Gren {name}", name=name) if branch else name
        return tr("Prosjekt") if origin == "Prosjekt" else origin

    def _choose(self, _event=None):
        mode = self.selected
        if mode == "custom":
            if not self.custom_initialized:
                self.entries = list(self.previous_standards)
                self.custom_initialized = True
            self.custom.grid(row=3, column=0, sticky="ew", pady=(0, 3))
            self.listbox.delete(0, "end")
            for name in self.entries:
                self.listbox.insert("end", name)
        else:
            self.custom.grid_remove()
        self.scope.configure(state="disabled" if mode == INHERIT else "readonly")
        self.refresh_preview()

    def refresh_preview(self):
        mode = self.selected
        effective = self._effective()
        standards = names(effective.get("standard"))
        self.previous_standards = [] if effective.get("standard_conflict") else standards
        self.applies.configure(text=tr("Valgte standarder") + "  ·  " + ("  /  ".join(standards) or tr("Ingen angitt")))
        sources = effective.get("_sources", {})
        source = self._source_name(sources.get("standard_profile") or sources.get("standard"))
        if self.selection and mode == INHERIT:
            basis = tr("Arvet fra {origin}", origin=source) if standards else tr("Ingen arvet normprofil.")
        elif self.selection:
            basis = (tr("Gjelder bare dette objektet.") if self.scope.current()
                     else tr("Gjelder dette objektet og nedstrøms kurser."))
        else:
            basis = tr("Gjelder nye kurser og objekter som arver fra prosjektet.")
        self.origin.configure(text=effective.get("standard_conflict") or basis)
        factor, rule = effective.get("i2_factor"), effective.get("i2_rule_ref")
        decimal = "." if get_language() == "en" else ","
        wording = ("I₂ ≤ " + str(factor).replace(".", decimal) + " × Iz"
                   if factor is not None else tr("Grensefaktor uavklart"))
        if rule:
            wording += "  ·  " + str(rule)
        elif factor is not None:
            wording += "  ·  " + tr("Kravreferanse mangler")
        if effective.get("criterion_conflict"):
            wording = tr(effective["criterion_conflict"])
        if effective.get("criterion_scope"):
            wording += "\n" + tr(effective["criterion_scope"])
        origin = sources.get("i2_factor") or sources.get("i2_rule_ref")
        if origin:
            wording += "\n" + tr("Krav fra {origin}", origin=self._source_name(origin))
        self.rule_text.configure(text=wording)
