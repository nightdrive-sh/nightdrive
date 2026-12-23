"""What Photos Cloud plans to do (cloud/plan.py), where a remote or a disk to try it on isn't at hand: one that takes IMG.jpg and
img.jpg for one file, a disk mounted in the library, moves that go round"""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import library  # noqa: E402
from cloud import local, plan, state  # noqa: E402


class Plans(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = t.name
        patch = mock.patch.dict(os.environ, HOME=self.root, XDG_CACHE_HOME=f"{self.root}/.cache")
        patch.start()
        self.addCleanup(patch.stop)

    def files(self, **has):
        """The library with these files: {name without .jpg: what is in it}"""
        for name, data in has.items():
            Path(self.root, f"{name}.jpg").write_text(data)
        return types.SimpleNamespace(root=self.root, kept=lambda p: False, files={
            f"{n}.jpg": local.stat(os.stat(os.path.join(self.root, f"{n}.jpg"))) for n in has})

    def rows(self, **has):
        """The record of a cloud with these"""
        out = {}
        for name, data in has.items():
            p = Path(self.root, "x")
            p.write_text(data)
            d = local.digest(self.root, "x")
            out[f"{name}.jpg"] = state.Row(f"{name}.jpg", "verified", 1, len(data), 0, 0, *d.sums.values(), 0)
        return out

    def test_names_that_are_one_file_there(self):
        got = plan.make({}, self.files(IMG="1", img="2"), case=True)
        self.assertEqual((got.send, list(got.problems)), (["IMG.jpg"], ["img.jpg"]))
        # The one that the cloud has keeps its name, whichever is first
        got = plan.make(self.rows(img="2"), self.files(IMG="1", img="2"), case=True)
        self.assertEqual((got.send, got.trash, list(got.problems)), ([], [], ["IMG.jpg"]))
        self.assertEqual(sorted(plan.make({}, self.files(IMG="1", img="2")).send), ["IMG.jpg", "img.jpg"])

    def test_a_name_whose_case_changed(self):
        got = plan.make(self.rows(img="1"), self.files(IMG="1"), case=True)
        self.assertEqual((got.rounds, got.trash, got.send), ([], ["img.jpg"], ["IMG.jpg"]))
        got = plan.make(self.rows(img="1"), self.files(IMG="1"))
        self.assertEqual((got.rounds, got.trash, got.send), ([[("img.jpg", "IMG.jpg")]], [], []))

    def test_a_problem_leaves_the_old_version(self):
        got = plan.make({**self.rows(a="old")}, self.files(a="new"))
        self.assertEqual((got.trash, got.send), (["a.jpg"], ["a.jpg"]))
        here = self.files(a="new")
        with mock.patch.object(local, "digest", side_effect=local.Changing):
            got = plan.make(self.rows_of("old"), here)
        self.assertEqual((got.trash, got.send, list(got.problems)), ([], [], ["a.jpg"]))

    def rows_of(self, data):
        return {"a.jpg": state.Row("a.jpg", "verified", 1, len(data), 0, 0, "00", "", "", 0)}

    def test_a_photo_that_cannot_go_by_its_new_name(self):
        """Its bytes in the cloud stay at the old place"""
        rows = self.rows(a="one", b="other")
        here = self.files(**{"a\nb": "one"})
        got = plan.make(rows, here)
        self.assertEqual((got.trash, len(got.problems)), (["b.jpg"], 1))
        self.assertIn("rclone", local.unfit("a\u201b.jpg"))

    def test_rounds(self):
        self.assertEqual(plan.rounds([("a", "b"), ("b", "c")]), ([[("b", "c")], [("a", "b")]], []))
        done, stuck = plan.rounds([("a", "b"), ("b", "c"), ("c", "a")])
        self.assertEqual((sum(map(len, done)), len(stuck)), (2, 1))

    def test_only_on_the_cloud_is_no_deletion(self):
        rows = {p: r._replace(here=0) for p, r in self.rows(a="1", b="2").items()}
        got = plan.make(rows, self.files(b="another", c="3"))
        self.assertEqual((got.trash, got.held, got.send, list(got.problems)), ([], [], ["c.jpg"], ["b.jpg"]))

    def test_the_only_copy_damaged(self):
        """Another photo of its name isn't it, and what is left of it stays"""
        rows = {p: r._replace(here=0, state="wrong") for p, r in self.rows(a="1", b="2").items()}
        got = plan.make(rows, self.files(a="another", b="2"))
        self.assertEqual((got.trash, got.send, list(got.problems)), (["b.jpg"], ["b.jpg"], ["a.jpg"]))


class Disks(Plans):
    def test_a_disk_that_is_away(self):
        """The folder it was mounted at is there, and empty"""
        top = Path(self.root, "Pictures")
        (top / "NAS").mkdir(parents=True)
        (top / "NAS/a.jpg").write_text("a")
        st = state.State.make(Path(self.root, "c.db"), "0" * 32, str(top))
        self.addCleanup(st.close)
        with mock.patch.object(os.path, "ismount", lambda p: p.endswith("/NAS")):
            self.assertFalse(local.Local(library.DiskSource(top), st).kept("NAS/a.jpg"))
        (top / "NAS/a.jpg").unlink()
        now = local.Local(library.DiskSource(top), st)
        self.assertTrue(now.kept("NAS/a.jpg"))
        self.assertFalse(now.gone("NAS/a.jpg"))
        self.assertFalse(now.kept("b.jpg"))
        (top / "NAS/b.jpg").write_text("b")         # what a program wrote to the empty folder is no sign of the disk
        now = local.Local(library.DiskSource(top), st)
        self.assertTrue(now.kept("NAS/a.jpg"))
        self.assertEqual((now.unmounted, now.away), (["NAS"], False))
        self.assertTrue(st.forget_mount("NAS"))
        self.assertFalse(local.Local(library.DiskSource(top), st).kept("NAS/a.jpg"))


if __name__ == "__main__":
    unittest.main()
