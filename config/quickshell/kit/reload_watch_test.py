#!/usr/bin/env python3
"""reload_watch.py: one "changed" per burst of writes, once quiet and no git command is writing (#3821). The window's
side (AppReload, a real reload) is reload_sandbox_test.py's, in the sandbox."""

import os
import select
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reload_watch  # noqa: E402

WATCH = os.path.join(HERE, "reload_watch.py")


def write(path, text="x\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


class Tree(unittest.TestCase):
    """An app's folder as the apps have it: its own QML, kit/ linked from elsewhere, Theme.qml linked alone"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.shared = os.path.join(t, "config", "quickshell")
        self.app = os.path.join(t, "plugins", "x", "app")
        write(os.path.join(self.shared, "kit", "AppRow.qml"))
        write(os.path.join(self.shared, "Theme.qml"))
        write(os.path.join(self.shared, "Bar.qml"))         # the desktop's own: not the app's
        write(os.path.join(self.app, "shell.qml"))
        write(os.path.join(self.app, "notes.txt"))
        os.symlink("../../../config/quickshell/kit", os.path.join(self.app, "kit"))
        os.symlink("../../../config/quickshell/Theme.qml", os.path.join(self.app, "Theme.qml"))
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            p.kill()
            p.wait()
            p.stdout.close()
        self.tmp.cleanup()

    def test_scan(self):
        dirs, files = reload_watch.scan(self.app)
        real = os.path.realpath
        self.assertIsNone(dirs[real(self.app)])
        self.assertIsNone(dirs[real(os.path.join(self.shared, "kit"))])
        self.assertEqual(dirs[real(self.shared)], {"Theme.qml"})
        self.assertEqual(sorted(os.path.basename(f) for f in files), ["AppRow.qml", "Theme.qml", "shell.qml"])

    def test_code(self):
        for name in ("shell.qml", "Format.js", "qmldir"):
            self.assertTrue(reload_watch.code(name), name)
        for name in (".shell.qml.swp", "notes.txt", "watch.py", "shell.qml~"):
            self.assertFalse(reload_watch.code(name), name)

    def test_git_lock(self):
        os.makedirs(os.path.join(self.tmp.name, ".git"))
        self.assertEqual(reload_watch.git_lock(self.app), os.path.join(self.tmp.name, ".git", "index.lock"))
        # A worktree: .git is a file pointing at its own git folder
        os.rmdir(os.path.join(self.tmp.name, ".git"))
        write(os.path.join(self.tmp.name, ".git"), "gitdir: /repo/.git/worktrees/w\n")
        self.assertEqual(reload_watch.git_lock(self.app), "/repo/.git/worktrees/w/index.lock")

    def start(self, since=0.0):
        p = subprocess.Popen([sys.executable, "-I", WATCH, self.app, str(since)], stdout=subprocess.PIPE, text=True)
        self.procs.append(p)
        time.sleep(0.3)         # its watches in place
        return p

    def lines(self, p, within):
        out, end = [], time.monotonic() + within
        while time.monotonic() < end:
            r, _, _ = select.select([p.stdout], [], [], max(0.0, end - time.monotonic()))
            if r:
                out.append(p.stdout.readline().strip())
        return out

    def test_burst_is_one_change(self):
        p = self.start()
        for i in range(8):      # replaced as a checkout does: unlinked, then made again
            path = os.path.join(self.app, "shell.qml")
            os.unlink(path)
            write(path, f"v{i}\n")
            write(os.path.join(self.shared, "kit", "AppRow.qml"), f"v{i}\n")
            time.sleep(0.1)
        self.assertEqual(self.lines(p, reload_watch.QUIET - 0.3), [])     # not while it's still being written
        self.assertEqual(self.lines(p, 1.5), ["changed"])

    def test_not_others(self):
        p = self.start()
        write(os.path.join(self.shared, "Bar.qml"), "y\n")       # the desktop's QML beside Theme.qml
        write(os.path.join(self.app, "notes.txt"), "y\n")
        write(os.path.join(self.app, ".shell.qml.swp"), "y\n")
        self.assertEqual(self.lines(p, reload_watch.QUIET + 0.7), [])
        write(os.path.join(self.app, "theme", "Theme.qml"), "y\n")  # but a folder made in the app's, and code in it
        write(os.path.join(self.app, "theme", "Theme.qml"), "z\n")
        self.assertEqual(self.lines(p, reload_watch.QUIET + 0.7), ["changed"])

    def test_waits_for_git(self):
        lock = os.path.join(self.tmp.name, ".git", "index.lock")
        write(lock, "")
        p = self.start()
        write(os.path.join(self.app, "shell.qml"), "y\n")
        self.assertEqual(self.lines(p, reload_watch.QUIET + 0.7), [])
        os.unlink(lock)
        self.assertEqual(self.lines(p, 1.0), ["changed"])

    def test_written_during_reload(self):
        # shell.qml written after the reload was asked for, before this watcher started: reloaded again
        p = self.start(since=time.time() - 5)
        self.assertEqual(self.lines(p, reload_watch.QUIET + 0.7), ["changed"])
        p = self.start(since=time.time() + 5)
        self.assertEqual(self.lines(p, reload_watch.QUIET + 0.7), [])


if __name__ == "__main__":
    unittest.main()
