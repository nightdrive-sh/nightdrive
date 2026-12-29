"""Photos that are only in the cloud moved, trashed, restored and deleted without fetching them (cloud/moved.py), and the cloud
following at the next upload"""
import contextlib
import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acts  # noqa: E402
import index  # noqa: E402
import library  # noqa: E402
import trash  # noqa: E402
from cloud import keep  # noqa: E402
from cloud_moved_case import BIN, Away  # noqa: E402
from cloud_room_case import DAY, data  # noqa: E402


class Moved(Away):
    # ── As the user has it ──

    def test_moved_while_the_cloud_is_away(self):
        self.offline()
        self.assertEqual(self.move("A/0.jpg", "A/1.jpg", "A/2.jpg"), ["B/0.jpg", "B/1.jpg", "B/2.jpg"])
        self.assertEqual(self.timeline(), {"B/0.jpg": False, "B/1.jpg": False, "B/2.jpg": True, "A/3.jpg": True})
        library.index_file(self.top).unlink()               # the record alone has it
        self.assertEqual(self.timeline(), {"B/0.jpg": False, "B/1.jpg": False, "B/2.jpg": True, "A/3.jpg": True})
        self.assertEqual(self.photos("status")["waiting"]["count"], 3)
        self.offline(False)
        self.upload(moved=3)
        self.assertFollowed()
        self.assertEqual(self.timeline()["B/0.jpg"], False)

    def test_there_and_back(self):
        self.move("A/0.jpg")
        self.act("move", "--back", self.top / "B/0.jpg", self.top / "A/0.jpg")
        self.assertEqual((self.places(), self.tree(self.box)), ({}, self.sent))
        self.upload()
        self.move("A/0.jpg")
        self.upload(moved=1)
        self.act("move", "--back", self.top / "B/0.jpg", self.top / "A/0.jpg")
        self.upload(moved=1)
        self.assertFollowed()

    def test_names_taken(self):
        """By one that is here, one that is only in the cloud, and one that came there in the same go"""
        self.shot(0, "B", b"here")
        self.shot(0, "C", b"other")
        self.mine = self.mine | {p: b for p, b in self.tree(self.top).items() if p[0] in "BC"}
        self.ask("sync")
        self.assertEqual(self.move("A/0.jpg", "C/0.jpg"), ["B/0 (2).jpg", "B/0 (3).jpg"])
        self.assertEqual(self.move("A/1.jpg"), ["B/1.jpg"])
        self.shot(1, more=b"new")
        self.mine["A/1.jpg"] = data(1, b"new")
        self.assertEqual(self.move("A/1.jpg"), ["B/1 (2).jpg"])
        self.photos("upload")
        self.assertFollowed()

    def test_trashed_and_restored(self):
        self.offline()
        self.assertEqual(self.act("trash", self.top / "A/0.jpg", self.top / "A/1.jpg"), [BIN + "0.jpg", BIN + "1.jpg"])
        self.assertEqual(set(self.timeline()), {"A/2.jpg", "A/3.jpg"})
        got = {p["file"]: (p["here"], p["from"], p["left"]) for p in self.ask("trash")["photos"]}
        self.assertEqual(got, {BIN + "0.jpg": (False, "A/0.jpg", 30), BIN + "1.jpg": (False, "A/1.jpg", 30)})
        self.assertEqual(self.ask("info", self.top / BIN / "0.jpg")["from"], "A/0.jpg")
        self.assertEqual(self.act("restore", "0.jpg"), ["A/0.jpg"])
        self.offline(False)
        self.upload(moved=1)
        self.assertFollowed()
        self.assertEqual(self.act("restore", "1.jpg"), ["A/1.jpg"])
        self.upload(moved=1)
        self.assertEqual(self.tree(self.top / library.HIDDEN), {})
        self.assertFollowed()

    def test_deleted_for_good(self):
        """It is in the cloud's trash then, for 30 days more"""
        self.act("trash", self.top / "A/0.jpg", self.top / "A/1.jpg")
        self.upload(moved=2)
        self.act("trash", self.top / "A/2.jpg")
        self.act("delete", "0.jpg", "2.jpg")
        self.assertEqual([p["file"] for p in self.ask("trash")["photos"]], [BIN + "1.jpg"])
        self.assertIn(BIN + "0.jpg", self.cloud())
        self.assertEqual(self.photos("status")["only_cloud"], 1)
        self.upload(trashed=2)
        self.assertEqual({p: b for p, b in self.trashed()}, {BIN + "0.jpg": data(0), "A/2.jpg": data(2)})
        self.assertFollowed()

    def test_another_at_the_old_place_of_a_deleted_one(self):
        self.act("trash", self.top / "A/0.jpg")
        self.act("delete", "0.jpg")
        self.shot(0)                                        # the same photo even
        self.mine["A/0.jpg"] = data(0)
        self.upload(uploaded=1, trashed=1)
        self.assertFollowed()

    # ── The Trash's 30 days ──

    def purge(self, at):
        source = library.DiskSource(self.top)
        with contextlib.closing(index.connect(source)) as db, mock.patch.object(trash, "now", lambda: at):
            got = acts.purge(db, source)
        for was, _ in got["done"]:
            del self.mine[was]
        self.assertWhole()
        return [f for f, _ in got["done"]], got["failed"]

    def test_thirty_days(self):
        now = trash.now()
        self.act("trash", self.top / "A/0.jpg", self.top / "A/3.jpg")
        infos = self.top / library.TRASH_INFO
        for p in infos.iterdir():
            os.utime(p, (1, 1))                             # not for that an info of nothing
        self.assertEqual(self.purge(now + 29 * DAY), ([], []))
        self.assertEqual(sorted(p.name for p in infos.iterdir()), ["0.jpg.json", "3.jpg.json"])
        self.upload(moved=2)
        self.assertEqual(self.purge(now + 30 * DAY + 60), ([BIN + "3.jpg", BIN + "0.jpg"], []))
        self.assertEqual(list(infos.iterdir()), [])
        self.assertIn(BIN + "0.jpg", self.cloud())
        self.upload(trashed=2)
        self.assertFollowed()

    def test_days_that_cannot_be_told(self):
        now = trash.now()
        self.act("trash", self.top / "A/0.jpg")
        info = self.top / library.TRASH_INFO / "0.jpg.json"
        os.utime(info, (1, 1))
        record = self.record()
        lost = record.rename(self.home / "record")
        with mock.patch.object(self, "assertWhole"):
            self.assertEqual(self.purge(now + 90 * DAY), ([], []))  # which are in the Trash isn't known: their infos stay
        self.assertTrue(info.exists())
        lost.rename(record)
        for bad in ("{", json.dumps({"from": "A/0.jpg", "deleted": "2001-01-01T00:00:00Z", "size": 1})):
            info.write_text(bad)                                    # lost, or another photo's: its days start now
            self.assertEqual(self.purge(now + 90 * DAY), ([], []))
        self.assertEqual(self.purge(now + 119 * DAY), ([], []))
        self.assertEqual(self.purge(now + 121 * DAY), ([BIN + "0.jpg"], []))

    # ── What needs the bytes ──

    def test_fetched_before_the_cloud_has_followed(self):
        self.move("A/0.jpg")
        self.act("trash", self.top / "A/1.jpg")
        got = json.loads(self.run_photos("cloud", "fetch", self.top / "A/0.jpg", "--json").stdout)
        self.assertIn("neither", got["failed"][0]["why"])       # no photo of the library any more, though the cloud has it there
        got = self.photos("fetch", self.top / "B/0.jpg", self.top / BIN / "1.jpg", changes=True)
        self.assertEqual((got["failed"], self.places()), ([], {}))
        self.assertEqual((self.top / "B/0.jpg").read_bytes(), data(0))
        self.assertEqual((self.top / BIN / "1.jpg").read_bytes(), data(1))
        self.upload(moved=2)
        self.assertEqual(self.act("restore", "1.jpg"), ["A/1.jpg"])
        self.upload(moved=1)
        self.assertFollowed()

    def test_all_of_them(self):
        self.move("A/0.jpg")
        self.act("trash", self.top / "A/1.jpg")
        self.assertEqual(sorted(self.photos("fetch", "--all", changes=True)["done"]), [BIN + "1.jpg", "B/0.jpg"])

    def test_a_fetch_killed_before_the_record_knows(self):
        self.move("A/0.jpg")
        self.dying("state.State.came = die", "fetch", self.top / "B/0.jpg")
        self.assertEqual(((self.top / "B/0.jpg").exists(), self.places()), (True, {"B/0.jpg": "A/0.jpg"}))
        self.upload(moved=1)
        self.assertEqual(self.rows()["B/0.jpg"][1], 1)
        self.assertFollowed()

    def test_a_wallpaper_is_fetched(self):
        got = self.ask("wallpaper", self.top / "A/0.jpg")
        self.assertEqual(got["done"], [["A/0.jpg", "Wallpapers/0.jpg"]])
        self.assertEqual((self.top / "Wallpapers/0.jpg").read_bytes(), data(0))
        self.assertEqual(self.act("move", "--to", self.top / "Wallpapers", self.top / "A/1.jpg"), ["Wallpapers/1.jpg"])
        self.assertTrue((self.top / "Wallpapers/1.jpg").exists())
        self.photos("upload")
        self.room(1)
        self.free()
        self.offline()
        self.assertIn("can't be downloaded", self.ask("wallpaper", self.top / "A/2.jpg", ok=False)["failed"][0]["why"])

    def test_kept_ones(self):
        """To be here, and moved before it came"""
        self.fault.write_text("cat down\n")
        self.run_photos("cloud", "keep", self.top / "A/0.jpg", "--json")
        self.move("A/0.jpg")
        cloud = self.record().stem.removeprefix("cloud-")
        self.assertEqual(keep.away(cloud), ["B/0.jpg"])
        self.upload(moved=1)
        self.assertEqual((keep.away(cloud), list(keep.load(cloud))), (["B/0.jpg"], ["B/0.jpg"]))
        self.act("trash", self.top / "B/0.jpg")
        self.assertEqual(keep.away(cloud), [])

    # ── What else has the place ──

    def test_another_file_at_the_place_here(self):
        self.move("A/0.jpg", "A/1.jpg")
        (self.top / "B/0.jpg").write_bytes(b"another")      # by another program
        shutil.copy(self.home / "box/A/1.jpg", self.top / "B/1.jpg")
        got = json.loads(self.run_photos("cloud", "upload", "--json").stdout)
        self.assertEqual([f["file"] for f in got["failed"]], ["B/0.jpg"])
        self.assertIn("another photo of this name", got["failed"][0]["why"])
        self.assertEqual((self.cloud()["A/0.jpg"], self.cloud()["B/1.jpg"], self.rows()["B/1.jpg"][1]), (data(0), data(1), 1))
        (self.top / "B/0.jpg").unlink()
        self.upload(moved=1)
        self.assertFollowed()

    def fail_upload(self, *files):
        got = json.loads(self.run_photos("cloud", "upload", "--json").stdout)
        self.assertEqual(sorted(f["file"] for f in got["failed"]), sorted(files), got)
        self.assertWhole()
        return got

    def test_the_place_of_one_that_has_changed_since(self):
        """A/3 left its place, the cloud's A/0 came there, and then a program wrote another file there: that isn't A/0"""
        self.shot(0, "C", b"was")
        self.photos("upload")
        self.mine["C/0.jpg"] = data(0, b"was")
        self.ask("sync")
        self.act("move", "--new", "--to", self.top / "Q", self.top / "C/0.jpg")
        self.assertEqual(self.move("A/0.jpg", to="C"), ["C/0.jpg"])
        self.shot(0, "C", b"new")
        got = self.fail_upload("C/0.jpg")
        self.assertIn("another photo of this name", got["failed"][0]["why"])
        self.assertEqual((self.rows()["A/0.jpg"][:2], self.places()), (("verified", 0), {"C/0.jpg": "A/0.jpg"}))
        self.assertEqual(self.photos("verify")["failed"], [])
        self.fail_upload("C/0.jpg")
        self.assertEqual(self.cloud()["A/0.jpg"], data(0))
        (self.top / "C/0.jpg").rename(self.top / "C/9.jpg")     # as it is told to
        self.mine["C/9.jpg"] = data(0, b"new")
        self.photos("upload")
        self.assertFollowed()

    def test_the_one_before_is_back_at_its_place(self):
        """It doesn't leave this computer: two that are only in the cloud would have one name"""
        self.shot(0, "C", b"was")
        self.photos("upload")
        self.ask("sync")
        (self.top / "C/0.jpg").rename(self.home / "x")
        self.ask("sync")
        self.assertEqual(self.move("A/0.jpg", to="C"), ["C/0.jpg"])
        (self.home / "x").rename(self.top / "C/0.jpg")
        self.fail_upload("C/0.jpg")
        self.room(1)
        self.a_day_on()
        self.run_photos("cloud", "free")
        self.assertEqual((self.top / "C/0.jpg").read_bytes(), data(0, b"was"))
        self.assertEqual((self.rows()["C/0.jpg"][1], self.rows()["A/3.jpg"][1]), (1, 0))
        self.assertWhole()

    def test_a_folder_whose_disk_is_away(self):
        """Which names it has can't be told"""
        (self.top / "NAS").mkdir()
        with self.record_open() as st:
            st.mounts(["NAS"])
        for photo in ("A/0.jpg", "A/3.jpg"):                # one that is here would be under the disk once it is back
            got = self.ask("move", "--to", self.top / "NAS", self.top / photo, ok=False)
            self.assertIn("isn't mounted", got["failed"][0]["why"])
        self.assertEqual((self.places(), list((self.top / "NAS").iterdir())), ({}, []))

    def test_on_a_disk_that_went_away(self):
        """Moved there, fetched, and the disk away before the cloud has followed: not a photo deleted"""
        self.move("A/0.jpg", to="NAS")
        self.photos("fetch", self.top / "NAS/0.jpg", changes=True)
        with self.record_open() as st:
            st.mounts(["NAS"])
        (self.top / "NAS").rename(self.home / "disk")
        (self.top / "NAS").mkdir()
        self.assertEqual(self.photos("upload")["trashed"], 0)
        self.assertEqual(self.cloud()["A/0.jpg"], data(0))
        (self.top / "NAS").rmdir()
        (self.home / "disk").rename(self.top / "NAS")
        with self.record_open() as st:
            st.forget_mount("NAS")
        self.upload(moved=1)
        self.assertFollowed()

    def test_a_damaged_one_is_not_in_the_way(self):
        for bad in (b"rot", None):
            with self.subTest(bad):
                self.setUp()
                self.had.clear()
                p = self.box / "A/0.jpg"
                p.write_bytes(bad) if bad else p.unlink()
                self.run_photos("cloud", "verify")
                self.mine.pop("A/0.jpg")
                self.ask("move", "--new", "--to", self.top / "B", self.top / "A/0.jpg")
                self.shot(0, more=b"new")
                self.mine["A/0.jpg"] = data(0, b"new")
                self.photos("upload")
                self.photos("upload")
                self.assertEqual((self.cloud()["A/0.jpg"], self.cloud().get("B/0.jpg")), (data(0, b"new"), bad))
                self.assertEqual((self.photos("status")["wrong"], self.places()), (["B/0.jpg"], {}))
                self.assertIn("B/0.jpg", self.timeline())

    def test_here_though_the_record_says_not(self):
        """A fetch was killed: what is moved and deleted then is gone from its old place too"""
        self.dying("state.State.came = die", "fetch", self.top / "A/0.jpg")
        self.dying("state.State.came = die", "fetch", self.top / "A/1.jpg")
        self.act("trash", self.top / "A/0.jpg")
        self.move("A/1.jpg")
        self.assertEqual(set(self.timeline()), {"B/1.jpg", "A/2.jpg", "A/3.jpg"})
        self.act("delete", "0.jpg")
        self.upload(moved=1, trashed=1)
        self.assertEqual(set(self.timeline()), {"B/1.jpg", "A/2.jpg", "A/3.jpg"})
        self.assertFollowed()

    def test_an_index_that_does_not_know_yet(self):
        """The names that photos only in the cloud have are the record's to tell"""
        self.shot(0, "E", b"here")
        self.mine["E/0.jpg"] = data(0, b"here")
        library.index_file(self.top).unlink()
        self.assertEqual(self.act("move", "--to", self.top / "A", self.top / "E/0.jpg"), ["A/0 (2).jpg"])
        self.photos("upload")
        self.assertFollowed()

    def test_another_file_at_the_place_in_the_cloud(self):
        self.move("A/0.jpg")
        (self.box / "B").mkdir()
        (self.box / "B/0.jpg").write_bytes(b"not Photos' own")
        self.shot(0, more=b"new")                           # and one that waits for its old place
        self.mine["A/0.jpg"] = data(0, b"new")
        got = json.loads(self.run_photos("cloud", "upload", "--json").stdout)
        self.assertEqual({f["file"] for f in got["failed"]}, {"A/0.jpg", "B/0.jpg"})
        self.assertEqual((self.cloud()["A/0.jpg"], self.cloud()["B/0.jpg"]), (data(0), b"not Photos' own"))
        self.assertWhole()
        self.photos("fetch", self.top / "B/0.jpg", changes=True)
        (self.box / "B/0.jpg").unlink()
        self.photos("upload")
        self.assertFollowed()

    def test_round_in_a_circle(self):
        """Two that change places: one goes beside its place first"""
        self.move("A/0.jpg", "A/1.jpg")
        self.act("move", "--back", *(self.top / p for p in ("B/0.jpg", "A/1.jpg", "B/1.jpg", "A/0.jpg")))
        self.assertEqual(self.places(), {"A/1.jpg": "A/0.jpg", "A/0.jpg": "A/1.jpg"})
        self.upload(moved=2)
        self.assertEqual(len([p for p in self.cloud() if "moving" in p]), 1)
        self.upload(moved=1)
        self.assertFollowed()

    def test_the_same_photo_there_already(self):
        self.shot(0, "B")
        self.photos("upload")
        with self.record_open() as st, st.at_once():
            st.want("A/0.jpg", "B/0.jpg")
        self.mine = {**self.mine, "B/0.jpg": data(0)}
        del self.mine["A/0.jpg"]
        self.upload(trashed=1)
        self.assertFollowed()

    def test_on_its_way_off_this_computer(self):
        self.photos("fetch", self.top / "A/0.jpg", changes=True)
        self.room(2 * 4000)

        def act(paths):
            got = self.ask("trash", *(self.top / p for p in paths), ok=False)
            self.assertIn("just now", got["failed"][0]["why"])
            return got
        with self.meanwhile(act):
            self.freed(trash.now() + 9 * DAY)
        self.assertEqual((self.places(), self.tree(self.top / library.TRASH_INFO)), ({}, {}))


if __name__ == "__main__":
    unittest.main()
