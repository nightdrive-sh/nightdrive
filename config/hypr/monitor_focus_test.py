#!/usr/bin/env python3
"""⌘ + an arrow at a screen's edge goes on to a window on the screen beside it (monitor-focus.lua, #4193), in the
sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/hypr/monitor_focus_test.py

Three screens as on a desk: the sandbox's own, a "USB" one on its left, and a "LAPTOP" one below that. Within a space the
arrows move as before; at the edge ⌘← goes to the USB screen's window and ⌘↓ from there to the laptop's; to a screen
with no window, or where no screen touches, the focus stays where it was. Checked with the active window, as
`hyprctl activewindow` gives it.

It opens real windows (kitty) and screens, so it runs only inside the sandbox's container, never on a desktop someone
uses: elsewhere (CI, check.py without a desktop, your own Hyprland) it skips itself.
"""

import json
import os
import signal
import subprocess
import time
import unittest

PREFIX = "mftest_"                # the test windows' titles
SCREENS = {"MFUSB": "-1920x0", "MFLAPTOP": "-1920x1080"}   # left of the main one, and below that (scale 1, 1920x1080)
SETTLE = 0.6

IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))


def hyprctl(*args):
    return subprocess.run(["hyprctl", *args], capture_output=True, text=True, check=True).stdout


def clients():
    return [c for c in json.loads(hyprctl("-j", "clients")) if c["title"].startswith(PREFIX)]


def address(title):
    return next((c["address"] for c in clients() if c["title"] == PREFIX + title), None)


def monitors():
    return {m["name"]: m for m in json.loads(hyprctl("-j", "monitors"))}


def active():
    """The active window's title without the prefix, from `hyprctl activewindow` ("" for none or another window)."""
    t = json.loads(hyprctl("-j", "activewindow") or "{}").get("title", "")
    return t.removeprefix(PREFIX) if t.startswith(PREFIX) else ""


def open_window(title, ws):
    hyprctl("dispatch", f'hl.dsp.exec_cmd("kitty -T {PREFIX}{title} sleep 600", {{ workspace = "{ws} silent" }})')
    for _ in range(80):
        if address(title):
            time.sleep(SETTLE)
            return
        time.sleep(0.1)
    raise AssertionError(f"{title} didn't open")


def focus(title):
    hyprctl("dispatch", f'hl.dsp.focus({{ window = "address:{address(title)}" }})')
    time.sleep(0.3)


def press(direction):
    """What ⌘ + the arrow does (bindings.lua)."""
    hyprctl("eval", f'NIGHTDRIVE_FOCUS("{direction}")')
    time.sleep(0.3)


@unittest.skipUnless(IN_SANDBOX, "opens windows: only inside nightdrive sandbox (nightdrive sandbox exec python3 …)")
class EdgeFocus(unittest.TestCase):
    """Built up in order, each step a check: unittest runs the methods in name order."""

    @classmethod
    def setUpClass(cls):
        mons = monitors()
        cls.made = [n for n in SCREENS if n not in mons]
        for n in cls.made:
            hyprctl("output", "create", "headless", n)
        time.sleep(1)
        hyprctl("eval", "; ".join(f'hl.monitor({{ output = "{n}", mode = "1920x1080", position = "{p}", scale = 1 }})'
                                  for n, p in SCREENS.items()))
        time.sleep(1)
        mons = monitors()
        main = next(n for n in mons if n not in SCREENS and not n.startswith("HEADLESS-"))
        cls.ws = {k: mons[n]["activeWorkspace"]["id"] for k, n in (("main", main), ("usb", "MFUSB"), ("laptop", "MFLAPTOP"))}
        taken = [c["title"] for c in json.loads(hyprctl("-j", "clients")) if c["workspace"]["id"] in cls.ws.values()]
        if taken:
            raise unittest.SkipTest(f"the screens' workspaces {sorted(cls.ws.values())} aren't empty: {taken}")
        open_window("m1", cls.ws["main"])
        open_window("m2", cls.ws["main"])   # dwindle: m1 left, m2 right
        open_window("u", cls.ws["usb"])

    @classmethod
    def tearDownClass(cls):
        for c in clients():
            try:
                os.kill(c["pid"], signal.SIGTERM)
            except ProcessLookupError:
                pass
        for n in cls.made:
            subprocess.run(["hyprctl", "output", "remove", n], capture_output=True)

    def test_1_within_the_space_as_before(self):
        focus("m2")
        press("left")
        self.assertEqual(active(), "m1")

    def test_2_left_at_the_edge_goes_to_the_usb_screen(self):
        focus("m1")
        press("left")
        self.assertEqual(active(), "u")

    def test_3_down_to_a_screen_with_no_window_stays(self):
        focus("u")
        press("down")
        self.assertEqual(active(), "u")

    def test_4_down_to_the_laptop_window(self):
        open_window("l", self.ws["laptop"])
        focus("u")
        press("down")
        self.assertEqual(active(), "l")

    def test_5_no_screen_touching_stays(self):
        focus("l")
        press("right")   # the main screen ends above the laptop's top edge: they don't touch
        self.assertEqual(active(), "l")
        press("left")    # nothing at all on that side
        self.assertEqual(active(), "l")

    def test_6_back_up_and_right_to_the_nearest(self):
        focus("l")
        press("up")
        self.assertEqual(active(), "u")
        press("right")   # m1 lies along the shared edge, m2 further in
        self.assertEqual(active(), "m1")


if __name__ == "__main__":
    unittest.main()
