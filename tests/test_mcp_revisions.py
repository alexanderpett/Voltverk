from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mcp_server import PROTOCOLS, _serve
from project import example_project, save_project


class McpRevisionTest(unittest.TestCase):
    def test_transport_recovers_and_enforces_tool_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Tavle Øst.voltverk"
            model = example_project()
            save_project(model, path)
            original = path.read_bytes()
            out = path.with_suffix(".voltforslag")
            draft = {"name": "stage_proposal", "arguments": {"summary": "Test", "project": model}}
            requests = [
                dict(id="start", method="initialize", params={"protocolVersion": PROTOCOLS[-1]}),
                dict(method="notifications/initialized"),
                dict(id=1, method="tools/list"),
                dict(id=2, method="tools/call", params=None),
                dict(id=3, method="tools/call", params={"name": "project_read", "arguments": []}),
                dict(id=4, method="tools/call", params={"name": "unknown"}),
                dict(id=5, method="tools/call", params={"name": "catalog_search",
                     "arguments": {"type": "kabel", "query": "BFOU", "offset": True}}),
                dict(id=6, method="tools/call", params={"name": "project_read",
                     "arguments": {"path": "other.voltverk"}}),
                dict(id=7, method="tools/call", params={"name": "stage_proposal",
                     "arguments": dict(draft["arguments"], path="other.voltforslag")}),
                dict(method="tools/call", params=draft),
                dict(id=8, method="tools/call", params={"name": "stage_proposal",
                     "arguments": dict(draft["arguments"], base_sha256="stale")}),
                dict(id=9, method="tools/call", params={"name": "project_read"}),
                dict(id=10, method="ping"),
            ]
            payload = b"invalid json\n[]\n" + b"".join(
                json.dumps({"jsonrpc": "2.0", **m}).encode() + b"\n" for m in requests
            )
            server = Path(__file__).resolve().parents[1] / "mcp_server.py"
            proc = subprocess.run([sys.executable, "-I", "-B", str(server), "--project", str(path),
                                   "--proposal", str(out)], input=payload, cwd=folder,
                                  capture_output=True, timeout=15, check=True)
            parse, invalid, init, listed, *replies = map(json.loads, proc.stdout.splitlines())
            self.assertEqual(parse["error"]["code"], -32700)
            self.assertEqual(invalid["error"]["code"], -32600)
            self.assertEqual(init["id"], "start")
            self.assertEqual(init["result"]["protocolVersion"], PROTOCOLS[-1])
            for tool in listed["result"]["tools"]:
                annotations = tool["annotations"]
                self.assertEqual(annotations["readOnlyHint"], tool["name"] != "stage_proposal")
                self.assertFalse(annotations["openWorldHint"] or annotations["destructiveHint"])
            self.assertEqual([msg["id"] for msg in replies], list(range(2, 11)))
            self.assertTrue(all(msg["error"]["code"] == -32602 for msg in replies[:3]))
            self.assertTrue(all(msg["result"]["isError"] for msg in replies[3:7]))
            self.assertIn("project_read", replies[6]["result"]["content"][0]["text"])
            self.assertEqual(json.loads(replies[7]["result"]["content"][0]["text"])["project"], model)
            self.assertEqual(replies[8]["result"], {})
            self.assertFalse(list(path.parent.glob("*.voltforslag")))
            self.assertEqual(path.read_bytes(), original)

    def test_changed_project_requires_restart_before_reading_or_staging(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.voltverk"
            model = example_project()
            save_project(model, path)
            opts = SimpleNamespace(project=path, proposal=path.with_suffix(".voltforslag"), number_proposals=True)
            requests = [{"name": "project_read"}, {"name": "project_read"}, {"name": "evaluate_model"},
                        {"name": "stage_proposal", "arguments": {"summary": "Test", "project": model}}]
            payload = b"".join(json.dumps(dict(jsonrpc="2.0", id=i, method="tools/call", params=p)).encode()
                               + b"\n" for i, p in enumerate(requests))
            with patch("sys.stdin", SimpleNamespace(buffer=BytesIO(payload))):
                session = _serve(opts)
                self.assertEqual(json.loads(next(session)["result"]["content"][0]["text"])["project"], model)
                updated = dict(model, name="Endret i Voltverk")
                save_project(updated, path)
                for _ in range(3):
                    result = next(session)["result"]
                    self.assertTrue(result["isError"])
                    self.assertIn("Start MCP-serveren på nytt", result["content"][0]["text"])
            with patch("sys.stdin", SimpleNamespace(buffer=BytesIO(payload))):
                reply = next(_serve(opts))
                self.assertEqual(json.loads(reply["result"]["content"][0]["text"])["project"], updated)
            self.assertFalse(opts.proposal.exists())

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
