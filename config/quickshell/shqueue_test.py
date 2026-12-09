#!/usr/bin/env python3
"""ShQueue runs every command given to it, one at a time and in order (#4755): three quick changes to a setting used to
run only the first and the last, as a Process's command set twice while it ran kept only the second.

ShQueue.qml runs in Quickshell (offscreen), beside a shell.qml that gives it the commands."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
ShellRoot {
    property var seen: []
    ShQueue {
        id: q
        onDone: (job, text, code) => {
            seen.push({ job: job, text: text.trim(), code: code })
            // a run from done waits its turn too, after those already queued
            if (job === "c") q.run(["sh", "-c", "echo d >> \\"$LOG\\"; echo dd"], "d", { LOG: "%(log)s" })
            if (job === "d") { console.warn("RESULT " + JSON.stringify({ seen: seen })); Qt.quit() }
        }
    }
    Timer {
        running: true; interval: 1
        onTriggered: {
            // the first is slow, so the others are given while it runs
            q.run(["sh", "-c", "sleep 0.3; echo a >> \\"$LOG\\"; echo out-a"], "a", { LOG: "%(log)s" })
            q.run(["sh", "-c", "echo b >> \\"$LOG\\"; echo oops >&2; exit 3"], "b", { LOG: "%(log)s" })
            q.run(["sh", "-c", "echo c >> \\"$LOG\\""], "c", { LOG: "%(log)s" })
        }
    }
    Timer { running: true; interval: 10000; onTriggered: { console.warn("RESULT " + JSON.stringify({ seen: seen, timeout: true })); Qt.quit() } }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Queue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "log"
            shutil.copy(HERE / "ShQueue.qml", Path(tmp) / "ShQueue.qml")
            (Path(tmp) / "shell.qml").write_text(RUNNER % {"log": log})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(Path(tmp) / "shell.qml")], env=env,
                                 capture_output=True, text=True, timeout=30)
            cls.ran = log.read_text().split() if log.exists() else []
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        if not found:
            raise AssertionError("ShQueue didn't run:\n" + run.stdout + run.stderr)
        cls.out = json.loads(found.group(1))

    def test_all_run_in_order(self):
        self.assertEqual(self.ran, ["a", "b", "c", "d"])
        self.assertNotIn("timeout", self.out)

    def test_each_job_gets_its_own_output(self):
        seen = {s["job"]: s for s in self.out["seen"]}
        self.assertEqual([s["job"] for s in self.out["seen"]], ["a", "b", "c", "d"])
        self.assertEqual((seen["a"]["text"], seen["a"]["code"]), ("out-a", 0))
        self.assertEqual((seen["b"]["text"], seen["b"]["code"]), ("oops", 3))   # stderr is in it
        self.assertEqual((seen["c"]["text"], seen["c"]["code"]), ("", 0))
        self.assertEqual(seen["d"]["text"], "dd")


# Sh.reread() while a read runs: that read began before a change and its answer is dropped; one more read follows
REREAD = """
import QtQuick
import Quickshell
ShellRoot {
    property var got: []
    Sh {
        id: read
        script: 'sleep 0.3; cat "%(file)s"'
        onResult: text => got.push(text.trim())
    }
    Timer {
        running: true; interval: 1
        onTriggered: { read.running = true; later.start() }
    }
    Timer {
        id: later; interval: 100
        onTriggered: { Quickshell.execDetached(["sh", "-c", "echo new > '%(file)s'"]); read.reread(); end.start() }
    }
    Timer { id: end; interval: 1500; onTriggered: { console.warn("RESULT " + JSON.stringify({ got: got })); Qt.quit() } }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Reread(unittest.TestCase):
    def test_stale_answer_dropped(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "value"
            f.write_text("old\n")
            shutil.copy(HERE / "Sh.qml", Path(tmp) / "Sh.qml")
            (Path(tmp) / "shell.qml").write_text(REREAD % {"file": f})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(Path(tmp) / "shell.qml")], env=env,
                                 capture_output=True, text=True, timeout=30)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        self.assertEqual(json.loads(found.group(1))["got"], ["new"])


if __name__ == "__main__":
    unittest.main()
