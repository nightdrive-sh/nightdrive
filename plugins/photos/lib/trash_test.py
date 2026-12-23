"""Photos' Trash (trash.py): what goes there, back, and for good after 30 days, with the clock where the test puts it"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case import Case
import acts
import index
import query
import thumbs
import trash

DAY = 86400
NOW = 1_800_000_000


class Trash(Case):
    def at(self, days):
        return mock.patch.object(trash.time, "time", return_value=NOW + days * DAY)

    def there(self):
        d = self.top / ".photos-trash/files"
        return sorted(os.listdir(d)) if d.is_dir() else []

    def infos(self):
        return sorted(os.listdir(self.top / ".photos-trash/info"))

    def library(self):
        return sorted(str(p.relative_to(self.top)) for p in self.top.rglob("*")
                      if p.is_file() and ".photos-trash" not in p.parts)

    def test_there_and_back(self):
        db = self.open()
        p = self.add("Norway/a.jpg", mtime=1_600_000_000)
        was, st = p.read_bytes(), p.stat()
        index.scan(db, self.source)
        with self.at(0):
            got = acts.put(db, self.source, ["Norway/a.jpg"])
            self.assertEqual(got, {"done": [["Norway/a.jpg", ".photos-trash/files/a.jpg"]], "failed": []})
            [one] = query.trashed(db, self.source)["photos"]
        self.assertEqual((one["file"], one["from"], one["left"], one["taken"]),
                         (".photos-trash/files/a.jpg", "Norway/a.jpg", 30, "2024-06-15T12:00:00"))
        self.assertEqual(self.library(), [])
        self.assertEqual(query.months(db, self.source)["count"], 0)
        self.assertEqual([f["folder"] for f in query.folders(db)], ["Norway", "Screenshots", "Wallpapers"])
        self.assertEqual(query.in_trash(db), 1)
        # The index had it right without reading anything: a scan finds nothing to do
        self.assertFalse(any(index.scan(db, self.source).values()))
        os.rmdir(self.top / "Norway")
        got = acts.restore(db, self.source, [one["file"]])
        self.assertEqual(got["done"], [[".photos-trash/files/a.jpg", "Norway/a.jpg"]])
        self.assertEqual((p.read_bytes(), p.stat().st_mtime_ns), (was, st.st_mtime_ns))
        self.assertEqual((self.there(), self.infos()), ([], []))
        self.assertEqual(query.months(db, self.source)["count"], 1)

    def test_thirty_days_from_the_deleting_not_the_photos_own_date(self):
        db = self.open()
        self.add("old.jpg", data=b"1", taken="1999:01:01 00:00:00", mtime=915_148_800)
        self.add("new.jpg", data=b"2")
        index.scan(db, self.source)
        thumbs.fill(db, self.source)
        with self.at(0):
            acts.put(db, self.source, ["old.jpg"])
            self.assertEqual(acts.purge(db, self.source)["done"], [])
        with self.at(1):
            acts.put(db, self.source, ["new.jpg"])
        with self.at(29.99):
            self.assertEqual(acts.purge(db, self.source)["done"], [])
            self.assertEqual([p["left"] for p in query.trashed(db, self.source)["photos"]], [2, 1])
        with self.at(30):       # exactly 30 days ago, or earlier
            self.assertEqual(acts.purge(db, self.source)["done"], [[".photos-trash/files/old.jpg", ""]])
        self.assertEqual((self.there(), self.infos()), (["new.jpg"], ["new.jpg.json"]))
        self.assertEqual(len(thumbs.made(self.source)), 1)      # its pictures in the cache went with it
        with self.at(300):
            self.assertEqual(len(acts.purge(db, self.source)["done"]), 1)
        self.assertEqual((self.there(), self.infos(), query.in_trash(db)), ([], [], 0))

    def test_the_command_the_timer_runs(self):
        self.add("a.jpg"), self.add("b.jpg", data=b"2"), self.add("stays.jpg", data=b"3")
        self.photos("trash", "a.jpg", "b.jpg")
        p = self.top / ".photos-trash/info/a.jpg.json"
        p.write_text(json.dumps({"from": "a.jpg", "deleted": "2020-01-01T00:00:00Z"}))
        r = self.run_photos("purge")
        self.assertEqual((r.returncode, r.stdout), (0, "1 photo deleted for good\n"))
        self.assertEqual((self.there(), self.library()), (["b.jpg"], ["stays.jpg"]))
        self.assertEqual(self.run_photos("purge").returncode, 0)

    def test_a_twin_keeps_its_thumbnail(self):
        db = self.open()
        self.add("a.jpg"), self.add("Copy/a.jpg")
        index.scan(db, self.source)
        thumbs.fill(db, self.source)
        acts.put(db, self.source, ["a.jpg"])
        acts.delete(db, self.source, ["a.jpg"])
        self.assertEqual(len(thumbs.made(self.source)), 1)

    def test_names_taken(self):
        db = self.open()
        a, b = self.add("A/x.jpg", data=b"1"), self.add("B/x.jpg", data=b"2")
        one, two = a.read_bytes(), b.read_bytes()
        got = acts.put(db, self.source, ["A/x.jpg", "B/x.jpg"])
        self.assertEqual(self.there(), ["x (2).jpg", "x.jpg"])
        self.add("A/x.jpg", data=b"3")                      # another came in its place meanwhile
        got = acts.restore(db, self.source, [now for _, now in got["done"]])
        self.assertEqual([now for _, now in got["done"]], ["A/x (2).jpg", "B/x.jpg"])
        self.assertEqual(((self.top / "A/x (2).jpg").read_bytes(), b.read_bytes()), (one, two))

    def test_a_name_as_long_as_can_be(self):
        db = self.open()
        name = "ä" * 125 + ".jpg"
        p = self.add(name)
        was = p.read_bytes()
        got = acts.put(db, self.source, [name])
        self.assertEqual(got["failed"], [])
        acts.restore(db, self.source, [got["done"][0][1]])
        self.assertEqual(p.read_bytes(), was)

    def test_an_info_that_lies(self):
        db = self.open()
        d = self.top / ".photos-trash"
        for i, origin in enumerate(("../../out.jpg", "/etc/out.jpg", ".hidden/x.jpg", "a//b.jpg", "", 5)):
            self.add(f"{i}.jpg", data=b"%d" % i)
            acts.put(db, self.source, [f"{i}.jpg"])
            (d / f"info/{i}.jpg.json").write_text(json.dumps({"from": origin, "deleted": "2026-12-01T00:00:00Z"}))
            acts.restore(db, self.source, [f".photos-trash/files/{i}.jpg"])
        self.assertIn("0.jpg", self.library())
        self.assertFalse((self.home / "out.jpg").exists())
        self.assertEqual(len(self.library()), 6)
        self.assertTrue(all("/" not in f for f in self.library()))

    def test_one_that_nothing_tells_of_starts_its_days(self):
        db = self.open()
        self.add("a.jpg"), self.add("b.jpg", data=b"2")
        acts.put(db, self.source, ["a.jpg", "b.jpg"])
        (self.top / ".photos-trash/info/a.jpg.json").unlink()
        (self.top / ".photos-trash/info/b.jpg.json").write_text("{")
        with self.at(0):
            self.assertEqual(acts.purge(db, self.source)["done"], [])
        with self.at(29):
            self.assertEqual(acts.purge(db, self.source)["done"], [])
        with self.at(31):
            self.assertEqual(len(acts.purge(db, self.source)["done"]), 2)

    def test_infos_of_nothing_go_later(self):
        db = self.open()
        self.add("a.jpg")
        acts.put(db, self.source, ["a.jpg"])
        (self.top / ".photos-trash/files/a.jpg").unlink()
        acts.purge(db, self.source)
        self.assertEqual(self.infos(), ["a.jpg.json"])          # its photo may be on its way
        os.utime(self.top / ".photos-trash/info/a.jpg.json", (1, 1))
        acts.purge(db, self.source)
        self.assertEqual(self.infos(), [])

    def test_what_isnt_a_photo_of_the_library_stays(self):
        db = self.open()
        (self.home / "out.jpg").write_bytes(b"x")
        (self.top / "notes.txt").write_text("x")
        (self.top / "Dir.jpg").mkdir()
        got = acts.put(db, self.source, ["../out.jpg", str(self.home / "out.jpg"), "notes.txt", "Dir.jpg", "gone.jpg", ""])
        self.assertEqual((got["done"], len(got["failed"])), ([], 6))
        self.assertEqual(got["failed"][4]["why"], "it isn't there any more")
        self.assertTrue((self.home / "out.jpg").exists())
        # and only what is in the Trash is deleted for good
        self.add("a.jpg")
        got = acts.delete(db, self.source, ["../../a.jpg", "a.jpg", ".photos-trash/files/../../a.jpg"])
        self.assertEqual((got["done"], self.library()), ([], ["a.jpg", "notes.txt"]))

    def test_a_folder_that_cant_be_written_keeps_its_photo(self):
        if os.geteuid() == 0:
            self.skipTest("root writes everywhere")
        db = self.open()
        self.add("Locked/a.jpg")
        os.chmod(self.top / "Locked", 0o500)
        self.addCleanup(os.chmod, self.top / "Locked", 0o700)
        got = acts.put(db, self.source, ["Locked/a.jpg"])
        self.assertEqual((len(got["failed"]), self.library(), self.infos()), (1, ["Locked/a.jpg"], []))

    def test_a_linked_photo(self):
        db = self.open()
        real = self.add("a.jpg").rename(self.home / "real.jpg")
        (self.top / "In").mkdir()
        os.symlink("../../real.jpg", self.top / "In/link.jpg")
        index.scan(db, self.source)
        [[_, now]] = acts.put(db, self.source, ["In/link.jpg"])["done"]
        self.assertTrue((self.top / now).is_file())             # leads where it did from there too
        acts.restore(db, self.source, [now])
        self.assertTrue((self.top / "In/link.jpg").is_file())
        acts.put(db, self.source, ["In/link.jpg"])
        acts.delete(db, self.source, ["link.jpg"])
        self.assertTrue(real.exists())


if __name__ == "__main__":
    unittest.main()
