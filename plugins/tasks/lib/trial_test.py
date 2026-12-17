#!/usr/bin/env python3
"""Try (#3913, trial.py): run with `.github/ci/check.py --test plugins/tasks/lib/trial_test.py`. What a task's
worktree has to try follows the paths its branch changes, committed or not: an app's files give its window, other
files a terminal, the shell's the worktree's sandbox (in a terminal that brings it up, when the repo has Nightdrive's
sandbox), which goes down with the worktree; the app opens from the worktree with its number and the worktree's
commands first in PATH, and a second Try finds it open. Quickshell and the terminal are fakes that write down how they
were called; Claude is work_test.py's."""

import json
import os
import shutil
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import trial  # noqa: E402
import worktree_test  # noqa: E402

FAKE = """#!{python}
import json, os, sys
a = sys.argv[1:]
if a[:1] == ["list"]:
    print(open({running!r}).read() if os.path.exists({running!r}) else "")
    sys.exit(0)
open({log!r}, "a").write(json.dumps({{"argv": a, "cwd": os.getcwd(), "try": os.environ.get("NIGHTDRIVE_TRY"),
                                      "path": os.environ["PATH"]}}) + "\\n")
"""


@unittest.skipUnless(shutil.which("git"), "needs git")
class Trial(unittest.TestCase):
    # worktree_test's helpers (its setUp calls work_test's as setUp_), its class not bound to a name here: unittest would
    # run its tests a second time
    setUp_ = worktree_test.work_test.Work.setUp
    tearDown, tasks, fake_claude, calls, until, git, write, commit, started = (
        getattr(worktree_test.Worktree, n) for n in ("tearDown", "tasks", "fake_claude", "calls", "until",
                                                     "git", "write", "commit", "started"))

    def setUp(self):
        worktree_test.Worktree.setUp(self)
        self.log = self.home / "opened.jsonl"
        self.running = self.home / "running"
        for name, var in (("qs", "NIGHTDRIVE_TASKS_QS"), ("term", "NIGHTDRIVE_TASKS_TRY_TERMINAL")):
            f = self.home / name
            f.write_text(FAKE.format(python=sys.executable, log=str(self.log), running=str(self.running)))
            f.chmod(0o755)
            self.env[var] = str(f)
        app = self.repo / "plugins/mail/app"
        app.mkdir(parents=True)
        self.write(app / "shell.qml", "// Mail\n")
        self.write(self.repo / "plugins/mail/plugin.conf", "name=Mail\n")
        self.commit(self.repo, "Mail")

    def opened(self, n):
        for _ in range(50):
            rows = [json.loads(l) for l in self.log.read_text().splitlines()] if self.log.exists() else []
            if len(rows) >= n:
                return rows
            time.sleep(0.1)
        self.fail(f"opened {len(rows)} times, not {n}")

    def test_try_is_not_the_runs_session(self):
        """#4919: a task added in Try's terminal or window is the user's, not one the run adds to its own list"""
        os.environ["NIGHTDRIVE_TASK"] = "7"
        try:
            env = trial.env_for(self.home, 7)
        finally:
            del os.environ["NIGHTDRIVE_TASK"]
        self.assertNotIn("NIGHTDRIVE_TASK", env)
        self.assertEqual(env["NIGHTDRIVE_TRY"], "7")

    def test_what_there_is_to_try(self):
        self.started()
        self.assertEqual(self.tasks("try", "--list", "--json", "1")["targets"], [])
        self.assertIn("changes nothing yet", self.tasks("try", "1", ok=False).stderr)
        # Documentation alone has nothing to try (#4187); SHORTCUTS.md is the launcher's, so the shell's
        (self.wt / "docs").mkdir()
        self.write(self.wt / "docs/how.md", "How\n")
        self.write(self.wt / "plugins/mail/README.md", "Mail\n")
        self.commit(self.wt, "Docs (#1)")
        self.assertEqual(self.tasks("try", "--list", "--json", "1")["targets"], [])
        self.assertIn("only documentation", self.tasks("try", "1", ok=False).stderr)
        self.write(self.wt / "plugins/mail/app/shell.qml", "// Mail, better\n")     # not committed yet
        ids = lambda: [(t["id"], t["label"], t["ready"]) for t in self.tasks("try", "--list", "--json", "1")["targets"]]
        self.assertEqual(ids(), [("app:mail", "Mail", True)])
        self.commit(self.wt, "Mail, better (#1)")
        (self.wt / "bin").mkdir()
        self.write(self.wt / "bin/tool", "#!/bin/sh\n")
        (self.wt / "config/topbar").mkdir(parents=True)
        self.write(self.wt / "config/topbar/modules.jsonc", "{}\n")
        self.assertEqual(ids(), [("app:mail", "Mail", True), ("terminal", "Terminal", True), ("sandbox", "Sandbox", False)])
        self.assertIn("more than one", self.tasks("try", "1", ok=False).stderr)
        self.assertIn("has no Nightdrive sandbox", self.tasks("try", "1", "sandbox", ok=False).stderr)

    def test_a_path_with_umlauts_is_its_app(self):
        # git quotes such a path without -z, and the app was a Terminal instead (#4709)
        self.started()
        (self.wt / "plugins/sää/app").mkdir(parents=True)
        self.write(self.wt / "plugins/sää/app/shell.qml", "// Sää\n")
        self.commit(self.wt, "Sää (#1)")
        self.write(self.wt / "plugins/sää/app/Row.qml", "// a row\n")     # not committed yet
        self.assertEqual(trial.changed(self.wt, 1), ["plugins/sää/app/Row.qml", "plugins/sää/app/shell.qml"])
        ids = [t["id"] for t in self.tasks("try", "--list", "--json", "1")["targets"]]
        self.assertEqual(ids, ["app:sää"])

    def test_the_app_opens_from_the_worktree(self):
        self.started()
        self.write(self.wt / "plugins/mail/app/shell.qml", "// Mail, better\n")
        out = self.tasks("try", "--json", "1")
        self.assertEqual((out["id"], out["opened"]), ("app:mail", True))
        call = self.opened(1)[0]
        self.assertEqual(call["argv"], ["-p", str(self.wt / "plugins/mail/app")])
        self.assertEqual(call["try"], "1")
        self.assertEqual(call["path"].split(":")[0], str(self.wt / "bin"))
        # Open already: no second one
        self.running.write_text("Instance x:\n  Process ID: 4242\n")
        self.env["PATH"] = str(self.home / "nohyprctl") + ":" + "/usr/bin:/bin"
        out = self.tasks("try", "--json", "1", "app:mail")
        self.assertEqual((out["opened"], out["pid"]), (False, "4242"))
        self.assertEqual(len(self.opened(1)), 1)

    def test_a_terminal_in_the_worktree(self):
        self.started()
        self.write(self.wt / "a.txt", "two\n")
        self.tasks("try", "--json", "1")
        call = self.opened(1)[0]
        self.assertEqual(call["argv"], ["--dir", str(self.wt)])
        self.assertEqual(call["path"].split(":")[:2], [str(self.wt / "bin"), str(Path(self.env["HOME"]) / ".local/bin")])

    def test_the_shell_in_its_sandbox(self):
        # A repo with Nightdrive's sandbox: a fake bin/nightdrive writes down what it was asked
        (self.repo / "config/sandbox").mkdir(parents=True)
        self.write(self.repo / "config/sandbox/sandbox", "#!/bin/sh\n")
        (self.repo / "bin").mkdir()
        nd = self.repo / "bin/nightdrive"
        self.write(nd, f"#!/bin/sh\necho \"$*\" >> {self.home / 'nightdrive.log'}\n")
        nd.chmod(0o755)
        self.commit(self.repo, "Sandbox")
        self.started()
        (self.wt / "config/topbar").mkdir(parents=True)
        self.write(self.wt / "config/topbar/modules.jsonc", "{}\n")
        out = self.tasks("try", "--json", "1")
        self.assertEqual((out["id"], out["opened"]), ("sandbox", True))
        a = self.opened(1)[0]["argv"]
        self.assertEqual(a[:4], ["--dir", str(self.wt), "--hold", "--"])
        self.assertEqual((Path(a[4]).name, a[5], a[6:]), ("try-sandbox", str(self.wt), []))   # the bar: nothing to open
        # A menu changed: it opens in the sandbox; picked by hand, what was asked
        (self.wt / "config/quickshell").mkdir(parents=True)
        self.write(self.wt / "config/quickshell/WifiMenu.qml", "Item {}\n")
        self.tasks("try", "--json", "1", "sandbox")
        self.assertEqual(self.opened(2)[1]["argv"][6:], ["menu", "toggle", "wifi"])
        self.tasks("try", "--json", "1", "sandbox:level:settings")
        self.assertEqual(self.opened(3)[2]["argv"][6:], ["launcher", "openLevel", "settings"])
        self.assertIn("Nothing to open", self.tasks("try", "1", "sandbox:nope", ok=False).stderr)
        (self.wt / "config/quickshell/WifiMenu.qml").unlink()
        # Done and landed: the worktree goes, its sandbox first
        self.commit(self.wt, "Bar (#1)")
        self.tasks("land", "1")
        self.until(lambda: not any(r["running"] for r in self.tasks("runs", "--json").values()))
        self.tasks("done", "1")
        self.assertFalse(self.wt.exists())
        self.assertIn("sandbox down", (self.home / "nightdrive.log").read_text())

    def test_sandbox_view(self):
        # What the change is in, opened in the sandbox (#4010): a menu first, then a level's first page, then the launcher
        wt = Path(self.home) / "wt"
        (wt / "plugins/calendar").mkdir(parents=True)
        self.write(wt / "plugins/calendar/CalendarLevels.qml", 'Item { readonly property var levels: ["calendar", "event"] }\n')
        v = trial.sandbox_view
        self.assertEqual(v(wt, ["config/hypr/bindings.lua", "config/quickshell/LauncherRow.qml"]), ["launcher", "toggle"])
        self.assertEqual(v(wt, ["plugins/calendar/CalendarLevels.qml", "config/quickshell/LauncherRow.qml"]),
                         ["launcher", "openLevel", "calendar"])
        self.assertEqual(v(wt, ["plugins/calendar/CalendarLevels.qml", "plugins/ferry/FerryMenu.qml"]),
                         ["menu", "toggle", "ferry"])
        self.assertEqual(v(wt, ["config/quickshell/kit/AppMenu.qml", "config/topbar/modules.jsonc"]), [])
        self.assertEqual(trial.picked_view("desktop"), [])

    def test_no_worktree_nothing_to_try(self):
        self.tasks("folder", "--json", "--worktree", "off", "Nightdrive")
        self.started()
        self.assertIn("no worktree", self.tasks("try", "--list", "1", ok=False).stderr)


if __name__ == "__main__":
    unittest.main()
