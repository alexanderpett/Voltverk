"""Fundamental-frequency phase and neutral currents on a radial 3P+N feeder.

Constant currents at the nominal phase voltage; sinusoidal lagging loads.
Voltage drops use the longitudinal component relative to each source-phase
phasor. The return path of an unbalanced four-wire feeder is shared. No
harmonic currents or neutral current through earth are inferred.
"""

from collections import defaultdict, deque
from dataclasses import dataclass, field
from math import isfinite, sqrt

from cable_catalog import rating_issue
from engine import Checks, fmt, number, protection_current, ref

PHASES = ("L1-N", "L2-N", "L3-N")
ANGLES = (1 + 0j, complex(-0.5, -sqrt(3) / 2), complex(-0.5, sqrt(3) / 2))
ALL = "ABC"


def path_phase(parent, selected):
    if selected in (None, ""):
        return parent
    if selected not in (*PHASES, ALL) or (parent != ALL and parent != selected):
        return "LN"
    return selected


def nominal_phase_voltage(d):
    if d.get("system") != "AC3":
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
    unknown: set = field(default_factory=set)
    baseline_unknown: set = field(default_factory=set)

    def merge(self, other):
        for p in range(3):
            self.amps[p] += other.amps[p]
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
        if not volts or kw is None or not pf or pf > 1 or allocation == "LN":
            return
        positions = range(3) if allocation == ALL else [PHASES.index(allocation)]
        nominal = ll / sqrt(3) if allocation == ALL and ll else volts
        k = kw * 1000 / nominal / len(positions)
        for p in positions:
            self.amps[p] += ANGLES[p] * complex(k, -k * sqrt((1 - pf) * (1 + pf)) / pf)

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
        if not all(
            isfinite(v.real) and isfinite(v.imag) and isfinite(abs(v))
            for v in self.amps
        ):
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


def _current_rows(result, node, wanted, volts, demand):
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
    if volts is not None:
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
    # Sum complex powers referred to their own phase voltages. For unbalanced
    # loads this is the vector apparent power |ΣS|; ampacity still uses max Ip.
    power = sum(volts * angle * current.conjugate()
                for angle, current in zip(ANGLES, demand.amps)) / 1000
    fields.update(active_kw=power.real, apparent_kva=abs(power),
                  power_basis="|Σ(Ufase · I* )|")
    fields.update(
        actual=highest,
        current_a=highest,
        phase_currents_a=currents,
        neutral_a=currents["N"],
        unit="A",
    )
    detail += f"Største fasestrøm {fmt(highest, 3)} A; Ufase = {fmt(volts, 3)} V. Grunnharmonisk."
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


def _segment(data, demand, selected):
    """Three signed longitudinal drops in V; None denotes missing cable data."""
    if data.get("kind") == "wire":
        return (0.0, 0.0, 0.0)
    if demand.missing:
        return None
    amps = demand.amps
    length = number(data, "length")
    area, rho, x = (
        number(data, "area"),
        number(data, "rho"),
        number(data, "x_ohm_km", zero=True),
    )
    if not (length and area and rho):
        return None
    neutral_current = sum(amps)
    neutral_used = abs(neutral_current) > max(map(abs, amps)) * 1e-14
    same = data.get("neutral_same") in (True, "yes", "true")
    narea = area if same else number(data, "neutral_area")
    nrho = rho if same else number(data, "neutral_rho")
    nx = x if same else number(data, "neutral_x_ohm_km", zero=True)
    if neutral_used and not (narea and nrho):
        return None
    values = []
    for k in range(3):
        if selected in PHASES and k != PHASES.index(selected):
            values.append(None)
            continue
        relative = amps[k] / ANGLES[k]
        nrelative = neutral_current / ANGLES[k]
        # A purely real projected current needs no X for this particular phase.
        if x is None and abs(relative.imag) > abs(relative) * 1e-12:
            values.append(None)
            continue
        drop = length * (rho / area * relative.real - (x or 0) / 1000 * relative.imag)
        if neutral_used:
            if nx is None and abs(nrelative.imag) > abs(nrelative) * 1e-12:
                values.append(None)
                continue
            drop += length * (
                nrho / narea * nrelative.real - (nx or 0) / 1000 * nrelative.imag
            )
        values.append(drop if isfinite(drop) else None)
    return tuple(values)


def _drop_rows(result, edge, wanted, segment, total, volts):
    data = edge["data"]
    wire = data.get("kind") == "wire"
    key = "connection" if wire else "drop"
    title = "Intern faseforbindelse" if wire else "Spenningsfall i fase–N-sløyfen"
    phases = [PHASES.index(wanted)] if wanted in PHASES else list(range(3))
    valid = (
        wanted != "LN"
        and volts
        and total is not None
        and all(total[k] is not None for k in phases)
    )
    segvals = {
        PHASES[k]: segment[k] for k in phases if segment and segment[k] is not None
    }
    totals = {PHASES[k]: total[k] for k in phases if total and total[k] is not None}
    fields = dict(
        phase_connection=wanted,
        per_phase_segment_v=segvals,
        per_phase_total_v=totals,
        nominal_voltage=volts,
        unit="%",
    )
    if segment and len(segvals) == len(phases) and volts:
        local = max(segvals.values())
        fields.update(segment_drop_v=local, segment_drop_pct=100 * local / volts)
    note = (
        f"Strekning {fmt(fields['segment_drop_v'], 4)} V. "
        if "segment_drop_v" in fields
        else ""
    )
    if not valid:
        result.put(
            edge,
            key,
            title,
            "skipped" if wire else "pending",
            note
            + "Samlet ΔU krever fasevalg, last og fase-/nøytralimpedans langs hele mateveien.",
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
    lead = max(phases, key=lambda k: total[k])
    dv = total[lead]
    pct = 100 * dv / volts
    # Fields on reported segment + sum refer to the same governing phase.
    fields.update(
        total_drop_v=dv, total_drop_pct=pct, actual=pct, governing_phase=PHASES[lead]
    )
    if segment and segment[lead] is not None:
        fields.update(
            segment_drop_v=segment[lead], segment_drop_pct=100 * segment[lead] / volts
        )
    note = (
        f"{PHASES[lead]}, referanse {fmt(volts, 3)} V. Strekning {fmt(fields['segment_drop_v'], 4)} V "
        f"({fmt(fields['segment_drop_pct'], 4)} %), samlet {fmt(dv, 4)} V ({fmt(pct, 4)} %). "
        "Langsgående spenningsfall med felles nøytralleder."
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


def _add(a, b):
    if a is None or b is None:
        return None
    return tuple(
        x + y if x is not None and y is not None and isfinite(x + y) else None
        for x, y in zip(a, b)
    )


def _solve_scope(children, nodes, incoming, source, order, result, row_phases, branch_phases):
    d = source["data"]
    volts = nominal_phase_voltage(d)
    ll = number(d, "voltage")
    phase = {}
    for i in order:
        edge = incoming.get(i)
        prior = (
            path_phase(phase[edge["source"]], edge["data"].get("phase"))
            if edge
            else ALL
        )
        phase[i] = path_phase(prior, nodes[i]["data"].get("phase"))
        if edge and edge["id"] in branch_phases:
            wiring = branch_phases[edge["id"]]
            # This solver supports balanced ABC and phase-to-neutral loads.
            # Keep a two-wire branch unresolved until its actual phase is known.
            phase[i] = wiring if wiring in (*PHASES, ALL) else "LN"
        row_phases["node", i] = phase[i]
        if edge:
            row_phases["edge", edge["id"]] = phase[i]
    flows = {}
    for i in reversed(order):
        n = nodes[i]
        data = n["data"]
        allocation = phase[i]
        flow = NetworkDemand()
        if volts is None:
            flow.unknown.add(
                "dokumentert AC3 L–N-spenning og tilgjengelig nøytralleder på matingen"
            )
        if allocation == "LN":
            flow.unknown.add("bekreftet fasetilkobling som lastmodellen støtter (L1–N, L2–N eller L3–N)")
        if n["kind"] == "load":
            flow.own_load(data, allocation, volts, ll)
        elif data.get("feedthrough_kw") not in (None, ""):
            flow.own_load(
                {"kw": data["feedthrough_kw"], "pf": data.get("feedthrough_pf")},
                allocation,
                volts,
                ll,
            )
        local_currents = flow.currents()
        flow.baseline(n)
        for e in children[i]:
            flow.merge(flows[e["target"]])
        flow.finish()
        flows[i] = flow
        _current_rows(result, n, allocation, volts, flow)
        if n["kind"] == "load" and local_currents and result.results:
            record = result.results[-1]
            record["local_current_a"] = max(
                local_currents[k] for k in ("L1", "L2", "L3")
            )
            record["detail"] += f" Egenlast {fmt(record['local_current_a'], 4)} A."
    total = {source["id"]: (0.0, 0.0, 0.0)}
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
            seg = _segment(data, flow, allocation)
            total[j] = _add(total[i], seg)
            _drop_rows(result, e, allocation, seg, total[j], volts)
            if data.get("kind") == "wire":
                continue
            currents = flow.currents()
            amps = None if flow.missing else max(currents[f"L{k}"] for k in (1, 2, 3))
            # Reuse phase-conductor cable verification; neutral ampacity is a
            # separate criterion because a smaller return conductor is possible.
            before = len(result.results)
            # Use the protective device's actual pole connection for product tests.
            device_phase = phase[breaker["id"]] if breaker else allocation
            poles = number(breaker["data"], "poles") if breaker else None
            device_system, product_voltage = d.get("system"), ll
            if poles in (1, 2) and device_system == "AC3":
                physical = branch_phases.get(e["id"])
                if physical in (*PHASES, "LN"):
                    device_system, product_voltage = "AC1", volts
                elif physical == "LL":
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
            if currents:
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
    """Replace balanced checks only in electrical sections containing LN assignments."""
    nodes = {n["id"]: n for n in model["nodes"]}
    children = defaultdict(list)
    incoming = {}
    for e in model["edges"]:
        children[e["source"]].append(e)
        incoming[e["target"]] = e
    from endpoint_protection import endpoint_paths
    branch_phases = {
        e["id"]: wiring for e, source, _, wiring in endpoint_paths(model)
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
        if i in incoming:
            continue
        order = []
        queue = deque([i])
        while queue:
            here = queue.popleft()
            order.append(here)
            queue.extend(e["target"] for e in children[here])
        if any(
            nodes[k]["data"].get("phase") not in (None, "", ALL)
            or k in incoming
            and (incoming[k]["data"].get("phase") not in (None, "", ALL)
                 or branch_phases.get(incoming[k]["id"], ALL) != ALL)
            for k in order
        ):
            if not any(k in unsupported for k in order):
                _solve_scope(children, nodes, incoming, root, order, result, row_phases, branch_phases)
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
    updated = []
    for row in rows:
        group = (row["scope"], row["id"])
        if group not in row_phases:
            updated.append(row)
            continue
        if row["key"] in changed:
            continue
        single = row_phases[group] != ALL
        if single and (row["key"] == "ac_fault" or row.get("fault_type") == "LL" and row_phases[group] in PHASES):
            updated.append(
                dict(
                    scope=row["scope"],
                    id=row["id"],
                    key=row["key"],
                    title=row["title"],
                    status="skipped",
                    detail="Feiltypen krever flere faseledere enn L–N-avgreningen.",
                )
            )
        else:
            updated.append(row)
    return updated + result.results
