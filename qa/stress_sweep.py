"""Sweep the synthetic 230 V IT final circuit and record every comparison."""

import argparse
from copy import deepcopy
import itertools
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from engineering import evaluate
from project import load_project
from test_febdok_reference import CATALOG, EXAMPLE, independent_secondary_loop, pick, trial_cable


def sweep():
    project = load_project(EXAMPLE)
    supply = independent_secondary_loop()
    lengths = (10, 48.6, 67.1, 100, 122, 150, 161.5, 200, 233.9, 300)
    loads = (0.23, 1.15, 2, 3.68, 4.14)
    phases = ("L1-L2", "L2-L3", "L3-L1")
    for area, (r90, x60, _) in CATALOG.items():
        _, cable = trial_cable(project, area)
        # Two loaded copper cores, method E, 35 °C, eight touching circuits on one ladder.
        iz = {2.5: 36, 6: 63}[area] * .96 * .78 * .70
        for length, load_kw, pair, has_loop in itertools.product(lengths, loads, phases, (True, False)):
            model = deepcopy(project)
            model["nodes"][-1]["data"]["kw"] = load_kw
            model["nodes"][-2]["data"]["phase"] = pair
            data = model["edges"][-1]["data"] = dict(cable, phase=pair, length=length)
            if not has_loop:
                data.pop("loop_ref")
            amps = load_kw * 1000 / 230
            expected = {
                "segment_v": 2 * length / 1000 * r90 * amps,
                "ik_min_a": 0.95 * 230 / abs(supply + 2 * length / 1000 * complex(r90, x60)) if has_loop else None,
                "upper_s": None,
                "ampacity": "pass" if amps <= iz else "fail",
                "iz_a": iz,
                **{phase: amps if phase in pair.split("-") else 0.0 for phase in ("L1", "L2", "L3", "N")},
            }
            entry = dict(area_mm2=area, length_m=length, load_kw=load_kw, phase=pair, loop_reference=has_loop)
            try:
                rows = evaluate(model)
                end = pick(rows, "W1", "endpoint_protection")
                ampacity = pick(rows, "W1", "ampacity")
                actual = dict(segment_v=pick(rows, "W1", "drop").get("segment_drop_v"),
                              ik_min_a=end.get("ik_min_a"), upper_s=end.get("upper_s"),
                              ampacity=ampacity["status"], iz_a=ampacity.get("limit"))
                actual.update(pick(rows, "L1", "load").get("phase_currents_a") or {})
                failed = []
                for key, value in expected.items():
                    match = key in actual and actual[key] == value
                    if isinstance(value, float) and isinstance(actual.get(key), (int, float)):
                        match = math.isclose(actual[key], value, abs_tol=1e-9, rel_tol=1e-10)
                    if not match:
                        failed.append(key)
            except Exception as exc:
                actual = {"exception": f"{type(exc).__name__}: {exc}"}
                failed = ["evaluate"]
            yield dict(inputs=entry, expected=expected, observed=actual, failed=failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="JSON Lines file for every scenario")
    output = parser.parse_args().output
    output.parent.mkdir(parents=True, exist_ok=True)
    failed = total = 0
    with output.open("w", encoding="utf-8") as log:
        for entry in sweep():
            total += 1
            log.write(json.dumps(entry, ensure_ascii=False, allow_nan=False) + "\n")
            failed += bool(entry["failed"])
    print(f"{total} scenarios, {failed} discrepancies. {output}")
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
