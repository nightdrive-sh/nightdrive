#!/usr/bin/env python3
"""A layer of a program testwin started never keeps the user's keyboard (test-layers.lua, #4261), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/hypr/test_layers_sandbox_test.py

A window on the desk (a text field that logs its keys) has the keyboard, and keys typed as a user types them (through
VNC: they go wherever Hyprland's keyboard is, unlike testwin keys) must keep reaching it while a test program on the
test screen maps a layer that asks for the keyboard:
- an exclusive one: its program is closed, and testwin's next shot says why (exit 1);
- an on-demand one: the keyboard comes back at once, and the program stays;
- one on the desk's screen: its program is closed too, whatever it asks for;
- Files' Quick Look: asks for none under testwin (QuickLook.qml), and stays open.
On a Nightdrive without test-layers.lua the desk loses the keys in the first two, and in Files' too before its fix.

It opens real windows and types, so it runs only inside the sandbox's container, never on a desktop someone uses:
elsewhere (CI, check.py without a desktop, your own Hyprland) it skips itself.
"""

import os
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TESTWIN = os.path.join(HERE, "scripts", "testwin")
FILES_APP = os.path.join(HERE, "..", "..", "plugins", "files", "app")
IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
VNC_PORT = 5999          # a wayvnc of the test's own, beside the sandbox's
LAYER_AFTER_MS = 2500    # the test program maps its layer this long after its window: testwin has returned by then

DESK = """
import QtQuick
import Quickshell
FloatingWindow {
    implicitWidth: 400; implicitHeight: 300; title: "desk-probe"
    TextEdit { anchors.fill: parent; focus: true; Keys.onPressed: e => console.warn("KEY " + e.text) }
}"""

LAYER = """
import QtQuick
import Quickshell
import Quickshell.Wayland
Scope {
    FloatingWindow { id: win; implicitWidth: 300; implicitHeight: 200; color: "#252" }
    PanelWindow {
        id: p; visible: false; color: "#80ff0000"
        %(screen)s
        anchors { top: true; left: true }
        implicitWidth: 200; implicitHeight: 100
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "test4261"
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.%(focus)s
    }
    Timer { interval: %(after)d; running: true; onTriggered: p.visible = true }
}"""


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=60)


def layers():
    """The mapped layers: {namespace: keyboard_interactivity} (hyprctl's JSON hasn't the latter)."""
    said = run("hyprctl", "repl", 'local o = {} for _, l in ipairs(hl.get_layers()) do if l.mapped then '
               'o[#o + 1] = l.namespace .. "=" .. tostring(l.keyboard_interactivity) end end return table.concat(o, " ")')
    return {a: int(b) for a, _, b in (w.partition("=") for w in said.stdout.split()) if b.isdigit()}


class Vnc:
    """Plain RFB key events: they come through Hyprland's seat, as a key the user types."""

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

    def type(self, ch):
        for down in (1, 0):
            self.s.sendall(struct.pack(">BBHI", 4, down, 0, ord(ch)))
            time.sleep(0.05)
        time.sleep(0.3)

    def close(self):
        self.s.close()


@unittest.skipUnless(IN_SANDBOX and shutil.which("wayvnc") and shutil.which("qs"),
                     "opens windows and types: only in the sandbox (nightdrive sandbox exec)")
class Layers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cfg = os.path.join(cls.tmp, "wayvnc.cfg")
        with open(cfg, "w") as f:
            f.write(f"address=127.0.0.1\nport={VNC_PORT}\nenable_auth=false\n")
        cls.vnc_proc = subprocess.Popen(["wayvnc", "-C", cfg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.log = os.path.join(cls.tmp, "desk.log")
        cls.qml(cls, "desk", DESK)
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "NIGHTDRIVE_TESTWIN")}
        with open(cls.log, "w") as log:
            cls.desk = subprocess.Popen(["qs", "-p", os.path.join(cls.tmp, "desk")], stdout=log,
                                        stderr=subprocess.STDOUT, env={**env, "NO_COLOR": "1"})
        time.sleep(3)
        cls.vnc = Vnc(VNC_PORT)

    @classmethod
    def tearDownClass(cls):
        cls.vnc.close()
        cls.desk.terminate()
        cls.vnc_proc.terminate()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def qml(self, name, text):
        os.makedirs(os.path.join(self.tmp, name), exist_ok=True)
        with open(os.path.join(self.tmp, name, "shell.qml"), "w") as f:
            f.write(text)
        return os.path.join(self.tmp, name)

    def keys(self):
        with open(self.log, errors="replace") as f:
            return [ln.rpartition("KEY ")[2].strip() for ln in f if "qml" in ln and "KEY " in ln]

    def assertDeskTypes(self, ch):
        self.vnc.type(ch)
        self.assertEqual(self.keys()[-1:], [ch], "the key didn't reach the desk's window")

    def keep(self, *cmd, options=()):
        r = run(TESTWIN, "--keep", *options, "--", *cmd)
        self.assertEqual(r.returncode, 0, r.stderr)
        name = r.stdout.split()[0]
        self.addCleanup(run, TESTWIN, "close", name)
        return name

    def layer_test(self, focus, screen="screen: win.screen"):
        name = self.keep("qs", "-p", self.qml(focus, LAYER % {"focus": focus, "after": LAYER_AFTER_MS,
                                                              "screen": screen}))
        time.sleep(LAYER_AFTER_MS / 1000 + 1)
        return name

    def test_exclusive_closed(self):
        self.assertDeskTypes("a")
        name = self.layer_test("Exclusive")
        self.assertNotIn("test4261", layers())
        self.assertDeskTypes("b")
        r = run(TESTWIN, "shot", name, os.path.join(self.tmp, "x.png"))
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("test4261 asked for the keyboard", r.stderr)

    def test_on_demand_given_back(self):
        name = self.layer_test("OnDemand")
        self.assertEqual(layers().get("test4261"), 2)
        self.assertDeskTypes("c")
        r = run(TESTWIN, "shot", name, os.path.join(self.tmp, "x.png"))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_on_the_desk_closed(self):
        # Names no screen: Hyprland's focused one, the user's (#5747)
        name = self.layer_test("None", screen="")
        self.assertNotIn("test4261", layers())
        r = run(TESTWIN, "shot", name, os.path.join(self.tmp, "x.png"))
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("its layer test4261 came to your desk", r.stderr)

    def test_files_quick_look(self):
        home = os.path.join(self.tmp, "home")       # what Files shows: the test window's own home (#5044)
        os.makedirs(home)
        with open(os.path.join(home, "test4261.txt"), "w") as f:
            f.write("Quick Look on the test screen (#4261)\n")
        name = self.keep("qs", "-p", FILES_APP, options=("--fill", home))
        time.sleep(2)
        for key in ("j", "space"):
            r = run(TESTWIN, "keys", name, key)
            self.assertEqual(r.returncode, 0, r.stderr)
            time.sleep(1.5)
        self.assertEqual(layers().get("nightdrive-files-preview"), 0)
        self.assertDeskTypes("d")
        r = run(TESTWIN, "shot", name, os.path.join(self.tmp, "x.png"))
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
