#!/usr/bin/env python3
"""⌘0 and ⌘§ follow the screens there are (display.lua, bindings.lua, #5394), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/hypr/screen_workspaces_sandbox_test.py

The sandbox's own screen (WAYLAND-1) is the external display; a headless "eDP-1" is the laptop's screen (the lid open;
gone, as Hyprland leaves a closed lid's screen out of its list), and a headless "DP-9" a second external display.
Built up in order:
1. Lid closed, one display: ⌘§ does nothing, ⌘0 is workspace 10 on the display, ⌘⇧0 moves a window there.
2. The lid opens: 10 goes to the laptop's screen with its window; ⌘0 goes there, ⌘§ still does nothing.
3. A second display: ⌘§ goes to its workspace 11, ⌘⇧§ moves a window there; ⌘0 is the laptop's screen's.
4. Lid closed, two displays: 10 is on the main display, not the second one, even with the focus there.
Keys are pressed as a user presses them (through VNC, so Hyprland's binds fire).

It opens real windows and screens and presses keys, so it runs only inside the sandbox's container, never on a desktop
someone uses: elsewhere (CI, check.py without a desktop, your own Hyprland) it skips itself.
"""

import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import tempfile
import time
import unittest

IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
VNC_PORT = 5997          # a wayvnc of the test's own (close_keys 5998, test_layers 5999)
MAIN, LAPTOP, SIDE = "WAYLAND-1", "eDP-1", "DP-9"
PREFIX = "swtest_"       # the test windows' titles
SETTLE = 1.0             # for a key's bind, a reload and the arranging after a screen comes

# QEMU extended key events (keysym, XT scancode): Hyprland's binds see a chord only as real keys with their codes
SUPER = (0xffeb, 0xdb)
SHIFT = (0xffe1, 0x2a)
KEY_0 = (0x30, 0x0b)
KEY_1 = (0x31, 0x02)
KEY_SECTION = (0x60, 0x29)   # the key left of 1: grave on a US layout, § on a Nordic one; bound as both


def hyprctl(*args):
    return subprocess.run(["hyprctl", *args], capture_output=True, text=True, timeout=30).stdout


def monitors():
    return {m["name"]: m for m in json.loads(hyprctl("-j", "monitors") or "[]")}


def workspaces():
    return {w["id"]: w for w in json.loads(hyprctl("-j", "workspaces") or "[]") if "id" in w}


def active():
    return json.loads(hyprctl("-j", "activeworkspace") or "{}").get("id")


def clients():
    return [c for c in json.loads(hyprctl("-j", "clients") or "[]") if c["title"].startswith(PREFIX)]


def window(title):
    return next((c for c in clients() if c["title"] == PREFIX + title), None)


def wait(cond, what, tries=60):
    for _ in range(tries):
        if cond():
            return
        time.sleep(0.2)
    raise AssertionError(what)


def screen(name, there):
    """A screen comes or goes, and display.lua's rules and arranging follow (its monitor.added, scripts/lid)."""
    if (name in monitors()) == there:
        return
    hyprctl("output", "create" if there else "remove", *(["headless", name] if there else [name]))
    if there:
        hyprctl("eval", f'hl.monitor({{ output = "{name}", mode = "1280x800", position = "auto", scale = 1 }})')
    wait(lambda: (name in monitors()) == there, f"{name} didn't {'come' if there else 'go'}")
    time.sleep(SETTLE * 3)   # the reload, then NightdriveArrangeWorkspaces
    hyprctl("reload")        # once more, with the screen in Hyprland's list for certain
    time.sleep(SETTLE * 2)


def open_window(title):
    hyprctl("dispatch", f'hl.dsp.exec_cmd("kitty -T {PREFIX}{title} sleep 600")')
    wait(lambda: window(title), f"{title} didn't open")
    hyprctl("dispatch", f'hl.dsp.focus({{ window = "address:{window(title)["address"]}" }})')
    time.sleep(0.5)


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


@unittest.skipUnless(IN_SANDBOX and shutil.which("wayvnc") and shutil.which("kitty"),
                     "opens screens and windows and presses keys: only in the sandbox (nightdrive sandbox exec)")
class ScreenWorkspaces(unittest.TestCase):
    """Built up in order, each step a check: unittest runs the methods in name order."""

    @classmethod
    def setUpClass(cls):
        taken = [c["title"] for c in json.loads(hyprctl("-j", "clients") or "[]")
                 if c["workspace"]["id"] in (10, 11)]
        if taken:
            raise unittest.SkipTest(f"workspaces 10 and 11 aren't empty: {taken}")
        cls.tmp = tempfile.mkdtemp()
        cfg = os.path.join(cls.tmp, "wayvnc.cfg")
        with open(cfg, "w") as f:
            f.write(f"address=127.0.0.1\nport={VNC_PORT}\nenable_auth=false\n")
        cls.vnc_proc = subprocess.Popen(["wayvnc", "-o", MAIN, "-C", cfg],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
        cls.vnc = Vnc(VNC_PORT)
        screen(SIDE, False)
        screen(LAPTOP, False)   # the lid closed

    @classmethod
    def tearDownClass(cls):
        for c in clients():
            try:
                os.kill(c["pid"], signal.SIGTERM)
            except ProcessLookupError:
                pass
        cls.vnc.close()
        cls.vnc_proc.terminate()
        shutil.rmtree(cls.tmp, ignore_errors=True)
        screen(SIDE, False)
        screen(LAPTOP, False)
        hyprctl("dispatch", 'hl.dsp.focus({ workspace = 1 })')

    def go(self, *keys):
        self.vnc.chord(SUPER, *keys)

    def test_1_lid_closed_one_display(self):
        self.go(KEY_1)
        self.assertEqual(active(), 1)
        self.go(KEY_SECTION)
        self.assertEqual(active(), 1, "⌘§ went somewhere without a second display")
        self.assertNotIn(11, workspaces(), "⌘§ made workspace 11")
        open_window("a")
        self.go(SHIFT, KEY_0)
        wait(lambda: window("a")["workspace"]["id"] == 10, "⌘⇧0 didn't move the window to 10")
        self.go(KEY_0)
        self.assertEqual(active(), 10)
        self.assertEqual(workspaces()[10]["monitor"], MAIN)

    def test_2_lid_opens(self):
        screen(LAPTOP, True)
        wait(lambda: workspaces().get(10, {}).get("monitor") == LAPTOP, "10 didn't go to the laptop's screen")
        self.assertEqual(window("a")["workspace"]["id"], 10, "10's window didn't go with it")
        self.go(KEY_1)
        self.go(KEY_0)
        self.assertEqual(active(), 10)
        self.assertEqual(monitors()[LAPTOP]["activeWorkspace"]["id"], 10)
        self.go(KEY_SECTION)
        self.assertEqual(active(), 10, "⌘§ went somewhere without a second display")
        self.assertNotIn(11, workspaces())

    def test_3_second_display(self):
        screen(SIDE, True)
        wait(lambda: monitors()[SIDE]["activeWorkspace"].get("id") == 11, "the second display isn't on 11")
        self.go(KEY_1)
        open_window("b")
        self.go(SHIFT, KEY_SECTION)
        wait(lambda: window("b")["workspace"]["id"] == 11, "⌘⇧§ didn't move the window to 11")
        self.go(KEY_1)
        self.go(KEY_SECTION)
        self.assertEqual(active(), 11)
        self.assertEqual(json.loads(hyprctl("-j", "activeworkspace"))["monitor"], SIDE)
        self.go(KEY_0)
        self.assertEqual(active(), 10)
        self.assertEqual(json.loads(hyprctl("-j", "activeworkspace"))["monitor"], LAPTOP)

    def test_4_lid_closed_two_displays(self):
        screen(LAPTOP, False)
        hyprctl("dispatch", f'hl.dsp.focus({{ monitor = "{SIDE}" }})')
        time.sleep(0.5)
        self.go(KEY_0)
        self.assertEqual(active(), 10)
        self.assertEqual(workspaces()[10]["monitor"], MAIN, "10 isn't on the main display with the lid closed")
        self.go(KEY_SECTION)
        self.assertEqual(active(), 11, "⌘§ didn't go to the second display with the lid closed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
