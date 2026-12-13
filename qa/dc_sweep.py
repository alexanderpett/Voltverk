"""Exercise synthetic DC return paths, source boundaries and documented breaking duty."""

import argparse
from copy import deepcopy
from functools import partial
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from equipment_library import supplied_profiles
from qa.fault_sweep import Sweep, edge, node, write_report


SUITES = ("dc_radial", "dc_variant", "dc_breaking_duty")


def cable(uid, here, there, length, rho, **data):
    return edge(
        uid, here, there, "cable", length=length, dc_rho_max=rho,
        area=6, dc_return_path="equal", **data,
    )


def source_data(voltage, minimum, resistance, reference):
    return dict(
        system="DC", source_type="dc", voltage=voltage,
        dc_umin=minimum, dc_rmax=resistance, dc_ref=reference,
    )


def converter_data(voltage, minimum, resistance):
    return dict(
        output_system="DC", output_voltage=voltage, output_ref="Independent DC backup output",
        input_ref="Documented input power", efficiency=.91, dc_umin=minimum,
        dc_rmax=resistance, dc_ref="Conditional resistive output equivalent",
    )


def protector_data(voltage):
    return dict(
        rating=30, poles=2, operating_system="DC", trip_a=70, trip_s=.12,
        trip_ref="Synthetic sustained-current interval", dc_trip_voltage=voltage,
        dc_trip_max_a=600, dc_connection_ref="Confirmed pole wiring and polarity",
    )


def duration_evidence(device):
    return dict(
        time_source_ref="Qualified >=0.2 s current plateau in normal mode",
        time_case="Normal", time_fault_kind="DC", time_device_id=device,
        endpoint_time_limit=.14, endpoint_time_ref="Synthetic maximum time",
    )


def radial_project(length, rho, offset, source_limit):
    settings = dict(
        scenario="Normal",
        scenarios={"Normal": {}, "C2_open": {"Q2": "open"}, "Reserve": {}},
    )
    primary_resistance, separate_resistance = .10 + offset, .17 + offset
    # The resistive equivalents match the synthetic source bounds into a zero-impedance loop.
    u48, u24 = 43.0, 22.0
    r48, r24 = u48 / source_limit, u24 / (source_limit * .77)
    nodes = [
        node("G", "source", **source_data(110, 96, primary_resistance, "Battery Z")),
        node("GS", "source", **source_data(110, 97, separate_resistance, "Separate battery Z")),
        node("Q0", "breaker", **protector_data(110)),
        node("T", "board", existing_a=0, capacity=60),
        node("C1", "ups", **converter_data(48, u48, r48)),
        node("Q1", "breaker", **protector_data(48)),
        node("B1", "board", existing_a=0, capacity=50),
        node("L1", "load", kw=.3),
        node("C2", "ups", **converter_data(24, u24, r24)),
        node("Q2", "breaker", **protector_data(24)),
        node("L2", "load", kw=.2),
        node("QS", "breaker", **protector_data(110)),
        node("LS", "load", kw=.4),
    ]
    edges = [
        edge("G-Q0", "G", "Q0"),
        cable("F0", "Q0", "T", length, rho, **duration_evidence("Q0")),
        edge("T-C1", "T", "C1"),
        edge("C1-Q1", "C1", "Q1"),
        cable("F1", "Q1", "B1", length * .8, rho, **duration_evidence("Q1")),
        cable("W1", "B1", "L1", length * 1.3, rho, **duration_evidence("Q1")),
        edge("B1-C2", "B1", "C2"),
        edge("C2-Q2", "C2", "Q2"),
        cable("W2", "Q2", "L2", length * 1.1, rho, **duration_evidence("Q2")),
        edge("GS-QS", "GS", "QS"),
        cable("WS", "QS", "LS", length * .9, rho, **duration_evidence("QS")),
    ]
    # Include both hot conductors in each path. Each converter output starts
    # its own source equivalent, independent of the resistance on its input.
    loop_r_per_m = 2 * rho / 6
    expected = dict(
        F0=96 / (primary_resistance + length * loop_r_per_m),
        F1=u48 / (r48 + .8 * length * loop_r_per_m),
        W1=u48 / (r48 + 2.1 * length * loop_r_per_m),
        W2=u24 / (r24 + 1.1 * length * loop_r_per_m),
        WS=97 / (separate_resistance + .9 * length * loop_r_per_m),
    )
    return dict(settings=settings, nodes=nodes, edges=edges), expected


def verify_radial(project, currents, scenario, rows, model):
    sources = dict(F0="G", F1="@output:C1", W1="@output:C1", W2="@output:C2", WS="GS")
    devices = dict(F0="Q0", F1="Q1", W1="Q1", W2="Q2", WS="QS")
    scenario.verify("unchanged input", model, project)
    for uid, current in currents.items():
        result = scenario.row(rows, uid, "endpoint_protection")
        scenario.verify("minimum current A", result.get("ik_min_a"), current, id=uid)
        scenario.verify("source routing", result.get("source_node_id"), sources[uid], id=uid)
        scenario.verify("device routing", result.get("device_id"), devices[uid], id=uid)
        scenario.verify("pickup", result.get("pickup_status"), "pass" if current >= 70 else "pending", id=uid)
        time_status = "pass" if 70 <= current <= 600 else "pending"
        scenario.verify("automatic timing", result.get("status"), time_status, id=uid)
        fault = scenario.row(rows, uid, "fault")
        scenario.verify("raw qualification", fault.get("dc_model_assumptions"), None, id=uid)


def verify_variant(name, endpoint, current, status, assumptions, battery_current, scenario, rows, _model):
    result = scenario.row(rows, endpoint, "endpoint_protection")
    scenario.verify(f"{name} current A", result.get("ik_min_a"), current, id=endpoint)
    scenario.verify(f"{name} status", result.get("status"), status, id=endpoint)
    separate = scenario.row(rows, "WS", "endpoint_protection")
    scenario.verify(f"{name} independent battery A", separate.get("ik_min_a"), battery_current, id="WS")
    model_assumptions = any(
        item.get("dc_model_assumptions") for item in rows
        if item["id"] == endpoint and item["key"] == "fault"
    )
    scenario.verify(f"{name} assumptions", model_assumptions, assumptions, id=endpoint)


def run_radial_variants(sweep, uid, inputs, original, currents):
    variants = (
        ("missing_return", "edges", "F1", dict(dc_return_path=None), "W1", None, "pending", True),
        ("wrong_return", "edges", "F1", dict(dc_return_path="other"), "W1", None, "pending", False),
        ("missing_polarity_reference", "nodes", "Q2", dict(dc_connection_ref=""), "W2", currents["W2"], "pending", False),
        ("older_trip_voltage", "nodes", "Q2", dict(dc_trip_voltage=48), "W2", currents["W2"], "pending", False),
        ("duration_evidence_absent", "edges", "W2", dict(time_source_ref=""), "W2", None, "pending", True),
        ("duration_evidence_stale", "edges", "W2", dict(time_case="Reserve"), "W2", None, "pending", True),
        ("documented_time_too_slow", "edges", "W2", dict(endpoint_time_limit=.08), "W2", currents["W2"], "pending", False),
        ("operating_scenario_changed", "settings", None, dict(scenario="Reserve"), "W2", None, "pending", True),
        ("breaker_open", "settings", None, dict(scenario="C2_open"), "W2", None, "skipped", False),
        ("missing_output_study", "nodes", "C2", dict(output_ref=""), "W2", None, "pending", False),
    )
    for name, scope, target, changes, endpoint, current, status, assumptions in variants:
        variant = deepcopy(original)
        data = (
            next(item["data"] for item in variant[scope] if item["id"] == target)
            if target else variant[scope]
        )
        data.update(changes)
        case_inputs = dict(inputs, mutation=dict(name=name, scope=scope, id=target, values=changes))
        sweep.run(
            "dc_variant", f"{uid}-{name}", case_inputs, variant,
            partial(verify_variant, name, endpoint, current, status, assumptions, currents["WS"]),
        )


def radial_trials(sweep):
    for length, rho, offset, source_limit in product(
        (8, 55, 170), (.016, .025), (0, .16, .32), (60, 170, 360),
    ):
        project, currents = radial_project(length, rho, offset, source_limit)
        uid = f"dc-radial-m{length}-rho{rho}-offset{offset}-source{source_limit}A"
        inputs = dict(
            reference_length_m=length, hot_resistivity_ohm_mm2_per_m=rho,
            primary_resistance_offset_ohm=offset, source_limit_a=source_limit,
        )
        sweep.run("dc_radial", uid, inputs, project, partial(verify_radial, project, currents))
        if length == 55:
            run_radial_variants(sweep, uid, inputs, project, currents)


def verify_duty(amps, status, scenario, rows, _model):
    endpoint = scenario.row(rows, "W", "endpoint_protection")
    scenario.verify("duty minimum A", endpoint.get("ik_min_a"), float(amps), id="W")
    timing = scenario.row(rows, "W", "time")
    scenario.verify("external time vs documented DC duty", timing.get("status"), status, id="W")


def breaking_duty_trials(sweep, profiles):
    for (article, max_v), voltage, amps, current_case in product(
        (("Eaton-279129", 250), ("Eaton-279134", 440)),
        (220, 250, 251, 439, 440, 441), (9999, 10000, 10001, 12000), ("Normal", "Other"),
    ):
        u_min, length, rho = 200, .03, .01
        loop_r = 2 * length * rho / 6
        resistance = u_min / amps - loop_r
        supply = source_data(voltage, u_min, resistance, "Known DC Thevenin equivalent")
        profile = dict(
            profiles[article], dc_connection_ref="Synthetic confirmation of installed product pole configuration",
        )
        project = dict(
            settings={},
            nodes=[node("A", "source", **supply), node("Q", "breaker", **profile), node("L", "load", kw=.5)],
            edges=[
                edge("link", "A", "Q"),
                cable(
                    "W", "Q", "L", length, rho, time=.10, time_ref="Whole external operating range",
                    time_fault_kind="external", time_case=current_case, time_device_id="Q",
                    time_limit=.2, time_rule_ref="Synthetic maximum time",
                ),
            ],
        )
        status = "pass" if voltage <= max_v and amps <= 10000 and current_case == "Normal" else "pending"
        uid = f"dc-duty-{article}-{voltage}V-{amps}A-{current_case}"
        inputs = dict(article=article, voltage_v=voltage, target_current_a=amps, time_case=current_case)
        sweep.run("dc_breaking_duty", uid, inputs, project, partial(verify_duty, amps, status))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the JSON report to this path (default: stdout).")
    args = parser.parse_args(argv)
    profiles = {item["id"]: item["data"] for item in supplied_profiles()}
    sweep = Sweep(SUITES)
    radial_trials(sweep)
    breaking_duty_trials(sweep, profiles)
    return write_report(sweep, args.output)


if __name__ == "__main__":
    raise SystemExit(main())
