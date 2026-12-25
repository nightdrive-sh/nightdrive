"""What the review of the whole of Photos Cloud for lost photos found (#5863): a cloud that is an older copy
(more of it: cloud_held_test.py, cloud_rebuilt_test.py)"""
import json
import os
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud_moved_case import Away  # noqa: E402
from cloud_room_case import data  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
