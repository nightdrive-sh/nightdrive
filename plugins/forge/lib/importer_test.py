#!/usr/bin/env python3
"""Models in: the kinds Forge takes, and a zip from the web that can't write outside its folder (#4468): `.github/ci/check.py --test plugins/forge/lib/importer_test.py`."""
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importer  # noqa: E402
import shapes  # noqa: E402
import slicer  # noqa: E402
from mesh import ModelError  # noqa: E402


def damage(path, member):
    """The first bytes of member's deflated data in the zip at path made invalid: zipfile then raises zlib.error (#4792)."""
    with open(path, "rb") as f:
        data = bytearray(f.read())
    at = data.index(member.encode()) + len(member)      # the local header's name, and its data right after
    data[at:at + 4] = b"\xff\xff\xff\xff"
    with open(path, "wb") as f:
        f.write(data)


class Importer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.into = os.path.join(self.tmp.name, "into", "source")
        os.makedirs(self.into)

    def file(self, name):
        return os.path.join(self.tmp.name, name)

    def zip(self, *names):
        with zipfile.ZipFile(self.file("a.zip"), "w") as z:
            for n in names:
                z.writestr(n, "x" * len(n))
        return self.file("a.zip")

    def test_a_zips_models_the_3mf_first_then_the_biggest(self):
        found = importer.bring(self.zip("files/a.stl", "files/longer.stl", "b.3mf", "readme.txt", "run.sh",
                                        "__MACOSX/files/._a.stl"), self.into)
        self.assertEqual(found, ["b.3mf", "longer.stl", "a.stl"])
        self.assertEqual(sorted(os.listdir(self.into)), ["a.stl", "b.3mf", "longer.stl", "readme.txt"])

    def test_a_zip_writes_only_into_its_folder(self):
        importer.bring(self.zip("../../evil.stl", "/tmp/evil.stl", "..\\evil.stl", ".hidden.stl"), self.into)
        self.assertEqual(sorted(os.listdir(self.into)), ["evil-2.stl", "evil-3.stl", "evil.stl", "hidden.stl"])
        self.assertEqual(sorted(os.listdir(self.tmp.name)), ["a.zip", "into"])

    def test_what_isnt_a_model_is_told(self):
        with open(self.file("a.txt"), "w", encoding="ascii"):
            pass
        with open(self.file("broken.zip"), "w", encoding="ascii"):
            pass
        for path in (self.file("a.txt"), self.file("none.stl"), self.file("broken.zip"), self.zip("a.txt")):
            with self.subTest(path=path), self.assertRaises(ModelError):
                importer.bring(path, self.into)

    def test_a_damaged_zip_is_told(self):
        with zipfile.ZipFile(self.file("a.zip"), "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("a.stl", "solid a\n" * 500)
        damage(self.file("a.zip"), "a.stl")
        with self.assertRaisesRegex(ModelError, "can't be opened"):
            importer.bring(self.file("a.zip"), self.into)
        with zipfile.ZipFile(self.file("a.zip"), "w", zipfile.ZIP_LZMA) as z:
            z.writestr("a.stl", "solid a\n" * 500)
        damage(self.file("a.zip"), "a.stl")
        with self.assertRaisesRegex(ModelError, "can't be opened"):
            importer.bring(self.file("a.zip"), self.into)

    def test_an_stl_has_no_designers_settings(self):
        shapes.write_stl(self.file("A.STL"), shapes.box(1, 2, 3))
        self.assertEqual(importer.bring(self.file("A.STL"), self.into), ["A.STL"])
        m, settings, notes = importer.read(os.path.join(self.into, "A.STL"))
        self.assertEqual((m.size().round(3).tolist(), settings, notes), ([1, 2, 3], {}, []))

    @unittest.skipUnless(shutil.which("prusa-slicer"), "needs prusa-slicer")
    def test_step(self):
        with open(self.file("a.step"), "w", encoding="ascii") as f:
            f.write(shapes.step_box(30, 20, 10))
        self.assertAlmostEqual(importer.read(self.file("a.step"))[0].volume(), 6000, 1)
        with open(self.file("a.step"), "w", encoding="ascii") as f:
            f.write("not a step")
        with self.assertRaises(slicer.SliceError):
            importer.read(self.file("a.step"))


if __name__ == "__main__":
    unittest.main()
