from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from project import example_project, save_project


class McpRevisionTest(unittest.TestCase):
    def test_stdio_session_can_compare_but_has_no_project_write(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.voltverk"
            model = example_project()
            earlier = deepcopy(model)
            earlier["name"] = "Prosjektert"
            model["voltverk_history"] = {"version": 1, "saves": [], "revisions": [
                {"label":"A", "at":"2026-12-01T08:00:00Z", "by":"Test", "model":earlier}]}
            save_project(model, path)
            original = path.read_bytes()
            args = [
                ("initialize", {"protocolVersion":"2025-11-25"}),
                ("tools/list", {}),
                ("tools/call", {"name":"revision_list", "arguments":{}}),
                ("tools/call", {"name":"revision_compare", "arguments":{"label":"A"}}),
            ]
            requests = "".join(json.dumps({"jsonrpc":"2.0", "id":i, "method":k, "params":v})+"\n"
                               for i, (k,v) in enumerate(args, 1))
            server = Path(__file__).resolve().parents[1] / "mcp_server.py"
            done = subprocess.run([sys.executable, str(server), "--project", str(path)], input=requests,
                                  capture_output=True, text=True, check=True)
            init, tools, revisions, comparison = [json.loads(line)["result"] for line in done.stdout.splitlines()]
            self.assertIn("tools", init["capabilities"])
            self.assertNotIn("stage_proposal", [t["name"] for t in tools["tools"]])
            self.assertEqual(json.loads(revisions["content"][0]["text"])[0]["by"], "Test")
            self.assertEqual(json.loads(comparison["content"][0]["text"])["changes"][0]["before"], "Prosjektert")
            self.assertEqual(path.read_bytes(), original)
