#!/usr/bin/env python3
"""The notifications' list over a restart and a crash of Quickshell (#5950), with the real server (Notifs.qml), offscreen
and on a bus of its own. What NotifKeep.js does with each row: notif_keep_test.py; the whole desktop: `nightdrive
sandbox crash`."""

import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEEDS = ("qs", "dbus-daemon", "notify-send")
PARTS = ("Notifs.qml", "NdSettings.qml", "SignalSocket.qml", "WebappClass.js", "kit", "prefs")
SHELL = """
import Quickshell
import Quickshell.Io
ShellRoot {
    readonly property int n: Notifs.history.length     // a singleton is made when first used
    IpcHandler { target: "test"; function menu(open: bool): void { Notifs.menuOpen = open } }
}
"""


@unittest.skipUnless(all(map(shutil.which, NEEDS)), "needs " + ", ".join(NEEDS))
class Restart(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.conf, run = self.dir / "conf", self.dir / "run"
        for p in (self.conf, self.dir / "home"):
            p.mkdir()
        (run / "nightdrive").mkdir(parents=True, mode=0o700)
        run.chmod(0o700)
        for f in HERE.iterdir():
            # The list's own only: the rest of the bar draws on layers, which offscreen doesn't have
            if f.name.startswith("Notif") and f.suffix == ".js" or f.name in PARTS:
                (self.conf / f.name).symlink_to(f)
        (self.conf / "shell.qml").write_text(SHELL)
        self.file = run / "nightdrive/notifications.json"
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.dir / "home"), "XDG_RUNTIME_DIR": str(run),
                    "DBUS_SESSION_BUS_ADDRESS": f"unix:path={run}/bus", "QT_QPA_PLATFORM": "offscreen",
                    "HYPRLAND_INSTANCE_SIGNATURE": "here", "LANG": "C.UTF-8", "QS_NO_RELOAD_POPUP": "1"}
        bus = subprocess.Popen(["dbus-daemon", "--session", "--nofork", f"--address=unix:path={run}/bus"], env=self.env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(bus.wait)
        self.addCleanup(bus.kill)
        self.qs = None
        self.until(lambda: (run / "bus").exists())
        self.addCleanup(self.stop)

    def until(self, check, timeout=20):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if got := check():
                return got
            if self.qs and "Failed to load" in (self.dir / "log").read_text():
                break
            time.sleep(0.05)
        self.fail("not in time:\n" + (self.dir / "log").read_text()[-2000:] if (self.dir / "log").exists() else "")

    def start(self, crashed=False, **env):
        with open(self.dir / "log", "w") as log:
            self.qs = subprocess.Popen(["qs", "-p", str(self.conf)], stdout=log, stderr=log,
                                       env={**self.env, "NIGHTDRIVE_QS_CRASHED": "1" if crashed else "", **env})
        self.until(lambda: (self.ipc("notifications", "count") or "").isdigit())

    def stop(self, how=signal.SIGKILL):
        if self.qs and self.qs.poll() is None:
            self.qs.send_signal(how)
        if self.qs:
            self.qs.wait(10)

    def ipc(self, *args):
        r = subprocess.run(["qs", "ipc", "--pid", str(self.qs.pid), "call", *args], env=self.env, capture_output=True,
                           text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else None

    def send(self, title):
        # Again until it is taken: the server gets its name on the bus a moment after its IPC answers
        self.until(lambda: subprocess.run(["notify-send", "-a", "t", title], env=self.env, timeout=10,
                                          stderr=subprocess.DEVNULL).returncode == 0)
        self.until(lambda: title in self.rows())

    def rows(self):
        out = self.ipc("notifications", "rows") or "[]"
        return [r["summary"] for r in json.loads(out)]

    def risk(self):
        return json.loads(self.file.read_text())["risk"]

    def test_over_restarts_and_a_crash(self):
        self.start()
        self.send("one")
        self.send("two")
        self.stop(signal.SIGTERM)
        self.start()
        self.assertEqual(self.rows(), ["two", "one"])
        self.send("three")            # the new server's first id, which "one" had
        self.assertEqual(self.rows(), ["three", "two", "one"])
        self.stop()
        self.start(crashed=True)
        self.assertEqual(self.rows(), ["three", "two", "one"])
        self.assertTrue(self.risk())
        self.stop(signal.SIGTERM)     # `nightdrive restart` right after the crash loses nothing
        self.start()
        self.assertEqual(self.rows(), ["three", "two", "one"])
        self.assertFalse(self.risk())
        self.stop(signal.SIGTERM)
        self.start(HYPRLAND_INSTANCE_SIGNATURE="next login")
        self.assertEqual(self.rows(), [])

    def test_a_row_that_crashes_it_goes(self):
        self.start()
        self.send("bad")
        self.stop()
        self.start(crashed=True)
        self.assertEqual(self.rows(), ["bad"])
        self.stop()                   # again at once: reading it back may be what does it
        self.start(crashed=True)
        self.assertEqual(self.rows(), [])
        self.send("bad to draw")
        self.stop(signal.SIGTERM)
        self.start()
        self.assertFalse(self.risk())
        self.ipc("test", "menu", "true")
        self.stop()                   # as the menu draws it
        self.start(crashed=True)
        self.assertEqual(self.rows(), [])

    def test_a_reload_keeps_the_list(self):
        """Also from a Notifs.qml that had no `begun` yet, as an update puts the new one under a running Quickshell."""
        notifs, new = self.conf / "Notifs.qml", (HERE / "Notifs.qml").read_text()
        old = new.replace("property bool begun: false", "property bool was: false").replace("persist.begun", "persist.was")
        old = old.replace("if (!begun && ", "if (!was && ").replace("            begun = true\n", "            was = true\n")
        self.assertNotIn("begun = true", old)
        notifs.unlink()
        notifs.write_text(old)
        self.start()
        self.send("one")
        self.send("two")
        self.ipc("notifications", "dismissAll")
        self.file.unlink()             # the old one had no file either
        for n in (2, 3):
            notifs.write_text(new + f"// {n}\n")
            self.until(lambda: (self.dir / "log").read_text().count("Configuration Loaded") == n
                       and (self.ipc("notifications", "rows") or "").startswith("["))
            time.sleep(0.5)            # the server hands the open ones over again
            self.assertEqual(self.rows(), ["two", "one"])
        self.stop()
        self.start(crashed=True)
        self.assertEqual(self.rows(), ["two", "one"])


if __name__ == "__main__":
    unittest.main()
