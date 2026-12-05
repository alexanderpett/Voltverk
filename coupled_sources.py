"""Balanced positive-sequence networks with multiple sources or parallel paths.

Complex RMS quantities per phase, in SI units. Ideal connections represent
one electrical bus. Source Norton equivalents and cable series admittances
form Y. For a bolted three-phase fault at f, Zf is column f of inv(Y):
If = V0[f] / Zf[f] and Vfault = V0 - If * Zf. The operating equivalent for
open-load circulation is a separate data set.
"""
from cmath import rect
from math import isfinite, radians, sqrt

from engine import fmt, number, ref


class Missing(ValueError):
    """Missing model, scope or numerical qualification."""


def _finite(z):
    return isfinite(z.real) and isfinite(z.imag) and isfinite(abs(z))


def _explicit_negative(d, key):
    try:
        return float(str(d.get(key)).strip().replace(",", ".")) < 0
    except (ValueError, TypeError, OverflowError):
        return False


def _angle(d):
    try:
        value = float(str(d.get("mesh_op_angle")).strip().replace(",", "."))
    except (TypeError, ValueError, OverflowError):
        return None
    return value if isfinite(value) and -360 <= value <= 360 else None


def _label(obj):
    return str(obj.get("name") or obj["id"])


def _row(obj, key, title, status, detail, **values):
    return dict(scope="edge" if "source" in obj else "node", id=obj["id"],
                key=key, title=title, status=status, detail=detail, **values)


def _bus_numbers(nodes, edges):
    parent = {n["id"]: n["id"] for n in nodes}

    def bus(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for e in edges:
        if e["data"].get("kind") == "wire":
            parent[bus(e["source"])] = bus(e["target"])
    roots = {n["id"]: bus(n["id"]) for n in nodes}
    mapping = {i: pos for pos, i in enumerate(dict.fromkeys(roots.values()))}
    return {i: mapping[b] for i, b in roots.items()}


def _electrical_scope(nodes, edges, sources, basis):
    if not sources:
        raise Missing("Mangler identifisert mating til det sammenkoblede nettet.")
    for n in nodes:
        if n["kind"] in ("vfd", "ups", "inverter", "transformer"):
            raise Missing(f"{_label(n)} har en omformingsgrense. Modellen trenger et eget "
                          "ekvivalentnett på samme spenningsnivå for den aktuelle siden.")
    volts = number(sources[0]["data"], "voltage")
    hz = number(sources[0]["data"], "frequency")
    for n in sources:
        d = n["data"]
        if d.get("system") != "AC3" or not number(d, "voltage") or not number(d, "frequency"):
            raise Missing(f"{_label(n)}: oppgi AC3, linjespenning og frekvens på hver aktiv mating.")
        if number(d, "voltage") != volts or number(d, "frequency") != hz:
            raise Missing(f"{_label(n)}: aktiv kilde har en annen spenning eller frekvens. "
                          "Modellen forutsetter ett synkront trefasenett på samme spenningsnivå.")
    for obj in [*nodes, *edges]:
        scope = "edge" if "source" in obj else "node"
        d = obj["data"]
        effective = basis.get((scope, obj["id"]), {})
        for key, expected in (("system", "AC3"), ("voltage", volts), ("frequency", hz)):
            # The project default is not an extra physical constraint on an
            # ordinary terminal. Validate local/branch declarations explicitly.
            own = effective.get("_sources", {}).get(key) not in (None, "", "Prosjekt")
            declared = effective.get(key) if own else d.get(key)
            if d.get("inherit_settings") is False and key in ("system", "voltage") and not declared:
                raise Missing(f"{_label(obj)}: arv er av. Oppgi system og spenning lokalt.")
            if declared not in (None, ""):
                value = declared if key == "system" else number({key: declared}, key)
                if value != expected:
                    raise Missing(f"{_label(obj)}: lokalt {key} avviker fra aktivt trefasenett.")
        if d.get("phase") not in (None, "", "ABC"):
            raise Missing(f"{_label(obj)}: énfasegren eller ukjent fasetilkobling. "
                          "Nettanalysen krever trefasetilkoblinger på hele det sammenkoblede området.")
    return volts, hz


def _source_model(node, case, volts):
    d = node["data"]
    x_key = {"open": "mesh_op_x", "max": "ac_x_min", "min": "ac_x_max"}[case]
    if _explicit_negative(d, x_key):
        raise Missing(f"{_label(node)}: negativ X betyr kapasitiv kildeekvivalent. "
                      "Den passive positivfølgemodellen støtter R ≥ 0 og induktiv X ≥ 0.")
    if case == "open":
        r = number(d, "mesh_op_r", zero=True)
        x = number(d, "mesh_op_x", zero=True)
        emf = number(d, "mesh_op_e")
        angle = _angle(d)
        doc = ref(d, "mesh_op_ref")
        if not doc or None in (r, x, emf, angle) or not (r or x):
            raise Missing(f"{_label(node)}: oppgi stasjonær kilde-R og -X (Ω), intern "
                          "linjespenning (V), felles vinkelreferanse (°) og dokumentert "
                          "tomgangsmodell under Parallelle kilder.")
        return complex(r, x), rect(emf / sqrt(3), radians(angle)), doc
    doc = ref(d, "mesh_source_ref")
    if not doc or not ref(d, "ac_fault_ref"):
        raise Missing(f"{_label(node)}: oppgi kildegrunnlag for 3P og referanse under "
                      "Parallelle kilder for selvstendig positivfølgeekvivalent, synkrone, "
                      "likefasede indre spenninger og bidrag i begge feiltilfellene.")
    if d.get("ac_source_un") not in (None, "") and number(d, "ac_source_un") != volts:
        raise Missing(f"{_label(node)}: feilgrunnlaget gjelder en annen nominell spenning.")
    greatest = case == "max"
    suffix = "min" if greatest else "max"
    r = number(d, "ac_r_" + suffix, zero=True)
    x = number(d, "ac_x_" + suffix, zero=True)
    c = number(d, "ac_c" + case)
    if None in (r, x, c) or not (r or x):
        raise Missing(f"{_label(node)}: oppgi R{suffix}, X{suffix} per fase i Ω og positiv c{case}.")
    c_lo, c_hi = number(d, "ac_cmin"), number(d, "ac_cmax")
    if c_lo and c_hi and c_lo > c_hi:
        raise Missing(f"{_label(node)}: cmin er større enn cmax.")
    return complex(r, x), volts * c / sqrt(3), f"{ref(d, 'ac_fault_ref')} · {doc}"


def _line_model(e, case):
    d = e["data"]
    if _explicit_negative(d, "x_ohm_km"):
        raise Missing(f"{_label(e)}: kapasitiv seriekompensering trenger en egen nettmodell.")
    x = number(d, "x_ohm_km", zero=True)
    length = number(d, "length")
    cold = number(d, "ac_r_cold", zero=True)
    hot = number(d, "ac_r_hot", zero=True)
    if None not in (cold, hot) and cold > hot:
        raise Missing(f"{_label(e)}: kald ledermotstand er større enn varm ledermotstand.")
    if case == "open":
        r = number(d, "mesh_op_r_km", zero=True)
        if r is None and cold is not None and hot == cold and d.get("mesh_op_r_km") in (None, ""):
            r = cold
        condition = "stasjonær ledermotstand ved parallelle kilder"
    else:
        r = cold if case == "max" else hot
        condition = "kald ledermotstand" if case == "max" else "varm ledermotstand"
    if None in (r, x, length) or not (r or x) or not ref(d, "ac_cable_ref"):
        raise Missing(f"{_label(e)}: oppgi lengde (m), {condition} og X (Ω/km per fase), "
                      "med kabelreferanse. Bruk intern forbindelse for en ideell samleskinne.")
    return complex(r, x) * (length / 1000)


class Factor:
    """Small dense complex LU with partial pivoting, reused across faults."""

    def __init__(self, matrix):
        n = len(matrix)
        a = self.a = [row[:] for row in matrix]
        self.swaps = []
        scale = max(abs(v) for row in a for v in row)
        if not isfinite(scale) or scale == 0:
            raise Missing("Numerisk ugyldig admittansmatrise.")
        for i in range(n):
            pivot = max(range(i, n), key=lambda j: abs(a[j][i]))
            if abs(a[pivot][i]) <= 1e-13 * scale:
                raise Missing("Impedansnettet er singulært eller numerisk dårlig bestemt. "
                              "Kontroller svært ulike impedanser og flytende knutepunkter.")
            self.swaps.append(pivot)
            if pivot != i:
                a[i], a[pivot] = a[pivot], a[i]
            for j in range(i + 1, n):
                mult = a[j][i] / a[i][i]
                a[j][i] = mult
                if mult:
                    for k in range(i + 1, n):
                        a[j][k] -= mult * a[i][k]

    def solve(self, rhs):
        b = rhs[:]
        n = len(b)
        for i, j in enumerate(self.swaps):
            b[i], b[j] = b[j], b[i]
        for i in range(n):
            b[i] -= sum(self.a[i][j] * b[j] for j in range(i))
        for i in reversed(range(n)):
            b[i] = (b[i] - sum(self.a[i][j] * b[j] for j in range(i + 1, n))) / self.a[i][i]
        if not all(_finite(v) for v in b):
            raise Missing("Resultatet ligger utenfor numerisk beregningsområde.")
        return b


def _case_solution(case, buses, sources, edges, volts):
    n = max(buses.values()) + 1
    if len(sources) * len(buses) > 250_000:
        raise Missing("Området overskrider grensen på 250 000 kildebidrag per feiltilfelle. "
                      "Velg en mindre dokumentert studiegrense.")
    if n > 96:
        raise Missing("Nettanalysen støtter inntil 96 elektrisk forskjellige knutepunkter per "
                      "sammenkoblet område etter sammenslåing av ideelle forbindelser.")
    matrix = [[0j] * n for _ in range(n)]
    rhs = [0j] * n
    models = []
    for obj in sources:
        i = buses[obj["id"]]
        z, emf, doc = _source_model(obj, case, volts)
        matrix[i][i] += 1 / z
        rhs[i] += emf / z
        models.append((obj, i, z, emf, doc))
    branches = []
    for edge in edges:
        i, j = buses[edge["source"]], buses[edge["target"]]
        if edge["data"].get("kind") == "wire":
            continue
        # A cable shorted by an ideal bus has zero terminal voltage.
        if i == j:
            continue
        z = _line_model(edge, case)
        y = 1 / z
        matrix[i][i] += y
        matrix[j][j] += y
        matrix[i][j] -= y
        matrix[j][i] -= y
        branches.append((edge, i, j, z))
    lu = Factor(matrix)
    v = lu.solve(rhs)
    return lu, v, models, branches


def _contributions(models, potentials, expected):
    currents = {}
    for obj, i, z, emf, _ in models:
        cur = (emf - potentials[i]) / z
        if not _finite(cur):
            raise Missing("Kildebidrag ligger utenfor numerisk beregningsområde.")
        currents[obj["id"]] = cur
    # Complex KCL at the boundary: total source injection equals fault current.
    # Relative scaling to source EMF/Z also tolerates round-off at zero flow.
    scale = max(1.0, abs(expected), sum(abs(emf / z) for _, _, z, emf, _ in models))
    if abs(sum(currents.values()) - expected) > 1e-8 * scale:
        raise Missing("Strømbalansen kunne ikke bekreftes numerisk.")
    return currents


def _fault_rows(nodes, buses, case, solved, volts, hz):
    lu, v0, models, branches = solved
    by_bus = {}
    for f in range(len(v0)):
        rhs = [0j] * len(v0)
        rhs[f] = 1
        z = lu.solve(rhs)
        if z[f] == 0:
            raise Missing("Null drivpunktsimpedans; kontroller kilde- og kabelimpedanser.")
        fault = v0[f] / z[f]
        voltage = [v - zj * fault for v, zj in zip(v0, z)]
        currents = _contributions(models, voltage, fault)
        if not _finite(fault) or not abs(fault):
            raise Missing("Feilstrømmen ligger utenfor beregningsområdet.")
        by_bus[f] = fault, currents, z[f]
    results = []
    doc = " / ".join(dict.fromkeys(m[4] for m in models))
    cable_docs = ", ".join(dict.fromkeys(ref(e["data"], "ac_cable_ref") for e, *_ in branches))
    motor_docs = ", ".join(f"{_label(n)}: {ref(n['data'], 'mesh_motor_ref')}"
                           for n in nodes if n["kind"] == "motor")
    evidence = f"Kildegrunnlag: {doc}."
    if cable_docs:
        evidence += f" Kabelgrunnlag: {cable_docs}."
    if motor_docs:
        evidence += f" Utelatte motorbidrag: {motor_docs}."
    for node in nodes:
        fault, inj, zff = by_bus[buses[node["id"]]]
        legs = ", ".join(f"{_label(obj)} {fmt(abs(inj[obj['id']])/1000, 4)} kA"
                         for obj, *_ in models)
        detail = (f"Metallisk trefasefeil ved {_label(node)} i angitt {case}-tilfelle, "
                  f"{fmt(volts)} V / {fmt(hz)} Hz. Symmetrisk initial RMS: "
                  f"{fmt(abs(fault)/1000, 4)} kA. Kildebidrag (vektorsum): {legs}. "
                  f"Drivpunktsimpedans {fmt(zff.real, 7)} + j{fmt(zff.imag, 7)} Ω. "
                  f"{evidence} Stasjonære R+jX-grener ved angitt frekvens, "
                  "uten shuntkapasitans. Støtstrøm og tidsforløp vurderes separat.")
        results.append(_row(node, "mesh_fault_" + case, "Trefasefeil i koblet nett · " + case,
                            "calculated", detail, actual=abs(fault)/1000, unit="kA",
                            fault_case=case, fault_current_a=abs(fault),
                            source_contributions_a={i: abs(a) for i, a in inj.items()},
                            source_phasors_a={i: [a.real, a.imag] for i, a in inj.items()},
                            thevenin_r=zff.real, thevenin_x=zff.imag))
    return results


def _open_rows(solved):
    _, v, models, branches = solved
    currents = _contributions(models, v, 0j)
    rows = []
    for obj, i, _, _, doc in models:
        a = currents[obj["id"]]
        power = 3 * v[i] * a.conjugate() / 1000
        if not _finite(power):
            raise Missing("Kompleks effekt ligger utenfor numerisk beregningsområde.")
        rows.append(_row(obj, "mesh_circulation", "Sirkulasjonsstrøm · tomgang",
                         "calculated", f"Alle eksterne laster frakoblet i denne modellen. "
                         f"Ut fra {_label(obj)}: {fmt(abs(a), 4)} A, "
                         f"{fmt(power.real, 4)} kW og {fmt(power.imag, 4)} kvar, "
                         f"linjespenning {fmt(sqrt(3)*abs(v[i]), 4)} V. Negativ effekt betyr opptak. "
                         f"Stasjonært ekvivalentgrunnlag: {doc}.",
                         actual=abs(a), unit="A", terminal_kw=power.real,
                         terminal_kvar=power.imag, terminal_line_v=sqrt(3)*abs(v[i]),
                         phasor_a=[a.real, a.imag]))
    for e, i, j, z in branches:
        current = (v[i] - v[j]) / z
        if not _finite(current):
            raise Missing("Grenstrøm ligger utenfor numerisk beregningsområde.")
        rows.append(_row(e, "mesh_circulation", "Kabelstrøm · tomgang", "calculated",
                         f"Alle eksterne laster frakoblet. Orientert fra {e['source']} til "
                         f"{e['target']}: {fmt(abs(current), 4)} A. Grunnlag: {ref(e['data'], 'ac_cable_ref')}.",
                         actual=abs(current), unit="A", phasor_a=[current.real, current.imag]))
    return rows


def analyze_group(nodes, edges, source_ids, basis, *, radial=False):
    """Analyze a single energized undirected group, leaving radial checks separate."""
    sources = [n for n in nodes if n["id"] in source_ids]
    try:
        volts, hz = _electrical_scope(nodes, edges, sources, basis)
    except Missing as exc:
        return [_row(obj, "scenario", "Samkjørt nett · modellgrunnlag", "pending", str(exc))
                for obj in [*nodes, *edges]]
    buses = _bus_numbers(nodes, edges)
    rows = []
    for case in ("max", "min", "open"):
        if case == "open" and len(sources) < 2:
            continue
        try:
            if case != "open":
                for node in nodes:
                    if node["kind"] == "motor" and not ref(node["data"], "mesh_motor_ref"):
                        raise Missing(f"{_label(node)}: dokumenter utelatt motorbidrag i begge "
                                      "feiltilfeller, eller modeller bidraget som egen "
                                      "positivfølgekilde ved motorklemmene.")
            solved = _case_solution(case, buses, sources, edges, volts)
            rows.extend(_open_rows(solved) if case == "open"
                        else _fault_rows(nodes, buses, case, solved, volts, hz))
        except (Missing, ArithmeticError) as exc:
            message = str(exc) if isinstance(exc, Missing) else "Impedanser ligger utenfor numerisk beregningsområde."
            targets = sources if case == "open" else nodes
            key = "mesh_circulation" if case == "open" else "mesh_fault_" + case
            title = "Sirkulasjonsstrøm · tomgang" if case == "open" else "Trefasefeil i koblet nett · " + case
            rows.extend(_row(obj, key, title, "pending", message) for obj in targets)
    high = {r["id"]: r["actual"] for r in rows if r["key"] == "mesh_fault_max" and r["status"] == "calculated"}
    low = {r["id"]: r["actual"] for r in rows if r["key"] == "mesh_fault_min" and r["status"] == "calculated"}
    contradictory = {i for i in high.keys() & low.keys() if high[i] < low[i] * (1 - 1e-10)}
    if contradictory:
        rows = [_row({"id": r["id"]}, r["key"], r["title"], "pending",
                     "Oppgitt maks-tilfelle gir lavere feilstrøm enn min-tilfellet ved dette "
                     "punktet. Kontroller kildespenninger, R/X og driftsbilde.")
                if r["id"] in contradictory and r["key"].startswith("mesh_fault_")
                else r for r in rows]
    if radial:
        return rows
    for obj in [*nodes, *edges]:
        rows.append(_row(obj, "mesh_operating", "Lastfordeling og vern i koblet nett", "pending",
                         "Dimensjonerende lastflyt, vernstrøm og utkobling i koblet drift krever "
                         "separat lastflyt- og vernanalyse. Feil ved et knutepunkt og "
                         "sirkulasjon med frakoblet last beskriver hvert sitt tilfelle."))
    return rows
