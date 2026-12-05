"""Portable project revisions and single-writer sessions for local files and SMB shares."""

import errno
import getpass
import hashlib
import json
import os
import socket
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from project import _write_project, decode_project, new_project, validate_project

HISTORY_KEY = "voltverk_history"
_MISSING = object()


class ReservationError(OSError):
    pass


class ProjectConflict(ValueError):
    pass


def operator_name():
    name = getpass.getuser()
    domain = os.environ.get("USERDOMAIN") if os.name == "nt" else None
    return f"{domain}\\{name}" if domain else name


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def windows_sync_mounts():
    import winreg

    # SharePoint document libraries can appear as Company/Team - Documents, outside the
    # ordinary OneDriveCommercial root. The sync provider registers each mount separately.
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\SyncEngines\Providers\OneDrive")
    except OSError:
        return
    with root:
        for index in range(winreg.QueryInfoKey(root)[0]):
            try:
                name = winreg.EnumKey(root, index)
                with winreg.OpenKey(root, name) as key:
                    mount = winreg.QueryValueEx(key, "MountPoint")[0]
                if isinstance(mount, str) and mount:
                    yield mount
            except OSError:
                continue


def sync_folder(path):
    """Recognize common *local replicas* where OS locks cannot coordinate machines."""
    path = Path(path).resolve()
    if str(path).startswith("\\\\"):
        return False
    for variable in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        root = os.environ.get(variable)
        if root and path.is_relative_to(Path(root).resolve()):
            return True
    if os.name == "nt" and any(
        path.is_relative_to(Path(mount).resolve()) for mount in windows_sync_mounts()
    ):
        return True
    return any(
        part.casefold() in {"onedrive", "dropbox"} or part.casefold().startswith("onedrive - ")
        for part in path.parts
    )


def comparison(before, after):
    """Diff the drawing by stable object ID, including added/deleted attributes and project settings."""
    rows = []

    def change(scope, uid, title, path, left, right):
        row = {"scope": scope, "id": uid, "title": title, "field": list(path)}
        if left is not _MISSING:
            row["before"] = deepcopy(left)
        if right is not _MISSING:
            row["after"] = deepcopy(right)
        rows.append(row)

    def walk(scope, uid, title, path, left, right):
        if left == right:
            return
        if isinstance(left, dict) and isinstance(right, dict):
            for key in sorted(left.keys() | right.keys()):
                walk(scope, uid, title, (*path, key), left.get(key, _MISSING), right.get(key, _MISSING))
        else:
            change(scope, uid, title, path, left, right)

    for collection, scope in (("nodes", "Symbol"), ("edges", "Forbindelse")):
        old = {o["id"]: o for o in before[collection]}
        new = {o["id"]: o for o in after[collection]}
        for key in sorted(old.keys() | new.keys()):
            item = new.get(key) or old[key]
            title = item["data"].get("tag") or item.get("name") or key
            walk(scope, key, str(title), (), old.get(key, _MISSING), new.get(key, _MISSING))
        # Existing objects' relative order is part of the file, even if they did not move on paper.
        old_order = [key for key in old if key in new]
        new_order = [key for key in new if key in old]
        if old_order != new_order:
            change("Prosjekt", "", "", (collection, "rekkefølge"), old_order, new_order)
    for key in sorted((before.keys() | after.keys()) - {"nodes", "edges", HISTORY_KEY}):
        walk("Prosjekt", "", "", (key,), before.get(key, _MISSING), after.get(key, _MISSING))
    return rows


def blank_history():
    return {"version": 1, "revisions": [], "saves": []}


def split_document(raw):
    model = decode_project(raw.decode("utf-8-sig"))
    hist = model.pop(HISTORY_KEY, blank_history())
    if not (
        isinstance(hist, dict)
        and hist.get("version") == 1
        and all(isinstance(hist.get(key), list) for key in ("revisions", "saves"))
    ):
        raise ValueError("Ukjent revisjonsformat. Åpne filen med en kompatibel Voltverk-versjon.")
    labels = set()
    for entry in hist["revisions"]:
        if (
            not _valid_entry(entry)
            or not isinstance(entry.get("label"), str)
            or not entry["label"].strip()
        ):
            raise ValueError("Prosjektet inneholder en ugyldig revisjon.")
        if entry["label"].casefold() in labels:
            raise ValueError("Prosjektet har gjentatte revisjonsbetegnelser.")
        labels.add(entry["label"].casefold())
        validate_project(entry.get("model"))
        if HISTORY_KEY in entry["model"]:
            raise ValueError("Revisjonen inneholder nøstet historikk.")
    for entry in hist["saves"]:
        if not _valid_entry(entry) or not isinstance(entry.get("changes"), list):
            raise ValueError("Prosjektet inneholder en ugyldig endringslogg.")
        for row in entry["changes"]:
            if not (
                isinstance(row, dict)
                and all(isinstance(row.get(key), str) for key in ("scope", "id", "title"))
                and isinstance(row.get("field"), list)
                and all(isinstance(key, str) for key in row["field"])
                and ("before" in row or "after" in row)
            ):
                raise ValueError("En feltendring i prosjektloggen kan ikke leses.")
    return model, hist


def _valid_entry(entry):
    return isinstance(entry, dict) and all(isinstance(entry.get(key), str) for key in ("at", "by"))


def _stamp(stat):
    return (stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_size)


def disk_state(path):
    with path.open("rb") as stream:
        raw = stream.read()
        stamp = _stamp(os.fstat(stream.fileno()))
    return raw, hashlib.sha256(raw).hexdigest(), stamp


def lock_file(path):
    # The inode must remain stable across atomic replacements of the .voltverk document.
    return path.with_name("." + path.name + ".vlock")


def _windows_lock(stream, *, unlock=False):
    import ctypes
    import msvcrt
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    action = kernel.UnlockFile if unlock else kernel.LockFile
    action.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
    action.restype = wintypes.BOOL
    if not action(msvcrt.get_osfhandle(stream.fileno()), 0, 0, 1, 0):
        code = ctypes.get_last_error()
        if not unlock and code == 33:  # ERROR_LOCK_VIOLATION, including on a remote SMB handle
            raise BlockingIOError(errno.EAGAIN, "Prosjektet er allerede reservert.")
        raise ctypes.WinError(code)


def _take_lock(stream):
    if os.name == "nt":
        _windows_lock(stream)
    else:
        import fcntl

        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _lock_info(stream):
    stream.seek(1)
    try:
        info = json.loads(stream.read(8192))
        return info if isinstance(info, dict) else {}
    except (ValueError, UnicodeError):
        return {}


class ProjectSession:
    """A held kernel lock authorizes writes until close or process exit. Readers hold no lock."""

    def __init__(self, path, author=None):
        self.path = Path(path).expanduser().resolve()
        self.author = author or operator_name()
        self.lock = None
        self.token = uuid4().hex
        self.owner = ""
        self.model = None
        self.history = blank_history()
        self.digest = None
        self.stamp = None

    @classmethod
    def open(cls, path, *, author=None, reading=False, create=False):
        session = cls(path, author)
        try:
            if not reading:
                session.reserve()
            try:
                if create and session.writable and session.path.stat().st_size == 0:
                    raw, session.digest, session.stamp = disk_state(session.path)
                    if raw:
                        session.model, session.history = split_document(raw)
                else:
                    session.reload()
            except FileNotFoundError:
                if not create or not session.writable:
                    raise
            return session
        except BaseException:
            session.close()
            raise

    @property
    def writable(self):
        return self.lock is not None

    def reserve(self):
        if self.writable:
            return True
        path = lock_file(self.path)
        try:
            # Opening with O_CREAT, without truncate or append, preserves an existing writer's record.
            fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o666)
        except PermissionError:
            self.owner = "skrivebeskyttet mappe"
            return False
        stream = os.fdopen(fd, "r+b", buffering=0)
        try:
            try:
                _take_lock(stream)
            except OSError as exc:
                if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                    raise
                self.owner = str(_lock_info(stream).get("by", "annen bruker"))
                return False
            stream.seek(1)
            info = {"token": self.token, "by": self.author, "host": socket.gethostname(), "at": now()}
            stream.write(json.dumps(info, ensure_ascii=True).encode("ascii"))
            stream.truncate()
            self.lock = stream
            self.owner = self.author
            return True
        finally:
            if self.lock is not stream:
                stream.close()

    def close(self):
        if self.lock is not None:
            # Stale owner text is ignored unless another process actually holds the lock.
            stream, self.lock = self.lock, None
            try:
                if os.name == "nt":
                    _windows_lock(stream, unlock=True)
            except OSError:
                pass  # Closing (or a previously disconnected handle) also drops this process's lock.
            finally:
                stream.close()

    def check_writer(self):
        guard = self.lock
        if not guard:
            raise ReservationError(
                "Prosjektet er åpnet med lesetilgang. Reserver det eller velg Lagre som."
            )
        # Verify the named sidecar still corresponds to this handle, and our lease is intact.
        if (
            not os.path.samestat(os.fstat(guard.fileno()), lock_file(self.path).stat())
            or _lock_info(guard).get("token") != self.token
        ):
            raise ReservationError(
                "Reservasjonen er brutt. Lagre en separat kopi og åpne prosjektet på nytt."
            )

    def read(self):
        raw, digest, stamp = disk_state(self.path)
        model, history = split_document(raw)
        return model, history, digest, stamp

    def adopt(self, state):
        self.model, self.history, self.digest, self.stamp = state

    def reload(self):
        self.adopt(self.read())

    def read_updates(self):
        if self.stamp == _stamp(self.path.stat()):
            return None
        return self.read()

    def check_current(self):
        self.check_writer()
        try:
            digest = disk_state(self.path)[1]
        except FileNotFoundError:
            digest = None
        if digest != self.digest:
            raise ProjectConflict(
                "Prosjektfilen er endret eller flyttet siden åpning. "
                "Behold arbeidet med Lagre som, eller åpne siste utgave på nytt."
            )

    def save(self, model, *, revision=None, fork=None):
        self.check_writer()
        validate_project(model)
        if HISTORY_KEY in model:
            raise ValueError("Arbeidsmodellen kan ikke inneholde innebygd historikk.")
        if fork:
            baseline, archive = fork.model, fork.history
        else:
            baseline, archive = self.model, self.history
        changes = comparison(baseline if baseline is not None else new_project(), model)
        revision = revision.strip() if revision is not None else None
        if revision is not None and (
            not revision
            or any(r["label"].casefold() == revision.casefold() for r in archive["revisions"])
        ):
            raise ValueError("Velg en ny, unik revisjonsbetegnelse.")

        self.check_current()
        if not changes and revision is None and self.digest and fork is None:
            return
        history = {**archive, "saves": list(archive["saves"]), "revisions": list(archive["revisions"])}
        identity = {"by": self.author, "at": now()}
        event = {**identity, "changes": changes}
        if fork:
            event["copied_from"] = fork.path.name
        if revision is not None:
            history["revisions"].append({**identity, "label": revision, "model": deepcopy(model)})
            event["revision"] = revision
        history["saves"].append(event)
        document = {**model, HISTORY_KEY: history}
        _write_project(document, self.path, self.check_current)
        # The saved bytes and baseline must refer to the same file, including when a legacy editor
        # ignores reservations and immediately replaces our document.
        raw, digest, stamp = disk_state(self.path)
        disk_model, disk_history = split_document(raw)
        if disk_model != model or disk_history != history:
            raise ProjectConflict(
                "En annen prosess erstattet prosjektet under lagring. Behold din kopi med Lagre som."
            )
        self.adopt((disk_model, disk_history, digest, stamp))
