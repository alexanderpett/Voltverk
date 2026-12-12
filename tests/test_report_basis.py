"""Synthetic desktop, print and data-export regressions for incomplete reports."""

from copy import deepcopy
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from engineering import evaluate
from project import example_project, new_project, start_supply
from report import STATUS, write_report
from report_basis import assess
from report_print import SECTIONS, pdf_report, report_dialog, scope_items
from spreadsheet import Workbook, project_workbook


def feeder():
    project = new_project("Prøvefelt")
    start_supply(project, "network")
    source, board = project["nodes"]
    source["data"].update(system="AC3", voltage=400, frequency=50, earthing="TN-S")
    board["data"].update(capacity=80, existing_a=0)
    cable = project["edges"][0]["data"]
    cable.update(area=16, length=20, iz=57, rho=.0225, x_ohm_km=.08,
                 drop_limit=5, drop_ref="Syntetisk spenningskrav")
    return project


class ReportBasisTests(unittest.TestCase):
    def test_missing_fields_even_when_every_supplied_result_passes(self):
        project = feeder()
        items = {("node", "T1")}
        rows = [row for row in evaluate(project) if row["key"] == "capacity"]
        self.assertEqual(rows[0]["status"], "pass")
        self.assertFalse(assess(project, rows, items).findings)
        project["nodes"][0]["data"].pop("frequency")
        project["nodes"][1]["data"].pop("existing_a")
        report = assess(project, rows, items)
        self.assertIn("UTKAST", report.label)
        self.assertIn("T1", report.location(report.findings[0]))
        self.assertIn("frekvens", report.findings[0]["detail"])
        self.assertIn("eksisterende belastning", report.findings[0]["detail"])
        self.assertEqual(rows[0]["status"], "pass")

    def test_dc_source_and_load_never_require_ac_fields_or_optional_voltage(self):
        project = feeder()
        source, load = project["nodes"]
        source["data"] = dict(system="DC", voltage=24, earthing="IT", network_ground="isolated",
                              dc_mid_conductor="none", dc_bank_current_a=40, dc_bank_ref="Test",
                              dc_umin=22, dc_rmax=.3, dc_ref="Ekvivalent A")
        load.update(kind="load", data={"kw": .02})
        report = assess(project, evaluate(project), {("node", "G1"), ("node", "T1")})
        self.assertFalse([r for r in report.rows if r["key"] == "report_basis"])
        source["data"].pop("dc_ref")
        report = assess(project, evaluate(project), sections={"sources"})
        self.assertTrue(any("Rmax" in r["detail"] for r in report.findings))
        source["data"].update(dc_set_voltage=25, dc_ref="Eksempel")
        for voltage, resistance, expected in ((26, .3, "Uinn"), (22, 0, "Rmax")):
            source["data"].update(dc_umin=voltage, dc_rmax=resistance)
            report = assess(project, evaluate(project), sections={"sources"})
            self.assertTrue(any(expected in r["detail"] for r in report.findings))
        source["data"].update(dc_umin=22, dc_rmax=.3, dc_bank_current_a=.1, dc_bank_ref="")
        report = assess(project, evaluate(project), sections={"sources"})
        self.assertIn("UTKAST", report.label)
        self.assertIn("avvik", report.label)
        self.assertTrue(any("kapasitet" in r["detail"] for r in report.findings if r["status"] == "pending"))

    def test_missing_fault_pf_does_not_turn_supplied_ik_into_verified_impedance(self):
        project = feeder()
        data = project["nodes"][0]["data"]
        case = dict(mode="ik", ik=2, pf=.6, c=1)
        data["source_studies"] = {"3P": dict(reference="Eksempel", voltage=400,
                                             max=case, min=dict(mode="ik", ik=1, c=1))}
        report = assess(project, evaluate(project), sections={"sources"})
        self.assertIn("UTKAST", report.label)
        self.assertIn("3P min", report.findings[0]["detail"])
        self.assertIn("cos φ", report.findings[0]["detail"])
        data["source_studies"]["3P"]["min"]["pf"] = .5
        report = assess(project, evaluate(project), sections={"sources"})
        self.assertFalse(report.findings)
        self.assertIn("DATAUTDRAG", report.label)

    def test_visible_sections_and_scope_never_import_unrelated_warnings(self):
        project = feeder()
        rows = evaluate(project)
        cable = {("edge", "e1")}
        self.assertTrue(assess(project, rows).findings)
        self.assertFalse(assess(project, rows, cable, {"drawing", "inputs"}).findings)
        self.assertFalse(assess(project, rows, cable, {"schedule"}).findings)
        self.assertIn("UTKAST", assess(project, rows, cable, {"endpoints"}).label)
        self.assertIn("UTKAST", assess(project, [], cable, {"endpoints"}).label)
        project["edges"][0]["data"].pop("iz")
        report = assess(project, evaluate(project), cable, {"schedule"})
        self.assertIn("UTKAST", report.label)
        self.assertTrue(all(row["id"] == "e1" for row in report.findings))

    def test_disabled_checks_hide_values_and_do_not_look_like_a_pass(self):
        project = feeder()
        cable = {("edge", "e1")}
        project["settings"]["disabled_checks"] = ["drop"]
        report = assess(project, evaluate(project), cable, {"schedule"})
        self.assertEqual(report.omitted, 1)
        drop = next(row for row in report.exports() if row["key"] == "drop")
        self.assertIsNone(drop["actual"])
        self.assertIsNone(drop["limit"])
        self.assertIn("DATAUTDRAG", report.label)
        project["nodes"][0]["data"]["state"] = "open"
        project["edges"][0]["data"].pop("length")
        report = assess(project, evaluate(project), cable)
        self.assertFalse(report.counts["pending"])
        self.assertGreater(report.omitted, 0)

    def test_failure_remains_visible_when_basis_is_also_incomplete(self):
        project = feeder()
        board = {("node", "T1")}
        project["nodes"][1]["data"].update(existing_a=100)
        rows = evaluate(project)
        report = assess(project, rows, board)
        self.assertIn("UTKAST", report.label)
        self.assertIn("avvik", report.label)
        self.assertIn("1 avvik", report.summary)
        only_limit = [r for r in rows if r["key"] == "capacity"]
        self.assertIn("AVVIK", assess(project, only_limit, board).label)

    def test_settings_and_residual_current_data_are_not_implied_by_in(self):
        project = feeder()
        breaker = project["nodes"][1]
        breaker.update(kind="breaker", data=dict(device_class="rcbo", rating=16, adjustable_ir=True))
        report = assess(project, [], {("node", "T1")})
        self.assertIn("Ir", report.findings[0]["detail"])
        self.assertIn("IΔn", report.findings[0]["detail"])

    def test_empty_or_deselected_controls_do_not_certify_the_project(self):
        self.assertIn("DATAUTDRAG", assess(new_project(), []).label)
        project = feeder()
        report = assess(project, evaluate(project), sections={"coordination"})
        self.assertIn("UTKAST", report.label)
        self.assertIn("vern", report.findings[0]["detail"])

    def test_draft_print_stamp_on_every_page_and_data_extract_on_drawing(self):
        from reportlab.pdfgen.canvas import Canvas

        project = feeder()
        items = scope_items(project, "all", [])
        labels = []
        old = Canvas.drawCentredString
        def record(canvas, x, y, line, *args, **kwargs):
            labels.append((canvas.getPageNumber(), line))
            return old(canvas, x, y, line, *args, **kwargs)
        with TemporaryDirectory() as folder, patch.object(Canvas, "drawCentredString", record):
            path = Path(folder) / "Rapport.pdf"
            rows = evaluate(project)
            pdf_report(path, project, rows, items, set(SECTIONS) - {"coordination"}, "Hele anlegget")
            self.assertTrue(path.read_bytes().startswith(b"%PDF"))
            self.assertGreater(len(labels), 1)
            self.assertEqual([n for n, s in labels if "UTKAST" in s], list(range(1, len(labels) + 1)))
            labels.clear()
            pdf_report(path, project, rows, items, {"drawing"}, "Tegning")
            self.assertIn("DATAUTDRAG", labels[0][1])

    def test_html_csv_and_workbook_have_same_draft_and_missing_inputs(self):
        from main import App

        project = example_project()
        project["nodes"][0]["name"] = "=Test<tom>"
        rows = evaluate(project)
        initial = deepcopy((project, rows))
        label = assess(project, rows).label
        app = SimpleNamespace(project=project, results=rows, root=None, run_checks=lambda: True, note=Mock(),
                              item=lambda _: project["nodes"][0])
        with TemporaryDirectory() as folder:
            html, xlsx, csvfile = (Path(folder) / ("r." + ext) for ext in ("html", "xlsx", "csv"))
            write_report(html, project, rows)
            body = html.read_text(encoding="utf-8")
            self.assertIn(label, body)
            self.assertIn("frekvens", body)
            self.assertNotIn("Test<tom>", body)
            project_workbook(xlsx, project, rows, STATUS)
            workbook = Workbook(xlsx)
            for sheet in workbook.sheets:
                self.assertEqual(workbook.table(sheet)[2][0][1]["Rapportstatus"], label)
            with patch("main.filedialog.asksaveasfilename", return_value=str(csvfile)):
                App.export_csv(app)
            with csvfile.open(encoding="utf-8-sig", newline="") as f:
                records = list(csv.DictReader(f, delimiter=";"))
            self.assertEqual(records[0]["Navn"], "'=Test<tom>")
            for data in (records, [r for _, r in workbook.table("Kontroller")[2]]):
                self.assertTrue(all(r["Rapportstatus"] == label for r in data))
                self.assertTrue(any(r["Objekt-ID"] == "T1" and "frekvens" in r["Detaljer"] for r in data))
            self.assertEqual((project, rows), initial)


class ReportDialogTests(unittest.TestCase):
    def test_live_review_scope_and_drawing_only(self):
        import tkinter as tk
        from tkinter import ttk

        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        app = SimpleNamespace(root=root, inspector=SimpleNamespace(flush=lambda: True), project=feeder(),
                              selected_items=[("edge", "e1")])
        report_dialog(app)
        root.update()
        win = root.grab_current()

        def descendants(parent):
            for child in parent.winfo_children():
                yield child
                yield from descendants(child)
        def click(label):
            widget = next(w for w in descendants(win) if isinstance(w, (ttk.Button, ttk.Checkbutton, ttk.Radiobutton))
                          and w["text"] == label)
            self.assertTrue(widget.winfo_ismapped())
            top = widget.winfo_toplevel()
            self.assertGreaterEqual(widget.winfo_rooty(), top.winfo_rooty())
            self.assertLessEqual(widget.winfo_rooty() + widget.winfo_height(), top.winfo_rooty() + top.winfo_height())
            widget.invoke()
            root.update()
        def labels():
            return " ".join(str(w["text"]) for w in descendants(win) if isinstance(w, ttk.Label))
        self.assertIn("UTKAST", labels())
        click("Vis funn…")
        details = root.grab_current()
        self.assertEqual(details.title(), "Rapportgrunnlag")
        contents = next(w for w in descendants(details) if isinstance(w, tk.Text)).get("1.0", "end")
        self.assertIn("Foranliggende nett", contents)
        self.assertNotIn("Foranliggende nett · G1", contents)
        self.assertIn("W1", contents)
        self.assertNotIn("W1 · e1", contents)
        self.assertEqual(details["background"], "white")
        click("Tilbake")
        self.assertEqual(root.grab_current(), win)
        click("Markerte objekter")
        for key in ("checks", "sources", "inputs", "schedule", "endpoints"):
            click(SECTIONS[key])
        self.assertIn("DATAUTDRAG", labels())
        click(SECTIONS["endpoints"])
        self.assertIn("UTKAST", labels())
        app.item = Mock(return_value=app.project["edges"][0])
        app.select = Mock(return_value=True)
        app.drawing = Mock()
        click("Vis funn…")
        findings = next(w for w in descendants(root.grab_current()) if isinstance(w, tk.Text))
        x, y, *_ = findings.bbox(findings.tag_ranges("object")[0])
        for event in ("<Motion>", "<ButtonPress-1>", "<ButtonRelease-1>"):
            findings.event_generate(event, x=x + 2, y=y + 2)
        root.update()
        app.select.assert_called_once_with(("edge", "e1"))
        app.drawing.reveal.assert_called_once_with(("edge", "e1"), focus=True)
        self.assertFalse(win.winfo_exists())
