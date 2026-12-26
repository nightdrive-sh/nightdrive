#!/usr/bin/env python3
"""The shell makes its launcher, cards and dialogs after the bar's first frame (#6051), and nothing is lost by it, in the
sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/quickshell/shell_start_sandbox_test.py

A notification sent as soon as the service answers, while those parts are still being made, is in the list; every IPC
target the keys and scripts call is there by itself, without anything opened first; and what the parts do to each other
over their files still works: the launcher closes a menu and Ask Claude, Ask Claude closes the launcher, and the
launcher makes way for Claude's card. It starts the shell anew, so it runs only inside the sandbox's container.
"""

import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
ENV = dict(os.environ, LANG="C.UTF-8")   # without it Qt's locale warning comes first on stdout
TARGETS = {"bar", "menu", "launcher", "askClaude", "osd", "remind", "clean", "claudeConfirm", "power", "picker", "code",
           "airpods", "themeeditor", "sharepicker", "write"}
QUIET = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=60, env=ENV, check=False).stdout.strip()


def ipc(*args):
    return run("qs", "ipc", "call", *args)


def until(what, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.05)
    return False


def targets():
    return {line.split()[1] for line in run("qs", "ipc", "show").splitlines() if line.startswith("target ")}


def layer(namespace):
    said = run("hyprctl", "repl", 'local o = {} for _, l in ipairs(hl.get_layers()) do if l.mapped then '
               'o[#o + 1] = l.namespace end end return table.concat(o, " ")')
    return namespace in said.split()


def service_up():
    return "true" in run("dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.DBus", "/org/freedesktop/DBus",
                         "org.freedesktop.DBus.NameHasOwner", "string:org.freedesktop.Notifications")


@unittest.skipUnless(IN_SANDBOX, "starts the shell anew: only in the sandbox (nightdrive sandbox exec)")
class Start(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pids = run("pgrep", "-x", "qs").split()
        run("qs", "kill", "--any-display")     # its supervisor ends with it
        if not until(lambda: not run("pgrep", "-x", "qs"), 5):
            for p in pids:
                os.kill(int(p), signal.SIGKILL)
        until(lambda: not service_up(), 5)
        subprocess.Popen(["qs"], start_new_session=True, **QUIET)   # it stays, as the sandbox's shell from now on
        cls.up = until(service_up)
        run("notify-send", "-a", "Start", "Sent while the shell was starting")
        cls.all = until(lambda: TARGETS <= targets())
        cls.missing = TARGETS - targets()

    def tearDown(self):
        for args in (("launcher", "close"), ("menu", "close"), ("askClaude", "cancel")):
            ipc(*args)
        time.sleep(0.4)

    def test_a_notification_at_the_start_is_kept(self):
        self.assertTrue(self.up)
        self.assertTrue(until(lambda: "Sent while the shell was starting" in ipc("notifications", "rows"), 3))

    def test_every_target_comes_by_itself(self):
        self.assertEqual(self.missing, set())

    def test_the_launcher_closes_a_menu(self):
        ipc("menu", "toggle", "system")
        self.assertTrue(until(lambda: layer("nightdrive-menu"), 3))
        ipc("launcher", "toggle")
        self.assertTrue(until(lambda: not layer("nightdrive-menu"), 3))
        self.assertEqual(json.loads(ipc("launcher", "rows"))["level"], "root")

    def test_the_launcher_and_ask_claude_close_each_other(self):
        ipc("launcher", "toggle")
        self.assertTrue(until(lambda: layer("quickshell"), 3))
        ipc("askClaude", "open")
        self.assertTrue(until(lambda: not layer("quickshell"), 3))
        self.assertEqual(ipc("askClaude", "shown"), "open")
        ipc("launcher", "toggle")
        self.assertTrue(until(lambda: ipc("askClaude", "shown") == "closed", 3))

    def test_the_launcher_makes_way_for_claudes_card(self):
        ipc("launcher", "toggle")
        self.assertTrue(until(lambda: layer("quickshell"), 3))
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump({"id": "start", "title": "A test", "source": "test", "tool": "test", "glyph": "bot", "timeout": 30,
                       "fields": [{"label": "To", "text": "Nobody"}]}, f)
            f.flush()
            self.assertTrue(ipc("claudeConfirm", "open", f.name).startswith("shown "))
        self.addCleanup(ipc, "claudeConfirm", "close", "start")
        self.assertTrue(until(lambda: not layer("quickshell"), 3))
        ipc("claudeConfirm", "close", "start")
        self.assertTrue(until(lambda: layer("quickshell"), 3))      # back where it was

    def test_a_broken_part_leaves_the_others_and_says_so(self):
        self.assertTrue(until(lambda: not layer("nightdrive-notifications"), 15))    # the start's own
        with tempfile.TemporaryDirectory() as d:
            conf = shutil.copytree(os.path.dirname(os.path.realpath(__file__)), os.path.join(d, "conf"))
            with open(os.path.join(conf, "BehaviourLevels.qml"), "a") as f:
                f.write("\nnot QML")
            p = subprocess.Popen(["qs", "-p", conf], **QUIET)
            try:
                mine = ("qs", "ipc", "--pid", str(p.pid))
                self.assertTrue(until(lambda: "target power" in run(*mine, "show")))
                shown = run(*mine, "show")
                self.assertIn("target osd", shown)
                self.assertNotIn("target launcher", shown)
                self.assertTrue(until(lambda: layer("nightdrive-notifications"), 3))    # not kept in the list
            finally:
                p.kill()
                p.wait()


if __name__ == "__main__":
    unittest.main(verbosity=2)
