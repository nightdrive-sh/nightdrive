#!/usr/bin/env python3
"""Files' changes and their undo: `python3 plugins/files/lib/fsops_test.py`. A copy or move never writes over a name
(" (2)" instead), a folder can't go into itself, a rename to a taken name is refused, each change's undo (cli.py's
"undo") takes it back, and a copy stopped midway leaves no half-written file. Nothing cut short or failed leaves
anything under its own name, what was done before a failure has its undo, a move goes across disks with a read-only
folder in it, a link isn't renamed over its target, and a copy goes on when the window kills its helper (#4718)."""

import errno
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cli  # noqa: E402
import fsops  # noqa: E402


class Drop(unittest.TestCase):
    """A drag let go on a folder (#5028): moved on the same disk, copied onto another"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        (self.home / "into").mkdir()
        (self.home / "a.txt").write_text("a")

    def cli(self, *args):
        out = subprocess.run([sys.executable, "-I", HERE / "cli.py", *map(str, args)], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout.splitlines()[-1])

    def other_disk(self):
        shm = Path("/dev/shm")
        if not os.access(shm, os.W_OK) or shm.stat().st_dev == self.home.stat().st_dev:
            self.skipTest("no other disk to write to (/dev/shm)")
        d = tempfile.TemporaryDirectory(dir=shm)
        self.addCleanup(d.cleanup)
        return Path(d.name)

    def test_same_disk_moves_and_undo_puts_back(self):
        a, into = self.home / "a.txt", self.home / "into"
        self.assertEqual(self.cli("drop-kind", "--into", into, "--", a), {"kind": "move"})
        d = self.cli("drop", "--into", into, "--", a)
        self.assertFalse(a.exists())
        self.assertTrue((into / "a.txt").exists())
        self.cli(*d["undo"])
        self.assertTrue(a.exists())

    def test_another_disk_copies(self):
        a, into = self.home / "a.txt", self.other_disk()
        self.assertEqual(self.cli("drop-kind", "--into", into, "--", a), {"kind": "copy"})
        d = self.cli("drop", "--into", into, "--", a)
        self.assertEqual(d["made"], [str(into / "a.txt")])
        self.assertTrue(a.exists())

    def test_what_is_there_already_stays(self):
        """A mounted drive let go where it lies isn't copied beside itself, nor is a file marked with one from another disk"""
        a, other = self.home / "a.txt", self.other_disk()
        (other / "b.txt").write_text("b")
        self.assertEqual(self.cli("drop", "--into", self.home, "--", a), {"moved": []})
        self.assertEqual(self.cli("drop", "--into", self.home, "--", a, other / "b.txt")["made"], [str(self.home / "b.txt")])
        self.assertFalse((self.home / "a (2).txt").exists())
        args = cli.parser().parse_args(["drop", "--into", "/dev", "--", "/dev/shm"])       # a mount point
        self.assertEqual(cli.drop_kind(args), "move")

    def test_link_is_where_it_is_itself(self):
        link = self.home / "link"
        link.symlink_to(self.other_disk())
        self.assertTrue(fsops.same_disk([link], self.home / "into"))
        self.assertFalse(fsops.same_disk([self.home / "a.txt"], link))      # a folder's link leads there

    def test_gone(self):
        self.assertFalse(fsops.same_disk([self.home / "a.txt"], self.home / "nowhere"))

    def test_btrfs_subvolumes_are_one_disk(self):
        """Each has a device number of its own"""
        mounts = [("/", "btrfs", "/dev/x"), ("/home", "btrfs", "/dev/x"), ("/media/S T", "btrfs", "/dev/y"),
                  ("/home/net", "fuse.rclone", "r:")]
        self.assertEqual(fsops._btrfs("/home/me/sub/a", mounts), "/dev/x")
        self.assertEqual(fsops._btrfs("/homes", mounts), "/dev/x")
        self.assertEqual(fsops._btrfs("/media/S T/a", mounts), "/dev/y")
        self.assertIsNone(fsops._btrfs("/home/net/a", mounts))
        with mock.patch.object(fsops, "_mounts", return_value=[("/", "btrfs", "/dev/x")]), \
             mock.patch.object(fsops.os, "stat", return_value=mock.Mock(st_dev=-1)):
            self.assertTrue(fsops.same_disk([self.home / "a.txt"], self.home / "into"))


class Names(unittest.TestCase):
    def test_numbered(self):
        self.assertEqual(fsops.numbered("photo.jpg", 2), "photo (2).jpg")
        self.assertEqual(fsops.numbered("backup.tar.gz", 3), "backup (3).tar.gz")
        self.assertEqual(fsops.numbered("my.folder", 2, is_dir=True), "my.folder (2)")
        self.assertEqual(fsops.numbered(".bashrc", 2), ".bashrc (2)")
        self.assertEqual(fsops.numbered("a.txt", 1), "a.txt")

    def test_valid_name(self):
        for bad in ("", " ", ".", "..", "a/b"):
            with self.assertRaises(fsops.Refused):
                fsops.valid_name(bad)
        self.assertEqual(fsops.valid_name(" x.txt "), "x.txt")


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
        self.env["HOME"] = str(self.home)
        self.a, self.b = self.home / "a", self.home / "b"
        self.a.mkdir(); self.b.mkdir()
        (self.a / "note.txt").write_text("hello")
        (self.a / "sub").mkdir()
        (self.a / "sub" / "deep.txt").write_text("deep")

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *argv, ok=True):
        r = subprocess.run([sys.executable, "-I", str(HERE / "cli.py"), *map(str, argv)], capture_output=True,
                           text=True, env=self.env)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout.strip().splitlines()[-1])
        self.assertNotEqual(r.returncode, 0)
        return r.stderr.strip()

    def test_copy_numbers_a_taken_name_and_undo_trashes_the_copies(self):
        d = self.cli("copy", "--into", self.a, self.a / "note.txt", self.a / "sub")
        self.assertEqual(d["made"], [str(self.a / "note (2).txt"), str(self.a / "sub (2)")])
        self.assertEqual((self.a / "sub (2)" / "deep.txt").read_text(), "deep")
        self.assertEqual(d["undo"][:2], ["trash", "--"])
        self.cli(*d["undo"])
        self.assertFalse((self.a / "note (2).txt").exists())
        self.assertTrue((self.a / "note.txt").exists())

    def test_move_and_move_back(self):
        d = self.cli("move", "--into", self.b, self.a / "note.txt", self.a / "sub")
        self.assertTrue((self.b / "sub" / "deep.txt").exists())
        self.assertFalse((self.a / "note.txt").exists())
        self.cli(*d["undo"])
        self.assertEqual((self.a / "note.txt").read_text(), "hello")
        self.assertTrue((self.a / "sub" / "deep.txt").exists())
        self.assertEqual(list(self.b.iterdir()), [])

    def test_move_where_it_is_does_nothing(self):
        d = self.cli("move", "--into", self.a, self.a / "note.txt")
        self.assertEqual(d["moved"], [])
        self.assertTrue((self.a / "note.txt").exists())

    def test_folder_into_itself_is_refused(self):
        why = self.cli("move", "--into", self.a / "sub", self.a, ok=False)
        self.assertIn("into itself", why)
        why = self.cli("copy", "--into", self.a, self.a, ok=False)
        self.assertIn("into itself", why)

    def test_rename_refuses_a_taken_name_and_undoes(self):
        (self.a / "other.txt").write_text("x")
        self.assertIn("already", self.cli("rename", self.a / "note.txt", "other.txt", ok=False))
        d = self.cli("rename", self.a / "note.txt", "renamed.txt")
        self.assertTrue((self.a / "renamed.txt").exists())
        self.cli(*d["undo"])
        self.assertTrue((self.a / "note.txt").exists())
        self.assertFalse((self.a / "renamed.txt").exists())

    def test_move_back_leaves_what_has_moved_on(self):
        d = self.cli("rename", self.a / "note.txt", "renamed.txt")
        (self.a / "note.txt").write_text("new one in its place")
        back = self.cli(*d["undo"])
        self.assertEqual(back["left"], ["renamed.txt"])
        self.assertEqual(back["error"], "Not undone: renamed.txt has changed since")
        self.assertNotIn("undo", back)
        self.assertNotIn("partly", back)       # nothing was copied: a network drive there has all it had
        self.assertEqual((self.a / "note.txt").read_text(), "new one in its place")

    def test_new_file_and_folder(self):
        d = self.cli("new", self.b, "empty.txt")
        self.assertEqual((self.b / "empty.txt").read_text(), "")
        self.cli("new", self.b, "Folder", "--dir")
        self.assertTrue((self.b / "Folder").is_dir())
        self.assertIn("already", self.cli("new", self.b, "Folder", "--dir", ok=False))
        self.cli(*d["undo"])
        self.assertFalse((self.b / "empty.txt").exists())

    def test_a_copy_failing_partway_has_its_error_and_undo(self):
        os.mkfifo(self.a / "sub" / "pipe")
        d = self.cli("copy", "--into", self.b, self.a / "note.txt", self.a / "sub")
        self.assertIn("pipe", d["error"])
        self.assertEqual(d["undo"], ["trash", "--", str(self.b / "note.txt")])
        self.assertEqual(sorted(p.name for p in self.b.iterdir()), ["note.txt"])

    def test_links_are_copied_as_links(self):
        os.symlink("note.txt", self.a / "link")
        self.cli("copy", "--into", self.b, self.a / "link")
        self.assertEqual(os.readlink(self.b / "link"), "note.txt")


class Stop(unittest.TestCase):
    def test_a_stopped_copy_leaves_no_part(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "src").mkdir(); (t / "dst").mkdir()
            (t / "src" / "big").write_bytes(b"x" * (3 * fsops.CHUNK))
            (t / "src" / "small").write_bytes(b"y")
            # Stopped as the first chunk is written: the file under way goes, nothing is reported made
            fsops._stop = False
            calls = []

            def report(done, total, name):
                calls.append(done)
                fsops._stop = True
            old = fsops.TICK
            fsops.TICK = 0
            try:
                d = fsops.copy([t / "src" / "big"], t / "dst", report)
            finally:
                fsops.TICK, fsops._stop = old, False
            self.assertTrue(d["stopped"])
            self.assertEqual(d["made"], [])
            self.assertEqual(list((t / "dst").iterdir()), [])


def other_disk(*folders):
    """os.rename as if each of folders were on another disk than the rest (EXDEV), so moves from or into them copy"""
    real = os.rename
    folders = [Path(f) for f in folders]

    def fake(src, dst, *a, **k):
        def on(p):
            return any(f == Path(p) or f in Path(p).parents for f in folders)
        if on(src) != on(dst):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real(src, dst, *a, **k)
    return mock.patch.object(os, "rename", fake)


def names(folder):
    return sorted(p.name for p in Path(folder).iterdir())


class Partway(unittest.TestCase):
    """What fails or is cut short leaves nothing that looks finished, and what was done before it can be undone"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name).resolve()
        self.src, self.dst = t / "src", t / "dst"
        self.src.mkdir(); self.dst.mkdir()
        (self.src / "first.txt").write_text("first")
        fsops._stop = False

    def tearDown(self):
        for root, dirs, _ in os.walk(self.tmp.name):      # read-only folders the tests made
            for d in dirs:
                p = os.path.join(root, d)
                if not os.path.islink(p):
                    os.chmod(p, 0o755)
        self.tmp.cleanup()

    def test_a_link_renamed_to_its_targets_name_is_refused(self):
        (self.src / "report-v1.txt").write_text("the only copy")
        os.symlink("report-v1.txt", self.src / "report.txt")
        with self.assertRaises(fsops.Refused):
            fsops.rename(self.src / "report.txt", "report-v1.txt")
        # Its case alone differing from the target's isn't a change of case either
        os.symlink("report-v1.txt", self.src / "Report-V1.txt")
        with self.assertRaises(fsops.Refused):
            fsops.rename(self.src / "Report-V1.txt", "report-v1.txt")
        self.assertEqual((self.src / "report-v1.txt").read_text(), "the only copy")
        self.assertFalse((self.src / "report-v1.txt").is_symlink())

    def test_a_folder_with_a_fifo_leaves_nothing_and_what_was_copied_has_undo(self):
        d = self.src / "d"
        d.mkdir(); (d / "a").write_text("a"); os.mkfifo(d / "pipe"); (d / "z").write_text("z")
        r = fsops.copy([self.src / "first.txt", d], self.dst)
        self.assertEqual(r["made"], [str(self.dst / "first.txt")])
        self.assertIn("pipe", r["error"])
        self.assertEqual(names(self.dst), ["first.txt"])          # no d, no hidden part
        # Nothing made at all: refused, as before
        with self.assertRaises(fsops.Refused):
            fsops.copy([d], self.dst)
        self.assertEqual(names(self.dst), ["first.txt"])

    def test_a_full_disk_on_a_move_across_disks_keeps_the_first_and_its_undo(self):
        big = self.src / "big"
        big.mkdir(); (big / "one").write_text("1"); (big / "two").write_text("2")
        real = fsops._copy_file

        def full(src, dst, prog, fo=None):
            if src.name == "two":
                if fo:
                    fo.close()
                if os.path.lexists(dst):
                    os.unlink(dst)
                raise OSError(errno.ENOSPC, "No space left on device")
            return real(src, dst, prog, fo)
        with other_disk(self.dst), mock.patch.object(fsops, "_copy_file", full):
            r = fsops.move([self.src / "first.txt", big], self.dst)
            self.assertEqual(r["moved"], [[str(self.dst / "first.txt"), str(self.src / "first.txt")]])
            self.assertIn("No space", r["error"])
            self.assertEqual(names(self.dst), ["first.txt"])
            self.assertEqual(names(big), ["one", "two"])          # the original that failed is whole
            back = fsops.move_back(r["moved"])
        self.assertEqual(back["left"], [])
        self.assertEqual((self.src / "first.txt").read_text(), "first")
        self.assertEqual(names(self.dst), [])

    @unittest.skipIf(os.geteuid() == 0, "root writes anywhere")
    def test_a_refused_second_on_one_disk_keeps_the_first_and_its_undo(self):
        locked = self.src / "locked"
        locked.mkdir(); (locked / "x.txt").write_text("x"); os.chmod(locked, 0o555)
        r = fsops.move([self.src / "first.txt", locked / "x.txt"], self.dst)
        self.assertEqual(len(r["moved"]), 1)
        self.assertIn("Permission denied", r["error"])
        fsops.move_back(r["moved"])
        self.assertTrue((self.src / "first.txt").exists())

    def test_a_move_across_disks_with_a_read_only_folder_goes_whole_and_back(self):
        mod = self.src / "mod"
        (mod / "ro").mkdir(parents=True); (mod / "ro" / "go.mod").write_text("module x")
        os.chmod(mod / "ro", 0o555)
        with other_disk(self.dst):
            r = fsops.move([mod], self.dst)
            self.assertNotIn("error", r)
            self.assertFalse(os.path.lexists(mod))
            self.assertEqual((self.dst / "mod" / "ro" / "go.mod").read_text(), "module x")
            back = fsops.move_back(r["moved"])
        self.assertEqual(back["left"], [])
        self.assertEqual((mod / "ro" / "go.mod").read_text(), "module x")
        self.assertEqual(names(self.dst), [])

    def test_an_original_changed_while_it_was_copied_stays(self):
        """Saved into during a long move: neither the change nor a new file is in the copy (#6171)"""
        work = self.src / "work"
        work.mkdir(); (work / "a").write_text("1"); (work / "b").write_text("2"); (work / "link").symlink_to("a")

        def saved(done, total, name):
            if name == "b":
                (work / "a").write_text("edited")
                (work / "new").write_text("new")
        with other_disk(self.dst), mock.patch.object(fsops, "TICK", 0):
            with self.assertRaises(fsops.Refused) as e:
                fsops.move([work], self.dst, saved)
            self.assertIn("the original stays too: 2 files in it were changed", str(e.exception))
            self.assertEqual(names(work), ["a", "b", "link", "new"])
            self.assertEqual((work / "a").read_text(), "edited")
            self.assertEqual((self.dst / "work/a").read_text(), "1")
            r = fsops.move([work], self.dst)   # nobody saves: it goes
        self.assertEqual(r["moved"], [[str(self.dst / "work (2)"), str(work)]])
        self.assertFalse(work.exists())

    def test_a_failed_move_back_across_disks_leaves_nothing_at_the_old_place(self):
        with other_disk(self.dst):
            r = fsops.move([self.src / "first.txt"], self.dst)

            def broken(src, dst, prog, fo=None):
                if fo:
                    fo.close()
                if os.path.lexists(dst):
                    os.unlink(dst)
                raise OSError(errno.EIO, "Input/output error")
            with mock.patch.object(fsops, "_copy_file", broken):
                back = fsops.move_back(r["moved"])
        self.assertEqual(back["left"], ["first.txt"])
        self.assertIn("Input/output error", back["why"])
        self.assertEqual(back["partly"], [str(self.src)])
        self.assertEqual(names(self.src), [])
        self.assertEqual((self.dst / "first.txt").read_text(), "first")

    def test_a_move_back_across_disks_tells_how_far_and_stops_with_the_rest(self):
        for n in ("second.txt", "third.txt"):
            (self.src / n).write_text(n)
        with other_disk(self.dst), mock.patch.object(fsops, "TICK", 0):
            r = fsops.move([self.src / n for n in ("first.txt", "second.txt", "third.txt")], self.dst)
            told = []

            def report(done, total, name):
                told.append((done, total, name))
                fsops._stop = name == "second.txt"
            back = fsops.move_back(r["moved"], report)       # the last first: stopped in the second
            fsops._stop = False
            self.assertEqual([t[2] for t in told], ["third.txt", "second.txt"])
            self.assertTrue(back["stopped"])
            self.assertEqual(back["rest"], r["moved"][:2])
            self.assertEqual(names(self.src), ["third.txt"])
            self.assertEqual(names(self.dst), ["first.txt", "second.txt"])
            self.assertEqual(fsops.move_back(back["rest"])["left"], [])
        self.assertEqual(names(self.src), ["first.txt", "second.txt", "third.txt"])
        self.assertEqual(names(self.dst), [])

    def test_a_stop_that_leaves_something_says_so(self):
        """drivecopy.py on a Stop, when what it wrote on the drive can't all be taken away"""
        (self.src / "second.txt").write_text("second")
        with other_disk(self.dst):
            r = fsops.move([self.src / "first.txt", self.src / "second.txt"], self.dst)

            def leaves(*a):
                fsops._stop = True
                raise fsops.Refused("second.txt wasn't copied whole.")
            with mock.patch.object(fsops, "_copy_in", leaves):
                back = fsops.move_back(r["moved"])
        fsops._stop = False
        self.assertTrue(back["stopped"])
        self.assertEqual((back["why"], back["partly"]), ("second.txt wasn't copied whole.", [str(self.src)]))
        self.assertEqual(back["rest"], r["moved"])
        done = cli.moved_back(back)
        self.assertEqual((done["error"], len(done["undo"])), ("second.txt wasn't copied whole.", 6))

    def test_a_move_back_says_what_stays_behind(self):
        with other_disk(self.dst):
            r = fsops.move([self.src / "first.txt"], self.dst)
            with mock.patch.object(fsops, "remove", side_effect=OSError(errno.EACCES, "Permission denied")):
                back = cli.moved_back(fsops.move_back(r["moved"]))
        self.assertEqual(back["left"], [])
        self.assertIn("was moved back, but not all of it could be removed", back["error"])
        self.assertEqual((self.src / "first.txt").read_text(), "first")

    def test_a_move_back_keeps_its_order_across_disks(self):
        """A folder renamed, then a file in it moved to another disk: the file has to be back before the folder's name is"""
        old, new = self.src / "old", self.src / "new"
        old.mkdir(); (old / "f").write_text("f")
        with other_disk(self.dst):
            pairs = fsops.rename(old, "new")["moved"] + fsops.move([new / "f"], self.dst)["moved"]
            self.assertEqual(fsops.move_back(pairs)["left"], [])
        self.assertEqual((old / "f").read_text(), "f")

    def test_remove_takes_read_only_folders(self):
        t = self.src / "t"
        (t / "a" / "b").mkdir(parents=True); (t / "a" / "b" / "f").write_text("f")
        os.symlink(self.src, t / "a" / "out")                    # a link out isn't followed, nor made writable
        os.chmod(t / "a" / "b", 0o500); os.chmod(t / "a", 0o500)
        mode = stat.S_IMODE(self.src.stat().st_mode)
        fsops.remove(t)
        self.assertFalse(os.path.lexists(t))
        self.assertEqual(stat.S_IMODE(self.src.stat().st_mode), mode)


SLOW = """import sys, time
sys.path.insert(0, {lib!r})
import fsops
fsops.CHUNK = 4096
add = fsops.Progress.add
def slow(self, n, name):
    time.sleep(0.01)
    add(self, n, name)
fsops.Progress.add = slow
import runpy
sys.argv = [{cli!r}] + sys.argv[1:]
runpy.run_path({cli!r}, run_name="__main__")
"""


class Killed(unittest.TestCase):
    def test_a_copy_under_way_has_only_a_hidden_part_and_outlives_its_window(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "src").mkdir(); (t / "dst").mkdir()
            data = os.urandom(4096 * 150)                       # 150 slow chunks: ~1.5 s
            (t / "src" / "video.mkv").write_bytes(data)
            (t / "slow.py").write_text(SLOW.format(lib=str(HERE), cli=str(HERE / "cli.py")))
            env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
            env["HOME"] = str(t)
            p = subprocess.Popen([sys.executable, "-I", str(t / "slow.py"), "copy", "--into", str(t / "dst"),
                                  str(t / "src" / "video.mkv")], stdout=subprocess.PIPE, env=env)
            self.assertIn(b"progress", p.stdout.readline())
            under_way = names(t / "dst")
            self.assertEqual(len(under_way), 1)
            self.assertTrue(under_way[0].startswith(".video.mkv.") and under_way[0].endswith(".part"), under_way)
            # The window closes: its Process kills the helper, and its end of the pipe goes
            p.send_signal(signal.SIGKILL)
            p.stdout.close()
            p.wait()
            deadline = time.monotonic() + 20
            while names(t / "dst") != ["video.mkv"] and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertEqual(names(t / "dst"), ["video.mkv"])
            self.assertEqual((t / "dst" / "video.mkv").read_bytes(), data)

    def test_a_failure_after_its_window_closed_is_notified(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "src/a").mkdir(parents=True); (t / "dst").mkdir(); (t / "bin").mkdir()
            (t / "src/a/1").write_bytes(b"x" * 4096 * 60)
            os.mkfifo(t / "src/a/2")                            # can't be copied: it fails at its end
            (t / "bin/notify-send").write_text(f'#!/bin/bash\nprintf "%s|" "$@" > "{t}/told.tmp"; mv "{t}/told.tmp" "{t}/told"\n')
            (t / "bin/notify-send").chmod(0o755)
            (t / "slow.py").write_text(SLOW.format(lib=str(HERE), cli=str(HERE / "cli.py")))
            env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
            env.update(HOME=str(t), PATH=f"{t}/bin:{env['PATH']}")
            cmd = [sys.executable, "-I", str(t / "slow.py"), "copy", "--into", str(t / "dst"), str(t / "src/a")]
            run = subprocess.run(cmd, capture_output=True, env=env, text=True)
            self.assertEqual((run.returncode, run.stderr), (1, "2 isn't a file or a folder: it isn't copied.\n"))
            self.assertFalse((t / "told").exists())             # the window read it
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
            self.assertIn(b"progress", p.stdout.readline())
            p.send_signal(signal.SIGKILL)
            p.stdout.close()
            p.wait()
            deadline = time.monotonic() + 20
            while not (t / "told").exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertIn("Not copied whole|2 isn't a file or a folder: it isn't copied.|", (t / "told").read_text())
            # Closed while nothing is told (every file is looked up at the end): the failure is the first to find out
            (t / "told").unlink()
            (t / "late.py").write_text(f"""import runpy, sys, time
sys.path.insert(0, {str(HERE)!r})
import fsops
def copy(paths, into, report):
    report(1, 2, "x")
    time.sleep(1)
    raise fsops.Refused("1 of 2 files didn't arrive")
fsops.copy = copy
runpy.run_path({str(HERE / "cli.py")!r}, run_name="__main__")
""")
            p = subprocess.Popen([*cmd[:2], str(t / "late.py"), *cmd[3:]], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
            self.assertIn(b"progress", p.stdout.readline())
            p.send_signal(signal.SIGKILL)
            p.stdout.close(); p.stderr.close()
            p.wait()
            deadline = time.monotonic() + 10
            while not (t / "told").exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertIn("1 of 2 files didn't arrive", (t / "told").read_text())

    def test_stop_reaches_the_detached_copy(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "src").mkdir(); (t / "dst").mkdir()
            (t / "src" / "video.mkv").write_bytes(b"x" * 4096 * 300)
            (t / "slow.py").write_text(SLOW.format(lib=str(HERE), cli=str(HERE / "cli.py")))
            env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
            env["HOME"] = str(t)
            p = subprocess.Popen([sys.executable, "-I", str(t / "slow.py"), "copy", "--into", str(t / "dst"),
                                  str(t / "src" / "video.mkv")], stdout=subprocess.PIPE, env=env, text=True)
            self.assertIn("progress", p.stdout.readline())
            p.send_signal(signal.SIGTERM)
            out, _ = p.communicate(timeout=20)
            self.assertEqual(p.returncode, 0)
            self.assertTrue(json.loads(out.strip().splitlines()[-1])["stopped"])
            self.assertEqual(names(t / "dst"), [])


if __name__ == "__main__":
    unittest.main()
