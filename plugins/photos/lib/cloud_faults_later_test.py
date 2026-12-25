"""Photos Cloud when things break once the photos are there: a move or a deletion cut short, the server gone, the record lost. After
each, nothing may be lost or written over (cloud_case.assertSafe), and the next run must make it whole"""
import json
import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud_case import Server  # noqa: E402
from cloud_faults_case import Broken  # noqa: E402


class Later(Broken):
    # ── Moving ──

    def test_moves_that_break(self):
        self.begin()
        self.photos("upload")
        for fault in ("move down", "move kill", "move kill-before"):
            with self.subTest(fault):
                folder = next(p for p in self.top.iterdir() if p.is_dir())
                folder.rename(self.top / fault.replace(" ", "-"))
                self.broken(fault)
                self.whole(uploaded=0)

    def test_a_deletion_that_breaks(self):
        self.begin(6)
        self.photos("upload")
        for i, fault in enumerate(("move down", "move kill", "move kill-before")):
            with self.subTest(fault):
                (self.top / f"A/{i}.jpg").unlink()
                self.broken(fault)
                self.whole()
                self.assertEqual(len(self.trashed()), i + 1)

    def test_a_change_that_breaks(self):
        self.begin()
        self.photos("upload")
        for i, fault in enumerate(("move kill", "copy kill", "copy kill-before", "copy full")):
            with self.subTest(fault):
                self.add("A/0.jpg", f"version {i}".encode())
                self.add("A/1.jpg", f"other version {i}".encode())
                self.broken(fault)
                self.whole()

    # ── The remote ──

    def test_away(self):
        self.begin()
        self.photos("upload")
        self.box.rename(self.home / "away")
        (self.top / "A/0.jpg").unlink()
        self.add("new.jpg")
        self.had.clear()
        self.assertEqual(self.run_photos("cloud", "upload").returncode, 1)
        self.box.mkdir()                                # the empty folder of a disk that isn't mounted
        got = json.loads(self.run_photos("cloud", "upload", "--json").stdout)
        self.assertEqual(got["error"]["kind"], "elsewhere")
        got = json.loads(self.run_photos("cloud", "verify", "--json").stdout)
        self.assertEqual((got["error"]["kind"], got["checked"]), ("elsewhere", 0))
        self.assertEqual(list(self.box.iterdir()), [])
        self.box.rmdir()
        (self.home / "away").rename(self.box)
        self.whole(uploaded=1, trashed=1)

    def test_answers_that_fail(self):
        self.begin()
        self.photos("upload")
        self.add("new.jpg")
        for cmd in ("lsjson", "cat", "rcat"):
            got = self.broken(f"{cmd} down")
            self.assertEqual(got["error"]["kind"], "unreachable", cmd)
        got = self.broken("cat down", "verify")
        self.assertEqual((got["error"]["kind"], got["checked"]), ("unreachable", 0))
        got = self.broken("hashsum down always", "verify")     # not read isn't missing
        self.assertEqual(len(self.rows()), 4)
        self.assertEqual({r[0] for r in self.rows().values()}, {"verified"})
        self.whole(uploaded=1)

    def test_a_server_gone_in_the_middle(self):
        """A real cut: the SFTP server is killed while a photo is on its way"""
        server = Server(self, slow="2M")
        self.begin(1)
        self.add("big.jpg", os.urandom(6_000_000))
        self.photos("setup", "box:")
        pid = os.fork()
        if not pid:                                     # the cut, from the side
            end = time.monotonic() + 30
            while time.monotonic() < end and not list(self.box.rglob("*.ndpart")):
                time.sleep(0.02)
            time.sleep(0.3)
            os.kill(server.process.pid, 9)
            os._exit(0)
        got = self.photos("upload", ok=False)
        os.waitpid(pid, 0)
        self.assertEqual(got["error"]["kind"], "unreachable")
        self.assertNotIn("big.jpg", self.cloud())
        self.assertIn(self.rows()["big.jpg"][0], ("sending",))
        server.stop()
        server.slow = None
        server.start()
        self.whole()
        self.assertEqual([p for p, _ in self.trashed() if not p.endswith(".ndpart")], [])

    # ── The record ──

    def test_the_record_missing_or_broken(self):
        self.begin()
        self.photos("upload")
        (self.top / "A/0.jpg").unlink()
        self.add("new.jpg")
        for how in ("missing", "empty", "garbage", "cut"):
            with self.subTest(how):
                p = self.record()
                raw = p.read_bytes()
                p.unlink()
                if how != "missing":
                    p.write_bytes({"empty": b"", "garbage": b"not a database at all" * 200, "cut": raw[:len(raw) // 2]}[how])
                before = self.tree(self.box)
                for what in ("upload", "verify", "status"):
                    self.assertEqual(self.photos(what, ok=False)["error"]["kind"], "state", what)
                self.assertEqual(self.tree(self.box), before)
                self.photos("rebuild")
                self.assertEqual({r[0] for r in self.rows().values()}, {"verified"})
        self.assertEqual(self.photos("upload")["trashed"], 0)      # whether A/0.jpg was deleted isn't known any more
        self.assertIn("A/0.jpg", self.cloud())

    def test_a_rebuild_that_breaks(self):
        self.begin()
        self.photos("upload")
        self.record().unlink()
        self.assertTrue(self.broken("lsjson down", "rebuild")["error"])
        self.assertFalse(self.record().exists())
        self.photos("rebuild")
        self.whole(uploaded=0)


if __name__ == "__main__":
    unittest.main()
