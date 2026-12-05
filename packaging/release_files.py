"""Shared portable release contents. Projects are included only by explicit name."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
APPLICATION_ICONS = ("assets/voltverk-16.png", "assets/voltverk-32.png", "assets/voltverk.ico", "assets/voltverk.svg")
PUBLIC_PROJECTS = ("examples/AB-fordeling.voltverk",)
PUBLIC_TESTS = (
    "tests/test_engine.py",
    "tests/test_ac_fault.py",
    "tests/test_special_checks.py",
    "tests/test_cable_table.py",
    "tests/test_circuit_editor.py",
    "tests/test_circuit_fields.py",
    "tests/test_coupled_sources.py",
    "tests/test_pc_workflow.py",
    "tests/test_protection_picker.py",
    "tests/test_diagram_symbols.py",
    "tests/test_text_layout.py",
    "tests/test_project_sessions.py",
    "tests/test_report_schedule.py",
    "tests/test_spreadsheet.py",
    "tests/test_mcp_revisions.py",
    "tests/test_ups_operation.py",
    "tests/test_upstream_course.py",
)


def app_files(root=ROOT):
    paths = sorted(root.glob("*.py"))
    paths += [
        root / name
        for name in (
            "Brukerveiledning.md",
            "README.md", "CONTRIBUTING.md", "THIRD_PARTY.md", "LICENSE",
            "Faggrunnlag.html",
            "cable_catalog_data.csv",
            "fonts/DejaVuSans.ttf",
            "fonts/DejaVuSans-Bold.ttf",
            "fonts/LICENSE.txt",
            *APPLICATION_ICONS,
            *PUBLIC_PROJECTS,
            *PUBLIC_TESTS,
        )
    ]
    for path in paths:
        data = path.read_bytes()
        if path.name == "Faggrunnlag.html":
            start, end = (
                b"<!-- private-project:begin -->",
                b"<!-- private-project:end -->",
            )
            if data.count(start) != data.count(end):
                raise ValueError("Unbalanced private-project markers")
            data = re.sub(
                re.escape(start) + b".*?" + re.escape(end), b"", data, flags=re.S
            )
        yield path.relative_to(root).as_posix(), data
