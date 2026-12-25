"""What the review of the whole of Photos Cloud for lost photos found (#5863), each as it was found: photos held that went all the
same, a cloud that is an older copy, a rebuild that said nothing of what is missing, many photos spoiled at once, and a sync client
between the library and the cloud"""
import contextlib
import json
import os
import shutil
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import library  # noqa: E402
from cloud import plan, rebuild, remote  # noqa: E402
from cloud_case import Case  # noqa: E402
from cloud_moved_case import Away  # noqa: E402
from cloud_room_case import SIZE, data  # noqa: E402


class Held(Case):
    KEEPS = True

    def begin(self, n):
        self.kept(n, lambda: self.send(n))

    def send(self, n):
        for i in range(n):
            self.add(f"A/{i}.jpg")
        self.set_up()
        self.photos("upload")

    def held(self, *args):
        got = self.photos("upload", *args)
        return got["held"], got["trashed"]

    def test_most_of_them_come_back(self):
        self.begin(200)
        shutil.rmtree(self.top / "A")
        self.add("B/x.jpg")
        self.assertEqual(self.held(), (200, 0))
        for i in range(160):
            self.add(f"A/{i}.jpg")
        self.assertEqual([self.held(), self.held()], [(40, 0)] * 2)
        self.assertEqual(self.photos("status")["held"], 40)
        self.assertEqual(self.held("--deleted"), (0, 40))
        # One deleted after that is one deleted
        (self.top / "A/0.jpg").unlink()
        self.assertEqual(self.held(), (0, 1))

    def test_the_library_grows(self):
        self.begin(500)
        for i in range(55):
            (self.top / f"A/{i}.jpg").unlink()
        self.assertEqual(self.held(), (55, 0))
        for i in range(100):
            self.add(f"New/{i}.jpg")
        self.assertEqual([self.held(), self.held()], [(55, 0)] * 2)
        # They were only moved, as is seen once the disk of that folder is back
        for i in range(55):
            self.add(f"C/{i}.jpg", f"photo A/{i}.jpg".encode() * 50)
        got = self.photos("upload")
        self.assertEqual((got["held"], got["moved"], got["trashed"]), (0, 55, 0))

    def test_an_emptied_library(self):
        self.begin(40)
        shutil.rmtree(self.top / "A")
        self.assertEqual(self.held(), (40, 0))
        self.add("Screenshots/s.png")
        self.assertEqual(self.held(), (40, 0))

    def test_a_run_that_can_not_tell(self):
        """A disk away, or a folder that can't be read, for one run: what was asked about still is"""
        self.begin(200)
        shutil.rmtree(self.top / "A")
        self.add("B/x.jpg")
        self.assertEqual(self.held(), (200, 0))
        for i in range(160):
            self.add(f"A/{i}.jpg")
        self.assertEqual(self.held(), (40, 0))
        with contextlib.closing(sqlite3.connect(self.record())) as db, db:
            db.execute("INSERT INTO mounts VALUES (?)", (b"USB",))
        self.assertEqual(self.held(), (0, 0))
        with contextlib.closing(sqlite3.connect(self.record())) as db, db:
            db.execute("DELETE FROM mounts")
        self.assertEqual(self.held(), (40, 0))
        os.chmod(self.top / "A", 0)
        r = json.loads(self.run_photos("cloud", "upload", "--json").stdout)
        os.chmod(self.top / "A", 0o755)
        self.assertEqual(r["trashed"], 0)
        self.assertEqual(self.held(), (40, 0))

    def test_some_that_a_rebuild_could_not_read(self):
        self.begin(200)
        shutil.rmtree(self.top / "A")
        self.add("B/x.jpg")
        self.assertEqual(self.held(), (200, 0))
        for i in range(40):
            os.chmod(self.box / f"A/{i}.jpg", 0)
        r = json.loads(self.run_photos("cloud", "rebuild", "--json").stdout)
        for i in range(40):
            os.chmod(self.box / f"A/{i}.jpg", 0o644)
        self.assertEqual(r["unread"], 40)
        self.assertEqual(self.held(), (0, 0))
        self.assertEqual(len(self.rows()), 201)

    def test_many_moved_over_others(self):
        self.begin(100)
        for i in range(100):
            self.add(f"B/{i}.jpg")
        self.photos("upload")
        before = self.cloud()
        for i in range(100):
            (self.top / f"B/{i}.jpg").replace(self.top / f"A/{i}.jpg")
        got = self.photos("upload")
        self.assertEqual((got["held"], got["moved"], got["trashed"], len(got["failed"]), self.cloud()), (0, 0, 0, 100, before))
        got = self.photos("upload", "--changed")
        self.assertEqual((got["moved"], got["trashed"], got["failed"]), (100, 100, []))
        self.assertMirrored()

    def test_one_that_can_not_go_hides_no_others(self):
        """They are of its size, as raw files are"""
        for i in range(145):
            self.add(f"B/{i}.jpg", f"{i}".encode())
        for i in range(45):
            self.add(f"A/{i}.jpg", f"jpg {i}".encode())
            self.add(f"A/{i}.nef", f"raw {i}".encode().ljust(999))
        self.set_up()
        self.photos("upload")
        self.add("B/a\nb.nef", b"other".ljust(999))
        shutil.rmtree(self.top / "A")
        self.assertEqual(self.held(), (90, 0))
        self.assertEqual(self.held(), (90, 0))

    def test_changed_ones_that_a_rebuild_could_not_read(self):
        self.begin(100)
        before = self.cloud()
        for i in range(60):
            self.add(f"A/{i}.jpg", f"spoiled {i}".encode().ljust(len(f"photo A/{i}.jpg") * 50))
        self.assertEqual(len(self.photos("upload")["failed"]), 60)
        for i in range(40):
            os.chmod(self.box / f"A/{i}.jpg", 0)
        self.run_photos("cloud", "rebuild", "--json")
        for i in range(40):
            os.chmod(self.box / f"A/{i}.jpg", 0o644)
        self.run_photos("cloud", "upload", "--json")
        self.assertEqual(self.cloud(), before)

    def test_many_changed_at_once(self):
        self.begin(100)
        before = self.cloud()
        for i in range(60):
            self.add(f"A/{i}.jpg", f"spoiled {i}".encode())
        got = self.photos("upload")
        self.assertEqual((len(got["failed"]), got["trashed"], self.cloud()), (60, 0, before))
        self.assertIn("--changed", got["failed"][0]["why"])
        for i in range(50):
            self.add(f"A/{i}.jpg")
        for i in range(50, 60):         # these can't be read for a while
            os.chmod(self.top / f"A/{i}.jpg", 0)
        r = json.loads(self.run_photos("cloud", "upload", "--json").stdout)
        for i in range(50, 60):
            os.chmod(self.top / f"A/{i}.jpg", 0o644)
        self.assertEqual((len(r["failed"]), self.cloud()), (10, before))
        self.assertEqual((len(self.photos("upload")["failed"]), self.cloud()), (10, before))
        got = self.photos("upload", "--changed")
        self.assertEqual((got["failed"], got["uploaded"], got["trashed"]), ([], 10, 10))
        self.assertMirrored()

    def test_renumbered(self):
        """Many places with other bytes, but every photo is here. Many: plan.MANY and over; each is a move of its own in the cloud"""
        n = plan.MANY + 5
        self.begin(n)
        for i in reversed(range(n)):
            (self.top / f"A/{i}.jpg").rename(self.top / f"A/{i + 1}.jpg")
        got = self.photos("upload")
        self.assertEqual((got["failed"], got["held"]), ([], 0))
        self.assertMirrored()

    def test_emptied_files(self):
        self.begin(3)
        before = self.cloud()
        self.add("A/1.jpg", b"")
        got = self.photos("upload")
        self.assertEqual(([f["file"] for f in got["failed"]], got["trashed"], self.cloud()), (["A/1.jpg"], 0, before))
        # Nor when its copy there is damaged
        (self.box / "A/1.jpg").write_bytes(b"!" * len(before["A/1.jpg"]))
        self.had.clear()
        self.run_photos("cloud", "verify", "--json")
        self.assertEqual(self.photos("upload")["trashed"], 0)
        self.add("A/1.jpg", b"edited")
        self.assertEqual(self.photos("upload")["failed"], [])
        self.assertMirrored()


class Old(Away):
    """The cloud put back from a snapshot, or another copy of it"""

    def snapshot(self):
        shutil.copytree(self.box, self.home / "snap")

    def back(self):
        shutil.rmtree(self.box)
        (self.home / "snap").rename(self.box)
        self.had.clear()

    def listed(self):
        """The number of the last list of the photos there"""
        return max(int(p.name.split("-")[1].split(".")[0]) for p in self.box.glob(".nightdrive-cloud/catalog-*"))

    def test_it_is_told_apart_from_the_one_written_last(self):
        self.snapshot()
        self.mine["A/9.jpg"] = data(9)
        self.shot(9)
        self.upload(uploaded=1)
        listed = self.listed()
        self.back()
        self.assertLess(self.listed(), listed)
        self.shot(8)
        for command in ("upload", "verify", "upload"):
            r = self.run_photos("cloud", command, "--json")
            self.assertIn("older copy", json.loads(r.stdout)["error"]["text"], command)
        self.photos("rebuild")
        self.mine["A/8.jpg"] = data(8)
        self.upload(uploaded=2)
        # A computer that looks may have the list of the cloud that is no more: another has another number
        self.assertGreater(self.listed(), listed)
        self.assertFollowed()

    def test_one_moved_since_is_where_the_user_had_it(self):
        self.snapshot()
        self.move("A/0.jpg")
        self.upload(moved=1)
        self.back()
        self.assertEqual(self.photos("rebuild")["failed"], [])
        self.assertIn("B/0.jpg", self.timeline())
        self.upload(moved=1)
        self.assertFollowed()

    def test_set_up_at_an_older_copy(self):
        self.snapshot()
        self.shot(9)
        self.photos("upload")
        shutil.rmtree(self.box)
        self.box = self.home / "snap"
        self.had.clear()
        r = self.run_photos("cloud", "setup", self.box, "--json")
        self.assertFalse(json.loads(r.stdout)["record"], r.stdout)
        self.assertEqual(json.loads(self.run_photos("cloud", "status", "--json").stdout)["error"]["kind"], "state")

    def only_there(self):
        """All of A is only in the cloud"""
        self.a_day_on()
        self.room(1)
        self.photos("free", changes=True)
        self.room(10**9)
        self.ask("sync")

    def test_one_sent_since_is_missing_by_set_up_too(self):
        self.snapshot()
        self.shot(9)
        self.photos("upload")
        self.only_there()
        self.back()
        self.run_photos("cloud", "setup", self.box, "--json")
        for _ in range(2):
            self.assertEqual([f["file"] for f in self.photos("rebuild")["failed"]], ["A/9.jpg"])
        self.assertEqual(self.photos("status")["wrong"], ["A/9.jpg"])

    def test_another_photo_has_its_place_there(self):
        """The one that is there is whole and the only copy: it isn't taken for the missing one, damaged"""
        kept = self.mine["A/0.jpg"]
        self.snapshot()
        self.move("A/0.jpg")
        self.upload(moved=1)
        self.shot(8)
        (self.top / "A/8.jpg").rename(self.top / "A/0.jpg")
        other = (self.top / "A/0.jpg").read_bytes()
        self.photos("upload")
        self.only_there()
        self.back()
        failed = self.photos("rebuild")["failed"]
        self.assertEqual([(f["file"], "missing" in f["why"]) for f in failed], [("A/0.jpg", True)])
        self.assertIn("B/0.jpg", self.timeline())
        self.assertEqual(self.photos("status")["wrong"], ["A/0.jpg"])
        self.add("A/0.jpg", other)              # from a backup of the user's own
        self.run_photos("cloud", "upload", "--json")
        self.run_photos("cloud", "upload", "--json")
        self.assertIn(kept, self.cloud().values())
        self.assertNotIn(kept, [b for _, b in self.trashed()])
        self.assertEqual(self.photos("fetch", self.top / "B/0.jpg", changes=True)["failed"], [])
        self.assertEqual((self.top / "B/0.jpg").read_bytes(), kept)

    def test_a_place_that_can_not_be_read(self):
        kept = self.mine["A/0.jpg"]
        self.snapshot()
        self.move("A/0.jpg")
        self.upload(moved=1)
        other = b"of another size" + self.shot(8).read_bytes()
        (self.top / "A/8.jpg").unlink()
        self.add("A/0.jpg", other)
        self.photos("upload")
        self.only_there()
        self.back()
        os.chmod(self.box / "A/0.jpg", 0)
        self.run_photos("cloud", "rebuild", "--json")
        os.chmod(self.box / "A/0.jpg", 0o644)
        self.add("A/0.jpg", other)
        for _ in range(2):
            self.run_photos("cloud", "upload", "--json")
        self.assertIn(kept, self.cloud().values())
        self.run_photos("cloud", "rebuild", "--json")
        self.assertEqual(self.places().get("B/0.jpg"), "A/0.jpg")

    def test_a_place_that_can_not_be_read_with_one_of_its_size(self):
        """As raw files are: it isn't taken for the one that the record had there"""
        kept = self.mine["A/0.jpg"]
        self.snapshot()
        self.move("A/0.jpg")
        self.upload(moved=1)
        other = self.shot(8).read_bytes()
        (self.top / "A/8.jpg").rename(self.top / "A/0.jpg")
        self.photos("upload")
        self.only_there()
        self.back()
        os.chmod(self.box / "A/0.jpg", 0)
        failed = json.loads(self.run_photos("cloud", "rebuild", "--json").stdout)["failed"]
        os.chmod(self.box / "A/0.jpg", 0o644)
        self.assertFalse([f for f in failed if "missing" in f["why"]], failed)
        self.run_photos("cloud", "verify", "--json")
        self.add("A/0.jpg", other)
        for _ in range(2):
            self.run_photos("cloud", "upload", "--json")
        self.assertIn(kept, self.cloud().values())

    def test_an_older_version_that_no_list_has(self):
        kept = self.mine["A/0.jpg"]
        for p in self.box.glob(".nightdrive-cloud/catalog-*"):
            p.unlink()
        self.snapshot()
        self.photos("fetch", self.top / "A/0.jpg", changes=True)
        self.shot(0, more=b"edited")
        self.photos("upload")
        self.only_there()
        self.back()
        self.assertEqual([f["file"] for f in self.photos("rebuild")["failed"]], ["A/0.jpg"])
        self.photos("fetch", self.top / "A/0.jpg", changes=True)
        self.assertEqual((self.top / "A/0.jpg").read_bytes(), kept)

    def test_two_of_the_same_bytes(self):
        self.snapshot()
        self.add("C/same.jpg", self.mine["A/0.jpg"])
        self.photos("upload")
        self.only_there()
        (self.top / "C/same.jpg").unlink(missing_ok=True)
        self.back()
        self.assertEqual(["same photo as A/0.jpg" in f["why"] for f in self.photos("rebuild")["failed"]], [True])
        self.assertEqual(self.photos("status")["wrong"], [])
        self.assertEqual(self.photos("verify")["failed"], [])

    def test_an_older_version_is_all_there_is(self):
        kept = self.mine["A/0.jpg"]
        self.snapshot()
        self.photos("fetch", self.top / "A/0.jpg", changes=True)
        self.shot(0, more=b"edited")
        self.photos("upload")
        self.only_there()
        self.back()
        failed = self.photos("rebuild")["failed"]
        self.assertEqual([(f["file"], "older version" in f["why"]) for f in failed], [("A/0.jpg", True)])
        self.assertEqual(self.photos("status")["wrong"], ["A/0 missing.jpg"])
        self.photos("fetch", self.top / "A/0.jpg", changes=True)
        self.assertEqual((self.top / "A/0.jpg").read_bytes(), kept)

    def test_gone_from_here_as_well(self):
        self.snapshot()
        self.shot(9)
        self.photos("upload")
        self.back()
        for n in (2, 9):
            (self.top / f"A/{n}.jpg").unlink()
        bad = self.box / "A/2.jpg"
        bad.write_bytes(bad.read_bytes()[:-1] + b"!")
        self.assertEqual([f["file"] for f in self.photos("rebuild")["failed"]], ["A/2.jpg", "A/9.jpg"])
        self.assertEqual(sorted(self.photos("status")["wrong"]), ["A/2 missing.jpg", "A/9.jpg"])
        del self.mine["A/2.jpg"]
        # One found elsewhere, and put in another folder, is whole there; one that isn't can be given up on
        self.add("Found/9.jpg", data(9))
        self.photos("upload")
        self.photos("upload")
        self.assertEqual(self.photos("status")["wrong"], ["A/2 missing.jpg"])
        self.photos("forget", self.top / "A/2 missing.jpg")
        self.assertEqual(self.photos("forget", self.top / "A/3.jpg")["done"], [])
        self.upload()
        self.assertEqual(self.photos("status")["wrong"], [])
        self.assertNotIn("A/2 missing.jpg", self.rows())

    def test_a_mark_that_never_came_is_no_older_cloud(self):
        self.shot(9)
        self.broken("rcat down")
        self.shot(8)
        self.assertEqual(self.photos("upload")["uploaded"], 2)


class Rebuilt(Away):
    def failed(self):
        return {f["file"]: f["why"] for f in self.photos("rebuild")["failed"]}

    def test_missing_and_damaged_ones_are_told_of(self):
        self.move("A/0.jpg")
        good = (self.box / "A/1.jpg").read_bytes()
        (self.box / "A/0.jpg").unlink()
        (self.box / "A/1.jpg").write_bytes(good[:-1] + b"!")
        self.had.clear()
        sha = self.rows()["A/1.jpg"][2]
        for _ in range(2):          # the next one knows it by the first
            failed = self.failed()
            self.assertEqual(sorted(failed), ["A/1.jpg", "B/0.jpg"])
            self.assertIn("missing", failed["B/0.jpg"])
            self.assertEqual(self.rows()["A/1.jpg"], ("wrong", 0, sha))
        self.assertEqual(sorted(self.photos("status")["wrong"]), ["A/1.jpg", "B/0.jpg"])
        self.assertIn("B/0.jpg", self.timeline())
        # Put back by hand, it is what it was
        (self.box / "A/1.jpg").write_bytes(good)
        self.assertEqual(sorted(self.failed()), ["B/0.jpg"])
        self.assertEqual(self.rows()["A/1.jpg"][0], "verified")

    def test_a_second_copy_that_goes_takes_nothing_along(self):
        self.add("C/same.jpg", self.mine["A/0.jpg"])
        self.photos("upload")
        self.a_day_on()
        (self.box / "A/0.jpg").unlink()
        self.had.clear()
        self.run_photos("cloud", "verify", "--json")
        self.photos("upload")
        self.assertEqual(self.photos("status")["wrong"], ["A/0.jpg"])
        (self.top / "C/same.jpg").unlink()
        self.assertEqual(self.photos("upload")["trashed"], 1)
        self.assertEqual(self.photos("status")["wrong"], ["A/0.jpg"])
        self.assertIn("A/0.jpg", self.timeline())

    def test_missing_with_the_record_lost_too(self):
        """The list in the cloud has it"""
        (self.box / "A/0.jpg").unlink()
        self.had.clear()
        self.record().unlink()
        for _ in range(2):
            self.assertEqual(sorted(self.failed()), ["A/0.jpg"])
        self.assertEqual(self.photos("status")["wrong"], ["A/0.jpg"])

    def test_moved_in_the_cloud_after_its_list(self):
        self.move("A/0.jpg")
        lists = {p: p.read_bytes() for p in self.box.glob(".nightdrive-cloud/catalog-*")}
        self.upload(moved=1)
        for p in self.box.glob(".nightdrive-cloud/catalog-*"):
            p.unlink()
        for p, raw in lists.items():
            p.write_bytes(raw)
        self.record().unlink()
        self.assertEqual(self.failed(), {})
        self.assertEqual(self.places(), {})
        self.assertIn("B/0.jpg", self.timeline())

    def test_its_picture_when_another_has_the_place(self):
        """One of the same size, which the user has renamed here since: neither gets the other's"""
        self.shot(0, "S", b"another")
        self.photos("upload")
        self.ask("sync")
        first, other = self.key("A/0.jpg"), self.key("S/0.jpg")
        (self.top / "S/0.jpg").rename(self.top / "S/renamed.jpg")
        self.ask("move", "--to", self.top / "S", self.top / "A/0.jpg")
        self.photos("rebuild")
        self.assertEqual((self.key("A/0.jpg"), self.key("S/0.jpg")), (first, other))

    def test_missing_there_and_moved_here(self):
        (self.box / "A/3.jpg").unlink()
        self.had.clear()
        self.record().unlink()
        (self.top / "C").mkdir()
        (self.top / "A/3.jpg").rename(self.top / "C/3.jpg")
        self.assertEqual(self.failed(), {})

    def test_a_server_that_counts_other_checksums_now(self):
        self.move("A/0.jpg")
        source = library.DiskSource(self.top)
        with mock.patch.object(remote.Remote, "kinds", lambda _: ["sha1", "md5"]):
            self.assertEqual(rebuild.rebuild(source)["failed"], [])
        self.assertEqual(rebuild.rebuild(source)["failed"], [])
        self.assertIn("B/0.jpg", self.timeline())
        self.assertEqual(self.places(), {"B/0.jpg": "A/0.jpg"})
        self.upload(moved=1)
        with mock.patch.object(remote.Remote, "kinds", lambda _: ["md5"]):
            self.assertEqual(rebuild.rebuild(source)["failed"], [])
            self.record().unlink()
            self.assertEqual(rebuild.rebuild(source)["failed"], [])

    def test_deleted_ones_are_not_missing(self):
        self.ask("trash", self.top / "A/0.jpg")
        self.ask("delete", "0.jpg")
        del self.mine["A/0.jpg"]
        self.upload(trashed=1)
        self.assertEqual(self.failed(), {})
        (self.top / "A/2.jpg").unlink()
        del self.mine["A/2.jpg"]
        self.upload(trashed=1)
        self.record().unlink()
        self.assertEqual(self.failed(), {})

    def test_what_could_not_be_read_is_as_it_was(self):
        self.move("A/0.jpg")
        before = self.rows()
        self.fault.write_text("hashsum down always\n")
        r = self.run_photos("cloud", "rebuild", "--json")
        self.fault.unlink()
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual((self.rows(), self.places()), (before, {"B/0.jpg": "A/0.jpg"}))
        # Some of them
        os.chmod(self.box / "A/0.jpg", 0)
        got = json.loads(self.run_photos("cloud", "rebuild", "--json").stdout)
        os.chmod(self.box / "A/0.jpg", 0o644)
        self.assertEqual(got["unread"], 1)
        self.assertEqual((self.rows(), self.places()), (before, {"B/0.jpg": "A/0.jpg"}))
        self.assertIn("B/0.jpg", self.timeline())
        self.upload(moved=1)
        self.assertFollowed()

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_one_that_can_not_be_read_here(self):
        os.chmod(self.top / "A/2.jpg", 0)
        self.record().unlink()
        r = json.loads(self.run_photos("cloud", "rebuild", "--json").stdout)
        self.assertEqual([f["file"] for f in r["failed"]], ["A/2.jpg"])
        self.assertIn("A/2.jpg", self.rows())
        os.chmod(self.top / "A/2.jpg", 0o644)
        self.upload()
        self.assertEqual(self.rows()["A/2.jpg"][1], 1)

    def key(self, file):
        """Which thumbnail the timeline has for a photo"""
        return next(p["key"] for m in self.ask("timeline")["months"] for p in m["photos"] if p["file"] == file)

    def another(self):
        """Another photo of the same size, for a while at the place of A/0 and seen there"""
        p = self.top / "A/0.jpg"
        p.write_bytes(data(7))
        os.utime(p, (1_600_000_000,) * 2)
        self.ask("sync")
        return p

    def test_its_picture_is_not_that_of_another_here(self):
        key = self.key("A/0.jpg")
        p = self.another()
        self.assertNotEqual(self.key("A/0.jpg"), key)
        self.record().unlink()
        self.photos("rebuild")
        p.unlink()
        self.ask("sync")
        self.assertEqual(self.key("A/0.jpg"), key)

    def test_nor_once_it_is_fetched(self):
        key = self.key("A/0.jpg")
        self.another().unlink()
        self.photos("fetch", self.top / "A/0.jpg", changes=True)
        self.ask("sync")
        self.assertEqual(self.key("A/0.jpg"), key)


class InStep(Away):
    def test_a_sync_client_between_the_two(self):
        """Its folder has come here: what is removed here would go from there too"""
        shutil.copytree(self.box / ".nightdrive-cloud", self.top / ".nightdrive-cloud")
        self.room(SIZE)
        self.a_day_on()
        for command in (("upload",), ("free",), ("setup", self.box)):
            r = self.run_photos("cloud", *command, "--json")
            self.assertIn("another program", json.loads(r.stdout)["error"]["text"], command)
        self.assertEqual(self.here(), [2, 3])


if __name__ == "__main__":
    unittest.main()
