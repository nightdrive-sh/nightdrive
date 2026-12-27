#!/usr/bin/env python3
"""A kit app lives through its files being rewritten under it (AppReload, reload_watch.py, #3821), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/quickshell/kit/reload_sandbox_test.py
    nightdrive sandbox exec python3 nightdrive/config/quickshell/kit/reload_sandbox_test.py --compare

A copy of Files runs from a folder of its own, and a change is written into it as a checkout, `git apply` or
`nightdrive update` can write one: file by file, each replaced (unlinked, then made again) and torn (half of it, a
moment, the rest), shell.qml first and using a component that comes last. With AppReload the window reloads once, after
the last file, on the new code: no failed reload (each of which is Quickshell's "Config reload failed" popup), and it
never goes. A git command still holding its index.lock is waited for. --compare prints the same change without
AppReload too, Quickshell's own watcher reloading on each write: the repro.

It starts Quickshell windows, so it runs only inside the sandbox's container, never on a desktop someone uses (a failed
reload's popup isn't kept on a test screen): elsewhere it skips itself. Each copy is closed by its pid, as its path is
its own but the app's name isn't.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
APP = "files"
TITLE = "Files"
GAP, TEAR = 0.05, 0.03          # between files; between a file's two halves
SETTLE = 4                      # seconds after the last write before the outcome is read
PROBE = ('    Probe3821 { id: probe3821 }\n'
         '    IpcHandler { target: "probe3821"; function version(): string { return probe3821.version } }\n')


def read(path):
    with open(path) as f:
        return f.read()


def save(path, text):
    with open(path, "w") as f:
        f.write(text)


def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def copy(fix):
    """A Files of its own: plugins/files and config/quickshell (its kit and the files it links), without AppReload
    unless fix"""
    root = tempfile.mkdtemp(prefix="reload3821-")
    for part in (f"plugins/{APP}", "config/quickshell"):
        shutil.copytree(os.path.join(REPO, part), os.path.join(root, part), symlinks=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*_test.py"))
    shell = os.path.join(root, "plugins", APP, "app", "shell.qml")
    src = read(shell)
    if not fix:
        src = src.replace("    AppReload {}\n", "")
    save(shell, src)
    return root, os.path.join(root, "plugins", APP, "app")


def change(app):
    """(path, new text) in the order written: shell.qml first, using Probe3821 that comes last, and between them
    every other file of the app and the kit with a line more"""
    shell = os.path.join(app, "shell.qml")
    src = read(shell)
    i = src.rindex("}")
    out = [(shell, src[:i] + PROBE + "}\n")]
    for d in (app, os.path.join(app, "kit")):
        for n in sorted(os.listdir(d)):
            p = os.path.join(d, n)
            if n.endswith((".qml", ".js")) and n != "shell.qml" and not os.path.islink(p):
                out.append((p, read(p) + "\n// changed (#3821's test)\n"))
    out.append((os.path.join(app, "Probe3821.qml"),
                'import QtQuick\nQtObject { readonly property string version: "new" }\n'))
    return out


def write_torn(path, text):
    if os.path.exists(path):
        os.unlink(path)
    with open(path, "w") as f:
        f.write(text[: len(text) // 2])
        f.flush()
        time.sleep(TEAR)
        f.write(text[len(text) // 2:])


def windows(pid):
    out = sh("hyprctl", "-j", "clients").stdout
    return [c for c in json.loads(out or "[]") if c.get("pid") == pid and c.get("title") == TITLE]


def alive(pid):
    return os.path.exists(f"/proc/{pid}")


class Run:
    """Files started from its copy; its pid, its windows seen while the change is written, and its log"""

    def __init__(self, fix, git=False):
        self.root, self.app = copy(fix)
        if git:     # before the app starts, as a real checkout is: reload_watch.py looks for its repo once, at start
            subprocess.run(["git", "init", "-q", self.root], check=True)
        subprocess.Popen(["qs", "-p", self.app], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        self.pid = None
        for _ in range(100):
            self.pid = self.qs_pid()
            if self.pid and windows(self.pid):
                break
            time.sleep(0.1)
        self.seen, self._watching = [], False

    def qs_pid(self):
        for line in sh("qs", "list", "-p", self.app).stdout.splitlines():
            if "Process ID" in line:
                return int(line.split()[2])
        return None

    def watch(self):
        """Counts the window every 50 ms while the change is written: 0 is a moment without one, -1 no process"""
        self._watching = True

        def loop():
            while self._watching:
                self.seen.append(len(windows(self.pid)) if alive(self.pid) else -1)
                time.sleep(0.05)
        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()

    def outcome(self):
        self._watching = False
        self._thread.join()
        up = bool(self.pid) and alive(self.pid)
        log = sh("qs", "log", "-p", self.app).stdout if up else ""
        version = sh("qs", "ipc", "-p", self.app, "call", "probe3821", "version").stdout.strip() if up else ""
        return {
            "alive": up,
            "windows": len(windows(self.pid)) if up else 0,
            "never_without_window": all(n > 0 for n in self.seen),
            "code": "new" if version == "new" else "not the new",
            "reloads": log.count("Reloading configuration"),
            "failed": log.count("Failed to load configuration"),
        }

    def close(self):
        if self.pid and alive(self.pid):
            os.kill(self.pid, 15)
        shutil.rmtree(self.root, ignore_errors=True)


def scenario(fix, lock_for=0.0):
    """Writes the change into a running copy and returns what came of it. lock_for: a git index.lock held that long
    after the last write, as a checkout's still running"""
    run = Run(fix, git=lock_for > 0)
    try:
        if not run.pid:
            raise RuntimeError("Files' copy didn't start")
        lock = None
        if lock_for:
            lock = os.path.join(run.root, ".git", "index.lock")
            save(lock, "")
        run.watch()
        for path, text in change(run.app):
            write_torn(path, text)
            time.sleep(GAP)
        early = None
        if lock:
            os.utime(lock)      # however long the writes took, not old enough to pass for a crashed git's (LOCK_STALE)
            time.sleep(lock_for)
            early = sh("qs", "ipc", "-p", run.app, "call", "probe3821", "version").stdout.strip() == "new"
            os.unlink(lock)
        time.sleep(SETTLE)
        out = run.outcome()
        if lock:
            out["reloaded_while_locked"] = early
        return out
    finally:
        run.close()


@unittest.skipUnless(IN_SANDBOX, "starts Quickshell windows: only in the sandbox (nightdrive sandbox exec)")
class Reload(unittest.TestCase):
    def test_one_reload_on_the_new_code(self):
        out = scenario(fix=True)
        self.assertTrue(out["alive"], out)
        self.assertEqual(out["windows"], 1, out)
        self.assertTrue(out["never_without_window"], out)
        self.assertEqual(out["code"], "new", out)
        self.assertEqual(out["failed"], 0, out)        # no "Config reload failed" popup
        self.assertEqual(out["reloads"], 1, out)

    def test_waits_for_git(self):
        out = scenario(fix=True, lock_for=2.5)
        self.assertFalse(out["reloaded_while_locked"], out)
        self.assertEqual(out["code"], "new", out)
        self.assertEqual(out["failed"], 0, out)


if __name__ == "__main__":
    if "--compare" in sys.argv:
        if not IN_SANDBOX:
            sys.exit("only in the sandbox: nightdrive sandbox exec python3 …/reload_sandbox_test.py --compare")
        for fix in (False, True):
            print(("with AppReload:    " if fix else "Quickshell's own: "), json.dumps(scenario(fix)), flush=True)
    else:
        unittest.main()
