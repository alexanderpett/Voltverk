"""Replace one validated manufacturer catalogue at a time, independently of user profiles."""
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import os
from pathlib import Path
import sqlite3
from urllib.request import HTTPRedirectHandler, Request, build_opener

from vern_exchange import BUNDLED_VERSION, MAX_BYTES, encode, read_archive

FEED = "https://codeload.github.com/alexanderpett/Voltverk/zip/refs/heads/verndata"
SOURCE = "https://github.com/alexanderpett/Voltverk/tree/verndata"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Uventet videresending fra GitHub.")


def download():
    request = Request(FEED, headers={"User-Agent": "Voltverk-catalogue/1", "Accept":"application/zip"})
    with build_opener(_NoRedirect).open(request, timeout=20) as response:
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Katalogfilen er for stor.")
        return raw


def database():
    folder = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(folder) / "Voltverk" / "utstyr.sqlite3"


def _version(value):
    return tuple(map(int, value.split(".")))


def _current(con):
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vern_catalogue'").fetchone():
        return None
    row = con.execute("SELECT version, digest, payload FROM vern_catalogue WHERE slot=1").fetchone()
    if not row or _version(row[0]) < _version(BUNDLED_VERSION):
        return None
    return row


@lru_cache(maxsize=2)
def _unpack(version, digest, raw):
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Den lokale katalogen har feil kontrollsum. Gjenopprett medfølgende bibliotek.")
    index, records = read_archive(raw)
    if index["version"] != version:
        raise ValueError("Ugyldig lokal katalogversjon.")
    return records


def current(path=None):
    path = path or database()
    if Path(path).exists():
        with closing(sqlite3.connect(path, timeout=3)) as con:
            row = _current(con)
        if row:
            return row[0], deepcopy(_unpack(*row))
    from equipment_library import bundled_devices
    return BUNDLED_VERSION, bundled_devices()


@dataclass(frozen=True)
class Update:
    version: str
    old_version: str
    changes: tuple
    count: int
    raw: bytes
    digest: str
    old_digest: str


def _items(rows):
    return {r["id"]: r for r in rows}


def _compare(rows, new):
    prior, proposed = _items(rows), _items(new)
    from equipment_library import _builtins, PROTECTIVE_KINDS
    builtins = _builtins()
    existing_ids = {r["id"].casefold() for r in builtins if r["kind"] not in PROTECTIVE_KINDS}
    # Executable trip models are reviewed with the application. A downloaded
    # file cannot bind an arbitrary product or a new curve to an existing model.
    models = {r["id"]: r["data"] for r in builtins if r["data"].get("protection_model")}
    for uid, device in proposed.items():
        data = device["data"]
        if data.get("protection_model"):
            trusted = models.get(uid)
            if not trusted or any(data.get(k) != trusted.get(k)
                                  for k in (data.keys() | trusted.keys()) - {"description","gtin","etim_class","etim_release"}):
                raise ValueError(f"{uid} krever faglig kontroll av innstillingsmodellen i programmet.")
    if any(uid.casefold() in existing_ids for uid in proposed):
        raise ValueError("Profil-ID i bruk av annet utstyr i Voltverk.")
    changes = []
    for key in sorted(prior.keys() | proposed.keys()):
        old, candidate = prior.get(key), proposed.get(key)
        if old == candidate:
            continue
        if old and candidate:
            if old["kind"] != candidate["kind"] or any(
                old["data"].get(k) != candidate["data"].get(k)
                for k in ("manufacturer", "order_code", "rating", "poles", "operating_system", "characteristic", "device_class", "protection_model", "model", "pole_configuration", "residual_ma", "rcd_type")
            ):
                raise ValueError(f"{key} har endret produktidentitet. Bruk ny profil-ID.")
        kind = "Ny" if not old else "Utgår" if not candidate else "Endret"
        row = candidate or old
        changes.append((kind, row["data"]["manufacturer"], row["data"]["order_code"], row["name"]))
    return tuple(changes)


def _guard_local(con, rows):
    keys = {r["id"].casefold() for r in rows}
    for (uid,) in con.execute("SELECT id FROM profiles"):
        if uid.casefold() in keys:
            raise ValueError("Profil-ID i bruk i ditt lokale bibliotek: " + uid)


def prepare(library, raw):
    index, rows = read_archive(raw)
    version = index["version"]
    old_version, existing = current(library.path)
    if _version(version) < _version(old_version):
        raise ValueError(f"Utgave {version} er eldre enn {old_version}.")
    changes = _compare(existing, rows)
    if changes and version == old_version:
        raise ValueError("Endrede data krever et nytt versjonsnummer.")
    with closing(library._open()) as con:
        _guard_local(con, rows)
    return Update(version, old_version, changes, len(rows), raw, sha256(raw).hexdigest(),
                  sha256(encode(_items(existing))).hexdigest())


def install(library, update):
    """Single writer transaction, including stale-preview and local collision checks."""
    version, digest, raw = update.version, update.digest, update.raw
    rows = _unpack(version, digest, raw)
    if _version(version) <= _version(update.old_version):
        raise ValueError("Denne utgaven er allerede installert.")
    with closing(library._open()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        previous = _current(con)
        if previous:
            old_version, existing = previous[0], _unpack(*previous)
        else:
            from equipment_library import bundled_devices
            old_version, existing = BUNDLED_VERSION, bundled_devices()
        if (old_version != update.old_version or sha256(encode(_items(existing))).hexdigest() != update.old_digest
                or _compare(existing, rows) != update.changes):
            raise ValueError("Biblioteket er endret. Hent oversikten på nytt.")
        _guard_local(con, rows)
        con.execute("CREATE TABLE IF NOT EXISTS vern_catalogue (slot INTEGER PRIMARY KEY CHECK(slot=1),"
                    "version TEXT NOT NULL, digest TEXT NOT NULL, payload BLOB NOT NULL)")
        con.execute("INSERT OR REPLACE INTO vern_catalogue VALUES(1, ?, ?, ?)", (version, digest, raw))


def restore(library):
    from equipment_library import bundled_devices
    with closing(library._open()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        _guard_local(con, bundled_devices())
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vern_catalogue'").fetchone():
            con.execute("DELETE FROM vern_catalogue")
