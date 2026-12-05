import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from coordination_export import pair_readout, read_current, setting_text
from engineering import evaluate
from mcp_server import handle
from project import load_project
from report_print import pdf_report, scope_items


class CoordinationExportTests(unittest.TestCase):
    def setUp(self):
        example = Path(__file__).resolve().parents[1] / "examples" / "Selektivitet.voltverk"
        self.project = load_project(example)

    def test_mcp_reports_same_local_margin_and_unknown_frequency_as_window(self):
        msg = {"method": "tools/call", "id": 1, "params": {
            "name": "protection_pair_readout", "arguments": {"downstream_id": "Q3", "current_a": 10000}
        }}
        def read():
            result = handle(msg, self.project, None)["result"]
            return json.loads(result["content"][0]["text"])
        pair = read()
        self.assertEqual(pair["chain_ids"], ["Q3", "Q2", "Q1"])
        self.assertAlmostEqual(pair["margin"]["delta_s"], .060)
        self.assertEqual(pair["table"]["status"], "pending")
        default = pair_readout(self.project, "Q2")
        self.assertEqual(default["current_a"], default["ik_max_a"])
        self.assertGreater(default["ik_max_a"], pair["ik_max_a"])
        for source in self.project["nodes"]:
            if "frequency" in source["data"]:
                source["data"]["frequency"] = 400
        self.project["settings"]["frequency"] = 400
        self.assertEqual(read()["margin"]["status"], "unavailable")
        msg["params"]["arguments"]["downstream_id"] = "absent"
        self.assertTrue(handle(msg, self.project, None)["result"]["isError"])

    def test_pdf_can_include_coordination_alone(self):
        items = scope_items(self.project, "all", [])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.pdf"
            pdf_report(path, self.project, evaluate(self.project), items, {"coordination"}, "Øvingsanlegg", probe_a=10000)
            self.assertTrue(path.read_bytes().startswith(b"%PDF-"))
        self.assertEqual(setting_text("ii_a", "off"), "Ii av")
        self.assertEqual(setting_text("short_i2t", "on"), "I²t på")
        self.assertEqual(read_current("0,06"), 0.06)
        for invalid in ("inf", 0, "tekst"):
            with self.assertRaises(ValueError):
                read_current(invalid)
