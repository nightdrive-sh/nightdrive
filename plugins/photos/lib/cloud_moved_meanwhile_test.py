"""Photos that are only in the cloud, moved, deleted or fetched while an upload moves them there"""
import contextlib
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acts  # noqa: E402
import index  # noqa: E402
import library  # noqa: E402
from cloud import moved, rebuild, remote, run, state  # noqa: E402
from cloud_moved_case import BIN, Away  # noqa: E402
from cloud_room_case import data  # noqa: E402


class Meanwhile(Away):
    def in_the_middle(self, act):
        """An upload in this process with act() between the move in the cloud and the look at how it went"""
        real, done = remote.Remote.move, []

        def move(there, pairs):
            real(there, pairs)
            if not done:
                done.append(act())
        with mock.patch.object(remote.Remote, "move", move):
            got, stop = run.upload(library.DiskSource(self.top))
        self.assertEqual((len(done), stop), (1, None))
        self.assertSafe()
        self.assertWhole()
        return got

    def test_moved_again_as_it_moves(self):
        self.move("A/0.jpg", "A/1.jpg")

        def act():
            self.move("B/0.jpg", to="C")
            self.act("move", "--back", self.top / "B/1.jpg", self.top / "A/1.jpg")
        self.assertEqual(self.in_the_middle(act)["failed"], [])
        self.assertEqual(self.places(), {"C/0.jpg": "B/0.jpg", "A/1.jpg": "B/1.jpg"})
        self.assertEqual(self.timeline(), {"C/0.jpg": False, "A/1.jpg": False, "A/2.jpg": True, "A/3.jpg": True})
        self.upload(moved=2)
        self.assertFollowed()

    def test_deleted_as_it_moves(self):
        self.move("A/0.jpg")

        def act():
            self.act("trash", self.top / "B/0.jpg")
            self.act("delete", "0.jpg")
        self.in_the_middle(act)
        self.assertEqual(self.places(), {None: "B/0.jpg"})
        self.upload(trashed=1)
        self.assertFollowed()

    def test_fetched_as_it_moves(self):
        self.move("A/0.jpg", "A/1.jpg")

        def act():
            got = json.loads(self.run_photos("cloud", "fetch", self.top / "B/0.jpg", "--json").stdout)
            self.assertEqual(got["failed"], [])
        self.in_the_middle(act)
        self.assertEqual((self.rows()["B/0.jpg"][1], self.places()), (1, {}))
        self.assertFollowed()

    def test_moved_in_the_library_as_it_comes(self):
        self.move("A/0.jpg")
        real = remote.Remote.fetch

        def slow(there, *args):
            real(there, *args)
            self.move("B/0.jpg", to="C")
        with mock.patch.object(remote.Remote, "fetch", slow):
            self.assertIn("moved or deleted", self.fetched("B/0.jpg")["failed"][0]["why"])
        self.assertFalse((self.top / "B/0.jpg").exists())
        self.upload(moved=1)
        self.assertFollowed()

    def test_another_has_its_place_as_it_comes(self):
        self.shot(0, "E", b"other")
        self.photos("upload")
        self.mine["E/0.jpg"] = data(0, b"other")
        self.room(1)
        self.free()
        self.room(10**9)
        self.ask("sync")
        self.move("A/0.jpg")
        real = remote.Remote.fetch

        def slow(there, *args):
            real(there, *args)
            self.move("B/0.jpg", to="C")
            self.assertEqual(self.move("E/0.jpg"), ["B/0.jpg"])
        with mock.patch.object(remote.Remote, "fetch", slow):
            self.assertIn("moved or deleted", self.fetched("B/0.jpg")["failed"][0]["why"])
        self.assertFalse((self.top / "B/0.jpg").exists())
        self.upload(moved=2)
        self.assertFollowed()

    def test_the_cloud_follows_between_a_changes_steps(self):
        """The photo is at another path in the cloud by the time the record is written"""
        source = library.DiskSource(self.top)
        for act, place in (("put", BIN + "0.jpg"), ("move", "C/0.jpg"), ("delete", None)):
            with self.subTest(act):
                self.setUp()
                source = library.DiskSource(self.top)
                if act == "delete":
                    self.act("trash", self.top / "A/0.jpg")
                    file = BIN + "0.jpg"
                else:
                    self.move("A/0.jpg")
                    file = "B/0.jpg"
                (self.top / "C").mkdir()
                real = moved.Moved.row

                def row(one, f):
                    got = real(one, f)
                    with mock.patch.object(index, "lock", lambda *_: contextlib.nullcontext(True)):
                        run.upload(source)
                    return got
                with contextlib.closing(index.connect(source)) as db, mock.patch.object(moved.Moved, "row", row):
                    got = getattr(acts, act)(db, source, [file], *(["C"] if act == "move" else []))
                self.assertEqual((got["done"], got["failed"]), ([[file, place or ""]], []))
                self.assertEqual(self.places(), {place: file})
                photo = self.mine.pop(file)
                if place:
                    self.mine[place] = photo
                self.photos("upload")
                self.assertFollowed()

    def test_the_clean_up_as_the_cloud_follows(self):
        """What is in the Trash is asked at one moment"""
        self.act("trash", self.top / "A/0.jpg")
        real, source = state.State.wants, library.DiskSource(self.top)

        def wants(st):
            if not st.db.in_transaction:
                raise AssertionError("read apart from the photos")
            return real(st)
        with mock.patch.object(state.State, "wants", wants), moved.Moved(source) as away:
            self.assertEqual(away.trashed(), {"0.jpg": 4000})

    def test_a_copy_here_that_goes_as_it_moves(self):
        """The photo was found here, went, and was moved: it isn't one that was here and is deleted"""
        self.move("A/0.jpg")
        shutil.copy(self.box / "A/0.jpg", self.top / "B/0.jpg")

        def act():
            (self.top / "B/0.jpg").unlink()
            self.ask("sync")
            self.move("B/0.jpg", to="C")
        self.in_the_middle(act)
        self.assertEqual((self.rows()["B/0.jpg"][1], self.places()), (0, {"C/0.jpg": "B/0.jpg"}))
        self.assertIn("C/0.jpg", self.timeline())
        self.upload(moved=1)
        self.assertFollowed()

    def test_moved_as_the_record_is_made_again(self):
        """The change waits until the new one is in the old one's place"""
        real, held = rebuild.moved.carry, []

        def carry(*args):
            with index.lock("change", 0) as free:
                held.append(not free)
            return real(*args)
        with mock.patch.object(rebuild.moved, "carry", carry):
            rebuild.rebuild(library.DiskSource(self.top))
        self.assertEqual(held, [True])
        self.move("A/0.jpg")
        self.upload(moved=1)
        self.assertFollowed()

    def test_moved_in_the_cloud_as_it_comes(self):
        """The upload was quicker: not a photo that is missing there"""
        self.move("A/0.jpg")
        real = remote.Remote.fetch

        def late(there, *args):
            if self.places():
                self.upload(moved=1)
            real(there, *args)
        with mock.patch.object(remote.Remote, "fetch", late):
            self.assertIn("being moved", self.fetched("B/0.jpg")["failed"][0]["why"])
            self.assertEqual(self.fetched("B/0.jpg")["failed"], [])
        self.assertEqual(self.rows()["B/0.jpg"][0], "verified")

    def test_both_ends(self):
        """A remote that moves by copying, cut before the original went"""
        self.move("A/0.jpg")

        def act():
            shutil.copy(self.box / "B/0.jpg", self.box / "A/0.jpg")
        self.assertEqual(self.in_the_middle(act)["moved"], 1)
        self.assertEqual(self.timeline(), {"B/0.jpg": False, "A/1.jpg": False, "A/2.jpg": True, "A/3.jpg": True})
        self.upload(trashed=1)
        self.assertFollowed()

    def test_damaged_as_it_moves(self):
        """What is left of the only copy stays, and is told of"""
        for bad in (b"half", None):
            with self.subTest(bad):
                self.setUp()
                self.move("A/0.jpg")
                self.had.clear()

                def act():
                    p = self.box / "B/0.jpg"
                    p.write_bytes(bad) if bad else p.unlink()
                    del self.mine["B/0.jpg"]
                    self.had.clear()
                got = self.in_the_middle(act)
                self.assertEqual(([f["file"] for f in got["failed"]], got["damaged"]), (["B/0.jpg"], 1))
                for _ in range(2):
                    self.assertEqual(self.photos("status")["wrong"], ["B/0.jpg"])
                    self.assertEqual((self.cloud().get("B/0.jpg"), self.trashed()), (bad, []))
                    self.run_photos("cloud", "upload")
                self.assertIn("B/0.jpg", self.timeline())


if __name__ == "__main__":
    unittest.main()
