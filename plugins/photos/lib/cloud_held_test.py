"""What the review of the whole of Photos Cloud for lost photos found (#5863): photos held that went all the same, and many
spoiled at once"""
import contextlib
import json
import os
import shutil
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud import plan  # noqa: E402
from cloud_case import Case  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
