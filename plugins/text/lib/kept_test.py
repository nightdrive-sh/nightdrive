#!/usr/bin/env python3
"""Tests for kept.py: the unsaved text a closed window keeps, files' and untitled docs' (⌘N, #4310) alike."""
import fcntl
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kept.py")


class KeptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {**os.environ, "XDG_STATE_HOME": self.tmp.name}
        self.folder = os.path.join(self.tmp.name, "nightdrive", "text", "unsaved")

    def tearDown(self):
        self.tmp.cleanup()

    def kept(self, cmd, entries=None, ids=(), owner=None):
        r = subprocess.run([sys.executable, "-I", SCRIPT, cmd, *(["--owner", str(owner)] if owner else []), *ids],
                           input=json.dumps(entries or []).encode(), capture_output=True, env=self.env, check=True)
        return json.loads(r.stdout) if cmd in ("list", "take") else None

    def window(self):
        """A process standing for a window: it has drafts until it is killed"""
        p = subprocess.Popen(["sleep", "60"])
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def test_files_and_untitled_stay_until_dropped(self):
        self.kept("keep", [{"path": "/tmp/a.txt", "text": "a", "base": "x"},
                           {"untitled": "Untitled", "dir": "/tmp", "text": "one", "base": "y"},
                           {"untitled": "Untitled 2", "dir": "/tmp", "text": "two", "base": "y"}])
        got = self.kept("list")
        self.assertEqual(sorted(k.get("path") or k["untitled"] for k in got), ["/tmp/a.txt", "Untitled", "Untitled 2"])
        self.assertEqual({k["untitled"]: k["text"] for k in got if "untitled" in k}, {"Untitled": "one", "Untitled 2": "two"})
        # Listed isn't opened: each stays until the window says it has it
        self.assertEqual(self.kept("list"), got)
        self.kept("drop", ids=[got[0]["id"]])
        self.assertEqual(self.kept("list"), got[1:])
        self.kept("drop", ids=[k["id"] for k in got])
        self.assertEqual(self.kept("list"), [])

    def test_the_same_untitled_kept_again_replaces_it(self):
        self.kept("keep", [{"id": "a.json", "untitled": "Untitled", "dir": "/tmp", "text": "old", "base": "y"}])
        self.kept("keep", [{"id": "a.json", "untitled": "Untitled", "dir": "/tmp", "text": "new", "base": "y"}])
        self.assertEqual([k["text"] for k in self.kept("list")], ["new"])

    def test_taken_stays_on_disk_and_is_one_windows_at_a_time(self):
        self.kept("keep", [{"id": "a.json", "path": "/tmp/a", "text": "a", "base": "x"}])
        first, second = self.window(), self.window()
        self.assertEqual([k["text"] for k in self.kept("take", owner=first.pid)], ["a"])
        self.assertEqual([k["text"] for k in self.kept("list")], ["a"])
        self.assertEqual(self.kept("take", owner=second.pid), [])
        # Its own again after a reload, the same process
        self.assertEqual([k["id"] for k in self.kept("take", owner=first.pid)], ["a.json"])
        # Another window's text of the same file is a draft of its own
        self.kept("keep", [{"id": "b.json", "path": "/tmp/a", "text": "b", "base": "x"}], owner=second.pid)
        self.assertEqual([k["text"] for k in self.kept("list")], ["a", "b"])
        first.kill()
        first.wait()
        self.assertEqual([k["text"] for k in self.kept("take", owner=second.pid)], ["a", "b"])

    def test_a_number_used_again_is_not_its_window(self):
        window = self.window()
        self.kept("keep", [{"id": "a.json", "path": "/tmp/a", "text": "a", "base": "x"}], owner=window.pid)
        name = os.path.join(self.folder, "a.json")
        with open(name) as f:
            entry = json.load(f)
        pid, start, boot = entry["owner"].split()
        entry["owner"] = f"{pid} {int(start) - 1} {boot}"
        with open(name, "w") as f:
            json.dump(entry, f)
        self.assertEqual(len(self.kept("take", owner=self.window().pid)), 1)

    def test_a_killed_windows_last_keep_does_not_replace_the_next_ones(self):
        self.kept("keep", [{"id": "a.json", "path": "/tmp/a", "text": "now", "base": "x"}], owner=self.window().pid)
        self.kept("keep", [{"id": "a.json", "path": "/tmp/a", "text": "late", "base": "x"}], owner=2 ** 22 + 1)
        self.assertEqual(sorted(k["text"] for k in self.kept("list")), ["late", "now"])

    def test_killed_or_cut_short_while_keeping_leaves_the_one_before(self):
        self.kept("keep", [{"id": "a.json", "path": "/tmp/a", "text": "before", "base": "x"}])
        new = json.dumps([{"id": "a.json", "path": "/tmp/a", "text": "x" * 4_000_000, "base": "x"}]).encode()
        cut = subprocess.run([sys.executable, "-I", SCRIPT, "keep"], input=new[:-9], env=self.env, capture_output=True)
        self.assertNotEqual(cut.returncode, 0)
        self.assertEqual([k["text"] for k in self.kept("list")], ["before"])
        # Killed with the new one half written beside it: stopped right before the rename
        code = ("import os, runpy, signal, sys; os.replace = lambda *a: os.kill(os.getpid(), signal.SIGKILL); "
                "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")
        dead = subprocess.run([sys.executable, "-I", "-c", code, SCRIPT, "keep"], input=new, env=self.env)
        self.assertEqual(dead.returncode, -signal.SIGKILL)
        self.assertIn("a.json.tmp", os.listdir(self.folder))
        self.assertEqual([k["text"] for k in self.kept("take", owner=self.window().pid)], ["before"])
        self.assertNotIn("a.json.tmp", os.listdir(self.folder))

    def test_a_full_disk_still_shows_them(self):
        self.kept("keep", [{"id": "a.json", "path": "/tmp/a", "text": "a", "base": "x"}])
        code = ("import os, runpy, sys\ndef full(*a): raise OSError(28, 'No space left on device')\nos.replace = full\n"
                "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")
        r = subprocess.run([sys.executable, "-I", "-c", code, SCRIPT, "take", "--owner", str(os.getpid())],
                           capture_output=True, env=self.env, check=True)
        self.assertEqual([k["text"] for k in json.loads(r.stdout)], ["a"])

    def test_one_at_a_time(self):
        self.kept("keep", [{"id": "a.json", "path": "/tmp/a", "text": "a", "base": "x"}])
        with open(os.path.join(self.folder, ".lock")) as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaises(subprocess.TimeoutExpired):
                subprocess.run([sys.executable, "-I", SCRIPT, "take", "--owner", str(os.getpid())], env=self.env,
                               capture_output=True, timeout=1)

    def test_only_the_user_can_read_them(self):
        folder = os.path.join(self.tmp.name, "nightdrive", "text", "unsaved")
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        os.makedirs(folder)                              # as the first version left it, 0755
        entry = {"path": "/tmp/.env", "text": "KEY", "base": "x"}
        self.kept("keep", [entry])
        self.assertEqual(stat.S_IMODE(os.stat(folder).st_mode), 0o700)
        entry["id"] = self.kept("list")[0]["id"]
        name = os.path.join(folder, entry["id"])
        self.assertEqual(stat.S_IMODE(os.stat(name).st_mode), 0o600)
        with open(name + ".tmp", "w"):                   # left by a crash, 0644
            pass
        self.kept("keep", [entry])
        self.assertEqual(stat.S_IMODE(os.stat(name).st_mode), 0o600)

    def test_drop_stays_in_its_folder(self):
        other = os.path.join(self.tmp.name, "nightdrive", "text", "other.json")
        self.kept("keep", [{"path": "/tmp/a", "text": "a", "base": "x"}])
        with open(other, "w"):
            pass
        self.kept("drop", ids=["../other.json"])
        self.assertTrue(os.path.exists(other))


if __name__ == "__main__":
    unittest.main()
