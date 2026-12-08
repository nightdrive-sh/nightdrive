#!/usr/bin/env python3
"""What the window makes of the recorder command's answers (Store.qml, #4785):
`.github/ci/check.py --test plugins/recorder/app/store_test.py`.

A save without a transcription (off, or Voxtype not installed) is told as saved, not as "Nothing was heard"; a silent
one still is. A transcription's reply has a state of its own (queued, cancelled), which isn't the recording's: the
window stays idle. The real Store runs in Quickshell offscreen over a stand-in for bin/recorder."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# One command's canned answer for each step of the shell below
RECORDER = r'''#!/bin/sh
case "$1 $2" in
  "save plain")  echo '{"state": "idle", "saved": {"name": "a"}}' ;;
  "save job")    echo '{"state": "idle", "saved": {"name": "b"}, "transcribing": {"name": "b", "state": "queued"}}' ;;
  "save silent") echo '{"state": "idle", "saved": null}' ;;
  "transcribe --cancel") echo '{"name": "a", "state": "cancelled"}' ;;
  transcribe*)   echo '{"name": "a", "state": "queued"}' ;;
  record*)       echo '{"state": "recording", "name": "c", "mic": "", "elapsed": 1}' ;;
  status*)       sleep 60 ;;   # only the commands' own answers count here
  list*)         echo '{"folder": "/tmp", "recordings": []}' ;;
  transcriptions*) echo '{"jobs": []}' ;;
  *)             echo '{}' ;;
esac
'''

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    id: root
    property var log: []
    property var steps: [["save", "plain"], ["save", "job"], ["save", "silent"], ["transcribe"], ["cancel"], ["record"]]
    property var said: []
    Store {
        id: store
        onSaved: name => root.said.push("saved " + name)
        onFailed: text => root.said.push("failed " + text)
        onStateChanged: root.said.push("state " + state)
        onBusyChanged: if (!busy) Qt.callLater(root.next)
    }
    property int at: -1
    function next() {
        if (at >= 0) log.push(said)
        said = []
        if (++at >= steps.length) { console.warn("RESULT " + JSON.stringify(log)); Qt.quit(); return }
        const s = steps[at]
        if (s[0] === "transcribe") store.transcribe("a")
        else if (s[0] === "cancel") store.cancelTranscript("a")
        else if (s[0] === "record") store.record()
        else store.run(s)
    }
    Component.onCompleted: next()
    Timer { running: true; interval: 20000; onTriggered: Qt.quit() }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class StoreAnswers(unittest.TestCase):
    def test_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, command = Path(tmp) / "app", Path(tmp) / "bin/recorder"
            app.mkdir()
            command.parent.mkdir()
            for name in ("Store.qml", "Reader.qml"):
                (app / name).symlink_to(HERE / name)
            (app / "shell.qml").write_text(SHELL)
            command.write_text(RECORDER)
            command.chmod(0o755)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\[.*\])", log)
        self.assertTrue(found, "Store didn't run:\n" + log)
        plain, job, silent, transcribe, cancel, record = json.loads(found.group(1))
        self.assertEqual(plain, ["saved a"])
        self.assertEqual(job, ["saved b"])
        self.assertEqual(silent, ["failed Nothing was heard, so nothing was saved."])
        self.assertEqual(transcribe, [], "a queued transcription isn't the recording's state")
        self.assertEqual(cancel, [], "nor a cancelled one")
        self.assertEqual(record, ["state recording"])


if __name__ == "__main__":
    unittest.main()
