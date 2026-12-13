import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from main import STATUS
from engineering import evaluate
from project import example_project
from spreadsheet import Workbook, project_workbook, save_workbook
from table_import import mapped_project


class SpreadsheetTests(unittest.TestCase):
    def test_csv_and_workbook_report_distinct_standard_and_rule_origins(self):
        import csv
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from main import App

        model = example_project()
        model["settings"].setdefault("defaults", {}).update(standard_profile="offshore")
        local = model["edges"][-1]
        local["data"].update(standard_profile="quarters", i2_factor=1.0, i2_rule_ref="EL-10")
        row = dict(scope="edge", id=local["id"], key="i2", title="Konvensjonell utløsestrøm",
                   status="pass", standard="NEK 400:2026", standard_source=local["id"],
                   criterion_reference="EL-10", criterion_source=local["id"],
                   detail="23,2 ≤ 24 A", actual=23.2, limit=24, unit="A")
        app = SimpleNamespace(project=model, results=[row], root=None, run_checks=lambda: True,
                              item=lambda _: local, note=Mock())
        with tempfile.TemporaryDirectory() as tmp:
            xlsx = Path(tmp) / "Krav.xlsx"
            project_workbook(xlsx, model, [row], STATUS)
            book = Workbook(xlsx)
            cable = dict((v["Forbindelse-ID"], v) for _, v in book.table("Forbindelser")[2])[local["id"]]
            self.assertIn("NEK 400", cable["Standardgrunnlag"])
            self.assertNotIn("60079", cable["Standardgrunnlag"])
            xrow = book.table("Kontroller")[2][0][1]
            path = Path(tmp) / "Krav.csv"
            with patch("main.filedialog.asksaveasfilename", return_value=str(path)):
                App.export_csv(app)
            with path.open(encoding="utf-8-sig", newline="") as source:
                crow = next(csv.DictReader(source, delimiter=";"))
            for exported in (xrow, crow):
                self.assertEqual(exported["Standardgrunnlag"], row["standard"])
                self.assertEqual(exported["Grunnlag valgt på"], local["id"])
                self.assertEqual(exported["Kravreferanse"], "EL-10")
                self.assertEqual(exported["Krav fastsatt på"], local["id"])

    def test_schedule_sheet_round_trips_through_circuit_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kursliste.xlsx"
            save_workbook(path, {"Tomt": [["Overskrift"]], "Kurser": [["Tavle", "Last", "P (kW)"],
                          ["F1", "=Navn som skal leses som tekst", 0.018]]})
            book = Workbook(path)
            _, headers, rows = book.table("Kurser")
            model = mapped_project(headers, rows, dict(board="Tavle", load="Last", kw="P (kW)"), path)
            self.assertEqual(model["nodes"][1]["data"]["kw"], 0.018)
            self.assertTrue(model["nodes"][1]["name"].startswith("="))
            with self.assertRaises(ValueError):
                book.table("Tomt")

    def test_native_results_and_topology(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Kontroll.xlsx"
            model = example_project()
            project_workbook(path, model, evaluate(model), STATUS)
            book = Workbook(path)
            self.assertEqual(list(book.sheets), ["Komponenter", "Forbindelser", "Kontroller"])
            self.assertEqual(book.table("Forbindelser")[2][0][1]["Til ID"], "Q1")
            self.assertTrue(any(row["Grunnlag"] for _, row in book.table("Kontroller")[2]))
            with ZipFile(path) as archive:
                self.assertFalse(any(name.endswith(".bin") for name in archive.namelist()))
