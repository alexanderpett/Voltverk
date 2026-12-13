"""Generate WinGet community manifests for an official Voltverk Windows ZIP."""

import argparse
import hashlib
from pathlib import Path, PureWindowsPath
import re
from zipfile import BadZipFile, ZipFile


PROJECT = "https://github.com/alexanderpett/Voltverk"
PACKAGE = "Voltverk.Voltverk"
SCHEMA = "1.28.0"
LAUNCHER = "Voltverk/Voltverk.exe"


def check_archive(archive: Path, digest: str) -> None:
    """Check the final archive without extracting or running it."""
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("ZIP checksum does not match the release")
        with ZipFile(stream) as package:
            paths = package.namelist()
            for name in (LAUNCHER, "Voltverk/runtime/pythonw.exe", "Voltverk/program/main.py"):
                if paths.count(name) != 1 or package.getinfo(name).file_size == 0:
                    raise ValueError(f"Expected one non-empty {name} in the ZIP")


def generate(output: Path, version: str, sha256: str, url=None, archive=None) -> Path:
    version = version.removeprefix("v")
    if not re.fullmatch(r"[0-9]{4}\.(?:0?[1-9]|1[0-2])\.(?:0|[1-9][0-9]*)", version):
        raise ValueError("Expected a final YYYY.MM.patch release")
    digest = sha256.removeprefix("sha256:").lower()
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Expected the SHA-256 of the final Windows ZIP")
    release = f"{PROJECT}/releases"
    asset = f"{release}/download/v{version}/Voltverk-{version}-Windows-x64.zip"
    if url is not None and url != asset:
        raise ValueError(f"Expected the version-specific release URL {asset}")
    if archive is not None:
        check_archive(archive, digest)

    # Use the directory of the actual launcher on PATH. A symlink in the
    # WinGet links folder can break its relative path to runtime/pythonw.exe.
    installer = f"""\
InstallerType: zip
NestedInstallerType: portable
NestedInstallerFiles:
- RelativeFilePath: {PureWindowsPath(LAUNCHER)}
ArchiveBinariesDependOnPath: true
Installers:
- Architecture: x64
  InstallerUrl: {asset}
  InstallerSha256: '{digest.upper()}'
"""
    norwegian = f"""\
PackageLocale: nb-NO
Publisher: Voltverk
PublisherUrl: {PROJECT}
PublisherSupportUrl: {PROJECT}/issues
PackageName: Voltverk
PackageUrl: {PROJECT}
License: MIT
LicenseUrl: {PROJECT}/blob/v{version}/LICENSE
ShortDescription: Tegn enlinjeskjemaer og undersøk elektriske fordelingsnett.
Description: >-
  Voltverk er et åpent Windows-program for kabeldimensjonering, kortslutningsberegning,
  vernkoordinering og lysbuestudier i elektriske fordelingsnett.
  Programmet er under utprøving. Kontroller underlag og resultater uavhengig før dimensjonering.
Tags:
- elkraft
- enlinjeskjema
- kabeldimensjonering
- kortslutning
- lysbue
- vern
ReleaseNotesUrl: {release}/tag/v{version}
Documentations:
- DocumentLabel: Brukerveiledning
  DocumentUrl: {PROJECT}/blob/v{version}/Brukerveiledning.md
"""
    english = f"""\
PackageLocale: en-US
ShortDescription: Draw single-line diagrams and analyse electrical distribution networks.
Description: >-
  Voltverk is an open-source Windows application for cable sizing, short-circuit calculations,
  protection coordination and arc flash studies. The Norwegian interface includes draft
  translations in English, Swedish, Danish and German.
  This is an early release. Independently verify inputs and results before using them for design.
Tags:
- arc-flash
- electrical-engineering
- power-systems
- short-circuit
- single-line-diagram
Documentations:
- DocumentLabel: English quick start
  DocumentUrl: {PROJECT}/blob/v{version}/docs/english.md
"""
    manifests = (
        ("", "version", "DefaultLocale: nb-NO\n"),
        (".installer", "installer", installer),
        (".locale.nb-NO", "defaultLocale", norwegian),
        (".locale.en-US", "locale", english),
    )
    directory = output / "manifests" / "v" / "Voltverk" / "Voltverk" / version
    directory.mkdir(parents=True, exist_ok=True)
    for suffix, kind, body in manifests:
        schema = f"https://aka.ms/winget-manifest.{kind}.{SCHEMA}.schema.json"
        text = (
            f"# yaml-language-server: $schema={schema}\n\n"
            f"PackageIdentifier: {PACKAGE}\nPackageVersion: {version}\n"
            f"{body}ManifestType: {kind}\nManifestVersion: {SCHEMA}\n"
        )
        path = directory / f"{PACKAGE}{suffix}.yaml"
        if path.exists():
            if path.read_text(encoding="utf-8") != text:
                raise ValueError(f"Refusing to overwrite an existing manifest: {path}")
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
    return directory


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--sha256", required=True, help="SHA-256 of the final ZIP")
    parser.add_argument("--url", help="Verify the GitHub release asset URL")
    parser.add_argument("--archive", type=Path, help="Also verify the local ZIP and launcher layout")
    parser.add_argument("--output", type=Path, required=True, help="Root of a winget-pkgs checkout or staging area")
    args = parser.parse_args()
    try:
        print(generate(args.output, args.version, args.sha256, args.url, args.archive))
    except (OSError, ValueError, BadZipFile) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
