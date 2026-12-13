#!/usr/bin/env python3
"""Games' Game Mode switch (#4589): GameMode.qml and GameModeSwitch.qml in an offscreen Quickshell, with a stand-in
hypr/scripts/game-mode in a throwaway home and a bus of the test's own. A click picks while playing or off as `--by
games`, a change made elsewhere shows once the bus tells of it, a rule's cancel says why and leaves it as it was, and the window closing
doesn't end a request a rule still holds."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "config/signals"))
from testbus import CLI, Bus  # noqa: E402

WAIT = 20          # s for a line to come; a loaded machine's slack
HOLD = 1.5         # s the stand-in keeps a request, as a rule's card would

# ~/mode is the choice, ~/active there while it is on, ~/calls what was asked; ~/cancel makes a rule's no, ~/hold a rule's card
FAKE = f'''#!/bin/bash
if [[ $1 == status ]]; then
  [[ -e $HOME/none ]] && available=false || available=true
  [[ -e $HOME/active ]] && state=on || state=off
  echo "{{\\"state\\": \\"$state\\", \\"mode\\": \\"$(<"$HOME/mode")\\", \\"available\\": $available, \\"profile\\": \\"balanced\\"}}"; exit
fi
echo "$*" >> "$HOME/calls"
[[ -e $HOME/cancel ]] && {{ echo "Game Mode: a rule cancelled turning it $1." >&2; exit 1; }}
[[ -e $HOME/hold ]] && sleep {HOLD}
echo "$1" > "$HOME/mode"
'''

# Does the lines the test adds to ~/todo: click (on the words, as they take it like the switch itself) and quit
SHELL = '''
import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import qs
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 600; implicitHeight: 200
        function say(t) { console.warn("SAY " + t) }
        AppLook { id: look }
        GameMode {
            id: gm
            onAvailableChanged: w.say("available " + available)
            onModeChanged: w.say("mode " + mode)
            onActiveChanged: w.say("active " + active)
            onBusyChanged: w.say("busy " + busy)
            onFailed: why => w.say("failed " + why)
        }
        GameModeSwitch {
            id: sw
            x: 300; y: 40
            visible: gm.available
            c: look; mode: gm.mode; active: gm.active; busy: gm.busy
            onShownChanged: w.say("shown " + shown)
            onToggled: gm.toggle()
        }
        TestEvent { id: ev }
        Process {
            running: true
            command: ["bash", "-c", "exec tail -n +1 -f --pid=$PPID \\"$HOME/todo\\""]
            stdout: SplitParser {
                onRead: line => {
                    if (line === "quit") Qt.quit()
                    else ev.mouseClick(sw, 10, sw.height / 2, Qt.LeftButton, Qt.NoModifier, -1)
                }
            }
        }
        Timer { interval: 500; running: true; onTriggered: w.say("up " + gm.available + " " + gm.mode) }
    }
}
'''


@unittest.skipUnless(shutil.which("qs") and shutil.which("setsid"), "needs Quickshell (qs) and setsid")
class GameMode(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        script = self.home / ".config/hypr/scripts/game-mode"
        script.parent.mkdir(parents=True)
        script.write_text(FAKE)
        script.chmod(0o755)
        (self.home / "mode").write_text("off\n")
        for name in ("calls", "todo", "out"):
            (self.home / name).touch()
        app = self.home / "app"
        app.mkdir()
        for f in HERE.iterdir():
            if f.name == "kit" or (f.suffix == ".qml" and f.name != "shell.qml"):
                (app / f.name).symlink_to(f.resolve())
        (app / "shell.qml").write_text(SHELL)
        self.bus = Bus().start()
        self.addCleanup(self.bus.stop)

    def open(self):
        env = dict(os.environ, HOME=str(self.home), XDG_RUNTIME_DIR=self.bus.root, QT_QPA_PLATFORM="offscreen",
                   NO_COLOR="1")
        with open(self.home / "out", "w") as out:
            self.qs = subprocess.Popen(["qs", "-p", str(self.home / "app")], env=env, stdout=out, stderr=out)
        self.addCleanup(self.close)

    def close(self):
        if self.qs.poll() is None:
            self.qs.kill()
        self.qs.wait()

    def do(self, what):
        with open(self.home / "todo", "a") as f:
            f.write(what + "\n")

    def out(self):
        return (self.home / "out").read_text()

    def said(self):
        return [line.split("SAY ", 1)[1].strip() for line in self.out().splitlines() if "SAY " in line]

    def until(self, test, what):
        end = time.monotonic() + WAIT
        while time.monotonic() < end:
            if test():
                return
            time.sleep(0.05)
        self.fail(f"{what} didn't come: " + self.out())

    def heard(self, line):
        self.until(lambda: line in self.said(), line)

    def tell(self, topic, data):
        subprocess.run([sys.executable, "-I", CLI, "emit", topic, data, "--state", "--src", "test"],
                       env=self.bus.env, check=True, timeout=WAIT)

    def mode(self):
        return (self.home / "mode").read_text().strip()

    def calls(self):
        return (self.home / "calls").read_text().splitlines()

    def test_click_turns_it_and_a_change_elsewhere_shows(self):
        self.open()
        self.heard("up true off")
        self.do("click")
        self.heard("mode playing")
        self.assertEqual(self.calls(), ["playing --by games"])
        # A game starts: the shell turns it on, and the bus tells of the profile
        (self.home / "active").touch()
        self.tell("gamemode", "on:=true")
        self.heard("active true")
        self.heard("shown Game Mode  ·  Active")
        # Settings turns it off: no profile changes when no game runs, so the choice has its own signal
        (self.home / "active").unlink()
        (self.home / "mode").write_text("off\n")
        self.tell("gamemode.mode", "mode=off")
        self.heard("mode off")
        self.assertEqual(self.calls(), ["playing --by games"])      # only shown, not asked again

    def test_a_click_turns_always_off(self):
        (self.home / "mode").write_text("always\n")
        self.open()
        self.heard("up true always")
        self.do("click")
        self.heard("mode off")
        self.assertEqual(self.calls(), ["off --by games"])

    def test_a_rules_cancel_says_why_and_leaves_it(self):
        (self.home / "cancel").touch()
        self.open()
        self.heard("up true off")
        self.do("click")
        self.heard("failed Game Mode: a rule cancelled turning it playing.")
        self.heard("busy false")
        self.assertNotIn("mode playing", self.said())
        self.assertEqual(self.mode(), "off")

    def test_closing_the_window_leaves_a_held_request(self):
        (self.home / "hold").touch()
        self.open()
        self.heard("up true off")
        self.do("click")
        self.until(lambda: self.calls() == ["playing --by games"], "the request")
        self.do("click")                                       # while it is held, another click asks nothing
        time.sleep(0.3)
        self.do("quit")
        self.qs.wait(WAIT)
        self.assertEqual(self.mode(), "off")
        self.until(lambda: self.mode() == "playing", "Game Mode on after the window closed")
        self.assertEqual(self.calls(), ["playing --by games"])

    def test_no_performance_profile(self):
        (self.home / "none").touch()
        self.open()
        self.heard("up false off")
        self.do("click")
        time.sleep(0.5)
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
