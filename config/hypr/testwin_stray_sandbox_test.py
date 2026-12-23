#!/usr/bin/env python3
"""No window of a program testwin started shows on the user's desktop (#5747), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/hypr/testwin_stray_sandbox_test.py [Stray|Browsers]

Every window Hyprland maps meanwhile is noted with its workspace, as it opens and by a look every LOOK s, so one that
only flashes on the desk counts too:
- Stray: a window of a daemon with nothing in its environment goes to the test screen, and one with no place there (its
  slot has gone) is killed, as is one that leaves the test screen for full screen on the desk's;
- Browsers: Chromium, which writes over its environment, and Brave Origin where it is (copy /opt/brave.com into the
  container) with a throwaway profile: on the test screen, and in its picture.

It opens real windows, so elsewhere (CI, your own Hyprland) it skips itself.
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
sys.path.insert(0, os.path.join(HERE, "scripts"))
from testwin_proc import stat, test_name, variable  # noqa: E402

TESTWIN = os.path.join(HERE, "scripts", "testwin")
IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
SLOTS = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "nightdrive", "testwin", "win")
SCREEN = "HEADLESS-AGENT-"
NOWHERE = "TESTWIN-NOWHERE"     # test-display.lua's, where a window it refuses is until it has gone
LOOK = 0.05
BRAVE = "/opt/brave.com/brave-origin/brave-origin"
PAGE = "data:text/html,<body style='background:%23246'>"
WINDOW = """
import QtQuick
import Quickshell
FloatingWindow {
    implicitWidth: 300; implicitHeight: 200; title: "%s"; color: "#252"
    Rectangle { width: 50; height: 50 }
}"""
# Full screen on the desk's screen, as it opens (0) or that many ms later. GTK's, as Qt only asks for the one it is on
FULL_SCREEN = """
import sys
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk
def full(win):
    screens = list(win.get_display().get_monitors())
    win.fullscreen_on_monitor(next(m for m in screens if not m.get_connector().startswith("HEADLESS-AGENT-")))
def activate(app):
    win = Gtk.ApplicationWindow(application=app, title=sys.argv[1])
    if sys.argv[2] == "0":
        full(win)
    win.present()
    if sys.argv[2] != "0":
        GLib.timeout_add(int(sys.argv[2]), full, win)
app = Gtk.Application()
app.connect("activate", activate)
app.run([])
"""
# What a program needs to open a window, and nothing else: no NIGHTDRIVE_TESTWIN, a session of its own, no parent
BARE = ('env -i PATH="$PATH" HOME="$HOME" XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR" WAYLAND_DISPLAY="$WAYLAND_DISPLAY" '
        'QT_QPA_PLATFORM=wayland setsid -f sh -c \'sleep %s; exec qs -p "$1"\' sh "$1"; exec sleep 60')


def clients():
    r = subprocess.run(["hyprctl", "-j", "clients"], capture_output=True, text=True, timeout=10)
    return json.loads(r.stdout or "[]")


@unittest.skipUnless(IN_SANDBOX and shutil.which("qs"), "opens windows: only in the sandbox (nightdrive sandbox exec)")
class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        with open(os.path.join(self.tmp, "shell.qml"), "w") as f:
            f.write(WINDOW % self.id())
        self.seen, self.done = {}, threading.Event()    # a new window's address -> the workspaces it was seen on
        self.watch = threading.Thread(target=self.look)
        self.watch.start()
        self.addCleanup(self.stop)

    def mine(self, client):
        """A window of this test's: another run beside it has its own."""
        return client["title"] == self.id()

    def look(self):
        while not self.done.wait(LOOK):
            for c in clients():
                if self.mine(c):
                    self.seen.setdefault(c["address"], set()).add(c["workspace"]["name"])

    def stop(self):
        self.done.set()
        self.watch.join()

    def assertOnlyOnTheTestScreen(self):
        self.stop()
        desk = {a: w for a, w in self.seen.items() if any(not n.startswith((SCREEN, NOWHERE)) for n in w)}
        self.assertEqual(desk, {}, "a test window on the desktop")

    def open(self, *args, code=0):
        r = subprocess.run([TESTWIN, *args], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, code, r.stderr)
        return r.stdout


class Stray(Base):
    def keep(self, delay):
        name = json.loads(self.open("--keep", "--json", "--size", "300x200", "--", "sh", "-c", BARE % delay, "sh",
                                       self.tmp))["output"]
        self.addCleanup(subprocess.run, [TESTWIN, "close", name], capture_output=True, timeout=30)
        return name

    def test_a_daemon_without_the_variable(self):
        name = self.keep(0)
        pids = [c["pid"] for c in clients() if self.mine(c)]
        self.assertEqual([(variable(p), test_name(p)) for p in pids], [(None, name)])
        self.open("close", name)
        self.assertFalse(any((stat(p) or "Z")[0] != "Z" for p in pids), "it stayed after close")
        self.assertOnlyOnTheTestScreen()
        self.assertEqual(len(self.seen), 1)

    def test_no_place_on_the_test_screen(self):
        # A window that comes once its slot has gone: the program's second one, as testwin waits for the first
        first = os.path.join(self.tmp, "first")
        shutil.copytree(self.tmp, first)
        cmd = 'qs -p "$1/first" & (sleep 4; exec qs -p "$1") & exec sleep 60'
        name = json.loads(self.open("--keep", "--json", "--size", "300x200", "--", "sh", "-c", cmd, "sh",
                                       self.tmp))["output"]
        slot = os.path.join(SLOTS, name)
        with open(slot) as f:
            kept = f.read()
        self.addCleanup(subprocess.run, [TESTWIN, "close", name], capture_output=True, timeout=30)
        try:
            os.unlink(slot)
            time.sleep(5)
            left = [c for c in clients() if self.mine(c)]
        finally:
            with open(slot, "w") as f:      # for close
                f.write(kept)
        self.assertEqual([c["workspace"]["name"][:len(SCREEN)] for c in left], [SCREEN])
        self.assertOnlyOnTheTestScreen()


    def users_full_screen(self):
        """A window of the user's, full screen on the desk: a function that says whether it still is, with the focus."""
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "NIGHTDRIVE_TESTWIN")}
        user = subprocess.Popen(["kitty", "--start-as=fullscreen", "sleep", "60"], env=env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        self.addCleanup(user.wait)
        self.addCleanup(user.kill)

        def state():
            focused = json.loads(subprocess.run(["hyprctl", "-j", "activewindow"], capture_output=True, text=True,
                                                timeout=10).stdout or "{}")
            return [(c["fullscreen"], c["address"] == focused.get("address")) for c in clients() if c["pid"] == user.pid]
        for _ in range(50):
            if state() == [(2, True)]:
                return state
            time.sleep(0.1)
        self.fail(f"the user's window isn't full screen: {state()}")

    def full_screen(self, after):
        return self.open("--keep", "--json", "--size", "300x200", "--", "python3", "-c", FULL_SCREEN, self.id(), after)

    def test_full_screen_on_the_desk(self):
        user = self.users_full_screen()
        name = json.loads(self.full_screen("3000"))["output"]
        self.addCleanup(subprocess.run, [TESTWIN, "close", name], capture_output=True, timeout=30)
        time.sleep(3.5)
        self.assertEqual([c for c in clients() if self.mine(c)], [])
        r = subprocess.run([TESTWIN, "shot", name, os.path.join(self.tmp, "x.png")], capture_output=True, text=True,
                           timeout=30)
        self.assertEqual(r.returncode, 1)
        self.assertIn("a window of its moved to your desk", r.stderr)
        self.assertEqual(user(), [(2, True)], "the user's own full screen")

    def test_opened_full_screen(self):
        user = self.users_full_screen()
        name = json.loads(self.full_screen("0"))["output"]
        self.addCleanup(subprocess.run, [TESTWIN, "close", name], capture_output=True, timeout=30)
        self.assertOnlyOnTheTestScreen()
        self.assertEqual(user(), [(2, True)], "the user's own full screen")


class Browsers(Base):
    def mine(self, client):
        try:
            with open(f"/proc/{client['pid']}/cmdline") as f:
                return f"--user-data-dir={self.tmp}/profile" in f.read()
        except OSError:
            return False

    def browser(self, cmd):
        if not shutil.which(cmd):
            self.skipTest(f"{cmd} isn't here")
        shot = os.path.join(self.tmp, "shot.png")
        out = json.loads(self.open("--json", "--size", "900x700", "--wait", "3", "--shot", shot, "--", cmd,
                                      f"--user-data-dir={self.tmp}/profile", "--no-first-run", PAGE))
        self.assertIsNone(out["blank"])
        self.assertGreater(os.path.getsize(shot), 0)
        self.assertOnlyOnTheTestScreen()
        self.assertTrue(self.seen)

    def test_chromium(self):
        self.browser("chromium-browser")

    def test_brave_origin(self):
        self.browser(BRAVE)


if __name__ == "__main__":
    unittest.main()
