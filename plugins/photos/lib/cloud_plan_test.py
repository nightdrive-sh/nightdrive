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
        return types.SimpleNamespace(root=self.root, kept=lambda p: False, unmounted=[], files={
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
        self.assertTrue(local.unfit("a\x01.jpg") and local.unfit("a\n.jpg"))
        self.assertEqual(local.unfit("ä 1 – \u00a0.jpg"), "")

    def test_rounds(self):
        self.assertEqual(plan.rounds([("a", "b"), ("b", "c")]), ([[("b", "c")], [("a", "b")]], []))
        done, stuck = plan.rounds([("a", "b"), ("b", "c"), ("c", "a")])
        self.assertEqual((sum(map(len, done)), len(stuck)), (2, 1))

    def test_only_on_the_cloud_is_no_deletion(self):
        rows = {p: r._replace(here=0) for p, r in self.rows(a="1", b="2").items()}
        got = plan.make(rows, self.files(b="another", c="3"))
        self.assertEqual((got.trash, got.held, got.send, list(got.problems)), ([], [], ["c.jpg"], ["b.jpg"]))

    # ── One that isn't here, moved in the record alone ──

    def away(self, **has):
        return {p: r._replace(here=0) for p, r in self.rows(**has).items()}

    def test_moved_and_deleted_in_the_record(self):
        got = plan.make(self.away(a="1", b="2", c="3"), self.files(d="4"), wants={"a.jpg": "N/a.jpg", "b.jpg": None, "gone.jpg": "x.jpg"})
        self.assertEqual((got.rounds, got.trash, got.send, got.problems), ([[("a.jpg", "N/a.jpg")]], ["b.jpg"], ["d.jpg"], {}))
        self.assertEqual((got.gone, got.held), (set(), []))
        self.assertEqual(plan.make(self.away(a="1", b="2"), self.files()).work(), False)
        # Deleted by the user one by one, so not asked about however many
        got = plan.make(self.away(a="1", b="2"), self.files(), wants={"a.jpg": None, "b.jpg": None})
        self.assertEqual((got.trash, got.held), (["a.jpg", "b.jpg"], []))

    def test_new_ones_at_the_places_they_left(self):
        rows = self.away(a="1", b="2")
        got = plan.make(rows, self.files(a="1", b="new"), wants={"a.jpg": "N/a.jpg", "b.jpg": None})
        self.assertEqual((got.rounds, got.trash, sorted(got.send), got.touch), ([[("a.jpg", "N/a.jpg")]], ["b.jpg"], ["a.jpg", "b.jpg"], {}))

    def test_here_after_all(self):
        got = plan.make(self.away(a="1", b="2"), self.files(x="1", y="another"), wants={"a.jpg": "x.jpg", "b.jpg": "y.jpg"})
        self.assertEqual((got.rounds, got.trash, got.send, list(got.problems)), ([[("a.jpg", "x.jpg")]], [], [], ["y.jpg"]))
        bad = {p: r._replace(state="wrong") for p, r in self.away(a="1", b="2").items()}
        got = plan.make(bad, self.files(x="1"), wants={"a.jpg": "x.jpg", "b.jpg": "z.jpg"})
        self.assertEqual((got.rounds, got.trash, got.send, got.problems), ([[("b.jpg", "z.jpg")]], ["a.jpg"], ["x.jpg"], {}))

    def test_a_disk_away_that_it_may_be_on(self):
        rows, here = self.rows(**{"a": "1", ".photos-trash/files/b": "2"}), self.files(c="3")
        self.assertEqual(plan.make(rows, here).trash, [".photos-trash/files/b.jpg", "a.jpg"])
        here.unmounted = ["NAS"]
        got = plan.make(rows, here)
        self.assertEqual((got.trash, got.held), ([".photos-trash/files/b.jpg"], []))

    def test_an_old_place_that_another_waits_for(self):
        """The new one can't be had in the cloud: a name that rclone can't take, or another file here"""
        for name, more in (("x\u201b.jpg", {}), ("e.jpg", {"e": "other"})):
            got = plan.make(self.away(a="1"), self.files(a="new", **more), wants={"a.jpg": name})
            self.assertEqual((got.rounds, "a.jpg" in got.send, list(got.problems)), ([[("a.jpg", "a moving.jpg")]], True, [name]))

    def test_an_edited_file_at_the_place(self):
        rows = {**self.away(a="1"), **self.rows(d="old")}
        got = plan.make(rows, self.files(d="new"), wants={"a.jpg": "d.jpg"})
        self.assertEqual((got.work(), list(got.problems)), (False, ["d.jpg"]))

    def test_places_that_are_taken(self):
        rows = {**self.away(a="1", b="2", c="3"), **self.rows(d="1", e="other")}
        here = self.files(d="1", e="other")
        got = plan.make(rows, here, wants={"a.jpg": "d.jpg", "b.jpg": "e.jpg", "c.jpg": "E.jpg"}, case=True)
        self.assertEqual((got.rounds, got.trash, sorted(got.problems)), ([], ["a.jpg"], ["E.jpg", "e.jpg"]))
        self.assertIn("rclone", plan.make(rows, here, wants={"a.jpg": "x\u201b.jpg"}).problems["x\u201b.jpg"])

    def test_in_a_circle(self):
        """Never sent anew, as one that is here would be: one goes beside its place"""
        rows = self.away(**{"a": "1", "b": "2", "a moving": "3"})
        got = plan.make(rows, self.files(), wants={"a.jpg": "b.jpg", "b.jpg": "a.jpg"})
        first, second = got.rounds
        self.assertEqual((len(first), len(second), got.trash, got.send, got.problems), (1, 1, [], [], {}))
        self.assertIn(first[0], [("a.jpg", "a moving (2).jpg"), ("b.jpg", "b moving.jpg")])
        self.assertEqual(second[0][1], first[0][0])
        got = plan.make(self.away(a="1"), self.files(), wants={"a.jpg": "A.jpg"}, case=True)
        self.assertEqual(got.rounds, [[("a.jpg", "a moving.jpg")]])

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
