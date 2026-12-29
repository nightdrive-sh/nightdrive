#!/usr/bin/env python3
"""A folder's list is right after a burst of changes (#6176): `.github/ci/check.py --test
plugins/files/app/folder_missed_test.py`. Sixteen pictures trashed at once stayed in the list until Files was closed.
Qt's FolderListModel loses a change told between two of its thread's reads: FileInfoThread::dirChanged() only wakes
the thread, which isn't waiting yet, and nothing says that another read is due. So lib/listing.py, whose watch keeps
every change, tells the names that came and went, and Folder.qml reads again when its rows don't have them so.

Folder.qml runs in Quickshell (offscreen), on one core and with the reading thread at the lowest priority: the window's
own then always gets in between the two reads, which on the desk is a matter of luck. And a disk that goes and comes back
under the folder on show (a tmpfs, in namespaces of the test's own) has its new files, and is watched again, as a folder
deleted and made anew is."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEPT, MOVED, ROUNDS = 300, 16, 10

# Moves the pictures out of the folder or back, a millisecond apart: about what a read of it takes
MOVE = """
import os, sys, time
tasks = "/proc/%d/task/" % os.getppid()
readers = [int(t) for t in os.listdir(tasks) if open(tasks + t + "/comm").read() == "FileInfoThread\\n"]
assert readers, "Qt's reading thread has another name"
for t in readers:
    os.sched_setscheduler(t, os.SCHED_IDLE, os.sched_param(0))
a, b = sys.argv[1:]
for n in sorted(os.listdir(a)):
    if n.startswith("IMG"):
        os.rename(os.path.join(a, n), os.path.join(b, n))
        time.sleep(0.001)
"""

BURSTS = """
import QtQuick
import Quickshell
import Quickshell.Io
import "app" as A
ShellRoot {
    id: root
    property int round: 0
    property bool out: false
    property real since: 0
    A.Folder { id: f; path: "%(dir)s" }
    function right() { return f.rows.length === %(kept)d + (out ? 0 : %(moved)d) }
    Process {
        id: act
        onExited: code => { if (code) { console.warn("WRONG: no move"); Qt.quit() } root.since = Date.now(); look.start() }
    }
    function go() {
        out = !out
        act.command = ["python3", "-I", "%(move)s"].concat(out ? ["%(dir)s", "%(away)s"] : ["%(away)s", "%(dir)s"])
        act.running = true
    }
    // The first read, and the helper's watch, which is there once it has said its first line
    Timer { running: true; repeat: true; interval: 100; onTriggered: if (f.extraPath && root.right()) { stop(); root.go() } }
    Timer {
        id: look
        repeat: true; interval: 100
        onTriggered: {
            const took = Date.now() - root.since
            if (took < 400) return                  // a read that is still to come
            if (!root.right()) {
                if (took > 6000) { console.warn("WRONG in round " + root.round + ": " + f.rows.length + " rows"); Qt.quit() }
                return
            }
            stop()
            if (++root.round === %(rounds)d) { console.warn("RIGHT"); Qt.quit() } else root.go()
        }
    }
}
"""

# [what the list has, then]
STEPS = """
import QtQuick
import Quickshell
import Quickshell.Io
import "app" as A
ShellRoot {
    id: root
    property int at: 0
    A.Folder { id: f; path: "%(first)s" }
    function names() { return f.readPath === f.path ? f.rows.map(r => r.name).join("|") : "-" }
    Process { id: act }
    function sh(line) { act.command = ["sh", "-ec", line]; act.running = true }
    property var steps: [%(steps)s]
    Timer {
        running: true; repeat: true; interval: 50
        onTriggered: if (root.at < root.steps.length && !act.running && root.names() === root.steps[root.at][0]) root.steps[root.at++][1]()
    }
    Timer { running: true; interval: 15000; onTriggered: { console.warn("WRONG at step " + root.at + ": " + root.names()); Qt.quit() } }
}
"""
END = """["%s", () => { console.warn("RIGHT"); Qt.quit() }],"""
# The disk goes, comes back with other files, and one more is made on it; then one is mounted on a folder stepped into
DISK = """
        ["old", () => sh("umount '%(mnt)s'")],
        ["under", () => sh("mount -t tmpfs none '%(mnt)s'; touch '%(mnt)s/new'")],
        ["new", () => sh("sleep 1; touch '%(mnt)s/later'")],
        ["later|new", () => sh("rm '%(mnt)s/new'")],
        ["later", () => f.path = "%(top)s"],
        ["mnt|plain", () => f.path = "%(top)s/plain"],
        ["here", () => sh("mount -t tmpfs none '%(top)s/plain'; touch '%(top)s/plain/there'")],
""" + END % "there"
# Made anew by another program, as a build or a sync does: at once, by a rename, after a while, and with Files' own change
ANEW = """
        ["old", () => sh("rm -r '%(dir)s'; mkdir '%(dir)s'; touch '%(dir)s/new'")],
        ["new", () => sh("mkdir '%(dir)s2'; touch '%(dir)s2/other'; mv '%(dir)s' '%(dir)s1'; mv '%(dir)s2' '%(dir)s'")],
        ["other", () => sh("sleep 0.5; touch '%(dir)s/more'")],
        ["more|other", () => sh("mv '%(dir)s' '%(dir)s3'")],
        ["", () => sh("sleep 1; mv '%(dir)s3' '%(dir)s'")],
        ["more|other", () => sh("rm '%(dir)s/other'")],
""" + END % "more"
# Into the folder from one that listing.py lists (a name not UTF-8 here, a network drive's as a rule); then many go at
# once, one comes, one is written in place, and the rest go
AFTER_HELPER = """
        ["odd", () => f.path = "%(dir)s"],
        ["1|2|3|4|5|kept", () => sh("cd '%(dir)s'; rm 1 2 3 4 5")],
        ["kept", () => sh("touch '%(dir)s/new'")],
        ["kept|new", () => { f.path = "%(raw)s" }],
        ["odd", () => f.path = "%(dir)s"],
        ["kept|new", () => sh("rm '%(dir)s/kept'")],
        ["new", () => sh("rm '%(dir)s/new'")],
""" + END % ""
IN_NAMESPACE = ["unshare", "-Urm", "sh", "-ec", 'touch "$0/under"; mount -t tmpfs none "$0"; touch "$0/old"; exec "$@"']


def namespaces():
    try:
        return subprocess.run(["unshare", "-Urm", "mount", "-t", "tmpfs", "none", "/mnt"], capture_output=True).returncode == 0
    except OSError:
        return False


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Missed(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="files-missed-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def said(self, text, within=(), **how):
        shell = self.tmp / "shell"
        shell.mkdir()
        # As Quickshell has the app: its singletons (Mounts) work, and ../lib is beside it
        (shell / "app").symlink_to(HERE)
        (shell / "lib").symlink_to(HERE.parent / "lib")
        (shell / "shell.qml").write_text(text)
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_CACHE_HOME=str(self.tmp / "cache"))
        run = subprocess.run([*within, "qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=90, **how)
        said = [line for line in (run.stdout + run.stderr).splitlines() if "unresolvable import" not in line]
        self.assertTrue(any("RIGHT" in line for line in said), "\n".join(said))

    def test_pictures_moved_out_and_back(self):
        folder, away, move = self.tmp / "d", self.tmp / "away", self.tmp / "move.py"
        folder.mkdir()
        away.mkdir()
        move.write_text(MOVE)
        for i in range(KEPT):
            (folder / f"kept {i}").touch()
        for i in range(MOVED):
            (folder / f"IMG_{i}.jpeg").touch()
        core = {max(os.sched_getaffinity(0))}
        self.said(BURSTS % {"dir": folder, "away": away, "move": move, "kept": KEPT, "moved": MOVED,
                            "rounds": ROUNDS}, preexec_fn=lambda: os.sched_setaffinity(0, core))

    @unittest.skipUnless(namespaces(), "needs user namespaces (unshare -Urm)")
    def test_a_disk_that_goes_and_comes_back(self):
        top = self.tmp / "top"
        (top / "mnt").mkdir(parents=True)
        (top / "plain").mkdir()
        (top / "plain/here").touch()
        self.said(STEPS % {"first": top / "mnt", "steps": DISK % {"mnt": top / "mnt", "top": top}}, [*IN_NAMESPACE, str(top / "mnt")])

    def test_a_folder_made_anew(self):
        folder = self.tmp / "d"
        folder.mkdir()
        (folder / "old").touch()
        self.said(STEPS % {"first": folder, "steps": ANEW % {"dir": folder}})

    def test_a_folder_entered_from_one_the_helper_lists(self):
        folder, raw = self.tmp / "d", os.fsencode(self.tmp) + b"/r\xe4"
        folder.mkdir()
        os.mkdir(raw)
        Path(os.fsdecode(raw), "odd").touch()
        for n in (*"12345", "kept"):
            (folder / n).touch()
        in_js = f"{self.tmp}/r\\udce4"
        self.said(STEPS % {"first": in_js, "steps": AFTER_HELPER % {"dir": folder, "raw": in_js}})


if __name__ == "__main__":
    sys.exit(unittest.main())
