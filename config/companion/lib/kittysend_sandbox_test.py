#!/usr/bin/env python3
"""A message from Companion into a session's window, whatever is in the way (#6090), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/companion/lib/kittysend_sandbox_test.py

Real kitty windows with a stand-in for Claude Code in them, which draws its input line and writes down what it was sent:
with another window in use, another workspace on show, the screensaver up, the screen off and the session locked. The
same for a terminal without remote control, typed into with the keyboard, where a lock is an error. The screensaver took
the paste, and the message was lost while the page was told it went. It locks the session: elsewhere it skips itself.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import control  # noqa: E402

IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
SAVER = os.path.join(HERE, "../../screensaver")
LOCK = os.path.join(HERE, "../../hypr/scripts/lock")
CLAUDE = r'''#!/usr/bin/python3
import json, os, sys, tty
buf, raw = "", b""
def note(**what):
    with open(sys.argv[1], "a") as f: f.write(json.dumps(what) + "\n")
def draw():
    wide = os.get_terminal_size().columns
    os.write(1, ("\x1b[2J\x1b[H● Done.\r\n\r\n" + "─" * (wide - 7) + " Xcom ─\r\n❯\xa0" + buf + "\r\n" + "─" * wide
                 + "\r\n  auto mode\r\n").encode())
tty.setraw(0); os.write(1, b"\x1b[?2004h"); draw()
while True:
    raw += os.read(0, 65536)
    while raw:
        if raw.startswith(b"\x1b[200~"):
            if b"\x1b[201~" not in raw: break
            body, raw = raw[6:].split(b"\x1b[201~", 1)
            buf += body.decode()
        elif raw[:1] == b"\r": note(sent=buf); buf, raw = "", raw[1:]
        elif raw[:1] == b"\x1b": note(escape=True); raw = b""
        else: buf += raw.decode(errors="replace"); raw = b""
    draw()
'''


def hypr(*args):
    return subprocess.run(["hyprctl", *args], capture_output=True, text=True, timeout=10).stdout


def until(what, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if got := what():
            return got
        time.sleep(0.1)
    raise AssertionError("never came")


@unittest.skipUnless(IN_SANDBOX and shutil.which("kitty"), "locks the session: only in the sandbox (nightdrive sandbox exec)")
class WhateverIsInTheWay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.dir, ignore_errors=True)
        claude = os.path.join(cls.dir, "claude")
        with open(claude, "w") as f:
            f.write(CLAUDE)
        os.chmod(claude, 0o755)
        cls.kitty = cls.window([claude, cls.dir + "/kitty"])
        cls.bare = cls.window([claude, cls.dir + "/bare"], "-o", "allow_remote_control=no", "-o", "listen_on=none")
        cls.other = cls.window(["cat"])
        time.sleep(1)

    @classmethod
    def window(cls, command, *opts):
        env = {k: v for k, v in os.environ.items() if not k.startswith("KITTY")}
        p = subprocess.Popen(["kitty", *opts, *command], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.addClassCleanup(p.wait, 10)
        cls.addClassCleanup(p.terminate)
        return until(lambda: next((c["address"] for c in json.loads(hypr("-j", "clients") or "[]") if c["pid"] == p.pid), ""))

    def setUp(self):
        for name in ("kitty", "bare"):
            open(f"{self.dir}/{name}", "w").close()
        self.focus(self.other)

    def focus(self, addr):
        control.focus(addr)
        until(lambda: json.loads(hypr("-j", "activewindow") or "{}").get("address") == addr)

    def got(self, name):
        with open(f"{self.dir}/{name}") as f:
            return [json.loads(line) for line in f]

    def both(self, words, before=lambda: None):
        """The message into each session, once"""
        for name, addr, how in (("kitty", self.kitty, "taken"), ("bare", self.bare, "typed")):
            with self.subTest(name):
                before()
                self.assertEqual(control.type_text(addr, words, True), how)
                until(lambda: self.got(name), 3)
                self.assertEqual(self.got(name), [{"sent": words}])

    def saver(self, face="clock"):
        p = subprocess.Popen([SAVER + "/start", face], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait, 10)
        self.addCleanup(subprocess.run, [SAVER + "/stop"])
        until(control._saver_up)
        time.sleep(1.5)         # past its grace, when a key ends it

    def test_another_window_in_use(self):
        control.type_text(self.kitty, "ääkköset \\n and 'quotes'", True)
        self.assertEqual(self.got("kitty"), [{"sent": "ääkköset \\n and 'quotes'"}])
        self.assertEqual(json.loads(hypr("-j", "activewindow"))["address"], self.other)
        control.type_text(self.bare, "hello", True)
        self.assertEqual(self.got("bare"), [{"sent": "hello"}])

    def test_another_workspace_on_show(self):
        def away():
            hypr("dispatch", f'hl.dsp.window.move({{ window = "address:{self.other}", workspace = "5" }})')
            self.focus(self.other)
        self.both("from afar", away)

    def test_under_the_screensaver(self):
        def saver():
            if not control._saver_up():
                self.focus(self.bare)       # the window counts as active, though the screensaver has the keyboard
                self.saver()
        self.both("wake up", saver)

    def test_with_the_screen_off(self):
        self.addCleanup(hypr, "dispatch", 'hl.dsp.dpms({action = "on"})')
        self.both("in the dark", lambda: hypr("dispatch", 'hl.dsp.dpms({action = "off"})'))

    def test_stop(self):
        control.stop(self.kitty)
        control.stop(self.bare)
        time.sleep(0.5)
        self.assertEqual((self.got("kitty"), self.got("bare")), ([{"escape": True}], [{"escape": True}]))

    def test_zz_locked(self):       # last: the session stays locked until the lock below is ended
        lock = subprocess.Popen([LOCK], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lock.poll)
        until(lambda: hypr("locked").strip() == "true")
        control.type_text(self.kitty, "through the lock", True)
        self.assertEqual(self.got("kitty"), [{"sent": "through the lock"}])
        with self.assertRaisesRegex(ValueError, "locked.*nothing was sent"):
            control.type_text(self.bare, "hello", True)
        self.assertEqual(self.got("bare"), [])


if __name__ == "__main__":
    unittest.main()
