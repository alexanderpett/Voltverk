"""Fundamental-frequency phase and neutral currents on a radial AC3 feeder.

Loads draw constant current at nominal voltage. Voltage drops are projected
along the voltage phasor of the receiving conductor pair. The model does
not infer harmonic currents, earth return, or a neutral on an IT circuit.
"""

from collections import defaultdict, deque
from dataclasses import dataclass, field
from math import hypot, isfinite, sqrt

from cable_catalog import rating_issue
from engine import Checks, cable_loss_kw, fmt, number, protection_current, ref

PHASES = ("L1-N", "L2-N", "L3-N")
LINE_PAIRS = ("L1-L2", "L2-L3", "L3-L1")
ANGLES = (1 + 0j, complex(-0.5, -sqrt(3) / 2), complex(-0.5, sqrt(3) / 2))
PAIR_PHASES = dict(zip(LINE_PAIRS, ((0, 1), (1, 2), (2, 0))))
PAIR_ANGLES = {pair: (ANGLES[a] - ANGLES[b]) / sqrt(3) for pair, (a, b) in PAIR_PHASES.items()}
ALL = "ABC"


def nominal_phase_voltage(d):
    if d.get("system") != "AC3" or d.get("network_neutral") == "none":
        return None
    if d.get("network_neutral") not in ("N", "PEN") and d.get(
        "neutral_available"
    ) not in (True, "yes"):
        return None
    if d.get("network_secondary") == "D":
        return None
    explicit = number(d, "ln_voltage")
    if explicit:
        return explicit
    ll = number(d, "voltage")
    if ll and d.get("network_secondary") in ("Y", "Z"):
        return ll / sqrt(3)
    return None


@dataclass
class NetworkDemand:
    amps: list = field(default_factory=lambda: [0j, 0j, 0j])
    power_kva: complex = 0j
    unknown: set = field(default_factory=set)
    baseline_unknown: set = field(default_factory=set)

    def merge(self, other):
        for p in range(3):
            self.amps[p] += other.amps[p]
        self.power_kva += other.power_kva
        self.unknown |= other.unknown
        self.baseline_unknown |= other.baseline_unknown

    def own_load(self, data, allocation, volts, ll):
        kw = number(data, "kw", zero=True)
        if kw == 0:
            return
        pf = number(data, "pf")
        if kw is None:
            self.unknown.add("aktiv inngangseffekt")
        if not pf or pf > 1:
            self.unknown.add("induktiv effektfaktor")
        if kw is None or not pf or pf > 1:
            return
        power_kva = kw * complex(1, sqrt((1 - pf) * (1 + pf)) / pf)
        self.power_kva += power_kva
        phase_current = power_kva.conjugate() * 1000
        if allocation in LINE_PAIRS and ll:
            a, b = PAIR_PHASES[allocation]
            current = PAIR_ANGLES[allocation] * phase_current / ll
            self.amps[a] += current
            self.amps[b] -= current
        elif allocation == ALL and ll:
            current = phase_current / (sqrt(3) * ll)
            for p, angle in enumerate(ANGLES):
                self.amps[p] += angle * current
        elif allocation in PHASES and volts:
            p = PHASES.index(allocation)
            self.amps[p] += ANGLES[p] * phase_current / volts

    def baseline(self, node):
        d = node["data"]
        if node["kind"] != "board" and d.get("existing_a") in (None, ""):
            return
        existing = number(d, "existing_a", zero=True)
        if existing == 0:
            return
        # A reported total (or measured existing current without PF per phase)
        # cannot be silently divided among three conductors.
        self.baseline_unknown.add(
            "eksisterende last per fase / eksplisitt 0 A på " + node["name"]
        )

    def finish(self):
        phasors = (*self.amps, sum(self.amps), self.power_kva)
        if not all(isfinite(hypot(v.real, v.imag)) for v in phasors):
            self.unknown.add("lastdata innenfor beregningsområdet")

    @property
    def missing(self):
        return self.unknown | self.baseline_unknown

    def currents(self):
        if self.unknown:
            return {}
        values = [abs(a) for a in self.amps]
        neutral = abs(sum(self.amps))
        # Eliminate only machine-noise cancellation for a balanced vector sum.
        if neutral < max(values) * 1e-14:
            neutral = 0.0
        return {**dict(zip(("L1", "L2", "L3"), values)), "N": neutral}


def _fmt_currents(currents):
    return ", ".join(f"{phase} {fmt(amps, 3)} A" for phase, amps in currents.items())


def _current_rows(result, node, wanted, volts, ll, demand):
    kind = node["kind"]
    scope = {
        "board": ("capacity", "Tavlekapasitet per fase"),
        "breaker": ("rating", "Belastning per fase på vern"),
        "load": ("load", "Belastningsstrøm i fase- og nøytralleder"),
        "source": ("phase_load", "Matestrøm per leder"),
    }
    if kind not in scope:
        return
    key, title = scope[kind]
    currents = demand.currents()
    fields = dict(phase_connection=wanted, modeled_phase_currents_a=currents)
    if volts is not None and wanted not in LINE_PAIRS:
        fields["nominal_ln_voltage"] = volts
    detail = ("Tegnet last · " + _fmt_currents(currents) + ". ") if currents else ""
    if demand.missing:
        result.put(
            node,
            key,
            title,
            "pending",
            detail + "Mangler " + ", ".join(sorted(demand.missing)) + ".",
            **fields,
        )
        return
    highest = max(currents[k] for k in ("L1", "L2", "L3"))
    fields.update(active_kw=demand.power_kva.real, apparent_kva=abs(demand.power_kva),
                  power_basis="|ΣS|")
    fields.update(
        actual=highest,
        current_a=highest,
        phase_currents_a=currents,
        neutral_a=currents["N"],
        unit="A",
    )
    if wanted in LINE_PAIRS or volts is None:
        fields["nominal_ll_voltage"] = ll
        voltage_note = f"U L–L = {fmt(ll, 3)} V"
    else:
        voltage_note = f"Ufase = {fmt(volts, 3)} V"
    detail += f"Største fasestrøm {fmt(highest, 3)} A ved {voltage_note}. Grunnharmonisk."
    limit = (
        protection_current(node["data"])
        if kind == "breaker"
        else number(node["data"], "capacity")
    )
    if kind in ("source", "load"):
        if wanted in PHASES and highest:
            p = PHASES.index(wanted)
            fields["equivalent_pf"] = min(
                1.0, max(0.0, (demand.amps[p] / ANGLES[p]).real / highest)
            )
        if wanted in LINE_PAIRS and highest:
            a, _ = PAIR_PHASES[wanted]
            fields["equivalent_pf"] = min(
                1.0, max(0.0, (demand.amps[a] / PAIR_ANGLES[wanted]).real / highest)
            )
        result.put(node, key, title, "calculated", detail, **fields)
    elif not limit:
        result.put(
            node,
            key,
            title,
            "pending",
            detail + " Angi gyldig strømgrense / innstilt Ir.",
            **fields,
        )
    else:
        fields.update(limit=limit, margin_a=limit - highest)
        result.put(
            node,
            key,
            title,
            "pass" if highest <= limit else "fail",
            detail
            + f" Strømgrense {fmt(limit)} A, reserve {fmt(limit - highest, 3)} A.",
            **fields,
        )


def _projection(length, per_m_r, per_km_x, current):
    if per_km_x is None and abs(current.imag) > hypot(current.real, current.imag) * 1e-12:
        return None
    drop = length * (per_m_r * current.real - (per_km_x or 0) / 1000 * current.imag)
    return drop if isfinite(drop) else None


def _segment(data, demand, selected, has_neutral):
    """Longitudinal contributions in V for each conductor pair available here."""
    keys = {
        ALL: (*LINE_PAIRS, *PHASES) if has_neutral else LINE_PAIRS,
        **{pair: (pair,) for pair in (*LINE_PAIRS, *PHASES)},
    }.get(selected, ())
    if data.get("kind") == "wire":
        return dict.fromkeys(keys, 0.0)
    if demand.missing:
        return {}
    length = number(data, "length")
    area, rho, x = (
        number(data, "area"),
        number(data, "rho"),
        number(data, "x_ohm_km", zero=True),
    )
    if not (length and area and rho):
        return {}
    amps = demand.amps
    values = {}
    for pair in LINE_PAIRS:
        if pair in keys:
            a, b = PAIR_PHASES[pair]
            values[pair] = _projection(length, rho / area, x, (amps[a] - amps[b]) / PAIR_ANGLES[pair])
    if not has_neutral:
        return values
    neutral_current = sum(amps)
    neutral_used = abs(neutral_current) > max(map(abs, amps)) * 1e-14
    same = data.get("neutral_same") in (True, "yes", "true")
    narea = area if same else number(data, "neutral_area")
    nrho = rho if same else number(data, "neutral_rho")
    nx = x if same else number(data, "neutral_x_ohm_km", zero=True)
    for k, phase in enumerate(PHASES):
        if phase not in keys:
            continue
        drop = _projection(length, rho / area, x, amps[k] / ANGLES[k])
        if neutral_used:
            if not (narea and nrho) or drop is None:
                continue
            extra = _projection(length, nrho / narea, nx, neutral_current / ANGLES[k])
            drop = drop + extra if extra is not None and isfinite(drop + extra) else None
        values[phase] = drop
    return values


def _drop_rows(result, edge, wanted, segment, total, volts, ll, loss_kw):
    data = edge["data"]
    wire = data.get("kind") == "wire"
    key = "connection" if wire else "drop"
    pairs = ((*PHASES, *LINE_PAIRS) if volts else LINE_PAIRS) if wanted == ALL else (wanted,)
    nominal = {pair: ll if pair in LINE_PAIRS else volts for pair in pairs}
    title = "Intern faseforbindelse" if wire else "Spenningsfall på mateveien"
    totals = {pair: total[pair] for pair in pairs if total.get(pair) is not None and nominal[pair]}
    segvals = {pair: segment[pair] for pair in pairs if segment.get(pair) is not None and nominal[pair]}
    fields = dict(
        phase_connection=wanted,
        per_phase_segment_v=segvals,
        per_phase_total_v=totals,
        per_phase_nominal_v=nominal,
        cable_loss_kw=loss_kw,
        nominal_voltage=nominal[pairs[0]] if len(set(nominal.values())) == 1 else None,
        unit="%",
    )
    if len(segvals) == len(pairs):
        local = max(segvals, key=lambda pair: segvals[pair] / nominal[pair])
        fields.update(segment_drop_v=segvals[local], segment_drop_pct=100 * (segvals[local] / nominal[local]))
    note = (
        f"Strekning {fmt(fields['segment_drop_v'], 4)} V. "
        if "segment_drop_v" in fields
        else ""
    )
    if len(totals) != len(pairs):
        result.put(
            edge,
            key,
            title,
            "skipped" if wire else "pending",
            note
            + "Samlet ΔU krever fasevalg, last og dokumentert lederimpedans langs hele mateveien.",
            **fields,
        )
        if not wire and data.get("drop_override") not in (None, ""):
            result.put(
                edge,
                "drop",
                "Spenningsfall · prosjektkrav",
                "pending",
                "Samlet spenningsfall er uavklart.",
            )
        return
    lead = max(totals, key=lambda pair: totals[pair] / nominal[pair])
    dv = totals[lead]
    volts = nominal[lead]
    pct = 100 * (dv / volts)
    fields.update(
        total_drop_v=dv, total_drop_pct=pct, actual=pct, governing_phase=lead,
        end_voltage_v=volts - dv, nominal_voltage=volts,
        segment_drop_v=segvals[lead], segment_drop_pct=100 * (segvals[lead] / volts),
    )
    note = (
        f"{lead}, referanse {fmt(volts, 3)} V. Strekning {fmt(fields['segment_drop_v'], 4)} V "
        f"({fmt(fields['segment_drop_pct'], 4)} %), samlet {fmt(dv, 4)} V ({fmt(pct, 4)} %). "
        + ("Langsgående spenningsfall mellom faselederne." if lead in LINE_PAIRS
           else "Langsgående spenningsfall med felles nøytralleder.")
    )
    if wire:
        result.put(edge, key, title, "skipped", note, **fields)
        return
    limit, source = number(data, "drop_limit", zero=True), ref(data, "drop_ref")
    if limit is None or not source:
        result.put(
            edge, key, title, "pending", note + " Angi grense og referanse.", **fields
        )
    else:
        result.put(
            edge,
            key,
            title,
            "pass" if pct <= limit else "fail",
            note + f" Grense {fmt(limit)} %. {source}",
            limit=limit,
            **fields,
        )
    if data.get("drop_override") not in (None, ""):
        override, reason = (
            number(data, "drop_override", zero=True),
            ref(data, "drop_reason"),
        )
        ok = override is not None and reason and source and limit is not None
        result.put(
            edge,
            key,
            "Spenningsfall · prosjektkrav",
            ("pass" if pct <= override else "fail") if ok else "pending",
            note
            + (
                f" Prosjektgrense {fmt(override)} %. {reason}"
                if ok
                else " Angi dokumentert referansekrav, prosjektgrense og begrunnelse."
            ),
            limit=override,
            **fields,
        )


def _add(parent, segment):
    total = {}
    for k, drop in segment.items():
        upstream = parent.get(k)
        if drop is not None and upstream is not None and isfinite(upstream + drop):
            total[k] = upstream + drop
    return total


def _solve_scope(children, nodes, incoming, source, order, result, row_phases, branch_routes):
    d = source["data"]
    volts = nominal_phase_voltage(d)
    ll = number(d, "voltage")
    phase, has_neutral = {}, {}
    for i in order:
        edge = incoming.get(i)
        allocation, neutral = branch_routes.get(edge["id"], (ALL, "")) if edge else (
            ref(d, "phase") or ALL, ref(d, "network_neutral")
        )
        phase[i] = allocation
        has_neutral[i] = bool(volts) and neutral != "none"
        row_phases["node", i] = allocation
        if edge:
            row_phases["edge", edge["id"]] = allocation
    flows = {}
    for i in reversed(order):
        n = nodes[i]
        data = n["data"]
        allocation = phase[i]
        flow = NetworkDemand()
        if ll is None:
            flow.unknown.add("nominell L–L-spenning på matingen")
        if allocation in PHASES and not has_neutral[i]:
            flow.unknown.add("dokumentert AC3 L–N-spenning og tilgjengelig nøytralleder på mateveien")
        if allocation not in (ALL, *PHASES, *LINE_PAIRS):
            flow.unknown.add("bekreftet fasetilkobling med navngitt fase eller fasepar")
        if n["kind"] == "load":
            flow.own_load(data, allocation, volts, ll)
        elif data.get("feedthrough_kw") not in (None, ""):
            flow.own_load(
                {"kw": data["feedthrough_kw"], "pf": data.get("feedthrough_pf")},
                allocation,
                volts,
                ll,
            )
        flow.finish()
        local_currents = flow.currents() if n["kind"] == "load" else {}
        flow.baseline(n)
        for e in children[i]:
            flow.merge(flows[e["target"]])
        flow.finish()
        flows[i] = flow
        _current_rows(result, n, allocation, volts if has_neutral[i] else None, ll, flow)
        if n["kind"] == "load" and local_currents and result.results:
            record = result.results[-1]
            record["local_current_a"] = max(
                local_currents[k] for k in ("L1", "L2", "L3")
            )
            record["detail"] += f" Egenlast {fmt(record['local_current_a'], 4)} A."
    total = {source["id"]: dict.fromkeys((*PHASES, *LINE_PAIRS), 0.0)}
    breakers = {source["id"]: None}
    for i in order:
        n = nodes[i]
        breaker = n if n["kind"] == "breaker" else breakers[i]
        for e in children[i]:
            j = e["target"]
            allocation = phase[j]
            data = e["data"]
            flow = flows[j]
            breakers[j] = breaker
            seg = _segment(data, flow, allocation, has_neutral[j])
            total[j] = _add(total[i], seg)
            currents = flow.currents()
            loss = None
            if data.get("kind") != "wire" and not flow.missing:
                loss = cable_loss_kw(data, (currents[k] for k in ("L1", "L2", "L3")), currents["N"])
            _drop_rows(result, e, allocation, seg, total[j], volts if has_neutral[j] else None, ll, loss)
            if data.get("kind") == "wire":
                continue
            amps = None if flow.missing else max(currents[f"L{k}"] for k in (1, 2, 3))
            # Reuse phase-conductor cable verification; neutral ampacity is a
            # separate criterion because a smaller return conductor is possible.
            before = len(result.results)
            # Use the protective device's actual pole connection for product tests.
            device_phase = phase[breaker["id"]] if breaker else allocation
            poles = number(breaker["data"], "poles") if breaker else None
            device_system, product_voltage = d.get("system"), ll
            if poles in (1, 2) and device_system == "AC3":
                if allocation in (*PHASES, "LN"):
                    device_system, product_voltage = "AC1", volts if has_neutral[j] else None
                elif allocation in ("LL", *LINE_PAIRS):
                    device_system, product_voltage = "AC1", ll
                elif device_phase not in PHASES:
                    device_system, product_voltage = None, None
            result.cable_rating(e, amps, breaker, flow.missing, system=device_system, voltage=product_voltage,
                                frequency=number(d, "frequency"))
            for row in result.results[before:]:
                if row["key"] in ("ampacity", "protection"):
                    row.update(
                        phase_connection=allocation,
                        phase_currents_a=currents,
                        current_a=amps,
                    )
                    if amps is not None and row.get("actual") is None:
                        row.update(actual=amps, unit="A")
                        row["detail"] = (
                            f"Største fasestrøm {fmt(amps, 3)} A. " + row["detail"]
                        )
            if currents and has_neutral[j] and allocation not in LINE_PAIRS:
                issue, thermal_note = rating_issue(data)
                neutral_iz = None if issue else number(data, "neutral_iz")
                ni = currents["N"]
                detail = f"Grunnharmonisk nøytralstrøm {fmt(ni, 3)} A."
                status = (
                    "pending"
                    if neutral_iz is None or flow.missing
                    else "pass"
                    if ni <= neutral_iz
                    else "fail"
                )
                result.put(
                    e,
                    "neutral_ampacity",
                    "Strømføringsevne i nøytralleder",
                    "fail" if issue == "no_margin" and ni > 0 and not flow.missing else status,
                    detail
                    + (" " + thermal_note if thermal_note else "")
                    + (
                        f" Korrigert Iz,N {fmt(neutral_iz)} A."
                        if neutral_iz
                        else "" if issue else " Angi korrigert Iz,N."
                    ),
                    actual=ni,
                    limit=neutral_iz,
                    unit="A",
                )


def apply_phase_results(model, rows):
    """Replace balanced checks in AC3 sections with an unbalanced conductor assignment."""
    nodes = {n["id"]: n for n in model["nodes"]}
    children = defaultdict(list)
    incoming = {}
    for e in model["edges"]:
        children[e["source"]].append(e)
        incoming[e["target"]] = e
    from endpoint_protection import endpoint_routes
    branch_routes = {
        e["id"]: (wiring, neutral) for e, source, _, wiring, neutral in endpoint_routes(model)
        if source["data"].get("system") == "AC3"
    }
    result = Checks(model)
    row_phases = {}
    unsupported = {
        r["id"]
        for r in rows
        if r["scope"] == "node" and r["key"] == "topology" and r["status"] == "pending"
    }
    for i, root in nodes.items():
        if i in incoming or root["data"].get("system") != "AC3":
            continue
        order = []
        queue = deque([i])
        while queue:
            here = queue.popleft()
            order.append(here)
            queue.extend(e["target"] for e in children[here])
        if root["data"].get("phase") not in (None, "", ALL) or any(
            k in incoming and branch_routes.get(incoming[k]["id"], (ALL, ""))[0] != ALL for k in order
        ):
            if not any(k in unsupported for k in order):
                _solve_scope(children, nodes, incoming, root, order, result, row_phases, branch_routes)
    if not row_phases:
        return rows
    changed = {
        "capacity",
        "rating",
        "load",
        "drop",
        "connection",
        "ampacity",
        "protection",
        "i2",
        "adiabatic",
    }
    return [row for row in rows if (row["scope"], row["id"]) not in row_phases
            or row["key"] not in changed] + result.results
