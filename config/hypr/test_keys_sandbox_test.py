#!/usr/bin/env python3
"""testwin keys' failures come back to the run, not as a Lua error on the screen (test-keys.lua, #4260), in the sandbox
only:

    nightdrive sandbox exec python3 nightdrive/config/hypr/test_keys_sandbox_test.py

A key name Hyprland knows but the layout has only shifted (question on the sandbox's Finnish one) is refused before any
key is sent: exit 2 and what to send instead. A name xkb doesn't know ("?", a typo) is refused by testwin before it
reaches Hyprland. A window closed in the moment before its keys gives "gone", not a dispatch to no window. The keys
that can be sent still are. (That none of these shows "Runtime error in lua" was seen in the sandbox's screenshots:
Hyprland has no list of its notifications to ask.) A window with the kit's AppTestKeys gets its keys with no focus
moved: Hyprland says nothing of the active window or screen meanwhile (#4266).

It opens a real window (kitty) on a test screen, so it runs only inside the sandbox's container, never on a desktop
someone uses: elsewhere (CI, check.py without a desktop, your own Hyprland) it skips itself.
"""

import json
import os
import socket
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TESTWIN = os.path.join(HERE, "scripts", "testwin")
KIT = os.path.join(HERE, "..", "quickshell", "kit")
IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))


def testwin(*args):
    return subprocess.run([TESTWIN, *args], capture_output=True, text=True, timeout=60)


def repl(code):
    return subprocess.run(["hyprctl", "repl", code], capture_output=True, text=True, check=True).stdout.strip()


@unittest.skipUnless(IN_SANDBOX, "opens a window on a test screen: only in the sandbox (nightdrive sandbox exec)")
class Keys(unittest.TestCase):
    def setUp(self):
        r = testwin("--keep", "--", "kitty", "sleep", "600")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.name = r.stdout.split()[0]

    def tearDown(self):
        testwin("close", self.name)

    def window(self):
        ws = json.loads(subprocess.run(["hyprctl", "-j", "clients"], capture_output=True, text=True).stdout)
        return next(c for c in ws if c["pid"] == self.pid())

    def pid(self):
        out = testwin("list").stdout
        line = next(ln for ln in out.splitlines() if self.name in ln)
        return int(line.split("pid")[1].split()[0])

    def test_sent(self):
        for key in ("a", "shift+plus", "Return"):
            r = testwin("keys", self.name, key)
            self.assertEqual(r.returncode, 0, f"{key}: {r.stderr}")

    def test_shifted_only_refused(self):
        r = testwin("keys", self.name, "a", "question")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("no key gives question by itself", r.stderr)

    def test_unknown_name_refused(self):
        for key in ("?", "nosuchkey"):
            r = testwin("keys", self.name, key)
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("not a key name", r.stderr)

    def test_window_gone(self):
        address, pid = self.window()["address"], self.pid()
        with tempfile.TemporaryDirectory() as d:
            done = os.path.join(d, "keys")
            # Killed in the same call, so well within test-keys.lua's 40 ms before the keys
            said = repl(f'local r = NightdriveTestKeys("{address}", {{ {{ mods = "", key = "a" }} }}, "{done}"); '
                        f'os.execute("kill -9 {pid}"); return r')
            self.assertEqual(said, "started")
            for _ in range(50):
                if os.path.exists(done):
                    break
                time.sleep(0.05)
            with open(done) as f:
                self.assertEqual(f.read().strip(), "gone")


# A text field with the keys, as an app's window has them, and AppTestKeys
QUIET_APP = """
import QtQuick
import Quickshell
import "kit"
FloatingWindow {
    implicitWidth: 300; implicitHeight: 100
    AppTestKeys {}
    TextInput { focus: true; width: 300; height: 30; onTextChanged: console.warn("TEXT " + text) }
}
"""


def focus_events(during):
    """socket2's focus events (activewindow, focusedmon) while during() runs, and a moment after."""
    path = f"{os.environ['XDG_RUNTIME_DIR']}/hypr/{os.environ['HYPRLAND_INSTANCE_SIGNATURE']}/.socket2.sock"
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(path)
        during()
        s.settimeout(0.5)
        data = b""
        try:
            while chunk := s.recv(65536):
                data += chunk
        except TimeoutError:
            pass
    return [ln for ln in data.decode(errors="replace").splitlines() if ln.startswith(("activewindow", "focusedmon"))]


@unittest.skipUnless(IN_SANDBOX, "opens a window on a test screen: only in the sandbox (nightdrive sandbox exec)")
class Quiet(unittest.TestCase):
    def test_no_focus_moved(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "shell.qml"), "w") as f:
                f.write(QUIET_APP)
            os.symlink(os.path.abspath(KIT), os.path.join(d, "kit"))
            r = testwin("--keep", "--", "qs", "-p", d)
            self.assertEqual(r.returncode, 0, r.stderr)
            name = r.stdout.split()[0]
            try:
                time.sleep(1)
                sent = []
                events = focus_events(lambda: sent.append(testwin("keys", name, "o", "k")))
                self.assertEqual(sent[0].returncode, 0, sent[0].stderr)
                self.assertEqual(events, [])
                log = os.path.join(os.environ["XDG_RUNTIME_DIR"], "nightdrive", "testwin", name + ".log")
                with open(log, errors="replace") as f:
                    self.assertIn("TEXT ok", f.read())
            finally:
                testwin("close", name)


if __name__ == "__main__":
    unittest.main()
