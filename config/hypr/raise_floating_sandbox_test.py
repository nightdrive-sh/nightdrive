#!/usr/bin/env python3
"""An app brought up comes over the other floating windows (#6148), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/hypr/raise_floating_sandbox_test.py

A floating app (the probe, a background app as 1Password is) lies under another floating window. The launcher's row, a
click on its notification (scripts/focus-app) and its key (scripts/launch-or-focus) bring it over that window, from the
workspace and from special:bg. Tiled windows stay where they were and only get the focus. Before #6148 the probe got
the keyboard but stayed under. SHOTS=DIR leaves a picture of each case there.

It opens real windows and the launcher, so it runs only inside the sandbox's container, never on a desktop someone
uses: elsewhere (CI, check.py without a desktop, your own Hyprland) it skips itself.
"""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
SCRIPTS = os.path.expanduser("~/.config/hypr/scripts")
ENTRY = os.path.expanduser("~/.local/share/applications/raise-probe.desktop")
NAME = "Raise Probe"          # the app in the launcher and in background-apps
PROBE, OTHER = "raise-probe", "raise-other"      # window classes
SHOTS = os.environ.get("SHOTS")
SETTLE = 1.0                  # a window's move and its animation

WINDOW = """//@ pragma AppId %s
import QtQuick
import Quickshell
FloatingWindow {
    implicitWidth: 700; implicitHeight: 450; title: "%s"; color: "%s"
    Text { anchors.centerIn: parent; text: "%s"; color: "white"; font.pixelSize: 48 }
}
"""


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=60)


def dispatch(what):
    said = run("hyprctl", "dispatch", what).stdout.strip()
    if said != "ok":
        raise RuntimeError(f"{what}: {said}")


def ipc(*args):
    return run("qs", "ipc", "call", *args).stdout.strip()


def clients():
    """The open windows, in Hyprland's drawing order: the last one is on top."""
    return json.loads(run("hyprctl", "-j", "clients").stdout or "[]")


def window(cls):
    return next((c for c in clients() if c["class"] == cls), None)


def wait(what, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = what()
        if got:
            return got
        time.sleep(0.2)
    return None


@unittest.skipUnless(IN_SANDBOX and shutil.which("qs"),
                     "opens windows and the launcher: only in the sandbox (nightdrive sandbox exec)")
class RaiseFloating(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.dirname(ENTRY), exist_ok=True)
        with open(ENTRY, "w") as f:
            f.write(f"[Desktop Entry]\nType=Application\nName={NAME}\nExec=true\nStartupWMClass={PROBE}\n")
        # Reloads Hyprland's config: before the windows, whose rules it reads
        run(f"{SCRIPTS}/background-apps", "set", NAME, "on", f"^{PROBE}$")
        time.sleep(SETTLE)

    @classmethod
    def tearDownClass(cls):
        run(f"{SCRIPTS}/background-apps", "set", NAME, "off")
        os.unlink(ENTRY)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def open(self, cls, colour, floating):
        conf = os.path.join(self.tmp, f"{self.id().rpartition('.')[2]}-{cls}")
        os.makedirs(conf)
        with open(os.path.join(conf, "shell.qml"), "w") as f:
            f.write(WINDOW % (cls, cls, colour, cls))
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "NIGHTDRIVE_TESTWIN")}
        proc = subprocess.Popen(["qs", "-p", conf], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        self.addCleanup(proc.wait, 10)
        self.addCleanup(proc.terminate)
        w = wait(lambda: window(cls))
        self.assertTrue(w, f"{cls} didn't open")
        at = f'window = "address:{w["address"]}"'
        dispatch(f'hl.dsp.window.float({{ action = "{"enable" if floating else "disable"}", {at} }})')
        self.assertEqual(window(cls)["floating"], floating)
        if floating:
            # The first window opens as large as the screen, and would cover the other one
            dispatch(f"hl.dsp.window.resize({{ x = 700, y = 450, {at} }})")
            dispatch(f"hl.dsp.window.center({{ {at} }})")
        return at

    def under(self):
        """The probe open and floating, the other one floating over it with the focus."""
        self.probe = self.open(PROBE, "#a03050", True)
        other = self.open(OTHER, "#205080", True)
        dispatch(f"hl.dsp.window.move({{ x = 120, y = 90, relative = true, {other} }})")
        dispatch(f"hl.dsp.focus({{ {other} }})")
        dispatch(f'hl.dsp.window.alter_zorder({{ mode = "top", {other} }})')
        time.sleep(SETTLE)
        self.assertEqual(self.order(), [PROBE, OTHER])

    def order(self):
        return [c["class"] for c in clients() if c["class"] in (PROBE, OTHER)]

    def shot(self):
        if SHOTS:
            run("grim", os.path.join(SHOTS, self.id().rpartition(".")[2] + ".png"))

    def check_on_top(self):
        time.sleep(SETTLE)
        self.shot()
        self.assertEqual(json.loads(run("hyprctl", "-j", "activewindow").stdout)["class"], PROBE)
        self.assertEqual(self.order(), [OTHER, PROBE], "the app brought up stayed under the other window")

    def launcher(self):
        """Its row in the launcher, opened as Enter does."""
        ipc("launcher", "toggle")
        self.addCleanup(ipc, "launcher", "close")
        time.sleep(SETTLE)
        ipc("launcher", "setQuery", NAME)

        def row():
            rows = json.loads(ipc("launcher", "rows") or "{}").get("rows", [])
            return next(([i] for i, r in enumerate(rows) if NAME in json.dumps(r)), None)
        at = wait(row)
        self.assertTrue(at, "the launcher has no row for the probe")
        ipc("launcher", "pick", str(at[0]))

    def test_launcher(self):
        self.under()
        self.launcher()
        self.check_on_top()

    def test_notification(self):
        self.under()
        run(f"{SCRIPTS}/focus-app", NAME, PROBE, PROBE)
        self.check_on_top()

    def test_key(self):
        self.under()
        run(f"{SCRIPTS}/launch-or-focus", f"^{PROBE}$", "true")
        self.check_on_top()

    def test_from_background(self):
        self.under()
        dispatch(f'hl.dsp.window.move({{ workspace = "special:bg", follow = false, {self.probe} }})')
        time.sleep(SETTLE)
        self.assertEqual(window(PROBE)["workspace"]["name"], "special:bg")
        run(f"{SCRIPTS}/launch-or-focus", f"^{PROBE}$", "true")
        self.check_on_top()
        self.assertNotEqual(window(PROBE)["workspace"]["name"], "special:bg")

    def test_tiled_stay(self):
        self.open(PROBE, "#a03050", False)
        other = self.open(OTHER, "#205080", False)
        dispatch(f"hl.dsp.focus({{ {other} }})")
        time.sleep(SETTLE)
        before = {c["class"]: (c["at"], c["size"], c["floating"]) for c in clients()}
        order = self.order()
        run(f"{SCRIPTS}/launch-or-focus", f"^{PROBE}$", "true")
        time.sleep(SETTLE)
        self.shot()
        self.assertEqual(json.loads(run("hyprctl", "-j", "activewindow").stdout)["class"], PROBE)
        self.assertEqual({c["class"]: (c["at"], c["size"], c["floating"]) for c in clients()}, before)
        self.assertEqual(self.order(), order)


if __name__ == "__main__":
    unittest.main()
