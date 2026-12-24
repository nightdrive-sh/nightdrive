"""What an upload sends for computers without the originals: the list of the photos and their small pictures; and what the writing
computer itself has of them, once its cache or all it knew is lost (#5862)"""
import contextlib
import json
import shutil
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import index  # noqa: E402
import library  # noqa: E402
import thumbs  # noqa: E402
from cloud import Stop, catalog, conf, rebuild, remote, run, share  # noqa: E402
from cloud_case import Bucket, Server  # noqa: E402
from cloud_room_case import DAY, Room  # noqa: E402

GOOD = {"file": "A/ä.jpg", "size": 5, "mtime": 1, "key": "0" * 32, "taken": "2026-01-02T03:04:05", "dated": "exif", "width": 4, "height": 3,
        "turn": 1, "sha256": "a" * 64}


class Sharing(Room):
    def ours(self, what):
        return sorted(p.name for p in self.box.glob(f".nightdrive-cloud/{what}"))

    def listed(self):
        n = self.ours("catalog-*")[-1]
        return catalog.unpack((self.box / ".nightdrive-cloud" / n).read_bytes(), json.loads(conf.file().read_text())[str(self.top)]["id"])[1]

    def shared(self, **more):
        """In this process, for what is patched"""
        source = library.DiskSource(self.top)
        with contextlib.closing(index.connect(source)) as db:
            return share.share(source, db, **more)

    def hidden(self, file, *args):
        """photos cloud ARGS while a file of the cloud can't be read"""
        file.chmod(0)
        try:
            with mock.patch.object(self, "assertSafe"):         # which reads them all
                return self.photos(*args)
        finally:
            file.chmod(0o600)

    def keys(self, *files):
        with contextlib.closing(index.connect(library.DiskSource(self.top))) as db:
            return sorted(index.about(db, f)["key"] for f in files)

    def test_once_and_when_something_changes(self):
        self.begin(3)
        self.assertEqual((len(self.listed()), len(self.ours("thumbs/*"))), (3, 3))
        self.assertEqual(self.ours("catalog-*"), ["catalog-1.json.gz"])
        with mock.patch.object(remote.Remote, "_rclone", side_effect=AssertionError("the cloud was asked")):
            self.assertEqual(self.shared(), ({"listed": 0, "pictures": 0, "brought": 0}, None))
        for i in (3, 4, 5):
            self.shot(i)
            self.assertEqual(self.photos("upload", changes=True)["shared"]["pictures"], 1)
        self.assertEqual(self.ours("catalog-*"), ["catalog-3.json.gz", "catalog-4.json.gz"])
        self.assertEqual(sorted(self.listed()), [f"A/{i}.jpg" for i in range(6)])

    def test_moved_without_an_upload_between(self):
        """One that is only there has another place here than there until the next one"""
        self.begin(3, keep=1)
        self.free()
        self.assertEqual(self.here(), [2])
        self.run_photos("move", "--to", "B", "--new", self.top / "A/1.jpg")
        self.assertIsNone(self.shared()[1])
        self.assertEqual({p: e["at"] for p, e in self.listed().items()}, {"A/0.jpg": "A/0.jpg", "A/2.jpg": "A/2.jpg", "B/1.jpg": "A/1.jpg"})

    def test_a_picture_goes_30_days_after_its_photo(self):
        self.begin(3)
        gone = self.keys("A/1.jpg")
        (self.top / "A/1.jpg").unlink()
        self.photos("upload")
        self.assertEqual(sorted(self.listed()), ["A/0.jpg", "A/2.jpg"])
        self.assertEqual(len(self.ours("thumbs/*")), 3)
        with mock.patch.object(share, "now", lambda: 0):
            self.assertIsNone(self.shared()[1])
        real = share.now()
        with mock.patch.object(share, "now", lambda: real + 29 * DAY):
            self.shared()
        self.assertEqual(len(self.ours("thumbs/*")), 3)
        with mock.patch.object(share, "now", lambda: real + 31 * DAY):
            self.shared()
        self.assertEqual(self.ours("thumbs/*"), self.keys("A/0.jpg", "A/2.jpg"))
        self.assertNotIn(gone[0], self.ours("thumbs/*"))
        # One that comes back in time stays
        data = (self.top / "A/0.jpg").read_bytes()
        (self.top / "A/0.jpg").unlink()
        self.photos("upload")
        self.add("A/0.jpg", data)
        self.photos("upload", changes=True)
        with mock.patch.object(share, "now", lambda: real + 90 * DAY):
            self.shared()
        self.assertEqual(self.ours("thumbs/*"), self.keys("A/0.jpg", "A/2.jpg"))

    def test_cut_short(self):
        """Whatever breaks, the photos are there, and the next upload ends what was left"""
        for i in range(3):
            self.shot(i)
        self.set_up()
        # rcat: the run's number first, then the list; copy: the photos first, then the pictures
        for n, (fault, who) in enumerate((("rcat kill 1", None), ("rcat down 1", "unreachable"), ("copy kill 1", None), ("copy kill-before 1", None),
                                          ("moveto kill-before", None))):
            with self.subTest(fault):
                self.shot(10 + n)
                got = self.broken(fault)
                self.assertEqual(got and got["error"]["kind"], who)
                self.photos("upload", changes=True)
                self.assertEqual(sorted(self.listed()), sorted(self.cloud()))
                self.assertEqual(len(self.ours("thumbs/*")), len(self.cloud()))
        self.assertLessEqual(len(self.ours("catalog-*")), 2)        # the halves too are gone

    def test_half_a_picture(self):
        self.begin(3)
        k = self.keys("A/1.jpg")[0]
        half = self.box / ".nightdrive-cloud/thumbs" / k
        whole = half.read_bytes()
        half.write_bytes(whole[:100])
        with contextlib.closing(sqlite3.connect(self.record())) as db, db:
            db.execute("DELETE FROM thumbs WHERE key = ?", (k,))
        self.shared()
        self.assertFalse(half.exists())
        self.shared()
        self.assertEqual(half.read_bytes(), whole)

    def test_a_lost_cache(self):
        self.begin(4, keep=1)
        self.free()
        before = json.loads(self.run_photos("timeline", "--json").stdout)["months"]
        shutil.rmtree(library.cache())
        self.run_photos("timeline")
        self.assertEqual(self.run_photos("thumbs", "A/0.jpg").stdout.count("key"), 1)      # what a window shows, at once
        self.assertEqual(self.photos("upload")["shared"]["brought"], 2)
        after = json.loads(self.run_photos("timeline", "--json").stdout)["months"]
        self.assertEqual(after, before)
        source = library.DiskSource(self.top)
        for size in thumbs.SIZES:
            self.assertEqual(len(list(thumbs.folder(source, size).iterdir())), 4)
        self.assertEqual(list(library.cache().glob(".pictures-*")), [])

    def test_all_is_lost(self):
        """A new disk: the record, the index and the originals"""
        self.begin(4)
        before = [p["file"] for m in json.loads(self.run_photos("timeline", "--json").stdout)["months"] for p in m["photos"]]
        for p in (library.cache(), conf.states(), self.top / "A"):
            shutil.rmtree(p)
        self.assertEqual(self.photos("rebuild")["unseen"], 0)
        self.assertEqual(self.photos("upload")["shared"]["brought"], 4)
        after = [p for m in json.loads(self.run_photos("timeline", "--json").stdout)["months"] for p in m["photos"]]
        self.assertEqual([p["file"] for p in after], before)
        self.assertTrue(all(p["thumb"] and not p["here"] for p in after))
        self.photos("fetch", "--all", changes=True)
        self.assertEqual(self.tree(self.top), self.mine)

    def test_what_has_gone_from_here_all_at_once_stays_listed(self):
        """The upload leaves those in the cloud, so the list still has them, and a computer that only has the list too"""
        n = 60
        self.begin(n + 2, keep=n + 2)
        before = self.listed()
        for i in range(n):
            (self.top / f"A/{i}.jpg").unlink()
        self.assertEqual(self.photos("upload")["held"], n)
        self.assertEqual(self.listed(), before)
        self.shot(n + 5)
        self.photos("upload", changes=True)
        self.assertEqual(self.listed().keys(), before.keys() | {f"A/{n + 5}.jpg"})
        self.assertEqual({p: self.listed()[p] for p in before}, before)
        with contextlib.closing(sqlite3.connect(self.record())) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM thumbs WHERE gone IS NOT NULL").fetchone(), (0,))
        # And nothing is asked again and again for it, nor after a check
        self.photos("verify")
        with mock.patch.object(remote.Remote, "_rclone", side_effect=AssertionError("the cloud was asked")):
            self.assertEqual(self.shared(), ({"listed": 0, "pictures": 0, "brought": 0}, None))
        for p in self.top.rglob("*.jpg"):
            p.unlink()
        self.photos("upload")
        self.assertEqual(self.photos("rebuild")["unseen"], 0)

    def test_an_edited_one_that_does_not_go_is_listed_as_it_is_there(self):
        self.begin(3)
        before = self.listed()
        self.add("A/1.jpg", b"edited")
        self.assertIsNone(self.shared()[1])
        self.shot(4)
        self.assertIsNone(self.shared()[1])
        self.assertEqual(self.listed(), before)

    def test_a_list_that_can_not_be_read_stops_what_would_replace_it(self):
        self.begin(3)
        for p in (library.cache(), conf.states(), self.top / "A"):
            shutil.rmtree(p)
        away = mock.Mock(side_effect=[{"id": "", "machine": ""}, Stop("unreachable", "no answer")])
        with mock.patch.object(remote.Remote, "catalog", side_effect=Stop("unreachable", "no answer")), mock.patch.object(remote.Remote, "library", away), \
                mock.patch.object(rebuild, "enter", lambda _c, there: there.library()), self.assertRaises(Stop):
            rebuild.rebuild(library.DiskSource(self.top))
        self.assertFalse(self.record().exists())
        self.assertEqual(self.ours("catalog-*"), ["catalog-1.json.gz"])
        # A damaged one counts for nothing, and the one before it does
        (self.box / ".nightdrive-cloud/catalog-2.json.gz").write_bytes(b"half of o")
        self.assertEqual(self.photos("rebuild")["unseen"], 0)
        # Nor does one that never can be read keep it from ending
        shutil.rmtree(library.cache())
        shutil.rmtree(conf.states())
        there = self.box / ".nightdrive-cloud/catalog-2.json.gz"
        self.assertEqual(self.hidden(there, "rebuild")["unseen"], 0)

    def test_a_photo_that_could_not_be_read_for_a_record_stays_listed(self):
        self.begin(4)
        about = lambda: {p: {k: v for k, v in e.items() if k not in catalog.SUMS} for p, e in self.listed().items()}      # noqa: E731
        before = about()        # a record made again has only the checksum that it read
        for p in (library.cache(), conf.states(), self.top / "A"):
            shutil.rmtree(p)
        self.assertEqual(self.hidden(self.box / "A/1.jpg", "rebuild")["unread"], 1)
        self.assertIsNone(self.photos("upload")["error"])
        self.assertEqual(about(), before)
        for i in (7, 8):
            self.shot(i)
            self.photos("upload", changes=True)
        self.assertEqual({p: about()[p] for p in before}, before)
        self.assertEqual([self.photos("rebuild")[k] for k in ("unread", "unseen")], [0, 0])

    def test_two_at_one_place(self):
        """One that is only there, moved to where one was that has gone from here with many others"""
        n = 55
        for i in range(n):
            self.shot(i, "B", b"b")
        self.begin(2, keep=n + 1)
        self.free()
        self.assertFalse((self.top / "A/0.jpg").exists())
        shutil.rmtree(self.top / "B")
        self.run_photos("move", "--to", "B", "--new", self.top / "A/0.jpg")
        self.assertEqual(self.photos("upload")["held"], n)
        self.assertEqual({e["at"] for e in self.listed().values()}, set(self.cloud()))
        self.assertEqual(len(self.listed()), n + 2)

    def test_moved_there_after_the_last_list(self):
        self.begin(3)
        (self.top / "B").mkdir()
        (self.top / "A/1.jpg").rename(self.top / "B/1.jpg")
        with mock.patch.object(share, "share", return_value=(None, None)):
            run.upload(library.DiskSource(self.top))
        self.assertIn("B/1.jpg", self.cloud())
        for p in (library.cache(), conf.states(), self.top / "A", self.top / "B"):
            shutil.rmtree(p)
        self.assertEqual(self.photos("rebuild")["unseen"], 0)

    def test_what_breaks_here_does_not_undo_a_good_upload(self):
        self.begin(4, keep=2)
        self.a_day_on()
        self.shot(9)
        folder = thumbs.folder(library.DiskSource(self.top), "large")
        folder.chmod(0o500)
        self.addCleanup(folder.chmod, 0o700)
        got = self.photos("upload", changes=True)
        self.assertEqual((got["uploaded"], got["error"], got["shared"]["listed"]), (1, None, 5))
        self.assertGreater(got["freed"]["removed"], 0)
        folder.chmod(0o700)
        with mock.patch.object(index, "whole", side_effect=sqlite3.OperationalError("database or disk is full")):
            got, stop = self.shared()
        self.assertEqual((got, stop.kind), (None, "failed"))

    def test_a_list_of_other_bytes_is_not_believed(self):
        self.begin(2)
        self.had.clear()
        (self.box / "A/0.jpg").write_bytes(b"another".ljust(4000, b"."))
        for p in (library.cache(), conf.states(), self.top / "A"):
            shutil.rmtree(p)
        # What was sent is on record, and so is that it isn't there
        self.assertEqual([f["file"] for f in self.photos("rebuild")["failed"]], ["A/0.jpg"])
        self.assertEqual(self.photos("status")["wrong"], ["A/0.jpg"])

    def test_on_servers(self):
        """Sent, brought and dropped by SFTP, as a Storage Box has it, and encrypted in a bucket, where names are others"""
        for kind, spec in ((Server, "box:lib"), (Bucket, "secret:lib")):
            with self.subTest(spec):
                shutil.rmtree(self.top)
                self.top.mkdir()
                shutil.rmtree(conf.states(), ignore_errors=True)
                conf.file().unlink(missing_ok=True)
                server = kind(self)
                for i in range(3):
                    self.shot(i)
                with mock.patch.object(self, "assertSafe"):         # which reads a folder
                    self.set_up(spec)
                    self.assertEqual(self.photos("upload")["shared"], {"listed": 3, "pictures": 3, "brought": 0})
                there = remote.Remote(spec, reads=True)
                self.assertEqual((there.catalogs(), sorted(there.thumbs())), ([1], self.keys("A/0.jpg", "A/1.jpg", "A/2.jpg")))
                into = self.home / f"into-{kind.__name__}"
                into.mkdir()
                there.bring_thumbs([*there.thumbs(), "0" * 32], into)
                self.assertEqual(len(list(into.iterdir())), 3)
                remote.Remote(spec).drop_thumbs(self.keys("A/0.jpg", "A/1.jpg"))
                self.assertEqual(sorted(there.thumbs()), self.keys("A/2.jpg"))
                server.stop()

    def test_it_waits_as_the_photos_do(self):
        self.begin(2)
        self.shot(3)
        # Not sent yet: nothing of it to share
        self.assertEqual(self.shared(hold=lambda: "this network is metered")[0]["pictures"], 0)
        with contextlib.closing(sqlite3.connect(self.record())) as db, db:
            db.execute("DELETE FROM thumbs")
        self.assertEqual(self.shared(hold=lambda: "this network is metered")[1].kind, "held")


class List(unittest.TestCase):
    CLOUD = "c" * 32

    def read(self, *photos, **more):
        raw = catalog.pack(more.get("cloud", self.CLOUD), "desk", list(photos))
        return catalog.unpack(raw, self.CLOUD)[1]

    def test_what_leads_elsewhere_is_left_out(self):
        self.assertEqual(list(self.read(GOOD)), ["A/ä.jpg"])
        for bad in ({"file": "../a.jpg"}, {"file": "/etc/a.jpg"}, {"file": "A/../../a.jpg"}, {"file": "A//a.jpg"}, {"file": ".config/a.jpg"},
                    {"file": "a.desktop"}, {"file": "a\n.jpg"}, {"file": "a\0.jpg"}, {"file": 5}, {"at": "../../x.jpg"}, {"key": "../../x"},
                    {"key": "0" * 31}, {"sha256": "../x"}, {"sha256": None}, {"size": -1}, {"size": True}, {"taken": "soon"}, {"mtime": 1 << 70},
                    {"mtime": None}, {"width": "4"}, {"camera": 7}):
            self.assertEqual(self.read({**GOOD, **bad}, GOOD | {"file": "ok.jpg"}).keys(), {"ok.jpg"}, bad)

    def test_what_is_no_list(self):
        for raw in (b"", b"not gzipped", catalog.pack(self.CLOUD, "desk", [])[:-9], catalog.pack("d" * 32, "desk", [GOOD])):
            with self.assertRaises(Stop):
                catalog.unpack(raw, self.CLOUD)
        with mock.patch.object(catalog, "MOST", 100), self.assertRaises(Stop):
            self.read(GOOD)
        with mock.patch.object(catalog, "VERSION", 2):
            newer = catalog.pack(self.CLOUD, "desk", [])
        with self.assertRaises(Stop) as e:
            catalog.unpack(newer, self.CLOUD)
        self.assertIn("newer", str(e.exception))


if __name__ == "__main__":
    unittest.main()
