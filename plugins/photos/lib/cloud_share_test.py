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
from cloud import Stop, catalog, conf, remote, share  # noqa: E402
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

    def test_a_list_of_other_bytes_is_not_believed(self):
        self.begin(2)
        self.had.clear()
        (self.box / "A/0.jpg").write_bytes(b"another".ljust(4000, b"."))
        for p in (library.cache(), conf.states(), self.top / "A"):
            shutil.rmtree(p)
        self.assertEqual(self.photos("rebuild")["unseen"], 1)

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
