"""Cross-platform tests of the Microsoft Store layout, independent of the SDK."""
import argparse
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PIL import Image

import build_msix as msix


class StorePackage(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.archive = self.temp / "portable.zip"
        self.args = argparse.Namespace(zip=self.archive, version="2026.12.5", output=None,
                                       makeappx="MakeAppx.exe", smoke_test=True,
                                       name=None, publisher=None, publisher_display_name=None)
        exe = b"MZ".ljust(60, b"\0") + b"\x40\0\0\0PE\0\0\x64\x86"
        self.files = {
            msix.LAUNCHER: exe, msix.INTERPRETER: exe,
            "Voltverk/program/main.py": b"pass",
            "Voltverk/LES MEG.txt": b"Voltverk 2026.12.5 for Windows x64\r\n",
            "Voltverk/program/assets/voltverk.ico": (
                Path(__file__).resolve().parents[1] / "assets/voltverk.ico").read_bytes(),
        }

    def write_archive(self):
        with ZipFile(self.archive, "w") as archive:
            for name, value in self.files.items():
                archive.writestr(name, value)
        self.args.sha256 = hashlib.sha256(self.archive.read_bytes()).hexdigest()

    def test_version(self):
        self.assertEqual(msix.store_version("2027.01.0"), "2027.1.0.0")
        self.assertEqual(msix.store_version("2026.12.5"), "2026.12.5.0")
        for bad in ("2026.13.5", "2026.12.65536", "2026.12.5.1", "2026.12.5-rc.1"):
            with self.subTest(version=bad), self.assertRaises(ValueError):
                msix.store_version(bad)

    def test_manifest_and_icons_match_layout(self):
        self.write_archive()
        owner = ("Example.App", "CN=Example", "A & B")
        root = self.temp / "layout"
        msix.prepare(self.archive, self.args.sha256, self.args.version, owner, root)
        manifest = ET.parse(root / "AppxManifest.xml")
        ns = "{" + msix.NS + "}"
        self.assertEqual(manifest.find(ns + "Identity").get("Publisher"), owner[1])
        self.assertEqual([entry.get("Language") for entry in manifest.findall(".//" + ns + "Resource")],
                         ["nb-NO", "en-US", "sv-SE", "da-DK", "de-DE"])
        self.assertEqual(manifest.find(".//" + ns + "PublisherDisplayName").text, owner[2])
        app = manifest.find(".//" + ns + "Application")
        self.assertEqual(app.get("Executable"), r"Voltverk\Voltverk.exe")
        self.assertEqual(app.get("EntryPoint"), "Windows.FullTrustApplication")
        self.assertEqual(manifest.find(".//{*}Capability").get("Name"), "runFullTrust")
        for name, data in self.files.items():
            self.assertEqual((root / name).read_bytes(), data)
        for name, size in msix.LOGOS.items():
            with Image.open(root / "Assets" / f"{name}.png") as logo:
                self.assertEqual(logo.size, (size, size))

    def test_identity_must_be_explicit_and_smoke_cannot_export(self):
        self.assertEqual(msix.identity(self.args), msix.TEST_ID)
        self.args.output = self.temp / "package.msix"
        with self.assertRaises(ValueError):
            msix.identity(self.args)
        self.args.smoke_test = False
        with self.assertRaises(ValueError):
            msix.identity(self.args)
        self.args.name, self.args.publisher, self.args.publisher_display_name = msix.TEST_ID
        with self.assertRaises(ValueError):
            msix.identity(self.args)
        self.args.name, self.args.publisher, self.args.publisher_display_name = "Example.App", "CN=Example", "A & B"
        self.assertEqual(msix.identity(self.args), ("Example.App", "CN=Example", "A & B"))

    def test_archive_must_have_expected_hash_version_and_architecture(self):
        self.write_archive()
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            msix.prepare(self.archive, "f" * 64, self.args.version, msix.TEST_ID, self.temp / "hash")
        with self.assertRaisesRegex(ValueError, "release version"):
            msix.prepare(self.archive, self.args.sha256, "2026.12.6", msix.TEST_ID, self.temp / "version")
        self.files[msix.INTERPRETER] = self.files[msix.INTERPRETER][:-2] + b"\x4c\x01"
        self.write_archive()
        with self.assertRaisesRegex(ValueError, "x64"):
            msix.prepare(self.archive, self.args.sha256, self.args.version, msix.TEST_ID, self.temp / "x86")

    def test_unsafe_zip_entries_are_rejected(self):
        for i, name in enumerate(("Voltverk/../../outside", "Voltverk/../outside", r"Voltverk/..\escape",
                                  "Voltverk/D:/file", "Voltverk/NUL.txt", "Voltverk/voltverk.EXE", "other/file")):
            with self.subTest(name=name), patch.dict(self.files, {name: b""}), self.assertRaises(ValueError):
                self.write_archive()
                msix.prepare(self.archive, self.args.sha256, self.args.version, msix.TEST_ID, self.temp / str(i))
        self.assertFalse((self.temp / "outside").exists())

    def test_smoke_output_is_discarded(self):
        self.write_archive()

        def fake_sdk(command, check):
            self.assertTrue(check)
            root = command[command.index("/d") + 1]
            package = command[command.index("/p") + 1]
            with ZipFile(package, "w") as z:
                for name in (*self.files, "AppxManifest.xml"):
                    z.write(root / name, name)
                z.writestr("AppxBlockMap.xml", "")
                z.writestr("[Content_Types].xml", "")

        with patch.object(msix.subprocess, "run", side_effect=fake_sdk) as run, patch("builtins.print"):
            msix.build(self.args)
        command = run.call_args.args[0]
        self.assertFalse(command[command.index("/p") + 1].exists())


if __name__ == "__main__":
    unittest.main()
