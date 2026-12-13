"""Check Voltverk against a local CSV of IEEE 1584-2018 spreadsheet results.

Reference and provenance:
https://github.com/LiaungYip/arcflash/blob/2a4bd82c6cbbef533f6d7e8f120e212e91a4f7cf/arcflash/ieee_1584/additional_test_cases/ieee_1584_spreadsheet_results.csv
https://doi.org/10.21227/8gch-a963

The published CSV was generated with the nominal 2.6.6 workbook and the
author's documented correction to its reduced-current counterpart. Use
`python qa/arc_flash_reference.py --csv <path-to-csv>` from the source tree.
"""
import argparse
from collections import Counter
import csv
from math import isclose, isfinite
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from arc_flash_calc import arc_result, arcing_currents


def verify(path):
    inputs = ("V_oc", "I_bf", "G", "D", "T")
    geometry = ("height", "width", "depth")
    fields = ("I_arc", "E_joules", "AFB")
    outputs = [f"{k}_{bound}" for bound in ("max", "min") for k in fields]
    counts = Counter()
    seen = set()
    peak_error = Counter()
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        required = {"EC", *inputs, *geometry, *outputs}
        missing = sorted(required - set(reader.fieldnames or ()))
        if missing:
            raise ValueError("Missing reference columns: " + ", ".join(missing))
        for row in reader:
            electrode = row["EC"]
            v, ibf, gap, distance, time = (float(row[k]) for k in inputs)
            height, width, depth = (float(row[k]) for k in geometry)
            if electrode not in ("VOA", "HOA") and width < 4 * gap:
                counts["invalid_width"] += 1
                continue
            box = {} if electrode in ("VOA", "HOA") else dict(height_mm=height, width_mm=width, depth_mm=depth)
            key = (electrode, v, ibf, gap, distance, time, *box.values())
            if key in seen:
                counts["repeated"] += 1
                continue
            seen.add(key)
            inputs_kw = dict(electrode=electrode, voltage_v=1000 * v, bolted_ka=ibf, gap_mm=gap)
            currents = arcing_currents(**inputs_kw)
            for reduced, bound in enumerate(("max", "min")):
                counts["branches"] += 1
                actual = arc_result(**inputs_kw, **box, distance_mm=distance,
                                    duration_s=time / 1000, reduced=bool(reduced))
                ref_current, ref_energy_j, ref_boundary = (float(row[f"{k}_{bound}"]) for k in fields)
                comparisons = (
                    ("current_kA", currents[reduced], ref_current),
                    ("result_current_kA", actual["arcing_ka"], ref_current),
                    ("energy_cal_cm2", actual["energy_cal_cm2"], ref_energy_j / 4.184),
                    ("boundary_mm", actual["boundary_mm"], ref_boundary),
                )
                for label, value, expected in comparisons:
                    if not isfinite(expected) or expected <= 0:
                        raise ValueError(f"Invalid reference value for {label} on line {reader.line_num}")
                    peak_error[label] = max(peak_error[label], abs(value / expected - 1))
                    counts["comparisons"] += 1
                    if not isclose(value, expected, rel_tol=0.001, abs_tol=1e-10):
                        if counts["mismatches"] < 12:
                            print(f"Line {reader.line_num}, {bound}, {label}: got {value!r}, expected {expected!r}",
                                  file=sys.stderr)
                        counts["mismatches"] += 1
    if not counts["branches"]:
        raise ValueError("No admissible cases in reference CSV")
    print(f"{len(seen)} distinct inputs, {counts['branches']} arc cases, {counts['comparisons']} comparisons, "
          f"{counts['mismatches']} outside tolerance (0.1%).")
    print(f"{counts['invalid_width']} enclosures below minimum width, {counts['repeated']} repeated inputs.")
    print("Maximum relative errors:", ", ".join(f"{name} {value:.6%}" for name, value in peak_error.items()))
    return int(bool(counts["mismatches"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--csv", required=True, type=Path, help="Local reference CSV")
    args = parser.parse_args()
    try:
        return verify(args.csv)
    except (OSError, ValueError) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
