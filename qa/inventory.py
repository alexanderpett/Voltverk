"""Run the complete unittest suite and link the result of every test to the QA matrix."""
import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib
import unittest

from run import QA_DIR, load_matrix


def cases_in(suite):
    for case in suite:
        if isinstance(case, unittest.TestSuite):
            yield from cases_in(case)
        else:
            yield case


class InventoryResult(unittest.TextTestResult):
    def startTestRun(self):
        super().startTestRun()
        self.passed = set()

    def addSuccess(self, test):
        self.passed.add(test.id())
        super().addSuccess(test)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=QA_DIR / "results" / "inventory")
    output = parser.parse_args().output
    root = QA_DIR.parent
    sys.path.insert(0, str(root))
    _, cases = load_matrix(QA_DIR / "coverage.toml")
    with (QA_DIR / "testomraader.toml").open("rb") as file:
        by_area = tomllib.load(file)["areas"]
    areas = {}
    for area, modules in by_area.items():
        for module in modules:
            if module in areas:
                raise ValueError(f"Duplicate functional area for {module}")
            areas[module] = area
    links = defaultdict(list)
    for case in cases:
        for name in case.get("tests", []):
            links[name].append(case["id"])
    loader = unittest.TestLoader()
    suite = loader.discover(str(root / "tests"))
    ids = [case.id() for case in cases_in(suite)]
    missing = sorted(links.keys() - set(ids))
    if loader.errors or missing or len(ids) != len(set(ids)):
        raise SystemExit(f"Invalid test inventory. Duplicate IDs, load errors or missing matrix tests: {loader.errors} {missing}")

    result = unittest.TextTestRunner(resultclass=InventoryResult).run(suite)
    statuses = {name: "pass" for name in result.passed}
    for kind, entries in (("expected-failure", result.expectedFailures), ("skipped", result.skipped),
                          ("fail", result.failures), ("error", result.errors)):
        for test, _ in entries:
            parent = getattr(test, "test_case", test)
            statuses[parent.id()] = kind
    for test in result.unexpectedSuccesses:
        statuses[test.id()] = "unexpected-success"
    tests = {}
    for name in sorted(ids):
        module = name.split(".", 1)[0]
        tests[name] = dict(status=statuses.get(name, "not-run"), controls=links.get(name, []),
                           area=areas.get(module, "Uten funksjonsområde"))
    counts = Counter(test["status"] for test in tests.values())
    revision = os.environ.get("GITHUB_SHA")
    if not revision:
        if (root / ".git").exists():
            git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True)
            if git.returncode == 0:
                revision = git.stdout.strip()
    report = dict(revision=revision, platform=sys.platform, counts=counts, tests=tests)
    output.mkdir(parents=True, exist_ok=True)
    (output / "inventory.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    mapped = sum(bool(t["controls"]) for t in tests.values())
    lines = ["# Testinventar", "", f"Revisjon {revision or 'ukjent'} · {sys.platform}", "",
             f"{len(tests)} metoder kjørt eller registrert, {counts['pass']} bestått. "
             f"{mapped} har navngitte kontrollpunkter. {len(tests)-mapped} trenger kobling til testmatrisen.",
             "", "| Funksjonsområde | Bestått | Registrert | Med kontrollpunkt |", "|---|---:|---:|---:|"]
    for area in sorted({entry["area"] for entry in tests.values()}):
        group = [entry for entry in tests.values() if entry["area"] == area]
        lines.append(f"| {area} | {sum(t['status']=='pass' for t in group)} | {len(group)} | "
                     f"{sum(bool(t['controls']) for t in group)} |")
    lines.extend(["", "| Testmetode | Funksjonsområde | Resultat | Kontrollpunkter |", "|---|---|---|---|"])
    for name, entry in tests.items():
        lines.append(f"| `{name}` | {entry['area']} | {entry['status']} | {', '.join(entry['controls']) or 'Uten matrise-ID'} |")
    (output / "inventory.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(lines[4])
    return int(not result.wasSuccessful() or counts["pass"] != len(tests))


if __name__ == "__main__":
    raise SystemExit(main())
