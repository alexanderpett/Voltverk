"""Dependency-free checks of radial DC and balanced AC drawings.

All currents refer to the root's nominal voltage. kW is electrical input
power. AC loads are sinusoidal and lagging. The sum of existing measured
board currents (exclusive of drawn downstream loads) is conservatively
added to the magnitude of the modelled load. A check only addresses its
named criterion. A supplied reference is documentation, not a rules engine.
"""

from collections import defaultdict, deque
from dataclasses import dataclass, field
from cable_catalog import rating_issue
from dc_supply import cumulative_return, source_voltage, supply_check
from math import hypot, isfinite, sqrt

SYSTEMS = {"AC1", "AC3", "DC"}
CHECK_KEYS = (
    "capacity",
    "load",
    "rating",
    "ampacity",
    "protection",
    "drop",
    "time",
    "fault",
)


def number(data, key, *, zero=False):
    value = data.get(key)
    if isinstance(value, bool):
        return None
    try:
        value = float(str(value).strip().replace(",", "."))
    except (ValueError, TypeError, OverflowError):
        return None
    if not isfinite(value) or value < 0 or (not zero and not value):
        return None
    return value


def ref(data, key):
    value = data.get(key)
    return value.strip() if isinstance(value, str) else ""


def protection_current(data):
    """Continuous trip setting used in Ib/In/Iz checks, in amperes."""
    nominal = number(data, "rating")
    if data.get("adjustable_ir") is not True and data.get("ir_a") in ("", None):
        return nominal
    setting = number(data, "ir_a")
    if setting is None:
        return None
    if data.get("protection_model"):
        from protection_characteristics import MODEL, discrete_ir_steps
        from nsx630_characteristic import MODEL as NSX_MODEL
        from vern_industrial_catalog import MODEL as XT4_MODEL

        # These releases have physical detents. An imported
        # numerical setting can be inside the range without being selectable.
        if data["protection_model"] in (MODEL, NSX_MODEL, XT4_MODEL) and (
            not isinstance(data.get("order_code"), str) or setting not in discrete_ir_steps(data)
        ):
            return None
    bounds = data.get("thermal_setting_range_a")
    if bounds is not None:
        if not isinstance(bounds, (list, tuple)) or len(bounds) != 2:
            return None
        lower, upper = (number({"amps": item}, "amps") for item in bounds)
        return setting if lower is not None and upper is not None and lower <= setting <= upper else None
    return setting if nominal is None or setting <= nominal else None


def fmt(value, digits=2):
    return (f"{value:.{digits}f}".rstrip("0").rstrip(".") or "0").replace(".", ",")


@dataclass
class Demand:
    kw: float = 0
    kvar: float = 0
    existing: float = 0
    missing: set = field(default_factory=set)

    def add(self, other):
        self.kw += other.kw
        self.kvar += other.kvar
        self.existing += other.existing
        self.missing.update(other.missing)

    def amps(self, volts, factor):
        return hypot(self.kw, self.kvar) * 1000 / volts / factor + self.existing


def cable_loss_kw(data, phase_currents, neutral_a=0.0):
    """Conductor I²R losses at the resistance used by the voltage-drop model."""
    length, area, rho = number(data, "length"), number(data, "area"), number(data, "rho")
    if not (length and area and rho):
        return None
    resistance = rho * length / area
    watts = sum(current * current * resistance for current in phase_currents)
    if neutral_a:
        if data.get("neutral_same") in (True, "yes", "true"):
            neutral_resistance = resistance
        else:
            n_area, n_rho = number(data, "neutral_area"), number(data, "neutral_rho")
            if not (n_area and n_rho):
                return None
            neutral_resistance = n_rho * length / n_area
        watts += neutral_a * neutral_a * neutral_resistance
    return watts / 1000 if isfinite(watts) else None


class Checks:
    def __init__(self, project):
        self.results = []
        settings = project.get("settings")
        disabled = (
            settings.get("disabled_checks") if isinstance(settings, dict) else None
        )
        self.disabled = disabled if isinstance(disabled, list) else []
        self.nodes = {n["id"]: n for n in project.get("nodes", [])}
        self.edges = project.get("edges", [])
        self.children = defaultdict(list)
        self.parents = defaultdict(list)
        self.links = defaultdict(set)

    def put(self, obj, key, title, status, detail, **values):
        scope = "edge" if "source" in obj else "node"
        source = ref(obj.get("data", {}), key + "_ref")
        if source and key not in ("drop", "time"):
            detail += f" Grunnlag: {source}."
        if key in self.disabled or obj.get("data", {}).get("skip_" + key) is True:
            status, detail = "skipped", "Utelatt i kontrollvalget."
        self.results.append(
            dict(
                scope=scope,
                id=obj["id"],
                key=key,
                title=title,
                status=status,
                detail=detail,
                **values,
            )
        )

    def run(self):
        for e in self.edges:
            a, b = e["source"], e["target"]
            if a not in self.nodes or b not in self.nodes:
                self.put(
                    e, "topology", "Tilkobling", "pending", "Et endepunkt mangler."
                )
                continue
            self.links[a].add(b)
            self.links[b].add(a)
            self.parents[b].append(e)
            self.children[a].append(e)
        visited = set()
        for first in self.nodes:
            if first in visited:
                continue
            members = []
            queue = [first]
            visited.add(first)
            while queue:
                here = queue.pop()
                members.append(here)
                for neighbor in self.links[here]:
                    if neighbor not in visited:
                        queue.append(neighbor)
                        visited.add(neighbor)
            self.component(members)
        return self.results

    def component(self, members):
        roots = [i for i in members if not self.parents[i]]
        reason = ""
        if len(roots) != 1 or any(len(self.parents[i]) > 1 for i in members):
            reason = "Velg én aktiv radiell matevei. Nettet har sløyfe eller flere innmatinger."
        elif self.nodes[roots[0]]["kind"] not in ("board", "source"):
            reason = "Koble tegningen til en tavle eller forsyning."
        elif any(
            self.nodes[i]["kind"] == "load"
            and self.children[i]
            and not self.nodes[i]["data"].get("_feedthrough")
            for i in members
        ):
            reason = "Last har en utgående forbindelse. Kontroller materetningen."
        elif any(self.nodes[i]["kind"] == "source" for i in members if i != roots[0]):
            reason = (
                "En forsyning har innkommende forbindelse. Kontroller driftsbildet."
            )
        if reason:
            self.deferred(members, reason)
            return
        root = self.nodes[roots[0]]
        system = root.get("data", {}).get("system")
        volts = number(root.get("data", {}), "voltage")
        if not isinstance(system, str) or system not in SYSTEMS or not volts:
            self.deferred(
                members,
                "Angi system og nominell spenning på matende forsyning eller rottavle.",
            )
            return
        for i in members:
            data = self.nodes[i].get("data", {})
            if (data.get("system") and data.get("system") != system) or (
                data.get("voltage") not in (None, "")
                and number(data, "voltage") != volts
            ):
                self.deferred(
                    members,
                    "Ulike spenningsnivåer eller systemer på samme nett krever separate modeller.",
                )
                return
        order = []
        queue = deque(roots)
        while queue:
            i = queue.popleft()
            order.append(i)
            queue.extend(e["target"] for e in self.children[i])
        factor = sqrt(3) if system == "AC3" else 1
        demand = {}
        for i in reversed(order):
            node = self.nodes[i]
            d = node.get("data", {})
            load = Demand()
            if node["kind"] == "load" or d.get("feedthrough_kw") not in (None, ""):
                if node["kind"] != "load":
                    d = dict(d, kw=d.get("feedthrough_kw"), pf=d.get("feedthrough_pf"))
                kw = number(d, "kw", zero=True)
                pf = 1 if system == "DC" else number(d, "pf")
                if kw is None:
                    load.missing.add(f"effekt på {node['name']}")
                if system != "DC" and (pf is None or pf > 1):
                    load.missing.add(f"cos φ på {node['name']} (0 < cos φ ≤ 1)")
                if not load.missing:
                    load.kw = kw
                    load.kvar = kw * sqrt((1 - pf) * (1 + pf)) / pf
            for edge in self.children[i]:
                load.add(demand[edge["target"]])
            if node["kind"] == "board" or (
                node["kind"] == "breaker" and d.get("existing_a") not in (None, "")
            ):
                existing = number(d, "existing_a", zero=True)
                if existing is None:
                    load.missing.add(
                        f"eksisterende last på {node['name']} (angi 0 hvis tom)"
                    )
                else:
                    load.existing += existing
            demand[i] = load
            self.node_checks(node, load, volts, factor)
        setting = volts
        if system == "DC":
            setting = source_voltage(root["data"], volts)
            if root["data"].get("source_type") not in ("vfd", "ups", "inverter", "transformer"):
                load = demand[root["id"]]
                current = load.amps(volts, factor)
                status, detail, values = supply_check(root["data"], volts,
                    current if not load.missing and isfinite(current) else None)
                self.put(root, "dc_supply", "DC-forsyning og tilgjengelig strøm", status, detail, **values)
        # Carry accumulated path quantities downstream; an unfinished cable
        # only makes the corresponding path incomplete.
        total_drop = {roots[0]: 0.0}
        loop_r = {roots[0]: 0.0}
        dc_returns = {roots[0]: True}
        upstream_breaker = {roots[0]: None}
        for i in order:
            node = self.nodes[i]
            breaker = node if node["kind"] == "breaker" else upstream_breaker[i]
            for edge in self.children[i]:
                j = edge["target"]
                upstream_breaker[j] = breaker
                d = edge.get("data", {})
                if system == "DC":
                    dc_returns[j] = cumulative_return(d, dc_returns[i])
                if d.get("kind") == "wire":
                    total_drop[j], loop_r[j] = total_drop[i], loop_r.get(i)
                    self.put(
                        edge,
                        "connection",
                        "Intern forbindelse",
                        "skipped",
                        "Idealisert intern forbindelse med null impedans.",
                        segment_drop_v=0,
                        segment_drop_pct=0,
                        total_drop_pct=total_drop[i],
                        total_drop_v=total_drop[i] * volts / 100
                        if total_drop[i] is not None
                        else None,
                        nominal_voltage=volts,
                    )
                    continue
                load = demand[j]
                amps = None if load.missing else load.amps(volts, factor)
                self.cable_rating(edge, amps, breaker, load.missing, system=system, voltage=volts,
                                  frequency=number(root["data"], "frequency"))
                total_drop[j] = self.voltage_drop(
                    edge, total_drop[i], load, system, volts, setting, dc_returns.get(j)
                )
                fault = None
                if system == "DC":
                    loop_r[j], fault = self.fault(edge, root, loop_r[i], setting)
                self.clearing_time(edge, breaker, fault, system)

    def deferred(self, members, reason):
        for i in members:
            self.put(self.nodes[i], "topology", "Nettgrunnlag", "pending", reason)
            for e in self.children[i]:
                self.put(e, "topology", "Nettgrunnlag", "pending", reason)

    def node_checks(self, n, load, volts, factor):
        kind = n["kind"]
        if kind not in ("board", "breaker", "load"):
            return
        d = n.get("data", {})
        key, title = {
            "board": ("capacity", "Tavlekapasitet"),
            "breaker": ("rating", "Belastning av vern"),
            "load": ("load", "Dimensjonerende strøm IB ved nominell spenning"),
        }[kind]
        limit = protection_current(d) if kind == "breaker" else number(d, "capacity")
        amps = load.amps(volts, factor)
        power = {}
        if not load.missing and not load.existing and isfinite(amps):
            power = {"active_kw": load.kw, "apparent_kva": hypot(load.kw, load.kvar)}
        inputs = set(load.missing)
        if kind != "load" and limit is None:
            inputs.add("gyldig strømgrense (In eller innstilt Ir)" if kind == "breaker" else "tavlekapasitet")
        if inputs:
            known_current = {"current_a": amps, "actual": amps} if not load.missing and isfinite(amps) else {}
            self.put(
                n, key, title, "pending", "Mangler " + ", ".join(sorted(inputs)) + ".", **known_current, **power
            )
            return
        if not isfinite(amps):
            self.put(n, key, title, "pending", "Inndata overskrider beregningsområdet.")
            return
        if kind == "load":
            self.put(
                n,
                key,
                title,
                "pass",
                f"{fmt(load.kw)} kW ved {fmt(volts)} V gir {fmt(amps)} A.",
                current_a=amps,
                actual=amps,
                **power,
                equivalent_pf=load.kw / hypot(load.kw, load.kvar)
                if load.kw and not load.existing
                else None,
            )
            return
        detail = (
            f"Eksisterende {fmt(load.existing)} A + tegnet last {fmt(amps - load.existing)} A"
            f" = {fmt(amps)} A. Grense {fmt(limit)} A. "
            f"{'Ledig' if amps <= limit else 'Overskridelse'} {fmt(abs(limit - amps))} A."
        )
        self.put(
            n,
            key,
            title,
            "pass" if amps <= limit else "fail",
            detail,
            current_a=amps,
            margin_a=limit - amps,
            **power,
            actual=amps,
            limit=limit,
        )

    def cable_rating(self, e, amps, breaker, missing, *, system=None, voltage=None, frequency=None):
        d = e.get("data", {})
        issue, thermal_note = rating_issue(d)
        iz = None if issue else number(d, "iz")
        area = number(d, "area")
        needed = sorted(missing)
        if amps is not None and not isfinite(amps):
            needed.append("lastdata innenfor beregningsområdet")
        if iz is None:
            needed.append("korrigert Iz")
        if area is None:
            needed.append("tverrsnitt")
        if issue:
            self.put(e, "ampacity", "Kabelens strømføringsevne",
                     "fail" if issue == "no_margin" and amps is not None and amps > 0 else "pending",
                     thermal_note, actual=amps, unit="A")
        elif needed:
            self.put(
                e,
                "ampacity",
                "Kabelens strømføringsevne",
                "pending",
                "Mangler " + ", ".join(needed) + ".",
                cable_capacity={"iz_a": iz} if iz is not None else {},
            )
        else:
            self.put(
                e,
                "ampacity",
                "Kabelens strømføringsevne",
                "pass" if amps <= iz else "fail",
                f"{fmt(area)} mm². IB = {fmt(amps)} A, oppgitt korrigert Iz = {fmt(iz)} A.",
                actual=amps,
                limit=iz,
            )
        from overload import assess_overload
        checks = assess_overload(d, breaker["data"] if breaker else {}, load_a=None if missing else amps,
                                 system=system, voltage_v=voltage, frequency_hz=frequency)
        for key, fields in checks.items():
            self.put(e, key, device_id=breaker["id"] if breaker else None, **fields)
        from thermal_withstand import PHASE, material_row
        row = material_row(e, PHASE)
        self.put(e, **{k: v for k, v in row.items() if k not in ("scope", "id")})

    def voltage_drop(self, e, upstream, load, system, volts, setting, dc_return):
        d = e.get("data", {})
        length, area = number(d, "length"), number(d, "area")
        rho, x = number(d, "rho"), number(d, "x_ohm_km", zero=True)
        # With strictly resistive AC loads, Q is zero and X does not enter
        # the longitudinal drop unless an existing unknown-PF current exists.
        need_x = system != "DC" and (load.kvar > 0 or load.existing > 0)
        path_drop = delta = None
        if (
            dc_return is not False
            and not load.missing
            and length
            and area
            and rho
            and (not need_x or x is not None)
        ):
            r = rho * length / area
            x = 0 if system == "DC" else (x or 0) * length / 1000
            line_factor = 1 if system == "AC3" else 2
            delta = line_factor * (load.kw * r + load.kvar * x) * 100000 / volts / volts
            current_factor = sqrt(3) if system == "AC3" else 2
            delta += current_factor * load.existing * hypot(r, x) * 100 / volts
            delta = delta if isfinite(delta) else None
            if (
                upstream is not None
                and delta is not None
                and isfinite(upstream + delta)
            ):
                path_drop = upstream + delta
        limit = number(d, "drop_limit", zero=True)
        source = ref(d, "drop_ref")
        if path_drop is None and system == "DC":
            status = "pending"
            detail = ("DC-modellen forutsetter like tur- og returledere. Mateveien har annen retur."
                      if dc_return is False else "Krever last- og kabeldata på hele mateveien.")
        elif path_drop is None:
            status, detail = (
                "pending",
                "Krever last- og kabeldata på hele mateveien. Angi reaktans ved reaktiv eller ukjent effektfaktor.",
            )
        elif limit is None or not source:
            status, detail = (
                "pending",
                f"Samlet spenningsfall {fmt(path_drop, 3)} %. Angi prosentgrense og kravreferanse.",
            )
        else:
            status = "pass" if path_drop <= limit else "fail"
            detail = f"Samlet spenningsfall {fmt(path_drop, 3)} %, grense {fmt(limit)} %. {source}"
        local_v = delta * volts / 100 if delta is not None else None
        total_v = path_drop * volts / 100 if path_drop is not None else None
        if delta is not None:
            detail = (
                f"Strekning {fmt(local_v, 3)} V ({fmt(delta, 3)} %), ved Un {fmt(volts)} V. "
                + detail
            )
        if total_v is not None:
            detail += f" Totalt {fmt(total_v, 3)} V."
        dc_values = {}
        if system == "DC":
            # Retain the nominal-current approximation. A voltage boost changes the
            # receiving voltage, not the physical drop or the project's drop limit.
            end = setting - total_v if setting and total_v is not None else None
            dc_values.update(source_voltage_v=setting, end_voltage_v=end, dc_return_confirmed=dc_return)
            if dc_return is None:
                status = "pending"
                detail += " Anslag med like tur- og returledere. Bekreft returveien i alle kabler."
            if not setting:
                status = "pending"
                detail += " Kontroller innstilt spenning."
            elif end is not None:
                detail += f" Uinn {fmt(setting, 3)} V. Endespenning {fmt(end, 3)} V ved Ib."
                if end <= 0:
                    status = "fail"
                    detail += " Spenningsfallet er minst lik kildespenningen. Kontroller driftsgrunnlaget."
        loss = None
        # The general AC baseline is an upper bound when its power factor is unknown.
        # Its arithmetic sum with the modeled demand is not a physical RMS current.
        if not load.missing and (not load.existing or system == "DC"):
            current = load.amps(volts, sqrt(3) if system == "AC3" else 1)
            if system == "AC3":
                loss = cable_loss_kw(d, (current,) * 3)
            elif system == "DC":
                if d.get("dc_return_path") == "equal":
                    loss = cable_loss_kw(d, (current, current))
            elif not any(d.get(key) for key in ("neutral_area", "neutral_rho", "neutral_x_ohm_km")):
                # The scalar AC1 model uses two equal current-carrying conductors.
                # An independently specified neutral requires a resolved conductor pair.
                loss = cable_loss_kw(d, (current, current))
        self.put(
            e,
            "drop",
            "Spenningsfall fra mating",
            status,
            detail,
            actual=path_drop,
            limit=limit,
            segment_drop_v=local_v,
            segment_drop_pct=delta,
            total_drop_v=total_v,
            total_drop_pct=path_drop,
            nominal_voltage=volts,
            drop_system=system,
            cable_loss_kw=loss,
            **dc_values,
        )
        if d.get("drop_override") not in (None, ""):
            chosen = number(d, "drop_override", zero=True)
            reason = ref(d, "drop_reason")
            if (
                path_drop is None
                or limit is None
                or not source
                or chosen is None
                or not reason
                or system == "DC" and (dc_return is not True or not setting)
            ):
                self.put(
                    e,
                    "drop",
                    "Spenningsfall · prosjektkrav",
                    "pending",
                    "Krever beregnet spenningsfall, referansekrav, prosjektgrense og begrunnelse.",
                )
            else:
                self.put(
                    e,
                    "drop",
                    "Spenningsfall · prosjektkrav",
                    "pass" if path_drop <= chosen and (system != "DC" or setting > total_v) else "fail",
                    f"Samlet spenningsfall {fmt(path_drop, 3)} %, prosjektgrense {fmt(chosen)} %. {reason}",
                    actual=path_drop,
                    limit=chosen,
                )
        return path_drop

    def fault(self, e, root, upstream_loop, setting):
        d, supply = e.get("data", {}), root.get("data", {})
        length, area = number(d, "length"), number(d, "area")
        rho = number(d, "dc_rho_max")
        rloop = None
        if upstream_loop is not None and length and area and rho:
            rloop = upstream_loop + 2 * length * rho / area
        umin, rmax = number(supply, "dc_umin"), number(supply, "dc_rmax")
        source = ref(supply, "dc_ref")
        if rloop is None or not umin or not setting or umin > setting or not rmax or not source:
            self.put(
                e,
                "fault",
                "Modellert DC-endefeil",
                "pending",
                "Krever dokumentert resistiv kilde (Umin ≤ Uinn, Rmax) og maksimal varm resistivitet, tverrsnitt og lengde på alle kabler.",
            )
            return rloop, None
        current = umin / (rmax + rloop)
        if not isfinite(current) or current <= 0:
            self.put(
                e,
                "fault",
                "Modellert DC-endefeil",
                "pending",
                "Inndata overskrider beregningsområdet.",
            )
            return rloop, None
        self.put(
            e,
            "fault",
            "Modellert DC-endefeil",
            "pass",
            f"{fmt(umin)} V / ({fmt(rmax, 5)} + {fmt(rloop, 5)}) Ω = {fmt(current)} A. "
            f"Metallisk topolet feil, like frem- og returledere. {source}",
            actual=current,
            loop_r_ohm=rmax + rloop,
            loop_x_ohm=0,
            min_loop_voltage_v=umin,
            fault_type="DC",
            source_reference=source,
        )
        return rloop, current

    def clearing_time(self, e, breaker, fault, system):
        d = e.get("data", {})
        actual = number(d, "time")
        actual_ref = ref(d, "time_ref")
        b = breaker.get("data", {}) if breaker else {}
        trip_a, trip_s, trip_ref = (
            number(b, "trip_a"),
            number(b, "trip_s"),
            ref(b, "trip_ref"),
        )
        external = d.get("time") not in (None, "") or bool(actual_ref)
        explanation = ""
        if (
            not external
            and system == "DC"
            and fault is not None
            and trip_a
            and trip_s
            and trip_ref
        ):
            if fault >= trip_a:
                actual, actual_ref = trip_s, trip_ref
                explanation = (
                    f"Feilstrøm {fmt(fault)} A når garantert DC-punkt {fmt(trip_a)} A. "
                )
            else:
                explanation = f"Feilstrøm {fmt(fault)} A er lavere enn garantert terskel {fmt(trip_a)} A. "
        base = number(d, "time_limit")
        rule = ref(d, "time_rule_ref")
        override = d.get("time_override") not in (None, "")
        target = number(d, "time_override") if override else base
        reason = ref(d, "time_reason")
        if actual is None or not actual_ref:
            self.put(
                e,
                "time",
                "Utkoblingstid · særskilt tidsgrunnlag" if system in ("AC1", "AC3") else "Utkoblingstid",
                "pending",
                (f"Oppgi øvre total brytetid for valgt feil ({d.get('time_fault_kind') or 'velg feiltype'}), "
                 "vern og driftsbilde ved bruk av eksternt tidsgrunnlag. "
                 "Kortslutning ved kursenden har egne automatiske resultater."
                 if system in ("AC1", "AC3") else
                 explanation + "Mangler dokumentert øvre total brytetid for denne feilen."),
            )
            return
        if not base or not rule:
            self.put(
                e,
                "time",
                "Utkoblingstid",
                "pending",
                f"Dokumentert tid {fmt(actual, 4)} s. Angi referansetid og kravreferanse.",
            )
            return
        label = "Utkoblingstid · referansekrav"
        detail = f"Øvre brytetid {fmt(actual, 4)} s ({actual_ref}). Grense {fmt(base, 4)} s ({rule})."
        self.put(
            e,
            "time",
            label,
            "pass" if actual <= base else "fail",
            explanation + detail,
            actual=actual,
            limit=base,
        )
        if override:
            if not target or not reason:
                self.put(
                    e,
                    "time",
                    "Utkoblingstid · prosjektkrav",
                    "pending",
                    "Angi positiv prosjektgrense og begrunnelse for overstyring.",
                )
            else:
                self.put(
                    e,
                    "time",
                    "Utkoblingstid · prosjektkrav",
                    "pass" if actual <= target else "fail",
                    f"Øvre brytetid {fmt(actual, 4)} s mot {fmt(target, 4)} s. Begrunnelse: {reason}",
                    actual=actual,
                    limit=target,
                )


def analyze(project):
    """Return per-object results. Blank electrical properties are valid input."""
    return Checks(project).run()
