"""Two desktop clients, named revisions and OS/file failure modes."""

import json
import os
import subprocess
import sys
import time
import tkinter as tk
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from project import example_project, load_project, new_project, save_project
from project_sessions import ProjectConflict, ProjectSession, ReservationError, comparison, lock_file


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "Anlegg Å.voltverk"
        self.base = example_project()
        save_project(self.base, self.path)

    def session(self, **kwargs):
        session = ProjectSession.open(self.path, **kwargs)
        self.addCleanup(session.close)
        return session

    def test_reservation_read_refresh_takeover_and_attribution(self):
        first = self.session(author="Ingeniør A")
        reader = self.session(author="Ingeniør B")
        self.assertTrue(first.writable)
        self.assertFalse(reader.writable)
        self.assertEqual(reader.owner, "Ingeniør A")
        with self.assertRaises(ReservationError):
            reader.save(self.base)
        first.save(self.base, revision="A")
        changed = deepcopy(self.base)
        changed["nodes"][1]["data"]["rating"] = 32
        first.save(changed)
        reader.adopt(reader.read_updates())
        self.assertEqual(reader.model, changed)
        self.assertIsNone(reader.read_updates())
        self.assertEqual(reader.history["revisions"][0]["model"], self.base)
        entry = reader.history["saves"][-1]
        self.assertEqual(entry["by"], "Ingeniør A")
        self.assertEqual(entry["changes"], comparison(self.base, changed))
        self.assertEqual(entry["changes"][0]["field"], ["data", "rating"])
        self.assertEqual(entry["changes"][0]["before"], 63)
        first.close()
        self.assertTrue(reader.reserve())
        reader.reload()
        reader.save(changed, revision="B")
        self.assertEqual(reader.history["saves"][-1]["by"], "Ingeniør B")
        self.assertEqual(load_project(self.path), changed)

    def test_external_edit_invalidates_write_and_retains_history(self):
        session = self.session()
        session.save(self.base, revision="A")
        stale = self.path.read_bytes()
        outsider = new_project("Endret av et annet program")
        self.path.write_text(json.dumps(outsider), encoding="utf-8")
        with self.assertRaises(ProjectConflict):
            session.save(self.base, revision="B")
        self.assertEqual(load_project(self.path), outsider)
        self.assertEqual([r["label"] for r in session.history["revisions"]], ["A"])
        self.path.write_bytes(stale)
        session.reload()
        with self.assertRaisesRegex(ValueError, "unik"):
            session.save(self.base, revision="a")
        self.assertEqual(self.path.read_bytes(), stale)
        with (
            patch("project.os.replace", side_effect=PermissionError),
            self.assertRaises(PermissionError),
        ):
            session.save(self.base, revision="B")
        self.assertEqual(self.path.read_bytes(), stale)
        self.assertFalse(list(self.path.parent.glob("*.tmp")))

    def test_copies_history_and_immutable_snapshots_and_ignores_noop_save(self):
        source = self.session()
        source.save(self.base, revision="A")
        change = deepcopy(self.base)
        change["settings"]["defaults"] = {"voltage": 690}
        target = ProjectSession.open(self.path.with_name("Kopi.voltverk"), create=True, author="B")
        self.addCleanup(target.close)
        target.save(change, fork=source)
        self.assertEqual(target.history["revisions"][0]["model"], self.base)
        log = target.history["saves"][-1]
        self.assertEqual(log["copied_from"], self.path.name)
        self.assertEqual(log["by"], "B")
        previous = target.path.read_bytes()
        target.save(change)
        self.assertEqual(target.path.read_bytes(), previous)
        self.assertEqual(source.model, self.base)
        self.assertEqual(target.model, change)
        self.assertNotIn("voltverk_history", target.history["revisions"][0]["model"])

    def test_public_save_preserves_audit_and_refuses_to_overwrite_a_reserved_file(self):
        writer = self.session()
        writer.save(self.base, revision="A")
        model = load_project(self.path)
        model["name"] = "Revidert"
        with self.assertRaises(ReservationError):
            save_project(model, self.path)
        writer.close()
        save_project(model, self.path)
        reopened = self.session()
        self.assertEqual(reopened.history["revisions"][0]["model"], self.base)
        self.assertEqual(reopened.history["saves"][-1]["changes"][0]["after"], "Revidert")

    def test_crashed_process_releases_lock(self):
        code = (
            "import sys; from project_sessions import ProjectSession; "
            "s=ProjectSession.open(sys.argv[1],author='Prosess A'); "
            "print(s.writable, flush=True); sys.stdin.readline()"
        )
        process = subprocess.Popen(
            [sys.executable, "-c", code, str(self.path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            cwd=Path(__file__).resolve().parents[1],
        )
        try:
            self.assertEqual(process.stdout.readline().strip(), "True")
            reader = self.session()
            self.assertFalse(reader.writable)
            process.kill()
            process.wait(timeout=10)
            self.assertTrue(reader.reserve())
            reader.check_writer()
        finally:
            process.kill()
            process.wait(timeout=10)
            process.stdout.close()
            process.stdin.close()

    def test_release_diff_distinguishes_removal_missing_and_null(self):
        left = deepcopy(self.base)
        left["nodes"][1]["data"]["remark"] = None
        right = deepcopy(self.base)
        right["nodes"] = [n for n in right["nodes"] if n["id"] != "M1"]
        rows = comparison(left, right)
        removed = next(r for r in rows if r["id"] == "M1")
        self.assertNotIn("after", removed)
        self.assertNotIn("after", next(r for r in rows if r["field"] == ["data", "remark"]))

    def test_removing_live_guard_cannot_enable_two_writers(self):
        first = self.session()
        try:
            lock_file(self.path).unlink()
        except PermissionError:
            # Windows can deny deletion as long as the file is open.
            self.assertFalse(self.session().writable)
            first.check_writer()
            return
        second = self.session()
        self.assertTrue(second.writable)
        with self.assertRaises(ReservationError):
            first.save(self.base, revision="A")


class DesktopSessionTests(unittest.TestCase):
    def setUp(self):
        from main import App

        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.addCleanup(self.root.destroy)
        config = patch.dict(os.environ, LOCALAPPDATA=self.folder.name)
        config.start()
        self.addCleanup(config.stop)
        self.app = App(self.root)
        self.app.error = lambda error: self.fail(str(error))
        self.path = Path(self.folder.name).resolve() / "Anlegg.voltverk"
        save_project(example_project(), self.path)
        self.root.update()

    def test_menu_normal_save_cancel_revision_then_compare(self):
        self.app.open(self.path)
        with patch("tkinter.simpledialog.askstring", return_value=None):
            self.app.revision_new()
        self.assertFalse(self.app.session.history["revisions"])
        self.app.add("load", 10, 60)
        with patch("tkinter.simpledialog.askstring", return_value="01"):
            self.app.revision_new()
        self.assertEqual(len(self.app.session.history["revisions"]), 1)
        self.app.add("lamp", 10, 70)
        self.app.revision_view()
        dialogs = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)]
        self.assertEqual(dialogs[-1].title(), "Revisjoner og endringslogg")
        dialogs[-1].destroy()
        with patch("tkinter.messagebox.askyesnocancel", return_value=None):
            self.app.open(self.path)
        self.assertTrue(self.app.session.writable)
        self.assertNotEqual(self.app.project, self.app.clean)

    def test_read_only_polls_releases_and_save_as_preserves_open_project(self):
        writer = ProjectSession.open(self.path, author="A")
        self.addCleanup(writer.close)
        self.app.open(self.path)
        self.assertTrue(self.app.is_reader())
        before = deepcopy(self.app.project)
        self.app.add("ups", 10, 10)
        self.assertEqual(self.app.project, before)
        change = deepcopy(before)
        change["name"] = "Sist lagret av A"
        writer.save(change, revision="01")
        deadline = time.monotonic() + 5
        while self.app.project != change and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.02)
        self.assertEqual(self.app.project, change)
        self.app.reserve_current()
        self.assertTrue(self.app.is_reader())
        with patch("tkinter.filedialog.asksaveasfilename", return_value=""):
            self.assertFalse(self.app.save(True))
        self.assertEqual(self.app.path, self.path)
        writer.close()
        self.app.reserve_current()
        self.assertFalse(self.app.is_reader())
        self.app.add("load", 12, 45)
        with patch("tkinter.messagebox.askyesnocancel", return_value=None):
            self.app.release_current()
        self.assertFalse(self.app.is_reader())
        with patch("tkinter.messagebox.askyesnocancel", return_value=False):
            self.app.release_current()
        self.assertTrue(self.app.is_reader())
        self.assertEqual(self.app.project, change)
        target = self.path.with_name("Anlegg B.voltverk")
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)):
            self.assertTrue(self.app.save(True))
        self.assertFalse(self.app.is_reader())
        self.assertEqual(self.app.path, target)
        self.assertEqual(self.app.session.history["revisions"][0]["label"], "01")
        with patch("tkinter.filedialog.askopenfilename", return_value=""):
            self.app.open()
        self.assertEqual(self.app.path, target)
        self.app.switch(new_project())
        other = ProjectSession.open(target)
        self.addCleanup(other.close)
        self.assertTrue(other.writable)
