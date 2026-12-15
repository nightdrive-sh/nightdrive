#!/usr/bin/env python3
"""⌘W over a layer with the keyboard closes that layer, not the window under it (#5233), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/hypr/close_keys_sandbox_test.py

A window (the probe) is on the desk with Ask Claude's toast, the launcher or a menu open over it, and ⌘W is pressed as a
user presses it (through VNC, so Hyprland's bind fires): the layer closes and the probe stays. With nothing over it,
⌘W closes the probe as before. ⌘Q over Ask Claude leaves the probe be too. Before #5233 the bind closed the window
Hyprland had as active, under whatever had the keys.

It opens real windows and presses keys, so it runs only inside the sandbox's container, never on a desktop someone
uses: elsewhere (CI, check.py without a desktop, your own Hyprland) it skips itself.
"""

import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import unittest

IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
VNC_PORT = 5998          # a wayvnc of the test's own, beside the sandbox's (test_layers_sandbox_test.py has 5999)
TITLE = "close-probe-5233"
SETTLE = 1.5             # for an IPC open, a key's bind and the close it runs

PROBE = """
import QtQuick
import Quickshell
FloatingWindow { implicitWidth: 400; implicitHeight: 300; title: "%s"; color: "#225" }
""" % TITLE

# QEMU extended key events (keysym, XT scancode): Hyprland's binds see a chord only as real keys with their codes
SUPER = (0xffeb, 0xdb)
KEY_W = (0x77, 0x11)
KEY_Q = (0x71, 0x10)


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=60)


def ipc(*args):
    return run("qs", "ipc", "call", *args).stdout.strip()


def layers():
    """The mapped layers' namespaces."""
    said = run("hyprctl", "repl", 'local o = {} for _, l in ipairs(hl.get_layers()) do if l.mapped then '
               'o[#o + 1] = l.namespace end end return table.concat(o, " ")')
    return said.stdout.split()


def probe():
    """The probe window's address, "" once it is closed."""
    for c in json.loads(run("hyprctl", "-j", "clients").stdout or "[]"):
        if c.get("title") == TITLE:
            return c["address"]
    return ""


def probe_open():
    return bool(probe())


class Vnc:
    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.s.recv(12)
        self.s.sendall(b"RFB 003.008\n")
        self.s.recv(self.s.recv(1)[0])     # security types
        self.s.sendall(b"\1")               # none
        self.s.recv(4)
        self.s.sendall(b"\1")               # shared
        init = self.s.recv(24)
        self.s.recv(struct.unpack(">I", init[20:24])[0])
        self.s.sendall(struct.pack(">BxHi", 2, 1, -258))   # SetEncodings: QEMU extended key events

    def key(self, k, down):
        self.s.sendall(struct.pack(">BBHII", 255, 0, down, *k))
        time.sleep(0.05)

    def chord(self, *keys):
        for k in keys:
            self.key(k, 1)
        for k in reversed(keys):
            self.key(k, 0)
        time.sleep(SETTLE)

    def close(self):
        self.s.close()


@unittest.skipUnless(IN_SANDBOX and shutil.which("wayvnc") and shutil.which("qs"),
                     "opens windows and presses keys: only in the sandbox (nightdrive sandbox exec)")
class CloseKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cfg = os.path.join(cls.tmp, "wayvnc.cfg")
        with open(cfg, "w") as f:
            f.write(f"address=127.0.0.1\nport={VNC_PORT}\nenable_auth=false\n")
        cls.vnc_proc = subprocess.Popen(["wayvnc", "-C", cfg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
        cls.vnc = Vnc(VNC_PORT)

    @classmethod
    def tearDownClass(cls):
        cls.vnc.close()
        cls.vnc_proc.terminate()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        # A folder of its own per test: Quickshell runs one instance of a config
        conf = os.path.join(self.tmp, self.id().rpartition(".")[2])
        os.makedirs(conf, exist_ok=True)
        with open(os.path.join(conf, "shell.qml"), "w") as f:
            f.write(PROBE)
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "NIGHTDRIVE_TESTWIN")}
        self.probe = subprocess.Popen(["qs", "-p", conf], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        self.addCleanup(self.probe.wait, 10)
        self.addCleanup(self.probe.terminate)
        for _ in range(50):
            if probe_open():
                break
            time.sleep(0.2)
        self.assertTrue(probe_open(), "the probe window didn't open")
        run("hyprctl", "dispatch", f'hl.dsp.focus({{ window = "address:{probe()}" }})')
        time.sleep(0.5)

    def tearDown(self):
        ipc("askClaude", "cancel")
        ipc("launcher", "close")
        ipc("menu", "close")

    def test_ask_claude_closes_window_stays(self):
        ipc("askClaude", "open")
        time.sleep(SETTLE)
        self.assertEqual(ipc("askClaude", "shown"), "open")
        self.vnc.chord(SUPER, KEY_W)
        self.assertEqual(ipc("askClaude", "shown"), "closed")
        self.assertTrue(probe_open(), "⌘W closed the window under Ask Claude")

    def test_ask_claude_quit_leaves_window(self):
        ipc("askClaude", "open")
        time.sleep(SETTLE)
        self.vnc.chord(SUPER, KEY_Q)
        self.assertTrue(probe_open(), "⌘Q quit the window under Ask Claude")
        ipc("askClaude", "toggle")

    def test_launcher_closes_window_stays(self):
        before = set(layers())
        ipc("launcher", "toggle")
        time.sleep(SETTLE)
        self.assertTrue(set(layers()) - before, "the launcher didn't open")
        self.vnc.chord(SUPER, KEY_W)
        self.assertFalse(set(layers()) - before, "the launcher stayed open")
        self.assertTrue(probe_open(), "⌘W closed the window under the launcher")

    def test_menu_closes_window_stays(self):
        before = set(layers())
        ipc("menu", "toggle", "notifications")
        time.sleep(SETTLE)
        self.assertTrue(set(layers()) - before, "no menu opened")
        self.vnc.chord(SUPER, KEY_W)
        self.assertFalse(set(layers()) - before, "the menu stayed open")
        self.assertTrue(probe_open(), "⌘W closed the window under the menu")

    def test_nothing_over_it_closes_window(self):
        self.vnc.chord(SUPER, KEY_W)
        self.assertFalse(probe_open(), "⌘W didn't close the window")


if __name__ == "__main__":
    unittest.main()
