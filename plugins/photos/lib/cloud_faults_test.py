"""Photos Cloud when things break: the network, the remote's disk and this one's, a crash at each step, the record. After each,
nothing may be lost or written over (cloud_case.assertSafe), and the next run must make it whole"""
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import library  # noqa: E402
from cloud import remote, run, state  # noqa: E402
from cloud_case import Case, Server  # noqa: E402


class Broken(Case):
    def begin(self, n=4):
        for i in range(n):
            self.add(f"A/{i}.jpg")
        self.set_up()

    def whole(self, **more):
        """The next run mends it, and there is nothing left for the one after"""
        got = self.photos("upload")
        self.assertEqual((got["failed"], got["error"]), ([], None))
        for k, n in more.items():
            self.assertEqual(got[k], n, k)
        self.assertMirrored()
        got = self.photos("upload")
        self.assertEqual((got["uploaded"], got["moved"], got["trashed"]), (0, 0, 0))
        self.assertIsNone(self.photos("status")["last_error"])

    # ── Sending ──

    def test_cut_in_the_middle(self):
        self.begin()
        got = self.broken("copy half")
        self.assertEqual((got["uploaded"], len(got["failed"])), (1, 3))
        self.whole(uploaded=3)
        self.assertEqual(len(self.trashed()), 1)        # the half is nobody's photo, but it isn't deleted either

    def test_the_remote_is_full(self):
        self.begin()
        got = self.broken("copy full")
        self.assertEqual(got["error"]["kind"], "full")
        self.assertEqual(self.photos("status")["last_error"]["kind"], "full")
        self.whole(uploaded=3)

    def test_killed_between_sending_and_checking(self):
        self.begin()
        self.assertIsNone(self.broken("copy kill"))
        self.assertEqual({r[0] for r in self.rows().values()}, {"sending"})     # there whole, but nobody has read it yet
        self.assertEqual(self.photos("status")["cloud"]["count"], 0)
        self.whole(uploaded=0)
        self.assertEqual({r[0] for r in self.rows().values()}, {"verified"})

    def test_killed_before_sending(self):
        self.begin()
        self.broken("copy kill-before")
        self.whole(uploaded=4)

    def test_a_copy_that_says_it_is_well_and_is_not(self):
        self.begin()
        got = self.broken("copy rot")
        self.assertEqual((got["uploaded"], len(got["failed"])), (3, 1))
        self.whole(uploaded=1)

    def test_checksums_that_do_not_come(self):
        self.begin()
        got = self.broken("hashsum down always")
        self.assertEqual((got["uploaded"], len(got["failed"])), (0, 4))
        self.assertIn("can't be read back", got["failed"][0]["why"])
        self.whole(uploaded=0)

    def test_a_server_that_cannot_count_a_checksum(self):
        """The bytes are read then: a big video would otherwise never count as sent"""
        self.begin()
        self.assertEqual(self.broken("hashsum down")["uploaded"], 4)
        self.whole()

    def test_one_photo_that_cannot_go(self):
        """It is named, and the others go all the same, on every run"""
        self.begin()
        self.photos("upload")
        (self.box / "Taken").write_bytes(b"theirs")         # a file where a folder is to come
        self.add("Taken/a.jpg")
        self.add("Folder/x.jpg")
        self.photos("upload")
        (self.top / "Folder/x.jpg").rename(self.top / "x.jpg")
        (self.top / "Folder").rmdir()
        self.add("Folder")                                  # and the folder it left there
        for n in range(2):
            self.add(f"new{n}.jpg")
            got = self.photos("upload")
            self.assertEqual(([f["file"] for f in got["failed"]], got["uploaded"]), (["Folder", "Taken/a.jpg"], 1))
        self.assertEqual(self.cloud()["Taken"], b"theirs")

    def test_the_newest_that_cannot_go_hold_up_nothing(self):
        self.begin(2)
        real = run.remote.Remote.copy
        for n in range(4):
            os.utime(self.add(f"bad{n}.jpg"), (4e9, 4e9))

        def copy(there, root, sizes, told=None):
            if any("bad" in p for p in sizes):
                there.fault = "it is refused"
            else:
                real(there, root, sizes)
        with mock.patch.object(run.remote.Remote, "copy", copy), mock.patch.object(run, "BATCH", 1):
            for sent in (0, 2, 0):
                got, stop = run.upload(library.DiskSource(self.top))
                self.assertEqual((got["uploaded"], stop.kind), (sent, "failed"))
        self.whole(uploaded=4)

    def test_whose_the_cloud_is_cut_while_it_is_written(self):
        self.add("a.jpg")
        for fault in ("rcat kill", "moveto kill-before", "moveto down"):
            self.fault.write_text(fault + "\n")
            self.run_photos("cloud", "setup", self.box)
            self.fault.unlink(missing_ok=True)
        self.set_up()
        self.whole(uploaded=1)

    def test_one_file_by_two_names(self):
        """On a remote that takes a.jpg and A.jpg for one: the photo isn't on record twice, or one would be trashed as gone"""
        self.add("a.jpg")
        self.set_up()
        self.photos("upload")
        source = library.DiskSource(self.top)
        with state.using(self.record().stem.removeprefix("cloud-")) as st:
            one = run.Run(source, remote.Remote(str(self.box)), st, st["id"], lambda *_, **__: None)
            one.case = True
            row = st.row("a.jpg")
            with mock.patch.object(remote.Remote, "look", lambda *_: {"A.jpg": ("sha256", row.sha256)}):
                one.adopt({"A.jpg": row._replace(path="A.jpg")}, {"A.jpg": row.size})
            self.assertEqual((list(st.rows()), list(one.problems)), (["a.jpg"], ["A.jpg"]))

    def test_one_that_cannot_be_moved(self):
        self.begin()
        self.add("B/b.jpg")
        self.photos("upload")
        (self.top / "B/b.jpg").unlink()
        (self.box / "B").chmod(0o500)
        self.addCleanup((self.box / "B").chmod, 0o700)
        if os.access(self.box / "B", os.W_OK):
            self.skipTest("root may write anywhere")
        self.add("new.jpg")
        got = self.photos("upload")
        self.assertEqual(([f["file"] for f in got["failed"]], got["uploaded"]), (["B/b.jpg"], 1))
        (self.box / "B").chmod(0o700)
        self.whole(trashed=1)

    def test_the_remote_goes_away_during_a_move(self):
        self.begin()
        self.photos("upload")
        (self.top / "A").rename(self.top / "B")
        (self.top / "B/0.jpg").unlink()
        real = run.remote.Remote.move

        def move(there, pairs):
            real(there, pairs)
            self.box.rename(self.home / "away")
            self.box.mkdir()
        with mock.patch.object(run.remote.Remote, "move", move):
            _, stop = run.upload(library.DiskSource(self.top))
        self.assertEqual(stop.kind, "elsewhere")
        self.assertEqual(len(self.rows()), 4)
        self.box.rmdir()
        (self.home / "away").rename(self.box)
        self.whole(uploaded=0)

    def test_changed_after_a_crash(self):
        self.begin()
        self.broken("copy kill")
        self.add("A/1.jpg", b"edited since")
        (self.top / "A/2.jpg").rename(self.top / "moved.jpg")
        self.photos("upload")
        self.whole()

    def test_changed_while_it_is_sent(self):
        self.begin(1)
        real = run.remote.Remote.copy

        def copy(there, root, sizes, told=None):
            (self.top / "A/0.jpg").write_bytes(b"written over meanwhile")
            real(there, root, sizes)
        with mock.patch.object(run.remote.Remote, "copy", copy):
            got, _ = run.upload(library.DiskSource(self.top))
        self.assertEqual((got["uploaded"], len(got["failed"])), (0, 1))
        self.assertSafe()
        self.whole(uploaded=1)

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

    def test_this_disk_is_full(self):
        self.begin(300)
        real = state.State.open

        def full(cloud):
            st = real(cloud)
            pages = st.db.execute("PRAGMA page_count").fetchone()[0]
            st.db.execute(f"PRAGMA max_page_count={pages + 2}")
            return st
        with mock.patch.object(state.State, "open", full), self.assertRaises(library.LibraryError):
            run.upload(library.DiskSource(self.top))
        self.assertSafe()
        self.whole(uploaded=300)

    def test_two_at_once(self):
        self.begin()
        cloud = self.record().stem.removeprefix("cloud-")
        with state.locked(cloud):
            self.assertEqual(self.photos("upload", ok=False)["error"]["kind"], "busy")
            self.assertTrue(self.photos("status")["running"])
        self.whole(uploaded=4)


if __name__ == "__main__":
    unittest.main()
