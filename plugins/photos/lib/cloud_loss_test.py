"""What the review of the whole of Photos Cloud for lost photos found (#5863), each as it was found: photos held that went all the
same, a cloud that is an older copy, a rebuild that said nothing of what is missing, many photos spoiled at once, and a sync client
between the library and the cloud"""
import json
import os
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud_case import Case  # noqa: E402
from cloud_moved_case import Away  # noqa: E402
from cloud_room_case import SIZE, data  # noqa: E402


class Held(Case):
    def begin(self, n):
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
        self.assertEqual((len(self.photos("upload")["failed"]), self.cloud()), (10, before))
        got = self.photos("upload", "--changed")
        self.assertEqual((got["failed"], got["uploaded"], got["trashed"]), ([], 10, 10))
        self.assertMirrored()

    def test_renumbered(self):
        """Many places with other bytes, but every photo is here"""
        self.begin(100)
        for i in reversed(range(100)):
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

    def test_it_is_told_apart_from_the_one_written_last(self):
        self.snapshot()
        self.mine["A/9.jpg"] = data(9)
        self.shot(9)
        self.upload(uploaded=1)
        self.back()
        self.shot(8)
        for command in ("upload", "verify", "upload"):
            r = self.run_photos("cloud", command, "--json")
            self.assertIn("older copy", json.loads(r.stdout)["error"]["text"], command)
        self.photos("rebuild")
        self.mine["A/8.jpg"] = data(8)
        self.upload(uploaded=2)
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

    def test_missing_with_the_record_lost_too(self):
        """The list in the cloud has it"""
        (self.box / "A/0.jpg").unlink()
        self.had.clear()
        self.record().unlink()
        self.assertEqual(sorted(self.failed()), ["A/0.jpg"])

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
