"""A second computer that looks at a library's cloud: it has the timeline, opens photos, and can change nothing there (#5862)"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud import Stop, browse, conf, remote  # noqa: E402
from cloud_room_case import SIZE, data  # noqa: E402
from cloud_two_case import Two  # noqa: E402


class Browsing(Two):
    def test_the_timeline(self):
        self.shot(0)
        self.add("clip.mov", b"a video")
        self.written(4)
        self.desk("trash", self.top / "A/0.jpg")
        self.send()
        got = self.laptop("cloud", "setup", self.box)
        self.assertEqual((got["reads"], got["writer"]), (True, "desk"))
        self.assertEqual(self.laptop("timeline")["count"], 0)
        got = self.laptop("cloud", "refresh")
        self.assertEqual(got["pictures"], 3)
        self.assertSameTimeline()
        self.assertEqual([f["count"] for f in self.laptop("folders")["folders"] if f["folder"] == "A"], [3])
        self.assertEqual(self.laptop("trash")["count"], 0)          # the desk's isn't the laptop's
        got = self.laptop("cloud", "status")
        self.assertEqual((got["writer"], got["cloud"]["count"], got["pictures"], got["none"]), ("desk", 3, 0, False))
        self.assertEqual(self.desk("cloud", "status")["writer"], "desk")
        self.assertEqual(self.tree(self.lap / "Pictures"), {})

    def test_opening_one(self):
        self.looked()
        path = Path(self.laptop("view", "A/1.jpg")["path"])
        self.assertEqual(path.read_bytes(), data(1))
        self.assertEqual(self.tree(self.lap / "Pictures"), {})
        self.box.rename(self.home / "away")             # it is here now, and the others aren't
        self.assertEqual(self.laptop("view", "A/1.jpg")["path"], str(path))
        self.assertIn("can't be fetched", self.laptop("view", "A/2.jpg", ok=False))
        self.assertEqual(self.laptop("cloud", "fetch", "A/1.jpg")["paths"], {"A/1.jpg": str(path)})
        self.assertEqual(self.laptop("timeline")["count"], 3)

    def test_it_can_change_nothing(self):
        self.looked()
        own = self.lap / "Pictures/own.jpg"
        own.write_bytes(data(9))
        for args in (("upload",), ("upload", "--deleted"), ("verify",), ("rebuild",), ("free",), ("free", "on"), ("free", "on", "--limit", "1GB"),
                     ("keep", "A/1.jpg"), ("unkeep", "A/1.jpg"), ("start", "upload"), ("start", "rebuild"), ("fetch", "--all")):
            got = self.laptop("cloud", *args, ok=False)
            self.assertEqual(got["error"]["kind"], "writer", args)
            self.assertIn("desk", got["error"]["text"])
        self.laptop("view", "A/0.jpg")
        for args in (("trash", "A/0.jpg"), ("move", "--to", "B", "--new", "A/0.jpg"), ("move", "--to", ".", "A/1.jpg")):
            got = self.laptop(*args)
            self.assertEqual((got["done"], len(got["failed"])), ([], 1), args)
            self.assertIn("desk", got["failed"][0]["why"])
        self.assertIsNone(self.laptop("purge")["failed"] or None)
        # Its own photos are its own to change, and go nowhere
        self.assertEqual(len(self.laptop("trash", own)["done"]), 1)
        self.assertEqual(len(self.laptop("restore", "own.jpg")["done"]), 1)
        for _ in range(2):
            self.laptop("cloud", "upload", "--auto")
        self.assertEqual(self.laptop("timeline")["count"], 4)
        self.assertEqual(set(self.cloud()), {f"A/{i}.jpg" for i in range(3)})
        got = self.send()
        self.assertEqual([got[k] for k in ("uploaded", "moved", "trashed", "failed")], [0, 0, 0, []])

    def test_nor_when_its_settings_say_that_it_writes(self):
        """As when they are copied from the desk, its record with them"""
        self.looked()
        for d in (".config", ".local"):
            (self.lap / d).rename(self.lap / f"{d}.was")
            subs = [p for p in (self.home / d).rglob("*") if p.is_file()]
            for p in subs:
                to = self.lap / d / p.relative_to(self.home / d)
                to.parent.mkdir(parents=True, exist_ok=True)
                raw = p.read_bytes()
                to.write_bytes(raw.replace(str(self.top).encode(), str(self.lap / "Pictures").encode()) if p.suffix == ".json" else raw)
        db = next((self.lap / ".local/state/nightdrive/photos").glob("cloud-*.db"))
        import sqlite3
        with sqlite3.connect(db) as c:
            c.execute("UPDATE meta SET value = ? WHERE key = 'root'", (json.dumps(str(self.lap / "Pictures")),))
        c.close()
        (self.lap / "Pictures/new.jpg").write_bytes(data(8))
        self.assertEqual(self.laptop("cloud", "upload", "--deleted", ok=False)["error"]["kind"], "writer")

    def test_it_follows(self):
        self.looked()
        self.laptop("view", "A/1.jpg")
        self.shot(5)
        self.desk("move", "--to", "B", "--new", self.top / "A/1.jpg")
        self.desk("trash", self.top / "A/2.jpg")
        self.shot(0, more=b"edited")
        self.send()
        # Before it has looked again: what has moved is found by the list as it is now, what has gone isn't
        self.assertIn("isn't in the cloud any more", self.laptop("view", "A/2.jpg", ok=False))
        self.assertEqual(Path(self.laptop("view", "A/0.jpg")["path"]).read_bytes(), data(0, b"edited"))
        self.laptop("cloud", "upload", "--auto")        # as the timer does
        self.assertSameTimeline()
        self.assertEqual({p["file"] for p in self.shown(self.laptop("timeline"))}, {"A/0.jpg", "A/5.jpg", "B/1.jpg"})
        n = len(self.log.read_text().splitlines())
        self.laptop("view", "B/1.jpg")                  # the same bytes: they are here
        self.assertEqual(len(self.log.read_text().splitlines()), n)

    def test_only_what_was_sent_is_shown(self):
        self.looked()
        rotten = (self.box / "A/1.jpg").read_bytes()
        (self.box / "A/1.jpg").write_bytes(rotten[:-1] + b"!")
        self.assertIn("isn't the photo", self.laptop("view", "A/1.jpg", ok=False))
        self.assertEqual(self.cached(), [])
        (self.box / "A/1.jpg").write_bytes(rotten[:SIZE // 2])
        self.assertIn("isn't the photo", self.laptop("view", "A/1.jpg", ok=False))
        self.assertFalse(list(self.lap.glob(".cache/nightdrive/photos/*/originals/.part-*")))

    def test_what_is_opened_has_a_limit(self):
        self.looked(4)
        self.laptop("cloud", "free", "--limit", f"{2 * SIZE / 1000}KB")
        for i in (0, 1, 0, 2):
            self.laptop("view", f"A/{i}.jpg")
        self.assertEqual(self.cached(), ["0.jpg", "2.jpg"])
        self.assertEqual(self.laptop("cloud", "status")["cached"], {"count": 2, "bytes": 2 * SIZE})

    def test_another_photo_of_the_same_name_here(self):
        p = self.lap / "Pictures/A/1.jpg"
        p.parent.mkdir()
        p.write_bytes(data(7))
        self.looked()
        self.assertEqual(self.laptop("cloud", "status")["covered"], ["A/1.jpg"])
        self.assertEqual(self.laptop("view", "A/1.jpg")["path"], str(p))
        p.unlink()
        self.laptop("cloud", "refresh")
        self.assertEqual(Path(self.laptop("view", "A/1.jpg")["path"]).read_bytes(), data(1))
        self.assertSameTimeline()

    def test_a_desk_that_has_sent_no_list(self):
        self.written()
        for p in self.box.glob(".nightdrive-cloud/catalog-*"):
            p.unlink()
        self.laptop("cloud", "setup", self.box)
        self.assertTrue(self.laptop("cloud", "refresh")["none"])
        self.assertTrue(self.laptop("cloud", "status")["none"])
        self.assertEqual(self.laptop("timeline")["count"], 0)

    def test_a_cloud_that_is_away_or_another(self):
        self.looked()
        self.box.rename(self.home / "away")
        self.box.mkdir()
        self.assertEqual(self.laptop("cloud", "refresh", ok=False)["error"]["kind"], "elsewhere")
        self.assertIsNone(self.laptop("cloud", "upload", "--auto") or None)
        self.assertEqual(self.laptop("cloud", "status")["ended"]["kind"], "elsewhere")
        self.assertEqual(self.laptop("timeline")["count"], 3)       # as it was last seen
        self.box.rmdir()
        (self.home / "away").rename(self.box)
        self.laptop("cloud", "refresh")
        self.assertIsNone(self.laptop("cloud", "status")["ended"])

    def test_wallpapers_and_leaving(self):
        self.looked()
        got = self.laptop("wallpaper", "A/1.jpg")
        self.assertEqual(got["failed"], [])
        self.assertEqual((self.lap / "Pictures/Wallpapers/1.jpg").read_bytes(), data(1))
        self.laptop("cloud", "leave")
        self.assertEqual(self.laptop("timeline")["count"], 0)
        self.assertEqual((self.laptop("cloud", "status"), self.cached()), ({"remote": None}, []))
        self.assertEqual(set(self.tree(self.lap / "Pictures")), {"Wallpapers/1.jpg"})
        self.assertEqual(self.laptop("timeline")["count"], 0)

    def test_it_takes_over(self):
        """The desk is broken for good, and what was only in the cloud is on the timeline all the same"""
        self.looked()
        r = self.on("laptop", "cloud", "setup", self.box, "--take-over", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(json.loads(r.stdout)["reads"])
        got = json.loads(self.on("laptop", "cloud", "rebuild", "--json").stdout)
        self.assertEqual((got["only_cloud"], got["unseen"]), (3, 0))
        got = json.loads(self.on("laptop", "cloud", "upload", "--json").stdout)
        self.assertEqual([got[k] for k in ("uploaded", "trashed", "error")], [0, 0, None])
        self.assertEqual(set(self.cloud()), {f"A/{i}.jpg" for i in range(3)})
        # The desk after all: it can't write, and then looks at it
        self.shot(6)
        self.assertEqual(self.desk("cloud", "upload", ok=False)["error"]["kind"], "writer")
        aside = self.top / ".photos-cloud/away/A/0.jpg"         # where a run that was killed had it
        aside.parent.mkdir(parents=True)
        (self.top / "A/0.jpg").rename(aside)
        self.assertEqual(self.desk("cloud", "setup", self.box)["writer"], "laptop")
        self.assertTrue((self.top / "A/0.jpg").exists())
        self.desk("cloud", "refresh")
        self.assertEqual(self.desk("timeline")["count"], 4)
        self.assertEqual(self.desk("cloud", "status")["covered"], [])
        self.assertNotIn("A/6.jpg", self.cloud())


class Guard(unittest.TestCase):
    def test_a_reader_asks_rclone_for_no_change(self):
        with mock.patch.object(remote.shutil, "which", return_value="/bin/false"), \
                mock.patch.object(remote.subprocess, "Popen", side_effect=AssertionError("rclone was run")):
            there = remote.Remote("box:Photos", reads=True)
            k = "0" * 32
            for name, args in (("copy", ("/tmp", {"a.jpg": 1})), ("move", ([("a.jpg", "b.jpg")],)), ("move", ([("a/x.jpg", "b/x.jpg")],)),
                               ("keep", ("x", {})), ("write", ("x", {})), ("mark", (1, "x")), ("drop_day", ("2026-12-24",)),
                               ("keep_catalog", (1, b"")), ("send_thumbs", ("/tmp", {k: 1})), ("drop_thumbs", ([k],))):
                with self.assertRaises(Stop, msg=name) as e:
                    getattr(there, name)(*args)
                self.assertEqual(e.exception.kind, "writer")
            for args in (("copy", "/tmp", "box:Photos"), ("copy", "box:Photos/.nightdrive-cloud/thumbs", "box:Photos/b"), ("purge", "box:Photos"),
                         ("backend", "cleanup", "box:Photos"), ("sync", "box:Photos", "/tmp"), ("rcat", "box:Photos/a")):
                with self.assertRaises(Stop, msg=args):
                    there._rclone(*args)

    def test_all_that_changes_a_cloud_stops_first(self):
        """conf.need is what every such command asks, whatever else the settings have"""
        with mock.patch.object(conf, "get", return_value={"remote": "box:", "id": "0" * 32, "reads": True, "host": "desk", "free": True}):
            for f in (conf.need, conf.room, lambda r: conf.choose(r, free=True), lambda r: conf.choose(r, limit=1)):
                with self.assertRaises(Stop) as e:
                    f("/x")
                self.assertEqual(e.exception.kind, "writer")
            self.assertEqual(conf.cache("/x"), conf.CACHE)
        self.assertTrue(os.path.isabs(str(browse.file("0" * 32))))


if __name__ == "__main__":
    unittest.main()
