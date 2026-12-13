"""Steady network equivalent for a bolted balanced three-phase fault.

Compute the initial prospective symmetrical RMS current from a documented
single-source positive-sequence equivalent referred to the given line-line
voltage. No motor, converter, parallel path or transformer correction is
derived here. The designer supplies componentwise bounding impedances and
voltage factors for the actual operating cases. Per-phase cable resistance
already includes the selected conductor temperature and AC effects.
"""

from collections import deque
from dataclasses import dataclass
from math import hypot, isclose, isfinite, sqrt

from engine import Checks, fmt, number, ref

KEY = "ac_fault"
BREAKER_TITLE = "Bryteevne ved forventet trefaset kortslutningsstrøm"
CABLE_TITLE = "Minste forventede trefasede kortslutningsstrøm ved kabelenden"


@dataclass(frozen=True)
class Impedance:
    r: float
    x: float


def _bad_bounds(data, low, high):
    lo, hi = number(data, low, zero=True), number(data, high, zero=True)
    return lo is not None and hi is not None and lo > hi


def _source(data, greatest):
    if data.get("ac_source_un") not in (None, "") and number(
        data, "ac_source_un"
    ) != number(data, "voltage"):
        return (
            None,
            "Kildeekvivalentens referansespenning avviker fra oppgitt nominell spenning.",
        )
    if data.get("ac_fault_mode") != "single_source" or not ref(data, "ac_fault_ref"):
        return (
            None,
            "Bekreft dokumentert énkildeekvivalent uten motorbidrag og parallelle mateveier.",
        )
    if any(
        _bad_bounds(data, lo, hi)
        for lo, hi in [
            ("ac_cmin", "ac_cmax"),
            ("ac_r_min", "ac_r_max"),
            ("ac_x_min", "ac_x_max"),
        ]
    ):
        return None, "Nedre grense overstiger øvre grense i kildedataene."
    suffix = "min" if greatest else "max"
    r = number(data, "ac_r_" + suffix, zero=True)
    x = number(data, "ac_x_" + suffix, zero=True)
    if r is None or x is None or r == x == 0:
        return (
            None,
            f"Angi en endelig, positiv kildeimpedans med R{suffix} og X{suffix} per fase.",
        )
    return Impedance(r, x), ""


def _add_cable(path, edge, greatest):
    impedance, reason = path
    if impedance is None or edge["data"].get("kind") == "wire":
        return path
    data = edge["data"]
    if _bad_bounds(data, "ac_r_cold", "ac_r_hot"):
        return None, f"Kald AC-motstand overstiger varm verdi på {edge['id']}."
    length = number(data, "length")
    r = number(data, "ac_r_cold" if greatest else "ac_r_hot")
    x = number(data, "x_ohm_km", zero=True)
    if length is None or r is None or x is None or not ref(data, "ac_cable_ref"):
        temp = "kald" if greatest else "varm"
        return (
            None,
            f"Mangler lengde, {temp} AC-motstand, reaktans eller kabelreferanse på {edge['id']}.",
        )
    km = length / 1000
    return Impedance(impedance.r + r * km, impedance.x + x * km), reason


def _current(path, voltage, supply, greatest):
    z, reason = path
    if z is None:
        return None, reason
    factor = number(supply, "ac_cmax" if greatest else "ac_cmin")
    if factor is None:
        field = "cmax" if greatest else "cmin"
        return None, "Angi positiv spenningsfaktor " + field + "."
    magnitude = hypot(z.r, z.x)
    if not isfinite(magnitude) or magnitude == 0:
        return None, "Impedansen ligger utenfor beregningsområdet."
    ka = voltage * factor / magnitude / sqrt(3) / 1000
    if not isfinite(ka) or ka <= 0:
        return None, "Feilstrømmen ligger utenfor beregningsområdet."
    text = (
        f"I″k3 = {fmt(ka, 4)} kA rms. Ulinje = {fmt(voltage)} V, c = {fmt(factor, 5)}, "
        f"RΣ = {fmt(z.r, 7)} Ω og XΣ = {fmt(z.x, 7)} Ω per fase. "
        f"Kildegrunnlag: {ref(supply, 'ac_fault_ref')}."
    )
    return ka, text


class ACChecks(Checks):
    """Reuse graph collection and result controls from the core engine."""

    arc_flash_boards = False

    def component(self, members):
        nodes = [self.nodes[i] for i in members]
        if not any(n["data"].get("system") == "AC3" for n in nodes):
            return
        roots = [n for n in nodes if not self.parents[n["id"]]]
        reason = ""
        if len(roots) != 1 or any(len(self.parents[i]) > 1 for i in members):
            reason = "Trefasemodellen krever én radiell innmating uten sløyfer eller parallellveier."
        elif roots[0]["kind"] not in ("source", "board"):
            reason = "Matende trefasekilde eller rottavle mangler."
        elif any(n != roots[0] and n["kind"] == "source" for n in nodes):
            reason = "Flere kilder i samme nett krever separat feilstrømanalyse."
        elif any(
            n["kind"] == "load"
            and self.children[n["id"]]
            and not n["data"].get("_feedthrough")
            for n in nodes
        ):
            reason = "Kontroller materetningen. Last har utgående forbindelse."
        else:
            root = roots[0]
            supply = root["data"]
            voltage = number(supply, "voltage")
            if supply.get("system") != "AC3" or voltage is None:
                reason = (
                    "Bekreft AC-trefase og positiv nominell linjespenning på matingen."
                )
            elif any(
                n["data"].get("system") not in (None, "", "AC3")
                or (
                    n["data"].get("voltage") not in (None, "")
                    and number(n["data"], "voltage") != voltage
                )
                for n in nodes
            ):
                reason = "Forskjellige systemer eller spenningsnivåer kan ikke bruke samme ekvivalent."

        if reason:
            for node in nodes:
                if node["kind"] == "breaker":
                    self.put(node, KEY, BREAKER_TITLE, "pending", reason)
                for edge in self.children[node["id"]]:
                    if edge["data"].get("kind") != "wire":
                        self.put(edge, KEY, CABLE_TITLE, "pending", reason)
            return

        queue = deque([(root["id"], _source(supply, True), _source(supply, False))])
        while queue:
            here, high_current_path, low_current_path = queue.popleft()
            node = self.nodes[here]
            if self.arc_flash_boards and node["kind"] == "board":
                highest, high_reason = _current(high_current_path, voltage, supply, True)
                lowest, low_reason = _current(low_current_path, voltage, supply, False)
                both = highest is not None and lowest is not None
                self.put(node, KEY, "Trefaset metallisk feilstrøm ved lysbuested",
                         "calculated" if both else "pending",
                         high_reason if both or highest is None else low_reason,
                         actual=highest, source_node_id=root["id"], source_reference=ref(supply, "ac_fault_ref"),
                         fault_bounds_a={"min": lowest * 1000 if lowest is not None else None,
                                         "max": highest * 1000 if highest is not None else None})
            if node["kind"] == "breaker":
                current, detail = _current(high_current_path, voltage, supply, True)
                minimum, _ = _current(low_current_path, voltage, supply, False)
                # The network calculation is independent of the breaker's published capacity.
                terminal = {"min": minimum * 1000 if minimum is not None else None,
                            "max": current * 1000 if current is not None else None}
                rating = number(node["data"], "ac_breaking_ka")
                doc = ref(node["data"], "ac_breaking_ref")
                operating_system = ref(node["data"], "operating_system").upper()
                if operating_system in ("DC", "AC1"):
                    self.put(
                        node, KEY, BREAKER_TITLE, "fail",
                        detail + f" Vernets angitte spenningssystem er {operating_system}. "
                        "Trefaset AC-bryteevne kan ikke godkjennes for dette vernet.",
                        actual=current, fault_bounds_a=terminal,
                    )
                elif current is None:
                    self.put(node, KEY, BREAKER_TITLE, "pending", detail, fault_bounds_a=terminal)
                elif rating is None or not doc:
                    self.put(
                        node,
                        KEY,
                        BREAKER_TITLE,
                        "pending",
                        detail
                        + " Angi dokumentert AC-bryteevne ved aktuell spenning og driftsbetingelser.",
                        fault_bounds_a=terminal,
                    )
                else:
                    detail += (
                        f" Oppgitt bryteevne {fmt(rating, 4)} kA rms ({doc}). "
                        "Kontrollen gjelder symmetrisk strøm ved vernet. Støtstrøm og bryteforløp vurderes separat."
                    )
                    self.put(
                        node,
                        KEY,
                        BREAKER_TITLE,
                        "pass" if current <= rating else "fail",
                        detail,
                        prospective_ka=current,
                        breaking_ka=rating,
                        fault_bounds_a=terminal,
                    )
            for edge in self.children[here]:
                maximum = _add_cable(high_current_path, edge, True)
                minimum = _add_cable(low_current_path, edge, False)
                if edge["data"].get("kind") != "wire":
                    current, detail = _current(minimum, voltage, supply, False)
                    near_max, _ = _current(high_current_path, voltage, supply, True)
                    if current is None:
                        self.put(edge, KEY, CABLE_TITLE, "pending", detail)
                    else:
                        detail += (
                            f" Kabelgrunnlag: {ref(edge['data'], 'ac_cable_ref')}. "
                            "Metallisk trefaset kortslutning ved kabelenden. Enpolet jordfeil og utkoblingstid må beregnes separat."
                        )
                        self.put(
                            edge,
                            KEY,
                            CABLE_TITLE,
                            "pass",
                            detail,
                            prospective_ka=current,
                            source_reference=ref(supply, "ac_fault_ref"),
                            near_max_a=near_max * 1000
                            if near_max is not None
                            else None,
                        )
                queue.append((edge["target"], maximum, minimum))


def analyze_ac(project):
    """Return optional 3-phase results independently of cable load or DC data."""
    checks = ACChecks(project)
    options = (project.get("settings") or {}).get("arc_flash")
    checks.arc_flash_boards = isinstance(options, dict) and options.get("enabled") is True
    return checks.run()


class LoopChecks(Checks):
    """Scalar fault-loop study using full metallic outgoing/return impedances.

    Bound values describe the actual upper/lower operating points for the
    specified fault type. Positive/zero-sequence impedance is never guessed
    from the three-phase equivalent. No earth electrode or IT first-fault
    model is inferred.
    """

    def component(self, members):
        roots = [i for i in members if not self.parents[i]]
        if len(roots) != 1 or any(len(self.parents[i]) > 1 for i in members):
            return
        root = self.nodes[roots[0]]
        if root["kind"] not in ("source", "board"):
            return
        d = root["data"]
        active = ref(d, "loop_kind")
        if active in ("LL", "LN", "LPE"):
            self.loop_study(root, d, active)
        # The editor stores each supplied fault type separately. The most
        # recently edited type also has flat fields for legacy projects.
        studies = d.get("source_studies")
        if not isinstance(studies, dict):
            return
        if d.get("loop_source_system") and d["loop_source_system"] != d.get("system"):
            return
        if d.get("loop_source_un") and number(d, "loop_source_un") != number(d, "voltage"):
            return
        from upstream import apply_study
        for kind in ("LL", "LN", "LPE"):
            if kind == active or not isinstance(studies.get(kind), dict):
                continue
            try:
                qualified = apply_study(d, d.get("system"), d.get("voltage"), kind, studies[kind])
            except (ValueError, KeyError, TypeError, OverflowError):
                continue
            self.loop_study(root, qualified, kind)

    def loop_study(self, root, d, fault_type):
        u = number(d, "loop_u")
        source_ref = ref(d, "loop_source_ref")
        system = d.get("system")
        voltage = number(d, "voltage")
        ok = system in ("AC1", "AC3") and voltage and u and source_ref
        reason = "Kontroller kildens AC-system, driftsspenning for feilen, kildegrunnlag og returvei."
        high = _loop_source(d, False)
        low = _loop_source(d, True)
        cmin = number(d, "loop_cmin")
        cmax = number(d, "loop_cmax")
        if (
            d.get("loop_source_un") not in (None, "")
            and number(d, "loop_source_un") != voltage
            or d.get("loop_source_system")
            and d["loop_source_system"] != system
        ):
            ok = False
            reason = "Spenning eller system avviker fra kildestudiens referansevilkår."
        if (cmin and cmax and cmin > cmax
                or _bad_bounds(d, "loop_r_min", "loop_r_max")
                or _bad_bounds(d, "loop_x_min", "loop_x_max")):
            ok = False
            reason = "Ugyldig intervall for kildeimpedans eller spenningsfaktorer."
        scheme = ref(d, "earthing").upper()
        if (
            fault_type == "LPE"
            and scheme not in ("TN", "TN-S", "TN-C", "TN-C-S")
            or fault_type == "LN"
            and d.get("network_neutral") == "none"
            or system == "AC1"
            and fault_type in ("LL", "LN")
            and d.get("network_pair") in ("LL", "LN")
            and d["network_pair"] != fault_type
        ):
            ok = False
            reason = "Feiltypen samsvarer ikke med dokumentert lederføring og returvei. IT-førstefeil og TT-jordretur krever egne beregningsmodeller."
        from phase_loads import nominal_phase_voltage
        if system == "AC1" or fault_type == "LL":
            expected_voltage = voltage
        elif fault_type == "LN":
            expected_voltage = nominal_phase_voltage(d)
        else:
            expected_voltage = None
        if u and expected_voltage and not isclose(u, expected_voltage, rel_tol=0.01):
            ok = False
            reason = "Feilsløyfens nominelle spenning avviker fra spenningen mellom de valgte lederne."
        if not ok:
            high = low = None
        queue = deque([(root["id"], high, low)])
        while queue:
            i, maximum, minimum = queue.popleft()
            n = self.nodes[i]
            if n["kind"] == "source" or n["kind"] == "breaker" or n["id"] == root["id"]:
                self.report_loop(
                    n, maximum, minimum, u, cmax, cmin, fault_type, source_ref, reason
                )
            for e in self.children[i]:
                hi, lo = maximum, minimum
                if e["data"].get("kind") != "wire":
                    hi = _loop_add(hi, e, False, fault_type)
                    lo = _loop_add(lo, e, True, fault_type)
                    self.report_loop(
                        e,
                        hi,
                        lo,
                        u,
                        cmax,
                        cmin,
                        fault_type,
                        source_ref,
                        reason,
                        near_path=maximum,
                    )
                queue.append((e["target"], hi, lo))

    def report_loop(
        self, obj, hi, lo, u, cmax, cmin, kind, doc, reason, near_path=None
    ):
        z_near = hypot(*near_path) if near_path else None
        near_max = (
            u * cmax / z_near if u and cmax and z_near and isfinite(z_near) else None
        )
        for path, coef, label in [(hi, cmax, "maks."), (lo, cmin, "min.")]:
            title = f"Feilsløyfe {kind} · {label}"
            z = hypot(*path) if path else 0
            current = u * coef / z if u and coef and z and isfinite(z) else None
            if not current or not isfinite(current):
                self.put(
                    obj,
                    "loop_fault",
                    title,
                    "pending",
                    reason
                    + " Krever dokumenterte R/X-verdier for hele sløyfen og spenningsfaktor.",
                    fault_type=kind, bound=label, source_reference=doc,
                )
                continue
            self.put(
                obj,
                "loop_fault",
                title,
                "calculated",
                f"{kind}: {fmt(coef, 4)} × {fmt(u)} V / |{fmt(path[0], 6)} + j{fmt(path[1], 6)}| Ω = {fmt(current)} A rms. {doc}",
                actual=current,
                fault_type=kind,
                bound=label,
                loop_voltage_v=u,
                loop_r_ohm=path[0],
                loop_x_ohm=path[1],
                min_loop_voltage_v=u * coef if label == "min." else None,
                unit="A",
                source_reference=doc,
                near_max_a=near_max if near_max and isfinite(near_max) else None,
            )


def _loop_source(d, minimum):
    suffix = "max" if minimum else "min"
    r = number(d, "loop_r_" + suffix, zero=True)
    x = number(d, "loop_x_" + suffix, zero=True)
    return (r, x) if None not in (r, x) and r + x > 0 else None


def _loop_add(path, e, minimum, kind):
    d = e["data"]
    if path is None:
        return None
    if ref(d, "loop_kind") == kind:
        if not ref(d, "loop_ref") or _bad_bounds(d, "loop_r_cold", "loop_r_hot"):
            return None
        r = number(d, "loop_r_hot" if minimum else "loop_r_cold", zero=True)
        x = number(d, "loop_x", zero=True)
    elif minimum and kind in ("LL", "LN") and ref(d, "ac_cable_ref"):
        # Manual AC phase data describes a conductor at operating frequency,
        # including cable AC effects. A phase pair in the symmetric cable
        # model has two such legs. L–N additionally requires a documented
        # identical neutral impedance. Other return paths need loop data.
        if kind == "LN" and not (d.get("neutral_same") is True and
                                 (ref(d, "neutral_ref") or d.get("neutral_auto") is True)):
            return None
        hot = number(d, "ac_r_hot")
        reactance = number(d, "x_ohm_km", zero=True)
        if hot is None or reactance is None or _bad_bounds(d, "ac_r_cold", "ac_r_hot"):
            return None
        r, x = 2 * hot, 2 * reactance
    else:
        return None
    length = number(d, "length")
    if None in (r, x, length) or r == x == 0:
        return None
    return (path[0] + r * length / 1000, path[1] + x * length / 1000)


def analyze_loops(project):
    return LoopChecks(project).run()
