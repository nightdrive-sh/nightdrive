#!/usr/bin/env python3
"""A window brought up comes over the other floating windows (#6148, #6158), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/hypr/raise_floating_sandbox_test.py

A floating app (the probe, a background app as 1Password is) lies under another floating window. The launcher's row, a
click on its notification (scripts/focus-app) and its key (scripts/launch-or-focus) bring it over that window, from the
workspace and from special:bg. So do the other ways up, which share hypr/window-raise.lua: one of Nightdrive's own apps
by its command (kit/app.sh, with Inbox), a click on a Claude session's notification (scripts/claude-notify) and
`nightdrive windows focus`. Tiled windows stay where they were and only get the focus. Before, the window got the
keyboard but stayed under. SHOTS=DIR leaves a picture of each case there.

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
REPO = os.path.realpath(os.path.join(SCRIPTS, "../../.."))
INBOX = os.path.join(REPO, "plugins/inbox/bin/inbox")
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
        return self.start(["qs", "-p", conf], cls, floating, env)

    def start(self, cmd, cls, floating, env=None):
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        self.addCleanup(proc.wait, 10)
        self.addCleanup(proc.terminate)
        return self.place(cls, floating)

    def place(self, cls, floating):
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
        self.cover()

    def cover(self, cls=PROBE):
        other = self.open(OTHER, "#205080", True)
        dispatch(f"hl.dsp.window.move({{ x = 120, y = 90, relative = true, {other} }})")
        dispatch(f"hl.dsp.focus({{ {other} }})")
        dispatch(f'hl.dsp.window.alter_zorder({{ mode = "top", {other} }})')
        time.sleep(SETTLE)
        self.assertEqual(self.order(cls), [cls, OTHER])

    def order(self, cls=PROBE):
        return [c["class"] for c in clients() if c["class"] in (cls, OTHER)]

    def shot(self):
        if SHOTS:
            run("grim", os.path.join(SHOTS, self.id().rpartition(".")[2] + ".png"))

    def check_on_top(self, cls=PROBE):
        time.sleep(SETTLE)
        self.shot()
        self.assertEqual(json.loads(run("hyprctl", "-j", "activewindow").stdout)["class"], cls)
        self.assertEqual(self.order(cls), [OTHER, cls], "the app brought up stayed under the other window")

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

    def test_windows_focus(self):
        self.under()
        said = run(f"{SCRIPTS}/windows", "focus", PROBE)
        self.assertEqual(said.returncode, 0, said.stderr)
        self.check_on_top()

    def test_nightdrive_app(self):
        self.addCleanup(run, INBOX, "quit")
        run(INBOX)
        self.place("org.quickshell", True)
        self.cover("org.quickshell")
        run(INBOX)
        self.check_on_top("org.quickshell")

    def test_claude_notification(self):
        """The hook runs under the session's terminal, whose window it finds by its parents; the click is made up."""
        stubs = os.path.join(self.tmp, "stubs")
        os.makedirs(stubs)
        for name, text in (("notify-send", "echo 7; echo default"), ("qs", "exit 1")):   # qs: no sessions bar to say it
            with open(os.path.join(stubs, name), "w") as f:
                f.write(f"#!/bin/bash\n{text}\n")
            os.chmod(f.name, 0o755)
        go = os.path.join(self.tmp, "go")
        hook = f"""until [[ -e {go} ]]; do sleep 0.1; done
            echo '{{"hook_event_name": "Notification", "cwd": "/tmp", "message": "Claude is waiting"}}' |
              PATH={stubs}:$PATH {SCRIPTS}/claude-notify; sleep 60"""
        self.start(["kitty", "--class", PROBE, "bash", "-c", hook], PROBE, True)
        self.cover()
        open(go, "w").close()
        self.check_on_top()

    def test_no_such_window(self):
        """A window that has closed meanwhile: Hyprland's own answer, as a plain focus gives (companion's control.py reads it)."""
        said = run("hyprctl", "dispatch", 'NIGHTDRIVE_RAISE("address:0xdead")').stdout
        self.assertEqual(said, run("hyprctl", "dispatch", 'hl.dsp.focus({ window = "address:0xdead" })').stdout)
        self.assertIn("window not found", said)

    def test_loaded_by_update(self):
        """A Hyprland still on the config from before has no such function: `nightdrive update` loads it after its pull."""
        with open(os.path.join(REPO, "bin/nightdrive.d/update.sh")) as f:
            line = next(x for x in f if "window-raise.lua" in x)
        self.under()
        self.addCleanup(run, "hyprctl", "reload")
        run("hyprctl", "eval", "NIGHTDRIVE_RAISE = nil")
        run("bash", "-c", line)
        run(f"{SCRIPTS}/windows", "focus", PROBE)
        self.check_on_top()

    def test_by_pid(self):
        """Connect's viewer is found by its pid (config/connect/here.py)."""
        self.under()
        dispatch(f'NIGHTDRIVE_RAISE("pid:{window(PROBE)["pid"]}")')
        self.check_on_top()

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
