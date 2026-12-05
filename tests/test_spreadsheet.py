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
