"""Run deterministic fault, phase-current and protection sweeps on synthetic drawings."""

import argparse
from cmath import rect
from collections import Counter
from copy import deepcopy
from functools import partial
from itertools import product
import json
from math import acos, isclose, isfinite, pi, sqrt
from pathlib import Path
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engineering import evaluate
from equipment_library import supplied_profiles


PHASES = tuple(rect(1, -2 * pi * index / 3) for index in range(3))
PAIRS = ((0, 1), (1, 2), (2, 0))
PAIR_NAMES = ("L1-L2", "L2-L3", "L3-L1")
SUITES = ("radial", "radial_variant", "pickup")


class MissingRow(Exception):
    """Stop dependent comparisons when the expected result row is ambiguous."""


class Scenario:
    def __init__(self, counts):
        self.counts = counts
        self.discrepancies = []

    def verify(self, check, observed, expected, **target):
        self.counts[check] += 1
        if isinstance(expected, float):
            matches = (
                isinstance(observed, (int, float))
                and not isinstance(observed, bool)
                and isclose(observed, expected, rel_tol=1e-10, abs_tol=1e-9)
            )
        else:
            matches = observed == expected
        if not matches:
            self.record(check, expected, observed, target)

    def record(self, check, expected, observed, target):
        self.discrepancies.append(dict(check=check, target=target, expected=expected, observed=observed))

    def row(self, rows, uid, key, **fields):
        matches = [
            row for row in rows
            if row["id"] == uid and row["key"] == key
            and all(row.get(field) == value for field, value in fields.items())
        ]
        if len(matches) != 1:
            self.record(
                "unique result row", 1, dict(count=len(matches), rows=matches),
                dict(id=uid, key=key, **fields),
            )
            raise MissingRow
        return matches[0]


class Sweep:
    def __init__(self, suites=SUITES):
        self.checks = Counter()
        self.suites = {suite: Counter(scenarios=0, passed=0, failed=0) for suite in suites}
        self.failures = []

    def run(self, suite, scenario_id, inputs, project, verify):
        totals = self.suites[suite]
        totals["scenarios"] += 1
        scenario = Scenario(self.checks)
        model = deepcopy(project)
        try:
            rows = evaluate(model)
            verify(scenario, rows, model)
        except MissingRow:
            pass
        except Exception as error:
            scenario.record(
                "evaluation or comparison", "completed",
                dict(error_type=type(error).__name__, message=str(error), traceback=traceback.format_exc()),
                {},
            )
        if scenario.discrepancies:
            totals["failed"] += 1
            self.failures.append(dict(
                scenario_id=scenario_id, suite=suite, inputs=inputs, project=project,
                discrepancies=scenario.discrepancies,
            ))
        else:
            totals["passed"] += 1

    def report(self):
        counts = sum(self.suites.values(), Counter())
        return dict(
            schema_version=1,
            summary=dict(
                status="fail" if self.failures else "pass",
                scenarios=sum(totals["scenarios"] for totals in self.suites.values()),
                passed=counts["passed"],
                failed=counts["failed"],
                comparisons=self.checks.total(),
                discrepancies=sum(len(failure["discrepancies"]) for failure in self.failures),
                by_suite=self.suites,
                by_check=self.checks,
            ),
            failures=self.failures,
        )


def node(uid, kind, **data):
    return dict(id=uid, name=uid, kind=kind, x=0, y=0, data=data)


def edge(uid, parent, target, kind="wire", **data):
    return dict(id=uid, source=parent, target=target, data=dict(kind=kind, **data))


def study(voltage, z_three, z_pair, c_min):
    return dict(
        frequency=60, earthing="IT", network_neutral="none", network_secondary="D",
        ac_fault_mode="single_source", ac_fault_ref="Synthetic positive-sequence equivalent",
        ac_cmin=c_min, ac_cmax=1.05, ac_r_max=z_three.real, ac_x_max=z_three.imag,
        ac_r_min=z_three.real * .8, ac_x_min=z_three.imag * .8,
        loop_kind="LL", loop_source_ref="Synthetic metallic loop equivalent",
        loop_u=voltage, loop_cmin=c_min, loop_cmax=1.05,
        loop_r_max=z_pair.real, loop_x_max=z_pair.imag,
        loop_r_min=z_pair.real * .75, loop_x_min=z_pair.imag * .75,
    )


def cable(uid, parent, target, length, impedance, **data):
    resistance, reactance = impedance.real, impedance.imag
    return edge(
        uid, parent, target, "cable", length=length, area=6, rho=resistance * 6 / 1000,
        x_ohm_km=reactance, ac_r_hot=resistance, ac_r_cold=.7 * resistance,
        ac_cable_ref="Synthetic per-conductor impedance", loop_kind="LL",
        loop_ref="Synthetic complete pair impedance", loop_r_hot=2 * resistance,
        loop_r_cold=1.4 * resistance, loop_x=2 * reactance,
        drop_limit=20, drop_ref="Synthetic drop limit", **data,
    )


def phasors(power, pf, voltage, pair=None):
    current = rect(1000 * power / (voltage * pf), -acos(pf))
    if pair is None:
        return [current * phase / sqrt(3) for phase in PHASES]
    first, second = pair
    current *= (PHASES[first] - PHASES[second]) / sqrt(3)
    result = [0j] * 3
    result[first], result[second] = current, -current
    return result


def longitudinal_drop(currents, impedance, pair):
    first, second = pair
    axis = (PHASES[first] - PHASES[second]) / sqrt(3)
    return ((currents[first] - currents[second]) * impedance * axis.conjugate()).real


def radial_project(impedance_case, pair_name, pf, length, device):
    c_primary, c_secondary = .87 + .02 * impedance_case, .91 + .01 * impedance_case
    scale = 1 + impedance_case / 3
    primary_three = (.02 + .015j) * scale
    primary_pair = (.09 + .045j) * scale
    secondary_three = (.31 + .1j) * scale
    secondary_pair = (.23 + .12j) * scale
    primary = study(690, primary_three, primary_pair, c_primary)
    primary.update(system="AC3", voltage=690, source_type="network")
    secondary_study = study(230, secondary_three, secondary_pair, c_secondary)
    transformer = {
        key: value for key, value in secondary_study.items() if key.startswith(("ac_", "loop_"))
    }
    transformer.update(
        output_network_neutral="none", output_network_secondary="D", output_system="AC3",
        output_voltage=230, output_earthing="IT", output_ref="Synthetic secondary equivalent",
        efficiency=.94, input_pf=.89, input_ref="Synthetic efficiency",
    )
    routes = (
        ("FEED", "Q0", "B", length, 1.6 + .12j),
        ("OTHER", "B", "Y", 1.2 * length, 2.8 + .14j),
        ("TRANS", "B", "T", .7 * length, 2.3 + .12j),
        ("SEC", "Q2", "C", .8 * length, 3.9 + .1j),
        ("TAIL", "C", "A", 1.1 * length, 9.64 + .129j),
        ("SPUR", "C", "D", .55 * length, 3.9 + .1j),
        ("FULL", "T", "E", .2 * length, 3.9 + .1j),
    )
    project = dict(
        settings={},
        nodes=[
            node("G", "source", **primary),
            node("Q0", "breaker", poles=3, rating=250),
            node("B", "board", capacity=250, existing_a=0),
            node("T", "transformer", **transformer),
            node("Y", "load", kw=7, pf=pf, phase=pair_name),
            node("Q2", "breaker", **deepcopy(device)),
            node("C", "board", capacity=50, existing_a=0),
            node("A", "load", kw=2.6, pf=.82, phase=pair_name),
            node("D", "load", kw=1.4, pf=pf),
            node("E", "load", kw=1.8, pf=.7),
        ],
        edges=[edge("G-Q0", "G", "Q0"), edge("T-Q2", "T", "Q2")]
        + [cable(*route) for route in routes],
    )
    segment_z = {uid: z * length_m / 1000 for uid, _, _, length_m, z in routes}
    return project, segment_z, (
        (690, c_primary, primary_three, primary_pair, "G"),
        (230, c_secondary, secondary_three, secondary_pair, "@output:T"),
    )


def verify_radial(project, segment_z, sources, pair, pf, scenario, rows, model):
    scenario.verify("project unchanged", model, project)
    path_segments = (
        ("FEED", ("FEED",), 0, "Q0", True),
        ("OTHER", ("FEED", "OTHER"), 0, "Q0", False),
        ("TRANS", ("FEED", "TRANS"), 0, "Q0", True),
        ("SEC", ("SEC",), 1, "Q2", False),
        ("TAIL", ("SEC", "TAIL"), 1, "Q2", False),
        ("SPUR", ("SEC", "SPUR"), 1, "Q2", False),
        ("FULL", ("FULL",), 1, None, True),
    )
    for uid, path, source_index, device, three_phase in path_segments:
        voltage, factor, z_three, z_pair, source = sources[source_index]
        cable_z = sum(segment_z[segment] for segment in path)
        result = scenario.row(rows, uid, "endpoint_protection", fault_type="LL")
        scenario.verify("LL minimum A", result.get("ik_min_a"), factor * voltage / abs(z_pair + 2 * cable_z), id=uid)
        scenario.verify("LL confirmed", result.get("connection_confirmed"), True, id=uid)
        scenario.verify("LL source factor", result.get("minimum_voltage_factor"), factor, id=uid)
        scenario.verify("LL source routing", result.get("source_node_id"), source, id=uid)
        scenario.verify("LL device routing", result.get("device_id"), device, id=uid)
        ac = scenario.row(rows, uid, "ac_fault")
        status = "calculated" if three_phase else "skipped"
        scenario.verify("3P applicability", ac.get("status"), status, id=uid)
        if three_phase:
            three = scenario.row(rows, uid, "endpoint_protection", fault_type="3P")
            expected = factor * voltage / (sqrt(3) * abs(z_three + cable_z))
            scenario.verify("3P minimum A", three.get("ik_min_a"), expected, id=uid)
        else:
            scenario.verify("3P no leakage", ac.get("prospective_ka"), None, id=uid)

    ln_reported = any(row.get("fault_type") == "LN" and row["key"] == "endpoint_protection" for row in rows)
    scenario.verify("IT prevents LN mode", ln_reported, False)
    voltage = scenario.row(rows, "Q2", "protection_voltage")
    scenario.verify("230 V product voltage", voltage.get("actual"), 230.0, id="Q2")
    tail = scenario.row(rows, "TAIL", "endpoint_protection", fault_type="LL")
    scenario.verify("external matching total time", tail.get("time_status"), "pass", id="TAIL")
    scenario.verify("external matching total seconds", tail.get("upper_s"), .06, id="TAIL")
    scenario.verify("no product pickup from 230 V LL", tail.get("pickup_status"), "pending", id="TAIL")

    other_current = phasors(7, pf, 690, pair)
    transformer_current = phasors((2.6 + 1.4 + 1.8) / .94, .89, 690)
    primary_current = [a + b for a, b in zip(other_current, transformer_current)]
    tail_current = phasors(2.6, .82, 230, pair)
    spur_current = phasors(1.4, pf, 230, pair)
    secondary_current = [a + b for a, b in zip(tail_current, spur_current)]
    for uid, currents in (
        ("B", primary_current), ("C", secondary_current), ("A", tail_current), ("D", spur_current),
    ):
        key = "capacity" if uid in ("B", "C") else "load"
        row = scenario.row(rows, uid, key)
        for phase, current in zip(("L1", "L2", "L3"), currents):
            observed = (row.get("phase_currents_a") or {}).get(phase)
            scenario.verify("phase magnitude A", observed, abs(current), id=uid, phase=phase)
        scenario.verify("IT no neutral current", row.get("neutral_a"), 0.0, id=uid)
    for uid, parent, currents, upstream in (
        ("OTHER", "FEED", other_current, primary_current),
        ("TAIL", "SEC", tail_current, secondary_current),
        ("SPUR", "SEC", spur_current, secondary_current),
    ):
        local_drop = longitudinal_drop(currents, segment_z[uid], pair)
        upstream_drop = longitudinal_drop(upstream, segment_z[parent], pair)
        observed = scenario.row(rows, uid, "drop").get("total_drop_v")
        scenario.verify("cumulative drop V", observed, upstream_drop + local_drop, id=uid)


def verify_variant(name, expected_status, expected_current, primary_current, scenario, rows, _model):
    outcome = scenario.row(rows, "TAIL", "endpoint_protection")
    scenario.verify(f"{name} time gating", outcome.get("status"), expected_status, id="TAIL")
    scenario.verify(f"{name} current gating", outcome.get("ik_min_a"), expected_current, id="TAIL")
    if name != "disable_loop_check":
        primary = scenario.row(rows, "OTHER", "endpoint_protection", fault_type="LL")
        scenario.verify(f"{name} primary isolated", primary.get("ik_min_a"), primary_current, id="OTHER")


def radial_trials(sweep, device):
    for impedance_case, pair_index, pf, length in product(range(3), range(3), (1, .91, .73), (7, 33, 155, 360)):
        pair_name = PAIR_NAMES[pair_index]
        project, segment_z, sources = radial_project(impedance_case, pair_name, pf, length, device)
        secondary_v, secondary_c, _, secondary_z, _ = sources[1]
        tail_minimum = secondary_c * secondary_v / abs(secondary_z + 2 * (segment_z["SEC"] + segment_z["TAIL"]))
        tail = next(item["data"] for item in project["edges"] if item["id"] == "TAIL")
        tail.update(
            time=.06, time_ref="Synthetic point", time_fault_kind="LL", time_device_id="Q2",
            time_case="Normal", time_limit=.08, time_rule_ref="Synthetic LL criterion",
            time_fault_a=tail_minimum,
        )
        inputs = dict(impedance_case=impedance_case, phase_pair=pair_name, power_factor=pf, length_m=length)
        uid = f"radial-z{impedance_case}-{pair_name}-pf{pf}-m{length}"
        sweep.run(
            "radial", uid, inputs, project,
            partial(verify_radial, project, segment_z, sources, PAIRS[pair_index], pf),
        )
        if length != 33:
            continue

        variants = (
            ("open_secondary", "settings", None, dict(scenario="Isolate", scenarios={"Isolate": {"Q2": "open"}}), "skipped"),
            ("disable_loop_check", "settings", None, dict(disabled_checks=["loop_fault"]), "pending"),
            ("wrong_loop_voltage", "nodes", "T", dict(loop_u=690), "pending"),
            ("wrong_time_case", "edges", "TAIL", dict(time_case="Isolate"), "pending"),
            ("conflicting_pair", "nodes", "D", dict(phase=PAIR_NAMES[(pair_index + 1) % 3]), "pending"),
            ("bad_transformer_frequency", "nodes", "T", dict(output_frequency=50), "pending"),
            ("one_protective_pole", "nodes", "Q2", dict(poles=1), "pending"),
        )
        primary_v, primary_c, _, primary_z, _ = sources[0]
        other_minimum = primary_c * primary_v / abs(primary_z + 2 * (segment_z["FEED"] + segment_z["OTHER"]))
        for name, scope, target, changes, expected_status in variants:
            variant = deepcopy(project)
            data = (
                next(item["data"] for item in variant[scope] if item["id"] == target)
                if target else variant[scope]
            )
            data.update(changes)
            case_inputs = dict(inputs, mutation=dict(name=name, scope=scope, id=target, values=changes))
            expected_current = tail_minimum if name == "wrong_time_case" else None
            sweep.run(
                "radial_variant", f"{uid}-{name}", case_inputs, variant,
                partial(verify_variant, name, expected_status, expected_current, other_minimum),
            )


def verify_pickup(amps, voltage, deadline, scenario, rows, _model):
    end = scenario.row(rows, "RUN", "endpoint_protection", fault_type="3P")
    scenario.verify("pickup study current A", end.get("ik_min_a"), float(amps), id="RUN")
    within_rating = voltage <= 690
    # Published definite-time plateaus with the configured MicroLogic settings.
    seconds = {7000: .32, 12000: .08}.get(amps) if within_rating else None
    scenario.verify("690 V product timing", end.get("upper_s"), seconds, id="RUN")
    scenario.verify("690 V product pickup", end.get("pickup_status"), "pass" if seconds else "pending", id="RUN")
    status = "pass" if seconds and seconds <= deadline else "pending"
    scenario.verify("690 V product criterion", end.get("time_status"), status, id="RUN")
    voltage_row = scenario.row(rows, "Q", "protection_voltage")
    scenario.verify("690 V product voltage criterion", voltage_row.get("status"), "pass" if within_rating else "fail", id="Q")


def pickup_trials(sweep, profile):
    device = dict(
        profile, ir_a=1000, tr_s=16, isd_a=5000, ii_a=10000, short_delay_s=.3, short_i2t="off",
        max_operating_ac_v=690, max_operating_ac_ref="Synthetic upper operating voltage",
    )
    for amps, voltage, hz, deadline in product(
        (5000, 7000, 10000, 12000, 19500), (660, 690, 691), (50, 60), (.07, .1, .4),
    ):
        factor, length_km = .92, .003
        cable_impedance = 1 + .25j
        # Choose a source with the same impedance angle as this cable so the
        # complex sum gives the independently prescribed far-end current.
        required_magnitude = factor * voltage / (sqrt(3) * amps)
        source_impedance = required_magnitude * cable_impedance / abs(cable_impedance) - length_km * cable_impedance
        supply = study(voltage, source_impedance, 2 * source_impedance, factor)
        supply.update(frequency=hz, system="AC3", voltage=voltage, source_type="network")
        project = dict(
            settings={},
            nodes=[node("S", "source", **supply), node("Q", "breaker", **device), node("L", "load", kw=300, pf=.8)],
            edges=[
                edge("W", "S", "Q"),
                cable(
                    "RUN", "Q", "L", 1000 * length_km, cable_impedance,
                    endpoint_time_limit=deadline, endpoint_time_ref="Synthetic upper total time",
                ),
            ],
        )
        inputs = dict(target_current_a=amps, voltage_v=voltage, frequency_hz=hz, limit_s=deadline)
        uid = f"pickup-{amps}A-{voltage}V-{hz}Hz-{deadline}s"
        sweep.run("pickup", uid, inputs, project, partial(verify_pickup, amps, voltage, deadline))


def json_safe(value):
    """Preserve even invalid numeric results in the failure report."""
    if isinstance(value, float) and not isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [json_safe(item) for item in value]
    return value


def write_report(sweep, output):
    report = sweep.report()
    serialized = json.dumps(json_safe(report), indent=2, ensure_ascii=True, allow_nan=False) + "\n"
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(serialized, encoding="utf-8")
    else:
        sys.stdout.write(serialized)
    return int(bool(report["failures"]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the JSON report to this path (default: stdout).")
    args = parser.parse_args(argv)

    profiles = {item["data"].get("order_code"): item["data"] for item in supplied_profiles()}
    sweep = Sweep()
    radial_trials(sweep, profiles["2CDS252001R0164"])
    pickup_trials(sweep, profiles["C100N350FM"])
    return write_report(sweep, args.output)


if __name__ == "__main__":
    raise SystemExit(main())
