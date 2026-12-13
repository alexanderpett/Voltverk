"""Build an unsigned Microsoft Store submission from a verified Voltverk ZIP.

Run with --smoke-test on Windows to exercise the SDK without keeping a package.
See docs/microsoft-store.md for identity, signing and submission requirements.
"""
from __future__ import annotations

import argparse
import hashlib
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import struct
import subprocess
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PIL import Image

NS = "http://schemas.microsoft.com/appx/manifest/foundation/windows10"
TEST_ID = ("Voltverk.PackagingTest", "CN=Voltverk Packaging Test", "Voltverk Packaging Test")
LAUNCHER = "Voltverk/Voltverk.exe"
INTERPRETER = "Voltverk/runtime/pythonw.exe"
LOGOS = {"StoreLogo": 50, "Square44x44Logo": 44, "Square150x150Logo": 150}


def store_version(version: str) -> str:
    if not re.fullmatch(r"20[0-9]{2}\.(0?[1-9]|1[0-2])\.(0|[1-9][0-9]{0,4})", version):
        raise ValueError("Expected a Voltverk release version in YYYY.MM.x format")
    year, month, patch = map(int, version.split("."))
    if patch > 65535:
        raise ValueError("The MSIX build number cannot exceed 65535")
    return f"{year}.{month}.{patch}.0"  # The Store owns the revision field.


def identity(args):
    fields = (args.name, args.publisher, args.publisher_display_name)
    if args.smoke_test:
        if any(fields) or args.output is not None:
            raise ValueError("Smoke tests do not accept publisher settings or persistent output")
        return TEST_ID
    if not args.output or args.output.suffix.lower() != ".msix":
        raise ValueError("Choose an output file ending in .msix")
    if not all(fields) or any(v != v.strip() or not v.isprintable() for v in fields):
        raise ValueError("Supply all three exact identity values from Partner Center")
    if any(a.casefold() == b.casefold() for a, b in zip(fields, TEST_ID)):
        raise ValueError("Test identities cannot be used for Store submissions")
    if not re.fullmatch(r"[a-zA-Z0-9.-]{3,50}", args.name) or not re.fullmatch(r"CN=\S.*", args.publisher):
        raise ValueError("Invalid package identity name or publisher")
    return fields


def write_manifest(root: Path, version: str, owner):
    name, publisher, display = owner
    package = ET.Element("Package", {
        "xmlns": NS, "xmlns:uap": "http://schemas.microsoft.com/appx/manifest/uap/windows10",
        "xmlns:rescap": NS + "/restrictedcapabilities", "IgnorableNamespaces": "uap rescap",
    })
    child = ET.SubElement
    child(package, "Identity", Name=name, Publisher=publisher, Version=store_version(version),
          ProcessorArchitecture="x64")
    properties = child(package, "Properties")
    child(properties, "DisplayName").text = "Voltverk"
    child(properties, "PublisherDisplayName").text = display
    child(properties, "Logo").text = r"Assets\StoreLogo.png"
    child(child(package, "Dependencies"), "TargetDeviceFamily", Name="Windows.Desktop",
          MinVersion="10.0.19041.0", MaxVersionTested="10.0.19041.0")
    resources = child(package, "Resources")
    for language in ("nb-NO", "en-US", "sv-SE", "da-DK", "de-DE"):
        child(resources, "Resource", Language=language)
    app = child(child(package, "Applications"), "Application", Id="Voltverk",
                Executable=LAUNCHER.replace("/", "\\"), EntryPoint="Windows.FullTrustApplication")
    child(app, "uap:VisualElements", DisplayName="Voltverk", BackgroundColor="transparent",
          Description="Tegn enlinjeskjema og beregn elektriske fordelingsnett.",
          Square44x44Logo=r"Assets\Square44x44Logo.png", Square150x150Logo=r"Assets\Square150x150Logo.png")
    child(child(package, "Capabilities"), "rescap:Capability", Name="runFullTrust")
    ET.indent(package)
    ET.ElementTree(package).write(root / "AppxManifest.xml", encoding="utf-8", xml_declaration=True)


def reserved(part: str) -> bool:
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(part)
    return PureWindowsPath(part).is_reserved()


def prepare(archive: Path, sha256: str, version: str, owner, root: Path):
    """Only copy files underneath Voltverk into a fresh package directory."""
    store_version(version)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != sha256.lower():
            raise ValueError("The portable archive does not match the expected SHA-256")
        stream.seek(0)
        with ZipFile(stream) as source:
            seen = set()
            for item in source.infolist():
                name = item.filename
                parts = name.split("/")
                if (parts[0] != "Voltverk" or len(parts) < 2 or name != item.orig_filename
                        or name.casefold() in seen or re.search(r'[\\:*?"<>|\x00-\x1f]', name)
                        or any(not p or p.endswith((" ", ".")) or reserved(p)
                               for p in parts)):
                    raise ValueError(f"Invalid or duplicate ZIP entry: {name!r}")
                seen.add(name.casefold())
                target = root.joinpath(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.open(item) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)

    heading = (root / "Voltverk/LES MEG.txt").read_text(encoding="utf-8-sig").splitlines()
    if not heading or heading[0] != f"Voltverk {version} for Windows x64":
        raise ValueError("The release version does not match the portable archive")
    for exe in (LAUNCHER, INTERPRETER):
        with (root / exe).open("rb") as file:
            header = file.read(64)
            if len(header) != 64 or header[:2] != b"MZ":
                raise ValueError(f"Missing Windows executable header: {exe}")
            file.seek(struct.unpack_from("<I", header, 60)[0])
            if file.read(6) != b"PE\0\0\x64\x86":
                raise ValueError(f"Expected Windows x64 executable: {exe}")
    main = root / "Voltverk/program/main.py"
    if not main.is_file() or not main.stat().st_size:
        raise ValueError("Missing Voltverk entry point")
    (root / "Assets").mkdir()
    with Image.open(root / "Voltverk/program/assets/voltverk.ico", formats=["ICO"]) as icon:
        for label, size in LOGOS.items():
            icon.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS).save(
                root / "Assets" / (label + ".png"))
    write_manifest(root, version, owner)


def find_sdk():
    if "ProgramFiles(x86)" not in os.environ:
        raise FileNotFoundError("This command requires the Windows SDK on Windows")
    sdk = Path(os.environ["ProgramFiles(x86)"]) / "Windows Kits/10/bin"
    tools = [p for p in sdk.glob("*/x64/makeappx.exe") if re.fullmatch(r"10\.0\.\d+\.\d+", p.parts[-3])]
    if not tools:
        raise FileNotFoundError("Install the Windows SDK or supply --makeappx")
    return max(tools, key=lambda p: tuple(map(int, p.parts[-3].split("."))))


def build(args):
    owner = identity(args)
    if args.output and args.output.exists():
        raise FileExistsError(args.output)
    tool = args.makeappx or find_sdk()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "layout"
        package = Path(tmp) / "Voltverk.msix"
        prepare(args.zip, args.sha256, args.version, owner, root)
        subprocess.run([tool, "pack", "/d", root, "/p", package, "/h", "SHA256"], check=True)
        with ZipFile(package) as result:
            for name in ("AppxBlockMap.xml", "[Content_Types].xml", LAUNCHER, INTERPRETER, "Voltverk/program/main.py"):
                result.getinfo(name)
            manifest = ET.fromstring(result.read("AppxManifest.xml"))
            entry = manifest.find(f"{{{NS}}}Identity")
            if (entry is None or entry.get("Name") != owner[0] or entry.get("Publisher") != owner[1]
                    or entry.get("Version") != store_version(args.version) or result.testzip()):
                raise ValueError("Invalid MSIX package or identity")
        if args.output:
            with package.open("rb") as src, args.output.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            print(f"Unsigned MSIX for Partner Center review: {args.output}")
        else:
            print("MSIX smoke test passed. Test package discarded.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--zip", type=Path, required=True)
    cli.add_argument("--sha256", required=True, help="Expected SHA-256 from the verified Windows build")
    cli.add_argument("--version", required=True, help="Voltverk release version, e.g. 2026.12.5")
    cli.add_argument("--smoke-test", action="store_true")
    cli.add_argument("--name", help="Partner Center Package/Identity/Name")
    cli.add_argument("--publisher", help="Partner Center Package/Identity/Publisher")
    cli.add_argument("--publisher-display-name", help="Partner Center Package/Properties/PublisherDisplayName")
    cli.add_argument("--output", type=Path)
    cli.add_argument("--makeappx", type=Path)
    build(cli.parse_args())
