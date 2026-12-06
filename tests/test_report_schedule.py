import unittest

from report_print import circuit_schedule, scope_items, scope_snapshot, source_schedule


class ReportSchedules(unittest.TestCase):
    def test_standard_summary_groups_selected_objects_and_preserves_origin_and_conflict(self):
        from report_print import standard_groups
        from report import rule_lines
        board = {"id": "A", "name": "Boligmodul", "data": {"tag": "TA"}}
        cable = {"id": "W", "name": "Belysning", "data": {}}
        resolved = {
            ("node", "A"): {"standard_profile": "quarters", "standard": "NEK 400:2026", "_sources": {"standard": "A"}},
            ("edge", "W"): {"standard_profile": "conflict", "standard_conflict": "To ulike kravgrunnlag"},
            ("node", "NotSelected"): {"standard_profile": "offshore", "standard": "IEC 60079-14"},
        }
        groups = standard_groups([board], [cable], resolved)
        self.assertEqual(dict(groups), {("NEK 400:2026", "A", ""): ["TA"],
                                       ("Uavklart standardgrunnlag", "", "To ulike kravgrunnlag"): ["Belysning"]})
        text = "\n".join(rule_lines(dict(standard="NEK 400:2026", standard_source="A", status="pass",
                                          criterion_source="W", criterion_reference="Prosjektspesifikasjon EB-3")))
        self.assertIn("NEK 400:2026 (A)", text)
        self.assertIn("Prosjektspesifikasjon EB-3 (W)", text)
        self.assertIn("Kravreferanse ikke angitt", rule_lines({"status": "pass", "standard": "IEC 60079-14"}))

    def test_selected_cable_pdf_identifies_project_and_local_criteria_separately(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from engineering import evaluate
        from project import load_project
        from report import COVERAGE_NOTE
        from report_print import pdf_report
        from reportlab.platypus import Paragraph

        root = Path(__file__).resolve().parents[1]
        project = load_project(root / "examples" / "Automatsikring-C16.voltverk")
        project["settings"]["defaults"] = {"standard_profile": "offshore"}
        board = next(n for n in project["nodes"] if n["id"] == "T1")
        board["data"]["standard_profile"] = "quarters"
        cable = next(e for e in project["edges"] if e["id"] == "W1")
        cable["data"].update(i2_factor=1.0, i2_rule_ref="Prosjektkrav EL-42")
        text = []
        draw = Paragraph.draw

        def record(paragraph):
            text.append(paragraph.getPlainText())
            return draw(paragraph)

        with TemporaryDirectory() as folder, patch.object(Paragraph, "draw", record):
            path = Path(folder) / "Vilkar.pdf"
            pdf_report(path, project, evaluate(project), {("edge", "W1")}, {"checks"}, "W1")
            self.assertTrue(path.read_bytes().startswith(b"%PDF"))
        self.assertTrue(any("Prosjektets standardgrunnlag" in line and "IEC 60079-14" in line for line in text))
        self.assertTrue(any("Standardgrunnlag · NEK 400:2026 (T1)" in line and
                            "Krav · Prosjektkrav EL-42 (W1)" in line for line in text))
        self.assertTrue(any(COVERAGE_NOTE in line for line in text))

    def test_source_keeps_different_types_and_incomplete_cases_separate(self):
        data = {"source_studies": {
            "3P": {"max": {"mode": "ik", "ik": 4.2, "pf": 0.2}, "min": {"mode": "ik"}, "reference": "Two generators"},
            "LL": {"min": {"mode": "rx", "r": 0.2, "x": 0}, "max": {"mode": "rx"}, "reference": "One generator"},
        }}
        rows = list(source_schedule([{"id": "AC", "data": data},
                                     {"id": "DC", "data": {"system": "DC", "dc_umin": 20, "dc_rmax": 0.1}}]))
        self.assertEqual([row[1:3] for row in rows], [("Trefase", "Maks."), ("L–L", "Min."), ("DC", "Min.")])
        self.assertIn("X 0 Ω", rows[1][3])
        self.assertEqual(rows[2][4], "Kilde mangler")

    def test_selected_cable_keeps_both_drops_and_qualified_values_only(self):
        project = {"nodes": [{"id": i, "name": i, "data": {}} for i in "ABC"], "edges": [
            {"id": "e", "source": "A", "target": "B", "data": {"length": 24, "area": 4}},
            {"id": "f", "source": "B", "target": "C", "data": {}},
        ]}
        results = [
            {"scope": "edge", "id": "e", "key": "drop", "status": "pending", "segment_drop_v": 1.2,
             "segment_drop_pct": 0.3, "total_drop_v": 2.4, "total_drop_pct": 0.6},
            {"scope": "edge", "id": "e", "key": "ampacity", "status": "skipped", "actual": 42, "limit": 70},
            {"scope": "edge", "id": "f", "key": "ampacity", "status": "pass", "actual": 42, "limit": 70},
        ]
        nodes, edges, bounds, rows = scope_snapshot(project, results, scope_items(project, "selected", [("edge", "e")]))
        report = list(circuit_schedule(edges, rows, {n["id"]: n["name"] for n in nodes + bounds}))
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0][1:], ("A (grensesnitt) → B (grensesnitt)", "4 mm²\n24 m",
                                         "—", "—", "1,2 V / 0,3 %", "2,4 V / 0,6 %"))


class EndpointReportTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        from project import load_project
        self.project = load_project(Path(__file__).resolve().parents[1] / "examples" / "Selektivitet.voltverk")
        base = {
            "scope": "edge", "id": "W3", "key": "endpoint_protection", "title": "Kursendekontroll",
            "device_id": "Q3", "end_node_id": "L1", "pickup_a": 160, "required_s": .4,
            "source_reference": "Nettberegning N-17", "protection_reference": "Vernrapport V-12",
            "criterion_reference": "Prosjektkrav K-7", "unit": "s", "standard": "Prosjektstandard",
        }
        self.rows = [
            dict(base, fault_type="LL", status="pass", pickup_status="pass", time_status="pass",
                 ik_min_a=240, upper_s=.15, time_kind="total_clearing", detail="Dokumentert brytetid ved L–L."),
            dict(base, fault_type="LN", status="pending", pickup_status="pending", time_status="pending",
                 cable_reference_a=22.761, relation="below", magnetic_low_a=30, magnetic_high_a=60,
                 source_ref="Kabeltabell K-9", connection_confirmed=False, detail="Kildeimpedans for L–N mangler."),
        ]

    def selection(self):
        return [e for e in self.project["edges"] if e["id"] == "W3"]

    def test_each_fault_remains_separate_and_reference_is_never_displayed_as_minimum(self):
        from endpoint_report import end_cases
        known, missing = end_cases(self.project, self.selection(), self.rows)
        self.assertEqual(known.values[2], "L–L")
        self.assertIn("Q3", known.values[3])
        self.assertEqual(known.values[4:7], ("240", "—", "160"))
        self.assertIn("brytetid", known.upper_time)
        self.assertEqual(missing.values[4], "—")
        self.assertEqual(missing.cable_only, "22,76 < I4 (30 A)")
        self.assertEqual(missing.fault, "L–N (ubekreftet)")
        self.assertIn(("Kabelgrunnlag", "Kabeltabell K-9"), missing.references)
        self.assertEqual(missing.values[-1], "Mangler grunnlag")
        self.assertTrue(any("Ideell kilde, bare kabel" in line for line in missing.notes))
        self.assertIn(("Krav til utkoblingstid", "Prosjektkrav K-7"), missing.references)
        self.rows[0]["status"] = "skipped"
        excluded = next(end_cases(self.project, self.selection(), self.rows))
        self.assertEqual(excluded.values[-1], "Utelatt")
        self.assertEqual(excluded.values[4], "—")
        self.assertEqual(excluded.upper_time, "—")

    def test_cable_without_endpoint_row_shows_missing_or_deenergized_topology(self):
        from endpoint_report import end_cases
        cable = self.selection()
        pending = next(end_cases(self.project, cable, []))
        self.assertEqual(pending.status("status"), "pending")
        cause = "Frakoblet i dette driftsbildet."
        rows = [dict(scope="edge", id="W3", key="scenario", status="skipped", detail=cause)]
        offline = next(end_cases(self.project, cable, rows))
        self.assertEqual((offline.status("time_status"), offline.notes), ("skipped", [cause]))
        wires = [e for e in self.project["edges"] if e["data"]["kind"] == "wire"]
        self.assertFalse(list(end_cases(self.project, wires, [])))

    def test_pdf_scopes_circuits_and_includes_missing_fault_and_shared_reference_once(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from reportlab.platypus import Paragraph, Table, SimpleDocTemplate
        from report_print import pdf_report, SECTIONS
        captured = []

        def text_of(item):
            if isinstance(item, Paragraph):
                captured.append(item.getPlainText())
            elif isinstance(item, Table):
                for row in item._cellvalues:
                    for cell in row:
                        text_of(cell)
        build = SimpleDocTemplate.build

        def record(doc, story, **kw):
            for item in story:
                text_of(item)
            return build(doc, story, **kw)
        self.assertIn("endpoints", SECTIONS)
        with TemporaryDirectory() as folder, patch.object(SimpleDocTemplate, "build", record):
            pdf = Path(folder) / "kursende.pdf"
            pdf_report(pdf, self.project, self.rows, {("edge","W3")}, {"checks","endpoints"}, "Kurs W3")
            self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
        all_text = "\n".join(captured)
        self.assertIn("Kortslutning ved kursenden", all_text)
        self.assertIn("Bare kabel [A]", all_text)
        self.assertIn("22,76 < I4 (30 A)", all_text)
        self.assertIn("L–L", all_text)
        self.assertIn("L–N", all_text)
        self.assertIn("Ideell kilde, bare kabel", all_text)
        self.assertIn("Mangler grunnlag", all_text)
        self.assertIn("Q3", all_text)
        self.assertNotIn("Kursendekontroll\nStandard", all_text)
        self.assertEqual(all_text.count("Nettberegning N-17"), 1)
        self.assertNotIn("W2", all_text)

    def test_a4_table_draws_current_values_and_time_heading_on_single_lines(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from reportlab.platypus import Paragraph
        from report_print import pdf_report
        # Check the layout used when drawing the actual PDF. Inspecting input
        # strings alone would miss a final digit or letter pushed to the next line.
        currents = (8765.43, 1.23456e12, .000100001)
        expected = {"8765,43", "1,23456e+12", "0,000100001", "Tidskontroll"}
        lines = {}
        original_draw = Paragraph.draw
        def trace(paragraph):
            value = paragraph.getPlainText()
            if value in expected:
                lines[value] = len(paragraph.blPara.lines)
            return original_draw(paragraph)
        rows = [dict(self.rows[0], ik_min_a=amps) for amps in currents]
        with TemporaryDirectory() as folder, patch.object(Paragraph, "draw", trace):
            path = Path(folder) / "layout.pdf"
            pdf_report(path, self.project, rows, {("edge","W3")}, {"endpoints"}, "Valgt kabel")
            self.assertTrue(path.read_bytes().startswith(b"%PDF"))
        self.assertEqual(lines, dict.fromkeys(expected, 1))

    def test_native_results_drill_down_to_selected_cable(self):
        import tkinter as tk
        from tkinter import ttk
        from types import SimpleNamespace
        from unittest.mock import Mock
        from circuit_fields import ENDPOINT_TAB
        from endpoint_report import open_end_results
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        app = SimpleNamespace(root=root, selection=("edge","W3"), project=self.project, results=self.rows,
                              run_checks=lambda: True, select=Mock(return_value=True),
                              drawing=Mock(), open_circuit=Mock())
        win = open_end_results(app)
        root.update()
        def children(widget):
            for child in widget.winfo_children():
                yield child
                yield from children(child)
        widgets = list(children(win))
        tree = next(w for w in widgets if isinstance(w, ttk.Treeview))
        self.assertEqual(tree.set(tree.selection()[0],"device").split(" · ")[0], "Q3")
        filt = next(w for w in widgets if isinstance(w, ttk.Combobox))
        filt.set("Mangler grunnlag")
        filt.event_generate("<<ComboboxSelected>>")
        root.update()
        self.assertTrue(all(tree.set(i,"result") == "Mangler grunnlag" for i in tree.get_children()))
        button = next(w for w in widgets if isinstance(w, ttk.Button) and w["text"] == "Åpne kurs…")
        button.invoke()
        app.select.assert_called_once_with(("edge","W3"))
        app.open_circuit.assert_called_once_with(tab=ENDPOINT_TAB)
