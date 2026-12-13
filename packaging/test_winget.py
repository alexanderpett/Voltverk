"""Offline tests for the WinGet release metadata. Run from packaging/ or via discovery."""

import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import winget


class WinGetRelease(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.archive = self.root / "synthetic.zip"
        with ZipFile(self.archive, "w") as package:
            for name in ("Voltverk/Voltverk.exe", "Voltverk/runtime/pythonw.exe", "Voltverk/program/main.py"):
                package.writestr(name, b"synthetic fixture")
        self.digest = hashlib.sha256(self.archive.read_bytes()).hexdigest()

    def test_manifest_for_complete_portable_archive(self):
        folder = winget.generate(self.root, "v2027.01.0", self.digest, archive=self.archive)
        self.assertEqual(folder, self.root / "manifests/v/Voltverk/Voltverk/2027.01.0")
        self.assertEqual(len(list(folder.glob("*.yaml"))), 4)
        locale = (folder / "Voltverk.Voltverk.locale.nb-NO.yaml").read_text(encoding="utf-8")
        self.assertIn("winget-manifest.defaultLocale.", locale)
        self.assertIn("ManifestType: defaultLocale", locale)
        installer = (folder / "Voltverk.Voltverk.installer.yaml").read_text(encoding="utf-8")
        self.assertIn("NestedInstallerType: portable", installer)
        self.assertIn(r"RelativeFilePath: Voltverk\Voltverk.exe", installer)
        self.assertIn("ArchiveBinariesDependOnPath: true", installer)
        self.assertNotIn("Scope:", installer)
        self.assertIn("/download/v2027.01.0/Voltverk-2027.01.0-Windows-x64.zip", installer)
        self.assertIn(self.digest.upper(), installer)
        self.assertEqual(folder, winget.generate(self.root, "2027.01.0", "sha256:" + self.digest))
        with self.assertRaisesRegex(ValueError, "overwrite"):
            winget.generate(self.root, "2027.01.0", "f" * 64)

    def test_rejects_inconsistent_metadata_before_writing(self):
        for version in ("2027.01.0-rc.1", "../2027.01.0", "2027.13.0", "2027.01.0\n"):
            with self.subTest(version=version), self.assertRaises(ValueError):
                winget.generate(self.root, version, self.digest)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            winget.generate(self.root, "2027.01.0", self.digest[:-1])
        with self.assertRaisesRegex(ValueError, "URL"):
            winget.generate(self.root, "2027.01.0", self.digest, url=winget.PROJECT + "/releases/latest")
        self.assertFalse((self.root / "manifests").exists())

    def test_rejects_changed_or_incomplete_zip(self):
        with ZipFile(self.archive, "w") as package:
            package.writestr("Voltverk/Voltverk.exe", b"launcher alone")
        with self.assertRaisesRegex(ValueError, "checksum"):
            winget.generate(self.root, "2027.01.0", self.digest, archive=self.archive)
        new_digest = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "pythonw"):
            winget.generate(self.root, "2027.01.0", new_digest, archive=self.archive)
        self.assertFalse((self.root / "manifests").exists())


if __name__ == "__main__":
    unittest.main()
