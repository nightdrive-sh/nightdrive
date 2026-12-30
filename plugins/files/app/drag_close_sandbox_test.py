#!/usr/bin/env python3
"""A file dragged out of Files stays on the pointer though its window is closed meanwhile (#6348), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/plugins/files/app/drag_close_sandbox_test.py

The real Files beside a window that takes files, the pointer and ⌘W as a user's (through VNC, so that Hyprland's bind
fires): a file is dragged, the window closed with the button down, and the file dropped in the other one. The closed
window is out of sight at once, and Files ends once the drag is over, dropped or cancelled. FILES_APP=DIR tries another
checkout's Files.

It opens real windows and moves the pointer, so it runs only inside the sandbox's container, never on a desktop someone
uses: elsewhere (CI, check.py, your own Hyprland) it skips itself.
"""

import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "kit"))
from waituntil import until  # noqa: E402

IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
APP = os.environ.get("FILES_APP", str(HERE))
VNC_PORT = 5997          # a wayvnc of the test's own (hypr/close_keys_sandbox_test.py has 5998)
TAKER = "drag-taker-6348"
SUPER, KEY_W = (0xffeb, 0xdb), (0x77, 0x11)     # keysym, XT scancode: Hyprland's binds want real keys

# Takes files in its right half only, so the left one is where a drop is cancelled
TAKER_QML = """
import QtQuick
import Quickshell
FloatingWindow { implicitWidth: 500; implicitHeight: 400; title: "%s"; color: "#225"
    DropArea { width: parent.width / 2; height: parent.height; x: width
        onEntered: console.warn("OVER")
        onDropped: e => { console.warn("GOT " + JSON.stringify(e.urls.map(String))); e.accept(Qt.CopyAction) } } }
""" % TAKER


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=60)


def windows(title):
    return [c for c in json.loads(run("hyprctl", "-j", "clients").stdout or "[]") if c["title"] == title and c["mapped"]]


class Vnc:
    """The pointer and keys of a user. A wayvnc of its own each time: one may stop taking presses once the cursor's
    shape has changed"""
    def __init__(self, tmp):
        cfg = os.path.join(tmp, "wayvnc.cfg")
        Path(cfg).write_text(f"address=127.0.0.1\nport={VNC_PORT}\nenable_auth=false\n")
        self.proc = subprocess.Popen(["wayvnc", "-C", cfg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.s = until(self.connect)
        self.s.recv(12)
        self.s.sendall(b"RFB 003.008\n")
        self.s.recv(self.s.recv(1)[0])
        self.s.sendall(b"\1")
        self.s.recv(4)
        self.s.sendall(b"\1")
        self.s.recv(self.head(24))
        self.s.sendall(struct.pack(">BxHi", 2, 1, -258))    # QEMU extended key events
        self.scale = json.loads(run("hyprctl", "-j", "monitors").stdout)[0]["scale"]

    @staticmethod
    def connect():
        try:
            return socket.create_connection(("127.0.0.1", VNC_PORT), timeout=5)
        except OSError:
            return None

    def head(self, n):
        return struct.unpack(">I", self.s.recv(n)[20:24])[0]

    def move(self, x, y, down=False):
        self.s.sendall(struct.pack(">BBHH", 5, int(down), round(x * self.scale), round(y * self.scale)))
        time.sleep(0.03)

    def slide(self, a, b, steps=12):
        for i in range(1, steps + 1):
            self.move(a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps, True)

    def chord(self, *keys):
        for down, ks in ((1, keys), (0, keys[::-1])):
            for k in ks:
                self.s.sendall(struct.pack(">BBHII", 255, 0, down, *k))
                time.sleep(0.05)

    def close(self):
        self.s.close()
        self.proc.terminate()
        self.proc.wait(10)


@unittest.skipUnless(IN_SANDBOX and shutil.which("wayvnc") and shutil.which("qs"),
                     "opens windows and moves the pointer: only in the sandbox (nightdrive sandbox exec)")
class DragClose(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.folder = os.path.join(self.tmp, "folder")
        os.makedirs(self.folder)
        for i in range(60):      # files wherever the list is pressed
            Path(self.folder, f"file {i:02}.txt").write_text("x\n")
        conf = os.path.join(self.tmp, "taker")
        os.makedirs(conf)
        Path(conf, "shell.qml").write_text(TAKER_QML)
        self.files, self.files_log = self.start(APP, "files")
        until(lambda: windows("Files"))
        until(lambda: self.ipc("openFolder", self.folder).returncode == 0)
        until(lambda: self.folder in self.ipc("selection").stdout)
        self.taker, self.taker_log = self.start(conf, "taker")
        until(lambda: windows(TAKER))
        self.vnc = Vnc(self.tmp)
        self.addCleanup(self.vnc.close)

    def start(self, path, name):
        log = os.path.join(self.tmp, name + ".log")
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "NIGHTDRIVE_TESTWIN")}
        env["XDG_STATE_HOME"] = os.path.join(self.tmp, "state")     # else Files brings back the last test's windows
        with open(log, "w") as f:
            proc = subprocess.Popen(["qs", "-p", path], stdout=f, stderr=f, env=dict(env, NO_COLOR="1", QT_QUICK_BACKEND="software"))
        self.addCleanup(proc.wait, 10)
        self.addCleanup(proc.terminate)
        return proc, log

    def ipc(self, *args):
        return run("qs", "-p", APP, "ipc", "call", "files", *args)

    def said(self, word):
        return [line.partition(word)[2].strip() for line in Path(self.taker_log).read_text().splitlines() if word in line]

    def spot(self, title, across, down=0.5):
        w = windows(title)[-1]
        return w["at"][0] + w["size"][0] * across, w["at"][1] + w["size"][1] * down

    def drag_and_close(self):
        """A file on the pointer, the button down, and the window it came from closed with ⌘W."""
        run("hyprctl", "dispatch", f'hl.dsp.focus({{ window = "address:{windows("Files")[-1]["address"]}" }})')
        before = len(windows("Files"))
        at = self.spot("Files", 0.5)
        self.vnc.move(*at)
        time.sleep(0.3)
        self.vnc.move(*at, True)
        time.sleep(0.3)
        out = (at[0] + 60, at[1] + 40)
        self.vnc.slide(at, out)
        time.sleep(0.5)
        self.vnc.chord(SUPER, KEY_W)
        until(lambda: len(windows("Files")) == before - 1)
        time.sleep(0.5)          # the other windows are where they stay
        return out

    def let_go(self, start, across):
        to = self.spot(TAKER, across)
        self.vnc.slide(start, to)
        time.sleep(0.3)
        self.vnc.move(*to)

    def test_dropped(self):
        start = self.drag_and_close()
        self.assertIsNone(self.files.poll(), "Files ended with the file on the pointer")
        self.let_go(start, 0.75)
        got = json.loads(until(lambda: self.said("GOT "))[0])
        self.assertEqual(len(got), 1)
        self.assertIn(self.folder, got[0])
        self.assertEqual(until(lambda: self.files.poll() is not None and [self.files.returncode]), [0])
        self.assertNotIn("WARN: same value", Path(self.files_log).read_text())      # the window made twice, or anew

    def test_cancelled(self):
        start = self.drag_and_close()
        self.let_go(start, 0.25)
        self.assertEqual(until(lambda: self.files.poll() is not None and [self.files.returncode]), [0])
        self.assertEqual(self.said("GOT "), [])

    def test_one_of_two(self):
        self.ipc("newWindow", self.folder)
        until(lambda: len(windows("Files")) == 2)
        time.sleep(1)
        start = self.drag_and_close()
        self.let_go(start, 0.75)
        self.assertIn(self.folder, until(lambda: self.said("GOT "))[0])
        time.sleep(1)
        self.assertIsNone(self.files.poll(), "the other window went too: " + Path(self.files_log).read_text()[-2000:])
        self.assertEqual(len(windows("Files")), 1)
        self.assertIn(self.folder, self.ipc("selection").stdout)

    def test_closed_without_a_drag(self):
        self.vnc.move(*self.spot("Files", 0.5))
        run("hyprctl", "dispatch", f'hl.dsp.focus({{ window = "address:{windows("Files")[0]["address"]}" }})')
        self.vnc.chord(SUPER, KEY_W)
        self.assertEqual(until(lambda: self.files.poll() is not None and [self.files.returncode]), [0])


if __name__ == "__main__":
    unittest.main()
