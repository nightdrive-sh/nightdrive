#!/usr/bin/env python3
"""The bottom bar's default, its switches and its missing programs (#4548), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/quickshell/bottom_bar_sandbox_test.py

It is on for someone who never chose, stays off for someone who turned it off, shows nothing without Claude Code and
Tasks, and each part turns off alone, from Settings › Bottom bar's own rows and with no restart. A stub stands for
Claude Code, and quick.json is written by hand. It restarts the bar and changes its settings, so it runs only inside the
sandbox's container: elsewhere it skips itself.
"""

import json
import os
import subprocess
import time
import unittest

IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
HOME = os.path.expanduser("~")
STATE = os.path.join(HOME, ".local/state/nightdrive")
ON_FILE = os.path.join(STATE, "claude-sessions-bar")
PARTS_FILE = os.path.join(STATE, "bottom-bar.json")
QUICK = os.path.join(STATE, "tasks/quick.json")
CLAUDE = os.path.join(HOME, ".local/bin/claude")
SHELL = os.path.join(HOME, ".config/hypr/scripts/desktop-shell")
TASKS_UNIT = "nightdrive-tasks-due.timer"     # plugins/tasks/plugin.conf's installed test; enabled by path, as the
UNIT_PATH = os.path.join(HOME, "nightdrive/plugins/tasks/systemd", TASKS_UNIT)   # sandbox doesn't link it


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=60).stdout.strip()


def ipc(*args):
    return run("qs", "ipc", "call", *args)


def read(path):
    with open(path) as f:
        return f.read().strip()


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)


def bar():
    """The bar's layer is on the screen"""
    return "nightdrive-sessions" in run("hyprctl", "layers")


@unittest.skipUnless(IN_SANDBOX, "restarts the bar: only in the sandbox (nightdrive sandbox exec)")
class BottomBar(unittest.TestCase):
    def tearDown(self):
        ipc("launcher", "close")
        for f in (ON_FILE, PARTS_FILE, QUICK, CLAUDE):
            if os.path.exists(f):
                os.remove(f)

    def start(self, claude=True, tasks=True, quick=1, on=None):
        self.tearDown()
        if claude:
            write(CLAUDE, "#!/bin/sh\n", 0o755)
        if on is not None:
            write(ON_FILE, on + "\n")
        rows = [{"id": f"q{i}", "kind": "later", "title": f"Thing {i}", "icon": "mail"} for i in range(quick)]
        write(QUICK, json.dumps({"rows": rows}))
        run("systemctl", "--user", *(("enable", UNIT_PATH) if tasks else ("disable", TASKS_UNIT)))
        run(os.path.join(HOME, ".local/bin/nightdrive"), "plugins", "installed")
        run(SHELL, "restart")
        self.until(lambda: ipc("claude", "barShown") in ("true", "false"), "Quickshell didn't start")
        time.sleep(3)                              # its files and checks read

    def until(self, test, message):
        for _ in range(40):
            if test():
                return
            time.sleep(0.25)
        self.fail(message)

    def rows(self):
        ipc("launcher", "openLevel", "bottombar")
        time.sleep(0.5)
        return json.loads(ipc("launcher", "rows"))["rows"]

    def press(self, name):
        names = [r["name"] for r in self.rows()]
        ipc("launcher", "pick", str(names.index(name)))
        time.sleep(0.7)

    def test_new_user_with_claude_has_it(self):
        self.start(tasks=False, quick=0)
        self.assertTrue(bar())
        self.assertEqual(ipc("claude", "barShown"), "true")
        self.assertEqual(ipc("askClaude", "state"), "bar")
        self.assertFalse(os.path.exists(ON_FILE))
        self.assertEqual([r["sub"] for r in self.rows() if r.get("missing")], ["Tasks isn’t installed"])

    def test_new_user_without_claude_has_none_until_it_is_installed(self):
        self.start(claude=False, tasks=False)
        self.assertFalse(bar())
        self.assertEqual([r["value"] for r in self.rows() if r.get("missing")], ["sessions", "new", "quick", "ask"])
        ipc("launcher", "close")
        write(CLAUDE, "#!/bin/sh\n", 0o755)
        ipc("launcher", "toggle")                  # looks for it, as the half-minute timer does
        self.until(bar, "no bar once Claude Code was installed")

    def test_tasks_alone_shows_it_only_with_a_quick_task(self):
        self.start(claude=False, quick=0)
        self.assertFalse(bar())
        write(QUICK, json.dumps({"rows": [{"id": "q", "kind": "later", "title": "Thing", "icon": "mail"}]}))
        self.until(bar, "no bar for a quick task")
        write(QUICK, json.dumps({"rows": []}))
        self.until(lambda: not bar(), "an empty bar stayed")

    def test_turned_off_before_stays_off(self):
        self.start(on="off")
        self.assertFalse(bar())
        self.press("Show bottom bar")
        self.until(bar, "the switch didn't bring it")
        self.until(lambda: read(ON_FILE) == "on", "the choice wasn't saved")

    def test_each_part_off_alone(self):
        self.start()
        self.assertFalse([r for r in self.rows() if r.get("missing")])
        for name, shown, ask in (("Claude sessions", "false", "bar"), ("New session button", "true", "bar"),
                                 ("Quick tasks", "true", "bar"),
                                 ("Ask Claude", "true", "idle")):
            with self.subTest(name):
                self.press(name)
                self.assertTrue(bar())
                # Without its sessions the bar doesn't tell their news: claude-notify does
                self.assertEqual(ipc("claude", "barShown"), shown)
                self.assertEqual(ipc("askClaude", "state"), ask)
                self.press(name)
                self.assertEqual(json.loads(read(PARTS_FILE)), {"hidden": []})

    def test_every_part_off_is_no_bar(self):
        self.start()
        for name in ("Claude sessions", "Quick tasks", "Ask Claude"):
            self.press(name)
        self.until(lambda: not bar(), "an empty bar stayed")
        run(SHELL, "restart")                      # and the choices outlive a restart
        self.until(lambda: ipc("claude", "barShown") == "false", "Quickshell didn't start")
        time.sleep(3)
        self.assertFalse(bar())

    def test_new_session_button_goes_with_the_sessions(self):
        """#6358: with the sessions off its switch does nothing, and it doesn't hold up an empty bar alone"""
        self.start(tasks=False, quick=0)
        self.press("Ask Claude")
        self.assertTrue(bar())                     # "New session" is there
        self.press("New session button")
        self.until(lambda: not bar(), "an empty bar stayed")
        self.press("New session button")
        self.until(bar, "the + didn't come back")
        self.press("Claude sessions")
        self.until(lambda: not bar(), "the + stayed without the sessions")
        before = read(PARTS_FILE)
        self.press("New session button")
        self.assertEqual(read(PARTS_FILE), before)

    def test_search_finds_it_by_its_old_name(self):
        self.start()
        ipc("launcher", "openLevel", "root")
        ipc("launcher", "setQuery", "sessions bar")
        time.sleep(0.7)
        self.assertIn("Bottom bar", [r["name"] for r in json.loads(ipc("launcher", "rows"))["rows"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
