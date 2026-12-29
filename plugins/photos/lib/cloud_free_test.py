"""Originals removed from this computer (cloud/free.py): which go, and that none is lost whatever breaks on the way"""
import contextlib
import json
import mmap
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud import Stop, aside, conf, free, remote, state  # noqa: E402
from cloud_case import LIB  # noqa: E402
from cloud_room_case import DAY, SIZE, Room, data  # noqa: E402


class Which(Room):
    def test_off_until_it_is_turned_on(self):
        self.shot(0)
        self.set_up()
        self.photos("free", "on", ok=False)             # nothing is there yet
        self.photos("upload")
        self.photos("free", "on", ok=False)             # and nobody has read it back
        self.photos("free", "--limit", "0.004mb")
        self.shot(1)
        self.assertIsNone(self.photos("upload")["freed"])
        self.assertEqual(self.photos("free", ok=False)["error"]["kind"], "setup")
        self.photos("verify")
        self.assertEqual(self.photos("free", "on"), {"free": True, "limit": SIZE})
        self.shot(2)
        self.assertEqual(self.photos("upload")["freed"]["removed"], 0)          # all were sent just now
        self.assertEqual(self.photos("free")["over"], 2 * SIZE)
        self.a_day_on()
        self.assertEqual(self.photos("upload", changes=True)["freed"]["removed"], 2)
        self.assertEqual(self.here(), [2])
        self.photos("free", "off")
        self.shot(3)
        self.photos("upload")
        self.assertEqual(self.here(), [2, 3])

    def test_the_default_limit(self):
        self.begin()
        got = json.loads(conf.file().read_text())
        got[str(self.top)].pop("limit")
        for raw, on in ((True, True), ("no", False), (1, False)):
            got[str(self.top)]["free"] = raw
            conf.file().write_text(json.dumps(got))
            self.assertEqual(conf.room(str(self.top)), (on, 100 * 10**9))
        self.room("all")
        self.assertEqual(self.photos("free", ok=False)["error"]["kind"], "setup")

    def test_the_oldest_go_until_it_fits(self):
        self.begin()
        got = self.free()
        self.assertEqual((got["removed"], got["bytes"], got["over"], got["failed"]), (3, 3 * SIZE, 0, []))
        self.assertEqual(self.here(), [3, 4, 5])
        self.assertEqual({p: r[1] for p, r in self.rows().items()}, {f"A/{n}.jpg": int(n > 2) for n in range(6)})
        s = self.photos("status")
        self.assertEqual((s["only_cloud"], s["gone"], s["waiting"]["count"], s["here"]["bytes"]), (3, 0, 0, 3 * SIZE))
        self.assertEqual((s["only_cloud_bytes"], s["cloud_not_photos"]["count"]), (3 * SIZE, 0))
        self.assertEqual(self.free()["removed"], 0)
        self.assertEqual(self.photos("verify")["checked"], 6)
        self.assertSettled(3, 4, 5)

    def test_all_gone_is_not_all_deleted(self):
        self.begin(keep=1)
        self.shot(6)
        self.room(1)
        self.photos("upload", changes=True)
        self.free()
        self.assertEqual(self.here(), [])
        self.assertSettled()

    def test_kept_ones_stay(self):
        self.begin()
        self.photos("keep", self.top / "A/0.jpg", self.top / "A/1.jpg", self.top / "A/2.jpg")
        (self.top / "A/1.jpg").rename(self.top / "A/7.jpg")     # known by its bytes
        self.photos("upload", changes=True)
        self.mine = self.tree(self.top)
        self.free()                                              # which removes others in its place
        self.assertEqual(self.here(), [0, 2, 7])
        self.shot(2, more=b"edited")                             # and by its path
        self.photos("upload", changes=True)
        (self.top / "A/2.jpg").rename(self.top / "A/8.jpg")
        self.shot(9)
        self.photos("upload", changes=True)
        self.mine = self.tree(self.top)
        self.assertEqual(self.free()["over"], 0)
        self.assertEqual(self.here(), [0, 7, 8])
        self.assertEqual(self.photos("status")["kept"], 3)
        self.photos("unkeep", self.top / "A/7.jpg")
        self.shot(9, "B")
        self.photos("upload", changes=True)
        self.free()
        self.assertEqual(self.here(), [0, 8])

    def test_kept_before_it_is_sent_and_then_moved(self):
        self.begin()
        self.shot(0, "N", b"new")
        self.photos("keep", self.top / "N/0.jpg")
        (self.top / "N/0.jpg").rename(self.top / "A/7.jpg")
        os.utime(self.top / "A/7.jpg", (1, 1))
        self.photos("upload", changes=True)
        self.free()
        self.assertEqual(self.here(), [4, 5, 7])

    def test_moved_in_the_cloud_just_now(self):
        self.begin()
        self.a_day_on()
        (self.top / "A").rename(self.top / "B")
        self.mine = self.tree(self.top)
        got = self.photos("upload", changes=True)
        self.assertEqual((got["moved"], got["freed"]["removed"]), (6, 0))
        self.assertEqual(self.free()["removed"], 3)

    def test_a_kept_list_that_cannot_be_read(self):
        self.begin()
        self.photos("keep", self.top / "A/0.jpg")
        next(conf.states().glob("keep-*")).write_text("{")
        self.assertEqual(self.free(ok=False)["error"]["kind"], "state")
        self.assertEqual(len(self.here()), 6)

    def test_what_is_never_removed(self):
        self.shot(0, "Wallpapers")
        self.add("t.jpg", b"x" * SIZE)
        self.run_photos("trash", self.top / "t.jpg")
        out = Path(tempfile.mkdtemp(dir="/dev/shm" if os.path.isdir("/dev/shm") else None))
        self.addCleanup(shutil.rmtree, out)
        other = os.stat(out).st_dev != os.stat(self.top).st_dev
        (out / "far.jpg").write_bytes(b"far" * SIZE)
        (self.top / "Disk").symlink_to(out)
        (self.home / "real.jpg").write_bytes(b"linked" * SIZE)
        (self.top / "link.jpg").symlink_to(self.home / "real.jpg")
        self.begin(2, keep=0)
        self.room(1)
        self.free()
        self.assertEqual(self.here(), [])
        self.assertTrue((self.top / "Wallpapers/0.jpg").exists() and (self.top / "link.jpg").is_symlink())
        self.assertTrue((self.top / ".photos-trash/files/t.jpg").exists())
        self.assertEqual((out / "far.jpg").exists(), other)

    def test_what_the_timeline_has_nothing_of(self):
        """A picture that can't be drawn, a video, a raw file, another program's own"""
        for name in ("no-picture.jpg", "clip.mov", "raw.nef", "digikam4.db"):
            self.add(f"B/{name}", name.encode() * 10)
        self.begin(2, keep=0)
        self.room(1)
        self.assertGreater(self.free()["over"], 0)
        self.assertEqual((self.here(), len(list((self.top / "B").iterdir()))), ([], 4))

    def test_turned_off_while_it_runs(self):
        self.begin()
        off = lambda: subprocess.run([str(LIB.parent / "bin/photos"), "cloud", "free", "off"], check=True, capture_output=True)      # noqa: E731
        with mock.patch.object(free, "BATCH", 1):
            for act, n in ((lambda _: off(), 0), (lambda _: self.keep(1, 2), 4)):
                self.room(10**9)
                self.photos("upload", changes=True)     # which reads those that were put back
                self.room(SIZE)
                with self.meanwhile(act):
                    self.assertEqual(self.freed()[0]["removed"], n)
        self.assertEqual(self.here(), [1, 2])               # which take the room there is

    def keep(self, *shots):
        subprocess.run([str(LIB.parent / "bin/photos"), "cloud", "keep", *(str(self.top / f"A/{n}.jpg") for n in shots)], check=True,
                       capture_output=True)


class Safe(Room):
    def test_one_that_is_not_as_it_was_sent(self):
        self.begin()
        p = self.top / "A/0.jpg"
        was = os.stat(p)
        p.write_bytes(data(0, b"edited"))
        os.utime(p, ns=(was.st_atime_ns, was.st_mtime_ns))      # only the ctime tells
        self.shot(9)                                            # and one that hasn't been sent
        self.mine = self.tree(self.top)
        self.free()
        self.assertEqual(self.here(), [0, 5, 9])
        self.assertEqual(p.read_bytes(), data(0, b"edited"))

    def test_one_the_cloud_has_not(self):
        """On record as verified, and since then gone from there or rotten"""
        self.begin()
        self.had.clear()
        self.a_day_on()
        (self.box / "A/0.jpg").write_bytes(b"A" * 10)
        (self.box / "A/1.jpg").unlink()
        r = self.run_photos("cloud", "free", "--json")
        self.assertEqual([f["file"] for f in json.loads(r.stdout)["failed"]], ["A/0.jpg", "A/1.jpg"])
        self.assertWhole()
        self.assertEqual(self.here(), [0, 1, 5])
        self.assertEqual(self.photos("upload", changes=True)["uploaded"], 2)

    def test_open_in_a_program(self):
        self.begin()
        with open(self.top / "A/0.jpg", "r+b") as f, open(self.top / "A/1.jpg", "r+b") as g, open(self.top / "A/2.jpg", "rb"):
            m = mmap.mmap(g.fileno(), 0)
            g.close()
            got = self.free()
            self.assertEqual([x["file"] for x in got["failed"]], ["A/0.jpg", "A/1.jpg"])
            self.assertEqual(self.here(), [0, 1, 5])            # one that only reads it isn't in the way
            f.write(b"new")
            m[:3] = b"new"
            m.close()
        for n in (0, 1):
            self.assertEqual((self.top / f"A/{n}.jpg").read_bytes()[:3], b"new")
            self.mine[f"A/{n}.jpg"] = (self.top / f"A/{n}.jpg").read_bytes()
        self.room(10**9)
        self.assertEqual(self.photos("upload")["uploaded"], 2)
        self.assertWhole()

    def test_the_cloud_gone_at_the_last_moment(self):
        self.begin()

        def away(_):
            self.box.rename(self.home / "away")
        with self.meanwhile(away), mock.patch.object(self, "assertSafe"), mock.patch.object(self, "cloud", dict):
            got, stop = self.freed()
        (self.home / "away").rename(self.box)
        self.assertEqual((got["removed"], stop.kind), (0, "elsewhere"))
        self.assertSettled(*range(6))

    def test_the_cloud_is_the_library(self):
        """By a way that the setup can't see: what has left its place here has left the cloud too"""
        self.begin()
        shutil.rmtree(self.box / "A")
        (self.box / "A").symlink_to(self.top / "A")
        with mock.patch.object(self, "cloud", dict), mock.patch.object(self, "assertSafe"):
            got, _ = self.freed()
        self.assertEqual((got["removed"], len(got["failed"])), (0, 6))
        self.assertEqual(self.here(), list(range(6)))

    def test_changed_at_the_last_moment(self):
        self.begin()

        def write(_):
            (self.top / ".photos-cloud/away/A/0.jpg").write_bytes(b"edited")    # as one that had it open could
            self.shot(1).write_bytes(b"another in its place")
        with self.meanwhile(write):
            self.mine.pop("A/0.jpg")
            self.freed()
        self.assertEqual((self.top / "A/0.jpg").read_bytes(), b"edited")
        self.assertEqual((self.top / "A/1.jpg").read_bytes(), b"another in its place")

    def test_killed_anywhere(self):
        self.begin()
        second = ("def second(real, seen=[]):\n def act(*a):\n  seen.append(a)\n  return die() if len(seen) == 2 else real(*a)\n"
                  " return act\n")
        for at, how in (("out", f"{second}aside.out = second(aside.out)"), ("record", "state.State.away = die"),
                        ("mark", "remote.Remote.mark = die"), ("drop", f"{second}aside.drop = second(aside.drop)")):
            with self.subTest(at):
                self.a_day_on()
                self.dying(how, "free")
                self.assertTrue([p for p in self.tree(self.top) if p.startswith(".photos-cloud/away")])
                self.room(10**9)
                self.photos("upload", changes=True)
                self.assertSettled(*range(at == "drop", 6))
                self.room(3 * SIZE)
        self.free()
        self.assertSettled(3, 4, 5)

    def test_an_old_record_brought_back(self):
        """It says that the photos are here: they aren't, and that isn't the user's doing"""
        self.begin()
        p = self.record()
        shutil.copy(p, self.home / "old.db")
        self.free()
        for end in ("-wal", "-shm"):
            Path(f"{p}{end}").unlink(missing_ok=True)
        shutil.copy(self.home / "old.db", p)
        r = json.loads(self.run_photos("cloud", "upload", "--deleted", "--json").stdout)
        self.assertEqual((r["error"]["kind"], r["trashed"]), ("state", 0))
        self.assertEqual(len(self.cloud()), 6)
        self.photos("rebuild")
        self.assertSettled(3, 4, 5)

    def test_a_record_copied_in_the_middle(self):
        """By a backup, while photos were being removed"""
        self.begin()
        copy = self.home / "copy.db"

        def back_up(paths):
            if "A/2.jpg" in paths:
                with contextlib.closing(self.reading()) as db, contextlib.closing(sqlite3.connect(copy)) as to:
                    db.backup(to)
        real = remote.Remote.look

        def look(there, wanted, download=False):
            back_up(wanted)
            return real(there, wanted, download)
        with mock.patch.object(free, "BATCH", 1), mock.patch.object(remote.Remote, "look", look):
            self.freed()
        p = self.record()
        for end in ("-wal", "-shm"):
            Path(f"{p}{end}").unlink(missing_ok=True)
        shutil.copy(copy, p)
        self.assertEqual(self.rows()["A/2.jpg"][1], 1)
        self.assertEqual(json.loads(self.run_photos("cloud", "upload", "--deleted", "--json").stdout)["error"]["kind"], "state")

    def test_an_answer_that_never_comes(self):
        self.begin()
        for fault in ("hashsum down always", "lsjson down", "lsjson down 1", "lsjson down 2", "cat down", "rcat down"):
            with self.subTest(fault):
                self.a_day_on()
                self.broken(fault, "free")
                self.assertWhole()
                self.room(10**9)
                self.photos("upload", changes=True)
                self.assertSettled(*range(6))
                self.room(3 * SIZE)
        self.free()
        self.assertSettled(3, 4, 5)

    def test_a_link_in_the_place_of_its_own_folder(self):
        self.begin()
        (self.home / "else").mkdir()
        (self.top / ".photos-cloud").symlink_to(self.home / "else")
        self.run_photos("cloud", "free")
        self.assertEqual((len(self.here()), list((self.home / "else").iterdir())), (6, []))

    def test_moves_not_settled_yet(self):
        self.begin()
        with state.using(self.record().stem.removeprefix("cloud-")) as st:
            st.begin([("A/0.jpg", "A/x.jpg")], False)
        got, stop = self.freed()
        self.assertEqual((got["removed"], got["over"], stop), (0, 3 * SIZE, None))

    def test_fetched_ones_go_first(self):
        self.begin()
        self.free()
        self.photos("fetch", self.top / "A/2.jpg", changes=True)
        self.assertEqual(self.freed()[0]["removed"], 0)         # just looked at: it stays, and the others too
        self.assertEqual(self.here(), [2, 3, 4, 5])
        self.assertEqual(self.freed(free.now() + 2 * DAY)[0]["removed"], 1)
        self.assertEqual(self.here(), [3, 4, 5])
        self.assertSettled(3, 4, 5)

    def test_a_server_that_counts_nothing(self):
        """An encrypted remote: the bytes themselves are read back"""
        from cloud_case import Bucket
        Bucket(self)
        for i in range(3):
            self.shot(i)
        self.photos("setup", "secret:")
        with mock.patch.object(self, "assertSafe"):             # it can't look into it
            self.photos("upload")
            self.room(SIZE)
            self.a_day_on()
            self.assertEqual(self.photos("free", changes=True)["removed"], 2)
            self.photos("fetch", self.top / "A/0.jpg", changes=True)
            self.assertEqual((self.top / "A/0.jpg").read_bytes(), data(0))


class Stops(Room):
    def test_a_photo_nobody_can_tell_of(self):
        """A file system without leases can't tell whether a program is writing: nothing is removed there"""
        self.begin()

        def none(*_):
            raise OSError(22, "Invalid argument")
        with mock.patch.object(aside.fcntl, "fcntl", none):
            got, _ = self.freed()
        self.assertEqual(got["removed"], 0)
        self.assertSettled(*range(6))

    def test_another_computer_writes(self):
        self.begin()
        with mock.patch.object(conf, "machine", lambda: "0" * 32):
            _, stop = self.freed()
        self.assertEqual(stop.kind, "writer")
        self.assertIsInstance(stop, Stop)
        self.assertEqual(len(self.here()), 6)


if __name__ == "__main__":
    unittest.main()
