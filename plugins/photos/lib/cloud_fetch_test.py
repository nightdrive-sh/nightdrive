"""Originals fetched from the cloud (cloud/fetch.py), and the timeline of photos that are only there"""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import case  # noqa: E402
import library  # noqa: E402
import sample  # noqa: E402
from cloud import aside, fetch, free, remote, state  # noqa: E402
from cloud_case import LIB, Server  # noqa: E402
from cloud_room_case import DAY, SIZE, Room, data  # noqa: E402


class Fetch(Room):
    def setUp(self):
        super().setUp()
        self.kept("two freed", self.two_freed)
        self.first = self.top / "A/0.jpg"

    def two_freed(self):
        self.sent_away(4, keep=2)
        self.free()

    def fetch(self, *files, ok=True):
        got = self.photos("fetch", *(files or [self.first]), changes=True)
        self.assertEqual(not got["failed"], ok, got)
        self.assertWhole()
        return got

    def test_comes_as_it_was(self):
        self.fetch()
        st = os.stat(self.first)
        self.assertEqual((self.first.read_bytes(), st.st_mtime), (data(0), 1_500_000_000))
        self.assertEqual(st.st_mode & 0o777, 0o666 & ~fetch.moves.umask())
        self.assertEqual(self.fetch()["done"], ["A/0.jpg"])
        self.assertSettled(0, 2, 3)

    def test_all_of_them(self):
        self.photos("fetch", ok=False)
        with mock.patch.object(aside, "room", lambda _: SIZE), self.assertRaises(library.LibraryError):
            fetch.only_there(library.DiskSource(self.top))
        self.assertEqual(self.photos("fetch", "--all", changes=True)["done"], ["A/0.jpg", "A/1.jpg"])
        self.assertSettled(0, 1, 2, 3)

    def test_its_folder_gone_too(self):
        shutil.rmtree(self.top / "A")
        self.mine = {p: b for p, b in self.mine.items() if p in ("A/0.jpg", "A/1.jpg")}
        self.fetch()
        self.assertEqual(self.here(), [0])

    def test_cut(self):
        for fault in ("cat cut", "cat short", "cat down", "cat kill", "cat kill-before"):
            with self.subTest(fault):
                got = self.broken(fault, "fetch", self.first)
                self.assertFalse(self.first.exists())
                self.assertTrue(got is None or got["failed"])
                self.assertEqual(self.rows()["A/0.jpg"][1], 0)
        self.fetch()
        with mock.patch.object(aside, "STALE", -9):                 # those of the killed ones: a later run clears them
            aside.tidy(str(self.top))
        self.assertSettled(0, 2, 3)

    def test_the_cloud_has_another(self):
        self.had.clear()
        (self.box / "A/0.jpg").write_bytes(data(9))
        got = json.loads(self.run_photos("cloud", "fetch", self.first, "--json").stdout)
        self.assertIn("isn't the photo", got["failed"][0]["why"])
        self.assertFalse(self.first.exists())
        self.assertFalse(list((self.top / ".photos-cloud").rglob("*.*")))

    def test_while_an_upload_is_at_work(self):
        with state.locked(self.record().stem.removeprefix("cloud-")):
            self.fetch()
        self.assertSettled(0, 2, 3)

    def test_fetched_between_an_uploads_looks(self):
        """The upload has the record from before and the library from after, or the other way round: either is well"""
        real = remote.Remote.library

        def library_(there):
            self.dyingless(self.first)
            return real(there)
        self.shot(5)
        self.mine = {**self.mine, **self.tree(self.top)}
        self.room(10**9)
        with mock.patch.object(remote.Remote, "library", library_):
            from cloud import run
            got, stop = run.upload(library.DiskSource(self.top))
        self.assertEqual((got["uploaded"], got["trashed"], got["failed"], stop), (1, 0, [], None))
        self.assertSettled(0, 2, 3, 5)

    def dyingless(self, file):
        subprocess.run([str(LIB.parent / "bin/photos"), "cloud", "fetch", str(file)], capture_output=True, check=True)

    def test_killed_before_the_record_knows(self):
        self.dying("state.State.came = die", "fetch", self.first)
        self.assertEqual((self.first.exists(), self.rows()["A/0.jpg"][1]), (True, 0))
        self.assertSettled(0, 2, 3)

    def test_edited_since(self):
        self.fetch()
        self.first.write_bytes(b"edited")
        self.mine["A/0.jpg"] = b"edited"
        got = self.photos("upload", changes=True)
        self.assertEqual((got["uploaded"], got["trashed"]), (1, 1))
        self.assertEqual(self.trashed(), [("A/0.jpg", data(0))])

    def test_another_in_its_place(self):
        self.first.write_bytes(b"another")
        self.assertIn("another file", self.fetch(ok=False)["failed"][0]["why"])
        self.assertEqual(self.first.read_bytes(), b"another")
        got = json.loads(self.run_photos("cloud", "upload", "--json").stdout)
        self.assertIn("another photo of this name", got["failed"][0]["why"])
        self.assertWhole()

    def test_no_room_and_no_disk(self):
        source = library.DiskSource(self.top)
        with mock.patch.object(aside, "room", lambda _: SIZE):
            self.assertIn("no room", fetch.fetch(source, None, ["A/0.jpg"])["failed"][0]["why"])
        with state.using(self.record().stem.removeprefix("cloud-")) as st:
            for folder in ("A", ""):        # a disk in the library, or the library's own
                st.mounts([folder])
                self.assertIn("isn't mounted", fetch.fetch(source, None, ["A/0.jpg"])["failed"][0]["why"])
                st.forget_mount(folder)
        self.assertFalse(self.first.exists())

    def test_written_to_an_empty_mount_folder(self):
        """By a program that syncs photos, while the disk is away: they are under it when it is back"""
        self.shot(0)
        with state.using(self.record().stem.removeprefix("cloud-")) as st:
            st.mounts(["A"])
        self.photos("upload")
        self.assertEqual(self.rows()["A/0.jpg"][1], 0)
        with state.using(self.record().stem.removeprefix("cloud-")) as st:
            st.mounts([""])
        self.assertEqual(self.photos("upload", ok=False)["error"]["kind"], "library")

    def test_edited_as_it_comes(self):
        real = fetch.moves.exact

        def exact(src, dst):
            real(src, dst)
            Path(dst).write_bytes(data(0, b"tag"))         # of the same size, before the record is made
        with mock.patch.object(fetch.moves, "exact", exact):
            self.fetched("A/0.jpg")
        self.mine["A/0.jpg"] = data(0, b"tag")
        self.freed(free.now() + 9 * DAY)
        got = self.photos("upload", changes=True)
        self.assertEqual((got["uploaded"], got["trashed"]), (1, 1))
        self.assertWhole()

    def test_its_part_is_not_taken_for_an_old_one(self):
        real = fetch._put

        def put(source, *rest):
            aside.tidy(source.root)
            real(source, *rest)
        with mock.patch.object(fetch, "_put", put):
            self.assertEqual(self.fetched("A/0.jpg")["failed"], [])

    def test_one_that_never_left(self):
        """It stays for a day too, and then goes by its age as before, not first"""
        self.a_day_on()
        self.room(SIZE)
        self.photos("fetch", self.top / "A/2.jpg", self.top / "A/3.jpg")
        self.assertEqual(self.photos("free")["removed"], 0)
        self.free()
        self.assertEqual(self.here(), [3])

    def test_a_record_made_again_knows_the_disks(self):
        with state.using(self.record().stem.removeprefix("cloud-")) as st:
            st.mounts(["A"])
        self.assertEqual(self.photos("rebuild")["empty"], [])
        self.fetch(ok=False)
        self.record().write_bytes(b"broken")
        shutil.rmtree(self.top / "A")
        self.mine = {}
        got = self.photos("rebuild")
        self.assertEqual((got["empty"], got["unseen"]), (["A"], 0))
        library.index_file(self.top).unlink()                   # as on a new computer
        self.record().unlink()
        self.assertEqual(self.photos("rebuild")["unseen"], 0)
        library.index_file(self.top).unlink()
        self.record().unlink()
        for p in self.box.glob(".nightdrive-cloud/catalog-*"):  # the list there is what knew them
            p.unlink()
        self.assertEqual(self.photos("rebuild")["unseen"], 4)

    def test_another_in_its_place_as_the_record_is_made_again(self):
        self.first.write_bytes(b"another")
        r = json.loads(self.run_photos("cloud", "rebuild", "--json").stdout)
        self.assertEqual([f["file"] for f in r["failed"]], ["A/0.jpg"])
        self.first.rename(self.top / "A/9.jpg")
        self.photos("upload", changes=True)
        self.fetch()
        self.assertEqual(self.first.read_bytes(), data(0))

    def test_what_is_nowhere(self):
        self.assertIn("neither", self.fetch(self.top / "A/none.jpg", ok=False)["failed"][0]["why"])
        self.fetch(self.top / "A", ok=False)

    def test_keep_brings_it(self):
        self.photos("keep", self.first, changes=True)
        self.assertEqual(self.here(), [0, 2, 3])
        self.freed(fetch.now() + 9 * DAY)
        self.assertEqual(self.here(), [0, 3])

    def test_a_server(self):
        shutil.copytree(self.box, self.home / "copy")
        Server(self)
        self.photos("setup", "box:")
        self.fetch(self.first, self.top / "A/1.jpg")
        self.assertSettled(0, 1, 2, 3)


@unittest.skipUnless(case.READY, "needs python3-gobject, gdk-pixbuf2 and libgexiv2")
class Shown(Room):
    """Photos, by the index and what Photos does to them"""

    def setUp(self):
        super().setUp()
        self.kept("two years freed", self.two_years_freed)

    def two_years_freed(self):
        for y in (2020, 2021, 2022):
            self.add(f"T/{y}.jpg", sample.with_exif(sample.picture(80, 60), taken=f"{y}:06:15 12:00:00"))
        self.set_up()
        self.photos("upload")
        self.mine = self.tree(self.top)
        self.room(len(self.mine["T/2022.jpg"]))
        self.assertEqual(self.free()["removed"], 2)
        self.ask("sync")

    def ask(self, *args, ok=True):
        r = self.run_photos(*args, "--json")
        self.assertEqual(r.returncode, 0 if ok else 1, r.stderr)
        return json.loads(r.stdout) if ok else r.stderr

    def timeline(self):
        return {p["file"]: (p["here"], p["thumb"], p["taken"][:4]) for m in self.ask("timeline")["months"] for p in m["photos"]}

    ALL = {"T/2020.jpg": (False, True, "2020"), "T/2021.jpg": (False, True, "2021"), "T/2022.jpg": (True, True, "2022")}

    def test_the_timeline_has_them_all(self):
        self.assertEqual(self.timeline(), self.ALL)
        library.index_file(self.top).unlink()               # it is only a cache
        self.assertEqual(self.timeline(), self.ALL)
        shutil.rmtree(self.top / "T")                       # these are deleted, and the others aren't
        self.assertEqual(set(self.timeline()), {"T/2020.jpg", "T/2021.jpg"})

    def test_another_of_its_name_that_goes_again(self):
        self.add("T/2020.jpg", sample.with_exif(sample.picture(80, 60), taken="2023:01:01 12:00:00"))
        self.assertEqual(self.timeline()["T/2020.jpg"], (True, False, "2023"))
        self.ask("trash", self.top / "T/2020.jpg")
        self.assertEqual(self.timeline(), self.ALL)

    def test_a_record_that_cannot_be_read(self):
        self.record().rename(self.home / "record")
        self.assertEqual(self.timeline(), self.ALL)
        self.photos("rebuild")                              # which has what the index knew
        library.index_file(self.top).unlink()
        self.assertEqual(self.timeline(), self.ALL)

    def test_opening_one_fetches_it(self):
        got = self.ask("view", self.top / "T/2020.jpg")
        self.assertEqual(Path(got["path"]).read_bytes(), self.mine["T/2020.jpg"])
        self.assertEqual(self.timeline(), {**self.ALL, "T/2020.jpg": (True, True, "2020")})
        self.box.rename(self.home / "away")
        self.assertIn("can't be downloaded", self.ask("view", self.top / "T/2021.jpg", ok=False))
        self.assertEqual(self.ask("info", self.top / "T/2021.jpg")["here"], False)

    def test_a_name_that_the_cloud_has(self):
        self.add("2020.jpg", sample.with_exif(sample.picture(80, 60), taken="2023:01:01 12:00:00"))
        got = self.ask("move", "--to", self.top / "T", self.top / "2020.jpg")
        self.assertEqual(got["done"], [["2020.jpg", "T/2020 (2).jpg"]])
        self.assertEqual(self.photos("upload", changes=True)["failed"], [])
        self.assertEqual(self.timeline()["T/2020.jpg"], (False, True, "2020"))


if __name__ == "__main__":
    unittest.main()
