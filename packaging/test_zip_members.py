"""Regression tests for WinGet's ZIP format checks on portable Windows packages."""
from io import BytesIO
import unittest
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from build_windows import add


class ZipMembers(unittest.TestCase):
    def test_do_not_expand_tiny_dependency_metadata(self):
        stream = BytesIO()
        files = {"empty": b"", "marker": b"\r\n", "small": b"x", "compressible": b"ab" * 2000}
        with ZipFile(stream, "w") as z:
            for name, data in files.items():
                add(z, name, data)
        with ZipFile(stream) as z:
            for name, data in files.items():
                self.assertEqual(z.read(name), data)
                self.assertLessEqual(z.getinfo(name).compress_size, len(data))
            self.assertEqual(z.getinfo("marker").compress_type, ZIP_STORED)
            self.assertEqual(z.getinfo("compressible").compress_type, ZIP_DEFLATED)
