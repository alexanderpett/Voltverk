"""Exercise the actual AI ribbon and generated Copilot command without a network or user configuration."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from copilot_setup import CLIENTS, TEST_PROMPT, CopilotSetup, ProposalPicker, check_server, configuration, install_config
from main import App
from mcp_server import proposal, read_proposal
from project import example_project, new_project, save_project


class ConfigTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name).resolve() / "Privat arbeidsmappe"
        self.folder.mkdir()
        self.file = self.folder / "Tavle Øst.voltverk"
        self.model = example_project()
        save_project(self.model, self.file)

    def test_generated_server_returns_project_and_stages_two_drafts_separately(self):
        original = self.file.read_bytes()
        self.assertEqual(check_server(self.file), 8)
        self.assertEqual(check_server(self.file, proposals=False), 7)
        draft = dict(self.model, name="Nytt navn")
        args = dict(project=draft, summary="Endre navn")
        calls = [
            dict(id=1, method="initialize", params={"protocolVersion": "2025-11-25"}),
            dict(method="notifications/initialized"),
            dict(id=2, method="tools/call", params={"name": "project_read"}),
            *(dict(id=i, method="tools/call", params={"name": "stage_proposal", "arguments": args}) for i in (3, 4)),
        ]
        payload = "".join(json.dumps({"jsonrpc": "2.0", **call}) + "\n" for call in calls).encode()
        for writable in (False, True):
            entry = configuration(self.file, proposals=writable)["mcpServers"]["voltverk"]
            result = subprocess.run([entry["command"], *entry["args"]], input=payload, cwd=self.folder,
                                    capture_output=True, timeout=15, check=True,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            _, project, one, two = [json.loads(line)["result"] for line in result.stdout.splitlines()]
            self.assertEqual(json.loads(project["content"][0]["text"])["project"], self.model)
            if not writable:
                self.assertTrue(one["isError"] and two["isError"])
                self.assertFalse(list(self.folder.glob("*.voltforslag")))
                continue
            for reply, name in ((one, "Tavle Øst.voltforslag"), (two, "Tavle Øst.2.voltforslag")):
                self.assertEqual(json.loads(reply["content"][0]["text"])["file"], name)
                self.assertEqual(read_proposal(self.folder / name, self.model)["project"], draft)
        self.assertEqual(self.file.read_bytes(), original)

    def test_installed_client_commands_read_the_right_project_from_another_folder(self):
        workspace = self.folder / "Øving med Copilot"
        workspace.mkdir()
        # Only run files just generated in this private, empty test directory.
        for client, relative, schema in (("code", ".mcp.json", "mcpServers"), ("cli", ".mcp.json", "mcpServers"),
                                         ("legacy", ".vscode/mcp.json", "servers"), ("vs", ".vs/mcp.json", "servers")):
            with self.subTest(client=client):
                dest = install_config(self.file, workspace, proposals=False, client=client)
                self.assertEqual(dest, workspace / relative)
                data = json.loads(dest.read_bytes())
                self.assertEqual(set(data), {schema})
                entry = data[schema]["voltverk"]
                self.assertEqual(entry["type"], "stdio")
                self.assertEqual("tools" in entry, schema == "mcpServers")
                self.assertNotIn("--proposal", entry["args"])
                calls = (dict(id=1, method="initialize", params={"protocolVersion": "2025-11-25",
                         "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}),
                         dict(method="notifications/initialized"),
                         dict(id=2, method="tools/call", params={"name": "project_read", "arguments": {}}))
                payload = "".join(json.dumps({"jsonrpc": "2.0", **c}) + "\n" for c in calls)
                result = subprocess.run([entry["command"], *entry["args"]], input=payload.encode(), cwd=workspace,
                                        capture_output=True, timeout=15, check=True,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                _, response = [json.loads(line)["result"] for line in result.stdout.splitlines()]
                self.assertEqual(json.loads(response["content"][0]["text"])["project"], self.model)

    def test_local_check_rejects_stale_projects_and_misleading_server_responses(self):
        with patch("copilot_setup.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "endret"):
                check_server(self.file, expected_model=dict(self.model, name="Changed"))
            run.assert_not_called()
            run.return_value.returncode = 0
            for reply in ({"isError": True}, {"content": []},
                          {"content": [{"text": json.dumps({"project": new_project()})}]}):
                replies = [{"serverInfo": {"name": "voltverk-local"}, "capabilities": {"tools": {}}},
                           {"tools": [{"name": name} for name in ("project_read", "evaluate_model", "stage_proposal")]},
                           reply]
                run.return_value.stdout = b"\n".join(json.dumps(dict(jsonrpc="2.0", id=i, result=r)).encode()
                                                       for i, r in enumerate(replies, 1))
                with self.assertRaisesRegex(ValueError, "project_read"):
                    check_server(self.file)
            run.side_effect = subprocess.TimeoutExpired(["private-command"], 15)
            with self.assertRaisesRegex(ValueError, "15"):
                check_server(self.file)

    def test_home_and_incomplete_windows_package_do_not_fall_back_to_global_settings(self):
        with patch("copilot_setup.Path.home", return_value=self.folder):
            with self.assertRaisesRegex(ValueError, "global"):
                install_config(self.file, self.folder)
        self.assertFalse((self.folder / ".mcp.json").exists())
        (self.folder / "runtime").mkdir()
        program = self.folder / "program"
        program.mkdir()
        (program / "mcp_server.py").touch()
        with patch("copilot_setup.BASE", program), patch("copilot_setup.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "Python"):
                check_server(self.file)
            run.assert_not_called()

    def test_portable_command_and_both_config_schemas(self):
        program = self.folder / "program"
        runtime = self.folder / "runtime" / "python.exe"
        runtime.parent.mkdir()
        runtime.touch()
        with patch("copilot_setup.BASE", program):
            for legacy, group, relative in ((False, "mcpServers", ".mcp.json"), (True, "servers", ".vscode/mcp.json")):
                dest = install_config(self.file, self.folder, legacy=legacy, proposals=False)
                self.assertEqual(dest, self.folder / relative)
                entry = json.loads(dest.read_text(encoding="utf-8"))[group]["voltverk"]
                self.assertEqual(entry["type"], "stdio")
                self.assertEqual(entry["command"], str(runtime))
                self.assertEqual(entry["args"], ["-I", "-B", str(program / "mcp_server.py"), "--project", str(self.file)])
                self.assertEqual("tools" in entry, not legacy)
        with self.assertRaises(ValueError):
            configuration(self.folder / "${workspaceFolder}.voltverk")

    def test_merge_and_confirmation_preserve_other_servers_and_concurrent_edits(self):
        path = self.folder / ".mcp.json"
        other = {"command": "keep-this"}
        path.write_text(json.dumps({"mcpServers": {"other": other}, "inputs": []}), encoding="utf-8")
        self.assertEqual(install_config(self.file, self.folder), path)
        original = path.read_bytes()
        self.assertEqual(install_config(self.file, self.folder), path)
        self.assertIsNone(install_config(self.file, self.folder, proposals=False, confirm=lambda _: False))
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(install_config(self.file, self.folder, proposals=False, confirm=lambda _: True), path)
        data = json.loads(path.read_bytes())
        self.assertEqual(data["inputs"], [])
        self.assertEqual(data["mcpServers"]["other"], other)
        self.assertNotIn("--proposal", data["mcpServers"]["voltverk"]["args"])
        with self.assertRaises(ValueError):
            install_config(self.file, self.folder, confirm=lambda p: p.write_bytes(b'{}'))
        self.assertEqual(path.read_bytes(), b'{}')

    def test_unknown_or_ambiguous_configuration_is_left_untouched(self):
        path = self.folder / ".mcp.json"
        for raw in [b'// comment\n{}', b'{"mcpServers":null}', b'{"servers":{}}',
                    b'{"mcpServers":{}, "mcpServers":{}}']:
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                install_config(self.file, self.folder)
            self.assertEqual(path.read_bytes(), raw)
        with self.assertRaises(ValueError):
            install_config(path, self.folder)


class CopilotDesktop(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name).resolve()
        self.file = self.folder / "Demo Øst.voltverk"
        env = patch.dict(os.environ, LOCALAPPDATA=directory.name, XDG_DATA_HOME=directory.name,
                         XDG_CONFIG_HOME=directory.name)
        env.start()
        self.addCleanup(env.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        errors = []
        self.root.report_callback_exception = lambda _exc, value, _tb: errors.append(str(value))
        self.addCleanup(self.assertEqual, errors, [])
        self.app = App(self.root)
        self.addCleanup(self.app.end_session)
        self.root.update()

    def click(self, key, window):
        self.app.ribbon.show("AI")
        self.root.update()
        label = self.app.ribbon.buttons[key][1][2]
        label.event_generate("<ButtonPress-1>", x=4, y=5)
        label.event_generate("<ButtonRelease-1>", x=4, y=5)
        self.root.update()
        return next(widget for widget in self.root.winfo_children() if isinstance(widget, window))

    def test_connect_from_unsaved_project_test_copy_install_and_change_client(self):
        with patch("main.filedialog.asksaveasfilename", return_value="") as save:
            setup = self.click("agent_config", CopilotSetup)
            save.assert_not_called()
            setup.save_btn.invoke()
            self.assertTrue(setup.actions[2].instate(["disabled"]))
        with patch("main.filedialog.asksaveasfilename", return_value=str(self.file)):
            setup.save_btn.invoke()
        self.root.update()
        test, copy, install, launch = setup.actions
        self.assertTrue(launch.instate(["disabled"]))
        test.invoke()
        self.assertIn("8 verktøy", setup.status.cget("text"))
        with patch.object(setup, "clipboard_clear"), patch.object(setup, "clipboard_append") as clipboard:
            copy.invoke()
            clipboard.assert_called_once_with(setup.json_text)
        install.invoke()
        self.assertEqual(json.loads((self.folder / ".mcp.json").read_bytes()), configuration(self.file))
        with patch("copilot_setup.webbrowser.open", return_value=True) as web, \
                patch("copilot_setup.os.startfile", create=True) as windows:
            launch.invoke()
            self.assertEqual(web.call_count + windows.call_count, 1)
        setup.client.current(1)
        setup.client.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertTrue(launch.instate(["disabled"]))
        self.assertIn("servers", json.loads(setup.json_text))
        setup.destroy()

    def test_cli_and_visual_studio_offer_the_test_prompt_without_starting_vs_code(self):
        base = new_project()
        save_project(base, self.file)
        self.app.switch(deepcopy(base), self.file)
        with patch.object(self.app, "is_reader", return_value=True):
            setup = self.click("agent_config", CopilotSetup)
            for client, relative in (("cli", ".mcp.json"), ("vs", ".vs/mcp.json")):
                setup.client.current(tuple(CLIENTS).index(client))
                setup.client.event_generate("<<ComboboxSelected>>")
                self.root.update()
                self.assertFalse(setup.proposals.get())
                self.assertTrue(setup.actions[-1].instate(["disabled"]))
                setup.actions[2].invoke()
                data = json.loads((self.folder / relative).read_bytes())
                self.assertEqual(data, configuration(self.file, client=client, proposals=False))
                with patch.object(setup, "clipboard_clear"), patch.object(setup, "clipboard_append") as copy:
                    setup.actions[-1].invoke()
                    copy.assert_called_once_with(TEST_PROMPT)
            setup.destroy()

    def test_proposal_picker_rejects_stale_and_allows_undo_before_saving(self):
        base = new_project()
        save_project(base, self.file)
        self.app.switch(deepcopy(base), self.file)
        original = self.file.read_bytes()
        picker = self.click("review_proposal", ProposalPicker)
        self.assertTrue(picker.show_button.instate(["disabled"]))
        draft = dict(base, name="Nytt navn")
        path = self.folder / "Demo Øst.2.voltforslag"
        path.write_text(json.dumps(proposal(draft, base, "Gammelt forslag")), encoding="utf-8")
        (self.folder / "Annen.voltforslag").touch()
        picker.refresh()
        self.assertEqual(picker.files, [path])
        with patch("copilot_setup.messagebox.showerror") as error:
            picker.show_button.invoke()
            error.assert_called_once()
        path.write_text(json.dumps(proposal(base, draft, "Nytt forslag")), encoding="utf-8")
        picker.show_button.invoke()
        self.root.update()
        preview = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)
                       and w.title() == "Gjennomgå agentforslag")
        self.assertEqual(self.app.project, base)
        apply = next(b for panel in preview.winfo_children() for b in panel.winfo_children()
                     if isinstance(b, ttk.Button) and b.cget("text") == "Bruk i tegningen")
        apply.invoke()
        self.assertEqual(self.app.project, draft)
        self.assertEqual(self.file.read_bytes(), original)
        self.app.undo()
        self.assertEqual(self.app.project, base)


if __name__ == "__main__":
    unittest.main()
