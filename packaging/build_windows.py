"""Build a portable Windows x64 package with a relocatable native GUI launcher.

Usage: python packaging/build_windows.py [-o Voltverk-Windows-x64.zip]
       [--runtime python-runtime.tar.gz | --from-release Voltverk-2.5-Windows-x64.zip]

The build machine may run Windows, Linux or macOS. End users need only Windows.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import io
from pathlib import Path
import tarfile
import tempfile
import zlib
from launcher_icon import with_icon
from release_files import APPLICATION_ICONS, GUIDE_FILES, PUBLIC_PROJECTS, PUBLIC_TESTS, app_files
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

RELEASE = "20261124"
RUNTIME = (
    f"cpython-3.13.18+{RELEASE}-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
)
URL = f"https://github.com/astral-sh/python-build-standalone/releases/download/{RELEASE}/{RUNTIME}"
SHA256 = "a455077dd29dd8637b3ab6d745fc0a210d3504a0dd6bd31195ce1e11a81ec9ae"
DISTLIB = "python/Lib/site-packages/pip/_vendor/distlib/"
ROOT = Path(__file__).resolve().parents[1]
BASE_RELEASE_HASHES = {
    "925169d20b007ef9ade1f46dacc4fa686f84407c4951dd19f5a07ed71d7bda1a",  # 2.2
    "ece8ac7d368f705476c60029a580cb29f774c691687352f4e8a224ae26799c30",  # 2.3
    "c7f36df0d3c19a49cd8bec373fc4e7f5b9fb66737f46ccc0c82a921b20d9a8bd",  # 2.4
    "9b10505df2d6c7cdfda804a8fe12bc13bd4f1a4a2713b78d309ba71a6b429064",  # 2.5
}

# Only distributable code belongs in the Windows package. This excludes local
# engineering fixtures, debug tools, customer data and temporary helper scripts.
MODULES = frozenset("""
app_settings first_run localization motor_starter ribbon ribbon_icons copilot_setup dc_supply report_basis
ac_fault arc_flash arc_flash_catalog arc_flash_calc arc_flash_coefficients arc_flash_transitions arc_flash_ui
board_overview cable_catalog cable_editor_ui cable_method_e cable_overview cable_screening cable_table circuit_editor circuit_fields component_forms coupled_sources
coordination_cable coordination_export coordination_plot coordination_tables coordination_ui
curve_steps curve_continuation curve_rescale vern_settings vern_settings_ui
dc_endpoint endpoint_cable endpoint_protection endpoint_report fault_trip_evidence
diagram_symbols drawing editor_actions engine engineering equipment_library equipment_types field_guidance
febdok_reader febdok_equipment febdok_network febdok_import_ui
inspector main manufacturer_clearing manufacturer_curves mcb_characteristic mcp_server native_layout nsx630_characteristic overload phase_loads
project project_options project_history_ui project_sessions protection_picker
protection_characteristics protection_curves protection_study protective_catalog remedies report report_print result_values special_checks
shock_protection spare_feeder spreadsheet standard_basis standard_profile_ui table_import
thermal_withstand time_current upstream ups_operation
vern_additions vern_clearing_catalog vern_electronic vern_reference vern_exchange vern_store vern_updates vern_etim
vern_abb_catalog vern_industrial_catalog vern_schneider_catalog vern_siemens_catalog
""".split())
PUBLIC_DATA = (
    "Brukerveiledning.md", "Faggrunnlag.html", "README.md", "CONTRIBUTING.md", "THIRD_PARTY.md", "LICENSE", "cable_catalog_data.csv",
    "fonts/DejaVuSans.ttf", "fonts/DejaVuSans-Bold.ttf", "fonts/LICENSE.txt",
    *APPLICATION_ICONS, *GUIDE_FILES, *PUBLIC_PROJECTS, *PUBLIC_TESTS,
)
PACKAGING = (
    "Tcl-8.6.15.txt", "build_windows.py", "launcher_icon.py", "release_files.py", "pdf-dependencies.json",
    "runtime-notices/CPython-3.13.18-license-and-credits.txt", "runtime-notices/Expat-2.9.0.txt",
    "runtime-notices/OpenSSL-3.5.9.txt", "runtime-notices/libffi.txt", "runtime-notices/zlib-1.4.txt",
)

BOOTSTRAP = """\
import ctypes
from pathlib import Path
import runpy
import sys
import traceback

base = Path(sys.argv[0]).resolve().parent
app = base / 'program'
sys.path.insert(0, str(app))
try:
    runpy.run_path(str(app / 'main.py'), run_name='__main__')
except Exception:
    ctypes.windll.user32.MessageBoxW(None, traceback.format_exc(), 'Voltverk', 16)
    raise SystemExit(1)
"""
INSTRUCTIONS = """Voltverk 2026.12.7 for Windows x64

Tidlig utgave. Kontroller beregninger uavhengig før bruk til dimensjonering.
Bruk en kopi av prosjektet.

Velg «Pakk ut alle» på ZIP-filen, åpne mappen Voltverk og dobbeltklikk
Voltverk.exe. Hele mappen kan flyttes samlet. Programmet kjører lokalt.

Ved oppgradering lagrer du åpne tegninger, avslutter Voltverk og pakker ut 2026.12.7
i en ny mappe. Åpne en eksisterende .voltverk-fil fra Fil-menyen. Last ned og
ta vare på sikkerhetskopier av eventuelle dokumenter som ligger i den gamle
programmappen før du fjerner den. Utstyrsbiblioteket følger brukerprofilen.

Voltverks kildekode og lisens ligger i program. Se program/README.md og program/LICENSE.
Komponentenes opphav og vilkår er beskrevet i program/THIRD_PARTY.md. Python og Tcl/Tk følger med i runtime.
Lisensvilkår for medfølgende komponenter ligger i runtime/LICENSE.txt,
runtime/tcl/tk8.6/license.terms og lisensmappen. Lisensene gjelder også
ved videredistribusjon. Python-distribusjonens opphav og kontrollsum
står i program/packaging/build_windows.py. Tilleggsvilkår for OpenSSL,
libffi, Expat og zlib finnes i program/packaging/runtime-notices.

PDF-rapportene bruker ReportLab, Pillow, charset-normalizer og DejaVu Sans.
Python-pakkenes egne lisensfiler ligger under runtime/Lib/site-packages.
Fontlisensen ligger i program/fonts/LICENSE.txt. Programvaren bygger delvis
på arbeid fra FreeType Team. Pakkens versjoner og SHA-256-kontrollsummer
står i program/packaging/pdf-dependencies.json.
"""


def add(zf: ZipFile, path: str, data: bytes) -> None:
    info = ZipInfo(path, (2026, 1, 1, 0, 0, 0))
    info.external_attr = 0o100644 << 16
    # Some wheel metadata files are empty or only two bytes long. WinGet
    # rejects ZIP entries that grow disproportionately during compression.
    info.compress_type = ZIP_DEFLATED if len(zlib.compress(data)) < len(data) else ZIP_STORED
    zf.writestr(info, data)


def write_application(dest: ZipFile) -> None:
    allowed = {name + ".py" for name in MODULES}.union(PUBLIC_DATA)
    seen = set()
    for name, data in app_files(ROOT):
        if name in allowed:
            add(dest, "Voltverk/program/" + name, data)
            seen.add(name)
    if missing := allowed - seen:
        raise FileNotFoundError(", ".join(sorted(missing)))
    for name in PACKAGING:
        add(dest, "Voltverk/program/packaging/" + name, (ROOT / "packaging" / name).read_bytes())
    add(dest, "Voltverk/LES MEG.txt", INSTRUCTIONS.replace("\n", "\r\n").encode("utf-8-sig"))


def verify(archive: Path) -> None:
    with ZipFile(archive) as result:
        if len(result.namelist()) != len(set(result.namelist())):
            raise ValueError("Duplicate Windows package entries")
        for entry in result.infolist():
            if entry.compress_size > entry.file_size:
                raise ValueError(f"ZIP entry larger than its source: {entry.filename}")
        if bad := result.testzip():
            raise ValueError(f"Bad ZIP member {bad}")
        for name in (
            "Voltverk.exe", "program/main.py", "runtime/pythonw.exe",
            "runtime/python.exe", "program/mcp_server.py", "program/copilot_setup.py",
            "program/localization.py", "program/first_run.py",
            *(f"program/locales/{code}.csv" for code in ("en", "sv", "da", "de")),
            "runtime/DLLs/_tkinter.pyd", "runtime/tcl/tk8.6/tk.tcl",
            "program/fonts/LICENSE.txt", "runtime/Lib/site-packages/reportlab/pdfbase/ttfonts.py",
        ):
            result.getinfo("Voltverk/" + name)


def pack_from_release(base: Path, output: Path) -> None:
    """Offline build from the authenticated, previously shipped Windows runtime."""
    if base.resolve() == output.resolve():
        raise ValueError("Choose a new path for the output package")
    with base.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() not in BASE_RELEASE_HASHES:
            raise ValueError("Unexpected base release. Supply a verified Voltverk 2.2, 2.3, 2.4 or 2.5 Windows x64 ZIP.")
        stream.seek(0)
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output.parent) as stage:
            temp = Path(stage) / "app.zip"
            with ZipFile(stream) as source, ZipFile(temp, "w") as dest:
                for entry in source.infolist():
                    if entry.filename == "Voltverk/Voltverk.exe":
                        add(dest, entry.filename, with_icon(source.read(entry), (ROOT / "assets/voltverk.ico").read_bytes()))
                    elif (entry.filename.startswith("Voltverk/runtime/") or entry.filename in (
                        "Voltverk/lisenser/distlib.txt",
                        "Voltverk/lisenser/Tcl-8.6.15.txt",
                    )):
                        add(dest, entry.filename, source.read(entry))
                write_application(dest)
            verify(temp)
            temp.replace(output)


def pack(runtime: Path, output: Path) -> None:
    with runtime.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != SHA256:
        raise ValueError("Runtime archive SHA-256 mismatch")
    for name in (
        "main.py",
        "engine.py",
        "drawing.py",
        "project.py",
        "inspector.py",
        "report.py",
        "Brukerveiledning.md",
        "Faggrunnlag.html",
        "editor_actions.py",
        "engineering.py",
        "report_print.py",
        "fonts/DejaVuSans.ttf",
        "fonts/DejaVuSans-Bold.ttf",
        "fonts/LICENSE.txt",
        "packaging/pdf-dependencies.json",
    ):
        if not (ROOT / name).is_file():
            raise FileNotFoundError(ROOT / name)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as stage:
        temp = Path(stage) / "app.zip"
        with tarfile.open(runtime, "r:gz") as source, ZipFile(temp, "w") as dest:
            for member in source:
                if not member.isfile() or not member.name.startswith("python/"):
                    continue
                path = member.name.removeprefix("python/")
                if path.startswith(
                    ("Lib/site-packages/", "include/", "libs/", "Scripts/")
                ):
                    continue
                add(dest, f"Voltverk/runtime/{path}", source.extractfile(member).read())

            dependencies = json.loads(
                (ROOT / "packaging/pdf-dependencies.json").read_text(encoding="utf-8")
            )
            for dep in dependencies:
                with urlopen(dep["url"], timeout=120) as stream:
                    wheel = stream.read()
                if hashlib.sha256(wheel).hexdigest() != dep["sha256"]:
                    raise ValueError("Dependency checksum mismatch: " + dep["filename"])
                with ZipFile(io.BytesIO(wheel)) as extra:
                    for entry in extra.infolist():
                        if not entry.is_dir():
                            add(
                                dest,
                                "Voltverk/runtime/Lib/site-packages/" + entry.filename,
                                extra.read(entry),
                            )
            stub = source.extractfile(DISTLIB + "w64.exe").read()
            if "<launcher_dir>".encode("utf-16-le") not in stub:
                raise ValueError("Launcher lacks relocatable interpreter support")
            launcher = io.BytesIO()
            with ZipFile(launcher, "w") as appzip:
                add(appzip, "__main__.py", BOOTSTRAP.encode())
            add(
                dest,
                "Voltverk/Voltverk.exe",
                with_icon(stub, (ROOT / "assets/voltverk.ico").read_bytes())
                + b"#!<launcher_dir>\\runtime\\pythonw.exe -I -B\n"
                + launcher.getvalue(),
            )
            add(
                dest,
                "Voltverk/lisenser/distlib.txt",
                source.extractfile(DISTLIB + "LICENSE.txt").read(),
            )
            add(
                dest,
                "Voltverk/lisenser/Tcl-8.6.15.txt",
                (ROOT / "packaging/Tcl-8.6.15.txt").read_bytes(),
            )
            write_application(dest)
        verify(temp)
        temp.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o", "--output", type=Path, default=Path("Voltverk-Windows-x64.zip")
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--runtime", type=Path)
    source.add_argument("--from-release", type=Path, help="Reuse the verified 2.2, 2.3, 2.4 or 2.5 Windows runtime offline")
    args = parser.parse_args()
    if args.from_release:
        pack_from_release(args.from_release, args.output)
    elif args.runtime:
        pack(args.runtime, args.output)
    else:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / RUNTIME
            with urlopen(URL, timeout=120) as stream:
                path.write_bytes(stream.read())
            pack(path, args.output)
    print(args.output.resolve())
