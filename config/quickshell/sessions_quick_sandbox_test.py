#!/usr/bin/env python3
"""A click on a quick task's icon in the bottom bar opens its task in Tasks (#4513), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/quickshell/sessions_quick_sandbox_test.py

The desktop's Quickshell may run with a PATH without ~/.local/bin (Hyprland's environment), and the click's
`tasks quick open` then started the step's bare `tasks task N` in vain: nothing happened, and nothing said why. So the
test restarts the sandbox's qs with such a PATH, clicks the icon as a user does (an RFB pointer event through wayvnc,
which goes through Hyprland's seat), and waits for Tasks' window. It restores the supervised qs after.

It restarts the bar and opens windows, so it runs only inside the sandbox's container: elsewhere it skips itself.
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
HOME = os.path.expanduser("~")
TASKS = os.path.join(HOME, ".local/bin/tasks")
SHELL = os.path.join(HOME, ".config/hypr/scripts/desktop-shell")
BAR_FILE = os.path.join(HOME, ".local/state/nightdrive/claude-sessions-bar")
PARTS_FILE = os.path.join(HOME, ".local/state/nightdrive/bottom-bar.json")
TASKS_UNIT = os.path.join(HOME, "nightdrive/plugins/tasks/systemd/nightdrive-tasks-due.timer")   # Tasks counts as installed
VNC_PORT = 5998          # a wayvnc of the test's own, beside the sandbox's (and test_layers' 5999)
NARROW_PATH = "/usr/local/bin:/usr/bin"   # Hyprland's, as the user's qs had it
# The icon's centre from the screen's right edge, in logical px: SessionsBar's pad 8, then half of SessionsQuick's cell
# (6 + 16 + 6). Ask Claude, otherwise at its right, is turned off for the test: its width is its name's, in the font
ICON_FROM_RIGHT = 8 + 14
OPEN_WAIT = 20           # s for Tasks' window to come


def run(*args, **kw):
    return subprocess.run(args, capture_output=True, text=True, timeout=60, **kw)


def clients():
    return json.loads(run("hyprctl", "clients", "-j").stdout or "[]")


def tasks_windows():
    return [c for c in clients() if "tasks" in (c.get("class", "") + c.get("title", "")).lower()]


class Vnc:
    """RFB pointer events: they come through Hyprland's seat, as the user's mouse"""

    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.s.recv(12)
        self.s.sendall(b"RFB 003.008\n")
        self.s.recv(self.s.recv(1)[0])     # security types
        self.s.sendall(b"\1")               # none
        self.s.recv(4)
        self.s.sendall(b"\1")               # shared
        init = self.s.recv(24)
        self.w, self.h = struct.unpack(">HH", init[:4])
        self.s.recv(struct.unpack(">I", init[20:24])[0])

    def click(self, x, y):
        """x y in the framebuffer's physical px; the button held a moment, as a hand does"""
        self.s.sendall(struct.pack(">BBHH", 5, 0, x, y))
        time.sleep(0.5)                     # hover first: the bar's MouseArea sees the pointer come
        self.s.sendall(struct.pack(">BBHH", 5, 1, x, y))
        time.sleep(0.2)
        self.s.sendall(struct.pack(">BBHH", 5, 0, x, y))

    def close(self):
        self.s.close()


@unittest.skipUnless(IN_SANDBOX and shutil.which("wayvnc") and os.path.exists(TASKS),
                     "restarts the bar and clicks: only in the sandbox (nightdrive sandbox exec)")
class QuickClick(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with open(BAR_FILE, "w") as f:
            f.write("on\n")
        self.hide_ask()
        run("systemctl", "--user", "enable", TASKS_UNIT)
        run(os.path.join(HOME, ".local/bin/nightdrive"), "plugins", "installed")
        self.n = str(json.loads(run(TASKS, "add", "Send the build", "--json").stdout)["number"])
        run(TASKS, "edit", "--step", "Send it to TestFlight", self.n)
        for c in tasks_windows():           # a Tasks window from before would pass the test by itself
            run("hyprctl", "dispatch", f"hl.dsp.window.close({{ window = 'address:{c['address']}' }})")
        # The bar with the narrow PATH: a clean `qs kill` ends the supervisor too, so this qs is the only one
        run("qs", "kill", "--any-display")
        time.sleep(1)
        env = {**os.environ, "PATH": NARROW_PATH}
        env.pop("CLAUDECODE", None)
        subprocess.Popen(["setsid", "-f", "qs"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         cwd=HOME)
        time.sleep(5)
        cfg = os.path.join(self.tmp, "wayvnc.cfg")
        with open(cfg, "w") as f:
            f.write(f"address=127.0.0.1\nport={VNC_PORT}\nenable_auth=false\n")
        self.vnc_proc = subprocess.Popen(["wayvnc", "-C", cfg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
        self.vnc = Vnc(VNC_PORT)

    def hide_ask(self):
        """Ask Claude out of the bar (Settings › Bottom bar), and the parts as they were after the test"""
        before = None
        if os.path.exists(PARTS_FILE):
            with open(PARTS_FILE) as f:
                before = f.read()

        def restore():
            if before is None:
                os.remove(PARTS_FILE)
            else:
                with open(PARTS_FILE, "w") as f:
                    f.write(before)
        with open(PARTS_FILE, "w") as f:
            f.write('{"hidden": ["ask"]}\n')
        self.addCleanup(restore)

    def tearDown(self):
        self.vnc.close()
        self.vnc_proc.terminate()
        run(TASKS, "trash", self.n)
        run(SHELL, "restart")               # the supervised qs again, with the session's environment
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_click_opens_the_steps_task(self):
        # The bar's layer, in logical px; wayvnc's framebuffer is the output's physical px
        bar = next(l for v in json.loads(run("hyprctl", "layers", "-j").stdout).values()
                   for ls in v["levels"].values() for l in ls if l["namespace"] == "nightdrive-sessions")
        mon = next(m for m in json.loads(run("hyprctl", "monitors", "-j").stdout) if m["focused"])
        scale = mon["scale"]
        x = round((bar["x"] + bar["w"] - ICON_FROM_RIGHT) * scale)
        y = round((bar["y"] + bar["h"] / 2) * scale)
        self.vnc.click(x, y)
        for _ in range(OPEN_WAIT * 4):
            if tasks_windows():
                break
            time.sleep(0.25)
        self.assertTrue(tasks_windows(), "the click opened no Tasks window")


if __name__ == "__main__":
    unittest.main(verbosity=2)
