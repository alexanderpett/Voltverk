"""Reporting guardrails for one evaluated operating case. Never grant installation approval."""

from collections import Counter, defaultdict
from dataclasses import dataclass

from engine import number, ref
from engineering import LOADS, _active, _basis
from equipment_types import gear_type


@dataclass
class ReportBasis:
    rows: list
    names: dict
    pairs: list
    extract: bool

    def __post_init__(self):
        self.counts = Counter(r["status"] for r in self.rows)
        self.findings = [r for r in self.rows if r["status"] in ("pending", "fail", "skipped")
                         and not (r["status"] == "skipped" and r["key"] == "connection")]
        self.omitted = sum(r["status"] == "skipped" for r in self.findings)
        missing, failed = self.counts["pending"], self.counts["fail"]
        if missing:
            self.label = "UTKAST · Mangler grunnlag" + (" og har avvik" if failed else "")
            self.notice = "Ufullstendig vurdering. Avklar punktene før resultatene brukes til dimensjonering."
            self.color = "#a2301b"
        elif failed:
            self.label = "AVVIK · Krav ikke oppfylt"
            self.notice = "Kontroller avvikene før resultatene brukes."
            self.color = "#a2301b"
        elif self.extract or not self.counts["pass"]:
            self.label = "DATAUTDRAG · Ingen verifikasjon"
            self.notice = "Utdraget dokumenterer ikke at kravene til anlegget er oppfylt."
            self.color = "#24536a"
        elif self.omitted:
            self.label = "BEGRENSET · Kontroller utelatt"
            self.notice = "Utelatte kontroller og frakoblede deler inngår ikke i vurderingen."
            self.color = "#80500a"
        else:
            self.label = "Valgte kontroller"
            self.notice = "Resultatene gjelder kun de viste kontrollene i valgt driftsscenario."
            self.color = "#24536a"

    @property
    def summary(self):
        return "   ·   ".join(s for s in (
            f"{self.counts['pending']} uavklarte punkter" if self.counts["pending"] > 1 else
            "1 uavklart punkt" if self.counts["pending"] else "",
            f"{self.counts['fail']} avvik" if self.counts["fail"] else "",
            f"{self.omitted} utelatt" if self.omitted else "",
        ) if s)

    def location(self, row):
        return self.names.get((row["scope"], row["id"]), row["id"] or "Rapportutvalg")

    def exports(self):
        """Keep a status even for an empty result set. Suppress disabled readings."""
        if not self.rows:
            yield dict(scope="report", id="", key="coverage", title="Rapportutvalg", status="skipped",
                       detail=self.notice)
        for row in self.rows:
            if row["status"] == "skipped":
                row = dict(row, actual=None, limit=None, unit="")
            yield row


def _base_fields(obj, effective):
    """Only require inputs applicable to the selected system. Zero existing load is valid."""
    from protection_characteristics import setting_options
    kind, data = obj.get("kind"), obj["data"]
    system = effective.get("system")
    if system not in ("AC1", "AC3", "DC"):
        yield "spenningssystem"
    if not number(effective, "voltage"):
        yield "nominell spenning Un"
    if system in ("AC1", "AC3") and not number(effective, "frequency"):
        yield "frekvens"
    if kind in ("source", "board") and ref(effective, "earthing") in ("", "unknown"):
        yield "fordelingssystem"
    if kind == "board":
        if not number(data, "capacity"):
            yield "tavlens merkestrøm"
        if number(data, "existing_a", zero=True) is None:
            yield "eksisterende belastning (angi 0 A ved ingen)"
    if kind in LOADS:
        if number(data, "kw", zero=True) is None:
            yield "aktiv effekt"
        if system in ("AC1", "AC3") and not 0 < (number(data, "pf") or 0) <= 1:
            yield "effektfaktor cos φ"
    if kind in ("breaker", "motor_protection", "rcd"):
        if not number(data, "rating"):
            yield "merkestrøm In"
        if gear_type(kind, data) in ("rcd", "rcbo"):
            if not number(data, "residual_ma"):
                yield "merkeutløsestrøm IΔn"
            if not ref(data, "rcd_type"):
                yield "type jordfeilvern"
        settings = set(setting_options(data, system))
        if data.get("adjustable_ir"):
            settings.add("ir_a")
        for key, label in (("ir_a", "Ir"), ("tr_s", "tr"), ("isd_a", "Isd"), ("short_delay_s", "tsd"),
                           ("short_i2t", "I²t"), ("ii_a", "Ii"), ("magnetic_setting_a", "Im")):
            if key in settings and data.get(key) in (None, ""):
                yield "verninnstilling " + label
    if "source" in obj:
        for key, label in (("length", "kabellengde"), ("area", "ledertverrsnitt"), ("iz", "korrigert Iz")):
            if not number(data, key):
                yield label


def _source_issues(data, effective):
    """A saved Ik reading alone may not define an equivalent supply impedance."""
    from upstream import equivalent, existing
    if effective.get("system") == "DC":
        from dc_supply import source_voltage
        setting = source_voltage(data, number(effective, "voltage"))
        minimum = number(data, "dc_umin")
        if not (minimum and number(data, "dc_rmax") and ref(data, "dc_ref")):
            yield "Oppgi positiv Umin, positiv Rmax og dokumentreferanse for minste DC-feilstrøm."
        if minimum and (not setting or minimum > setting):
            yield "Umin må ikke overstige innstilt spenning Uinn."
        return
    studies = dict(data.get("source_studies") or {})
    # Older projects can store the equivalent directly, without the study form.
    for kind, reference in (("3P", "ac_fault_ref"), (data.get("loop_kind"), "loop_source_ref")):
        if kind and kind not in studies and ref(data, reference):
            studies[kind] = existing(dict(data, voltage=effective.get("voltage")), kind)
    if not studies and not ref(data, "mesh_source_ref"):
        yield "Oppgi feilstrømmer eller kildeimpedans med driftsbilde og dokumentreferanse."
    for kind, study in studies.items():
        if not isinstance(study, dict):
            yield f"{kind} · Ugyldig kildegrunnlag."
            continue
        if not ref(study, "reference"):
            yield f"{kind} · Oppgi driftsbilde og dokumentreferanse."
        voltage = number(study, "voltage")
        if kind == "3P" and (effective.get("system") != "AC3" or voltage != number(effective, "voltage")):
            yield "3P · Kontroller at den oppgitte trefasestudien gjelder valgt system og spenning."
        for case, label in (("max", "maks"), ("min", "min")):
            row = study.get(case) or {}
            if not isinstance(row, dict):
                yield f"{kind} {label} · Ugyldig kildegrunnlag."
                continue
            try:
                impedance = equivalent(kind, voltage, row)
            except ValueError as exc:
                yield f"{kind} {label} · {exc}"
                continue
            if not impedance or not voltage or not number(row, "c"):
                fields = "Ik og cos φ" if row.get("mode") == "ik" else "R og X"
                yield f"{kind} {label} · Kontroller spenning, spenningsfaktor og {fields} for kildeimpedansen."


def _pairs(project, nodes, rows, probe_a):
    from coordination_export import pair_readout
    from equipment_library import supplied_profiles
    from protection_study import PROTECTION
    profiles = supplied_profiles()
    for uid, node in nodes.items():
        if node["kind"] not in PROTECTION:
            continue
        pair = pair_readout(project, uid, probe_a, rows=rows, profiles=profiles)
        if "margin" in pair and pair["chain_ids"][1] in nodes:
            yield pair


def assess(project, rows, items=None, sections=("checks",), *, resolved=None, probe_a=None):
    """Evaluate report coverage, retaining calculation rows and their original status."""
    objects = {(scope, obj["id"]): obj for scope, group in (("node", "nodes"), ("edge", "edges"))
               for obj in project[group] if items is None or (scope, obj["id"]) in items}
    names = {key: " · ".join(dict.fromkeys(str(v) for v in (obj["data"].get("tag"), obj.get("name"), key[1]) if v))
             for key, obj in objects.items()}
    full = "checks" in sections
    if not (set(sections) - {"inputs", "drawing"}):
        return ReportBasis([], names, [], True)
    if resolved is None:
        resolved = _basis(project, *_active(project)[:2])
    visible, extra = [], []
    by_item = defaultdict(list)
    keys = {"scenario", "topology"}
    if "schedule" in sections:
        keys.update(("ampacity", "drop"))
    if "endpoints" in sections:
        keys.add("endpoint_protection")
    if "sources" in sections:
        keys.update(("source_data", "dc_supply"))
    for row in rows:
        key = row["scope"], row["id"]
        if key in objects:
            by_item[key].append(row)
            if full or row["key"] in keys:
                visible.append(row)

    def add(key, title, detail, status="pending"):
        extra.append(dict(scope=key[0], id=key[1], key="report_basis", title=title, status=status, detail=detail))

    fed = {edge["target"] for edge in project["edges"]}
    for key, obj in objects.items():
        data, kind = obj["data"], obj.get("kind")
        power = key[0] == "edge" and data.get("kind", "cable") == "cable" and (
            data.get("cable_basis") or {}).get("usage") not in ("data", "instrument")
        source = kind == "source" or kind == "board" and (obj["id"] not in fed or data.get("source_studies"))
        current = by_item[key]
        if any(r["key"] in ("scenario", "topology") for r in current):
            continue
        cfg = resolved.get(key, {})
        if full or (power and "schedule" in sections) or (source and "sources" in sections):
            if power or kind in LOADS | {"breaker", "motor_protection", "rcd", "board", "source"}:
                missing = list(_base_fields(obj, cfg))
                if missing:
                    add(key, "Beregningsgrunnlag", "Oppgi eller kontroller " + ", ".join(missing) + ".")
            if full:
                for field in ("standard_conflict", "criterion_conflict"):
                    if cfg.get(field):
                        add(key, "Motstridende kravgrunnlag", str(cfg[field]))
        if source and (full or "sources" in sections):
            for row in current:
                if row["key"] == "dc_supply" and row["status"] == "fail" and row.get("missing_inputs"):
                    add(key, row["title"], "Mangler " + ", ".join(row["missing_inputs"]) + ".")
            for reason in _source_issues(data, cfg):
                add(key, "Foranliggende nett", reason)
        if power:
            present = {r["key"] for r in current}
            for section, field, label in (("schedule", "ampacity", "Strømføringsevne"),
                                          ("schedule", "drop", "Spenningsfall"),
                                          ("endpoints", "endpoint_protection", "Kortslutning ved kursenden")):
                if (full or section in sections) and field not in present:
                    add(key, label, "Ingen beregning for denne kabelen. Kontroller matevei og kabeldata.")
    pairs = []
    if "coordination" in sections:
        nodes = {k[1]: obj for k, obj in objects.items() if k[0] == "node"}
        pairs = list(_pairs(project, nodes, rows, probe_a))
        if not pairs:
            add(("report", ""), "Vernkoordinering", "Velg to påfølgende vern på samme aktive matevei.")
        for pair in pairs:
            down, up = pair["devices"]
            key = "node", down["id"]
            prefix = up["name"] + " → " + down["name"] + " · "
            if pair["margin"]["status"] != "gap":
                add(key, prefix + "Tidsmargin", pair["margin"]["reason"])
            if pair["table"]["status"] != "within":
                add(key, prefix + "Selektivitetsgrense", pair["table"]["reason"])
    return ReportBasis(visible + extra, names, pairs, not full)
