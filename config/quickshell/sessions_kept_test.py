#!/usr/bin/env python3
"""Tasks not answering doesn't take its runs off the bottom bar or Tasks' window (#5966):
`.github/ci/check.py --test config/quickshell/sessions_kept_test.py`.

The bar's list (Claude.qml) and Tasks' reads (plugins/tasks/app/Reads.qml) run offscreen on the real `cached` and
claude-sessions, with a stand-in hyprctl (one window, a project manager's) and `tasks` (its runs), which the test makes
fail or hang: the runs, the PM's name and the project's icon stay, and a run that ended goes at the next good scan."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
TASKS_APP = REPO / "plugins/tasks/app"

BAR_PARTS = ("Claude.qml", "Sh.qml", "SessionsSound.qml", "SessionsSignals.qml", "SessionsSignals.js",
             "SessionGroups.js", "SessionsTime.js", "SessionsHidden.js", "SessionsKept.js")
READS_PARTS = ("Reads.qml",)        # the rest of Tasks' app is linked as it is: a part Reads.qml begins to use is there (#6055)
NOTIFS = "pragma Singleton\nimport QtQuick\nQtObject { property bool locked: false; property bool dnd: false }\n"

SHOWN = """
    function shown(rows) {
        return rows.map(r => [r.address ? "window" : "run " + r.task, r.pmName || "", r.projectIcon || "",
                              r.projectColor || ""].join("|")).sort().join("\\n")
    }
"""
BAR = """
import QtQuick
import Quickshell
import Quickshell.Io
import "."
ShellRoot {
    id: root
    %s
    IpcHandler {
        target: "test"
        function rows(): string { return root.shown(Claude.found) }
        function runs(): string { return Claude.seen.map(s => s.task).sort().join(" ") }
    }
}
""" % SHOWN
READS = """
import QtQuick
import Quickshell
import Quickshell.Io
import "."
ShellRoot {
    id: root
    %s
    QtObject {
        id: window
        property var sessions: []
        property int sets: 0
        onSessionsChanged: sets++
        property var runs: ({})
        property bool reading: true
        property bool dragging: false
        property bool opened: false     // what the first rows (Reads.start, #6050) are set on
        property var waiting: null
        property var tasks: []
        property double tasksAt: 0
        property var lists: []
        property string today: ""
        property string now: ""
        property var sources: [{ kind: "today" }]
        property int source: -1
        property string viewKey: "today:"
        function afterFirstRead() {}
    }
    QtObject {
        id: none
        property bool busy: false
        property int returned: 0
        property bool reloaded: false
        function restore() { return false }
        function run(args, then) {}
        function runsRead(r) {}
    }
    Reads { app: window; listCli: none; toast: none; viewKeep: none; reorder: none; runs: none; Component.onCompleted: start() }
    IpcHandler {
        target: "test"
        function rows(): string { return root.shown(window.sessions) }
        function sets(): string { return String(window.sets) }
        function first(): string { return [window.opened, window.source, window.today, window.tasks.map(t => t.title)].join("|") }
    }
}
""" % SHOWN

TASKS = """#!/bin/bash
echo ask >> "$HOME/asks"
case $(<"$HOME/mode") in
  fail) exit 1 ;;
  once) echo ok > "$HOME/mode"; exit 1 ;;
  hang) sleep 60 ;;
esac
[[ " $* " == *" --pms "* ]] && exec cat "$HOME/answer.json"
exec python3 -c 'import json, sys; print(json.dumps(json.load(open(sys.argv[1]))["rows"]))' "$HOME/answer.json"
"""

# Tasks' own command, asked for the first rows (Reads.start) and for the runs
CLI = """import json, sys
start = sys.argv[1:] == ["list", "--json", "--view", "start"]
print(json.dumps({"tasks": [{"id": "a", "title": "Milk"}], "lists": [], "now": "2026-12-26T12:00"} if start else {}))
"""

SID = "4567abcd-0000-4000-8000-00000000cafe"
WINDOW = "window|Alpha PM|rocket|#7198eb"


def run(n):
    return {"address": "", "id": f"sid-{n}", "task": n, "project": "", "dir": "/w", "name": f"#{n} Thing", "pid": 0,
            "status": "idle", "started": 1_764_000_000 + n, "last": "", "pmName": "Alpha PM"}


def stub(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


class Kept:
    """What both must do. app(): the folder of the Quickshell config it makes"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        claude = self.home / "claude"            # its process is named claude, as claude-sessions looks for
        shutil.copy(shutil.which("sleep"), claude)
        proc = subprocess.Popen([str(claude), "600"], env={"HOME": str(self.home)})
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        records = self.home / ".claude/sessions"
        records.mkdir(parents=True)
        (records / f"{proc.pid}.json").write_text(json.dumps({"sessionId": SID, "name": "Alpha PM", "status": "idle"}))
        clients = json.dumps([{"address": "0xa1", "pid": proc.pid, "title": "x"}])
        stub(self.home / "bin/hyprctl", f"#!/bin/sh\necho '{clients}'\n")
        stub(self.home / ".local/bin/tasks", TASKS)
        self.mode("ok")
        self.answer(run(1), run(2))
        runtime = self.home / "run"
        runtime.mkdir(mode=0o700)
        self.env = dict(os.environ, HOME=str(self.home), XDG_RUNTIME_DIR=str(runtime), QT_QPA_PLATFORM="offscreen",
                        NO_COLOR="1", PATH=f"{self.home}/bin:{os.environ['PATH']}", CLAUDE_SESSIONS_TASKS_WAIT="1")
        for name in ("HYPRLAND_INSTANCE_SIGNATURE", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME", "XDG_STATE_HOME"):
            self.env.pop(name, None)
        self.log = open(self.home / "log", "w+")
        self.addCleanup(self.log.close)
        self.qs = subprocess.Popen(["qs", "-p", str(self.app())], env=self.env, stdout=self.log, stderr=self.log)
        self.addCleanup(self.stop)
        self.until(self.rows(1, 2), 40)

    def stop(self):
        self.qs.terminate()
        try:
            self.qs.wait(10)
        except subprocess.TimeoutExpired:
            self.qs.kill()
            self.qs.wait()

    def copy(self, folder, names, source):
        folder.mkdir(parents=True)
        for name in names:
            if (source / name).exists():         # so the test also runs, and fails, on the code from before it
                # Scanned more often than every 4 s, and none kept for 6 s, or this would take minutes
                (folder / name).write_text((source / name).read_text().replace("interval: 4000", "interval: 400")
                                           .replace("interval: 30000; onTriggered: c.hidden", "interval: 1500; onTriggered: c.hidden")
                                           .replace('"6000"', '"0"'))

    def mode(self, mode):
        self.put("mode", mode)

    def answer(self, *runs):
        self.put("answer.json", json.dumps({"rows": runs, "pms": {SID: "Alpha PM"},
                                            "looks": {SID: {"icon": "rocket", "color": "#7198eb"}}}))

    def put(self, name, text):
        new = self.home / (name + ".new")
        new.write_text(text)
        new.replace(self.home / name)            # whole, as a scan may be reading it

    def rows(self, *numbers):
        return "\n".join([f"run {n}|Alpha PM||" for n in numbers] + [WINDOW])

    def call(self, *args):
        return subprocess.run(["qs", "ipc", "--pid", str(self.qs.pid), "call", *args], env=self.env,
                              capture_output=True, text=True, timeout=20).stdout.strip()

    def until(self, want, wait):
        end = time.monotonic() + wait
        while (got := self.call("test", "rows")) != want:
            if self.qs.poll() is not None or time.monotonic() > end:
                self.log.flush()
                self.fail(f"it has {got!r}, not {want!r}:\n" + (self.home / "log").read_text()[-3000:])
            time.sleep(0.05)

    def asks(self):
        return len((self.home / "asks").read_text().splitlines())

    def stays(self, want, scans=2):
        """What it has all through that many scans begun after now, and the last one's answer"""
        n, end = self.asks(), time.monotonic() + 60
        while self.asks() < n + scans + 1:       # the next one begun: the one before it has been read
            self.assertEqual(self.call("test", "rows"), want)
            self.assertLess(time.monotonic(), end, "it no longer scans")
            time.sleep(0.1)
        self.assertEqual(self.call("test", "rows"), want)

    def test_tasks_fails(self):
        self.mode("fail")
        self.answer(run(2))                      # 1 ends meanwhile
        self.stays(self.rows(1, 2))
        self.mode("ok")
        self.until(self.rows(2), 30)

    def test_tasks_hangs(self):
        self.mode("hang")
        self.stays(self.rows(1, 2))
        self.answer()
        self.mode("ok")
        self.until(self.rows(), 30)

    def test_one_failure_that_passes(self):
        """Asked again at once without --pms, it answered whole but without the PMs"""
        self.mode("once")
        self.stays(self.rows(1, 2))


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Bar(Kept, unittest.TestCase):
    def app(self):
        app = self.home / "app"
        self.copy(app, BAR_PARTS, HERE)
        (app / "Notifs.qml").write_text(NOTIFS)
        (app / "qmldir").write_text("singleton Claude 1.0 Claude.qml\nsingleton Notifs 1.0 Notifs.qml\n"
                                    + "".join(f"{n[:-4]} 1.0 {n}\n" for n in BAR_PARTS[1:] if n.endswith(".qml")))
        (app / "shell.qml").write_text(BAR)
        (self.home / ".config/topbar").mkdir(parents=True)
        (self.home / ".config/topbar/scripts").symlink_to(REPO / "config/topbar/scripts")
        return app

    def test_a_done_runs_chip_stays_away(self):
        """Its task marked done (#5871) while Tasks doesn't answer: the run kept doesn't bring its chip back"""
        self.mode("fail")
        self.call("claude", "tasksDone", "1")
        self.call("claude", "tasksSettled", "1")
        self.stays(self.rows(1, 2))
        time.sleep(2)                            # nor when hiddenTimer's time is up
        self.assertEqual(self.call("test", "runs"), "2")
        self.mode("ok")                          # its Done had failed
        end = time.monotonic() + 30
        while self.call("test", "runs") != "1 2":
            self.assertLess(time.monotonic(), end, "it didn't come back")
            time.sleep(0.1)


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class TasksWindow(Kept, unittest.TestCase):
    def app(self):
        plugin = self.home / "repo/plugins/tasks"
        self.copy(plugin / "app", READS_PARTS, TASKS_APP)
        for part in TASKS_APP.iterdir():
            if part.name not in (*READS_PARTS, "shell.qml") and not part.name.endswith("_test.py"):
                (plugin / "app" / part.name).symlink_to(part.resolve())
        (plugin / "app/shell.qml").write_text(READS)
        stub(plugin / "lib/cli.py", CLI)
        # Until the window that reads it has gone, not a sleep that outlives it (#5963)
        stub(plugin / "lib/watch.py", "import select\np = select.poll()\np.register(1, 0)\np.poll()\n")
        (self.home / "repo/config/topbar").mkdir(parents=True)
        (self.home / "repo/config/topbar/scripts").symlink_to(REPO / "config/topbar/scripts")
        return plugin / "app"

    def test_the_first_rows_come(self):
        """Read by a command of Reads' own (startCli, #6050), which a missing part would take the whole window with"""
        end = time.monotonic() + 30
        while (got := self.call("test", "first")) != "true|0|2026-12-26|Milk":
            self.assertLess(time.monotonic(), end, got)
            time.sleep(0.05)

    def test_nothing_is_set_for_a_failure(self):
        """A new array works out every task's state again (#3957), also when it says the same"""
        sets = self.call("test", "sets")
        self.mode("fail")
        self.stays(self.rows(1, 2))
        self.mode("ok")
        self.stays(self.rows(1, 2))
        self.assertEqual(self.call("test", "sets"), sets)


if __name__ == "__main__":
    unittest.main()
