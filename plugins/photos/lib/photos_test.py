"""The `photos` command on a made-up library: what is on the timeline, folders, one photo, a file added, the watch"""
import json
import os
import resource
import select
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case import LIB, Case
import index
import library
import sample


class Command(Case):
    def test_the_timeline(self):
        self.add("b.jpg", taken="2024:06:15 12:00:00"), self.add("Norway/a.jpg", taken="2024:06:20 12:00:00")
        self.add("Norway/Lofoten/c.jpg", taken="2023:01:01 00:00:00")
        for f in ("Screenshots/s.jpg", "Screenshots/2024/t.jpg", "Wallpapers/w.jpg", "Shots/x.jpg", "Shots/In/y.jpg"):
            self.add(f)
        self.add("Shots%/z.jpg", taken="2022:01:01 00:00:00")       # beside a hidden folder, not in it
        self.hide("Shots")
        got = self.photos("timeline")
        self.assertEqual([(m["month"], m["count"]) for m in got["months"]],
                         [("2024-06", 2), ("2023-01", 1), ("2022-01", 1)])
        self.assertEqual(self.files(got), ["Norway/a.jpg", "b.jpg", "Norway/Lofoten/c.jpg", "Shots%/z.jpg"])
        self.assertEqual((got["count"], got["pending"]), (4, 0))
        self.assertEqual(self.files(self.photos("timeline", "--month", "2023-01")), ["Norway/Lofoten/c.jpg"])
        self.assertEqual(self.photos("timeline", "--counts")["months"][0], {"month": "2024-06", "count": 2})

    def test_folders(self):
        self.add("a.jpg"), self.add("Norway/a.jpg"), self.add("Norway/Lofoten/c.jpg"), self.add("Shots/x.jpg")
        (self.top / "Empty").mkdir()
        self.hide("Shots")
        self.assertEqual(self.photos("folders")["timeline"], self.photos("timeline")["count"])
        got = {f["folder"]: f for f in self.photos("folders")["folders"]}
        self.assertEqual(list(got), ["Empty", "Norway", "Norway/Lofoten", "Shots", "Screenshots", "Wallpapers"])
        self.assertEqual([f["count"] for f in got.values()], [0, 2, 1, 1, 0, 0])
        self.assertEqual([f for f in got if got[f]["hidden"]], ["Shots"])
        self.assertEqual(got["Screenshots"]["kind"], "screenshots")
        self.assertEqual(self.files(self.photos("folder", "Norway/Lofoten")), ["Norway/Lofoten/c.jpg"])
        self.assertEqual(self.photos("folder", "Norway")["count"], 2)
        self.assertEqual(self.photos("folder", self.top / "Shots")["count"], 1)      # by its path; hidden, but asked for
        self.assertEqual(self.photos("folder", "Screenshots")["count"], 0)
        for no in ("Nowhere", "/etc", "../..", "."):
            r = self.run_photos("folder", no)
            self.assertEqual((r.returncode, r.stdout), (1, ""), no)

    def test_one_photo(self):
        p = self.add("Norway/a.jpg", size=(90, 60), make="Apple", model="iPhone 15")
        self.photos("sync")
        got = self.photos("info", "Norway/a.jpg")
        self.assertEqual((got["path"], got["taken"], got["width"], got["height"], got["camera"], got["size"]),
                         (os.path.realpath(p), "2024-06-15T12:00:00", 90, 60, "Apple iPhone 15", p.stat().st_size))
        self.assertTrue(all(Path(t).is_file() for t in got["thumbs"].values()))
        self.assertEqual(json.loads(self.run_photos("info", "a.jpg", "--json", cwd=p.parent).stdout), got)
        self.assertIn("iPhone 15", self.run_photos("info", p).stdout)
        self.assertEqual(self.run_photos("info", "b.jpg").returncode, 1)

    def test_a_file_added_shows_up_and_its_thumbnail_after(self):
        self.assertEqual(self.photos("timeline")["count"], 0)
        os.environ["PHOTOS_BACKGROUND"] = "1"
        self.add("a.jpg")
        self.assertEqual(self.files(self.photos("timeline")), ["a.jpg"])
        end = time.monotonic() + 20
        while not self.photos("timeline", "--cached")["months"][0]["photos"][0]["thumb"]:
            self.assertLess(time.monotonic(), end, "no thumbnail from the background")
            time.sleep(0.1)
        os.environ["PHOTOS_BACKGROUND"] = "0"
        # The background's run has ended before the home goes
        self.photos("sync")

    def test_an_answer_while_another_reads_says_what_is_left(self):
        self.add("a.jpg"), self.add("b.jpg")
        with index.lock("scan"):
            got = self.photos("timeline")
        self.assertEqual((got["count"], got["pending"]), (0, 2))

    def test_the_first_commands_at_once(self):
        self.add("a.jpg")
        for _ in range(4):
            shutil.rmtree(self.home / ".cache", True)
            runs = [subprocess.Popen([LIB / "photos.py", c], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                    for c in ("timeline", "folders") * 3]
            self.assertEqual([r.communicate()[1] for r in runs], [b""] * 6)

    def test_an_index_damaged_further_in(self):
        for i in range(300):
            self.add(f"{i}.jpg", data=str(i).encode())
        self.photos("timeline")
        p = library.index_file(library.DiskSource().root)
        with open(p, "r+b") as f:
            f.seek(4096)
            f.write(b"\xa5" * (p.stat().st_size - 4096))
        self.assertEqual(self.photos("timeline")["count"], 300)

    def test_a_window_asks_for_what_it_shows(self):
        self.add("a.jpg", data=b"1"), self.add("b.jpg", data=b"2")
        self.photos("timeline")
        r = self.run_photos("thumbs", "b.jpg", "nothing.jpg")
        self.assertEqual([json.loads(line)["file"] for line in r.stdout.splitlines()], ["b.jpg"])
        self.assertEqual([p["thumb"] for p in self.photos("timeline")["months"][0]["photos"]], [True, False])

    def test_one_drawn_meanwhile_is_told_of(self):
        self.add("a.jpg")
        self.photos("sync")         # by another process, since the window read that it had none
        r = self.run_photos("thumbs", "a.jpg")
        self.assertEqual([json.loads(line)["file"] for line in r.stdout.splitlines()], ["a.jpg"])

    def test_an_answers_stamp(self):
        self.add("N/a.jpg")
        said = [self.run_photos(*a, "--json").stdout for a in (["timeline"], ["folder", "N"], ["folders"], ["trash"])]
        self.assertEqual(len({json.loads(s)["stamp"] for s in said}), 1)
        for s in said:
            self.assertTrue(s.startswith('{"stamp":"'), s[:40])     # Store.qml cuts it off the text
        self.assertEqual(self.run_photos("folders", "--json", "--cached").stdout, said[2])
        self.add("N/b.jpg", data=b"2")
        self.assertNotEqual(self.photos("folders")["stamp"], json.loads(said[2])["stamp"])

    def test_thousands_answer_fast(self):
        sample.library(self.top, 3000, size=(80, 60))
        self.photos("timeline")
        # The processor's time, not the clock's: a busy machine answers late whatever the code does
        cpu = lambda: sum(resource.getrusage(resource.RUSAGE_CHILDREN)[:2])     # noqa: E731
        start = cpu()
        got = self.photos("timeline")
        took = cpu() - start
        self.assertEqual(got["count"], 2750)
        self.assertLess(took, 1)        # 0.09 s on a laptop


class Watch(Case):
    def line(self, key):
        end = time.monotonic() + 20
        while time.monotonic() < end:
            if select.select([self.p.stdout], [], [], 0.2)[0]:
                got = json.loads(self.p.stdout.readline())
                if key in got:
                    return got[key]
        self.fail(f"the watch said nothing of {key}")

    def test_changes_are_told(self):
        self.add("a.jpg", data=b"1")
        # bufsize=0: a line left in Python's buffer is one select doesn't see
        self.p = subprocess.Popen([sys.executable, "-I", LIB / "photos.py", "watch"], stdout=subprocess.PIPE, bufsize=0)
        self.addCleanup(self.p.stdout.close)
        self.addCleanup(self.p.wait)
        self.addCleanup(self.p.kill)
        self.assertEqual(self.line("changed")["added"], 1)
        self.assertEqual(len(self.line("thumbs")), 1)
        self.add("New/b.jpg", data=b"2")
        self.assertEqual(self.line("changed")["added"], 1)
        self.assertEqual(len(self.line("thumbs")), 1)
        self.add("New/c.jpg", data=b"3")            # in a folder made while it watched
        self.assertEqual(self.line("changed")["added"], 1)
        (self.top / "a.jpg").unlink()
        got = self.line("changed")
        self.assertEqual((got["removed"], got["stamp"]), (1, self.photos("timeline", "--cached")["stamp"]))

        self.add("d.jpg", data=b"4")                # read in and drawn by a command first: told of all the same
        self.photos("sync")
        self.line("changed")
        self.assertEqual(len(self.line("thumbs")), 1)
        # A copy that goes on: told of while it does, not after it
        end, n = time.monotonic() + 8, 0
        while not select.select([self.p.stdout], [], [], 0)[0]:
            self.assertLess(time.monotonic(), end, "nothing said while photos kept coming")
            self.add(f"Copy/{n}.jpg", data=b"n%d" % n)
            n += 1
            time.sleep(0.1)

    def test_what_is_left_to_read_is_said_until_a_scan_tells(self):
        """The drawing ends a round while a large library is still being read (#6228)"""
        import follow
        db, teller, said = self.open(), follow.Teller(), []
        with mock.patch.object(follow, "say", said.append):
            left = {"added": 1, "changed": 0, "removed": 0, "folders": 0, "pending": 7}
            index.bump(db)
            teller.look(db, left)
            index.bump(db)
            teller.look(db)                             # the drawing's
            teller.look(db, {**left, "pending": 0})     # the last scan, which changed nothing more
            teller.look(db)
        self.assertEqual([d["changed"]["pending"] for d in said], [7, 7, 0])


if __name__ == "__main__":
    unittest.main()
