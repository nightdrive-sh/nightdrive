#!/usr/bin/env python3
"""Player.qml's held commands (#6189): Deck's window opens before Deck answers, so what is pressed while it starts is done
in order once it answers, and while it waits for the Spotify sign-in the note says so. In Quickshell, offscreen, with
stand-ins for `deck` and `deck-window`. Run: .github/ci/check.py --test plugins/deck/app/held_test.py"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHELL = '''import QtQuick
import Quickshell
FloatingWindow {
    id: w
    property string deckBin: Quickshell.env("HOME") + "/deck"
    property var notes: []
    readonly property QtObject act: QtObject {
        property string radioStarting: "x"
        function showNote(text, danger) { w.notes.push(text) }
    }
    Player { id: player; win: w }
    function sh(line) { Quickshell.execDetached(["sh", "-c", line]) }
    property var steps: [
        () => { player.ctl(["queue-song", "a b", "$c"]); player.ctl(["next"]); w.notes.push(player.held.length) },
        () => sh('printf \\'{"pid": %s, "updated_ms": 1, "info": null}\\' "$LIVE_PID" > "$XDG_RUNTIME_DIR/deck/state.json"'),
        () => {}, () => {},
        () => { w.notes.push(player.alive, player.held.length); sh('rm "$XDG_RUNTIME_DIR/deck/state.json"; echo signin > "$HOME/waits"') },
        () => {}, () => {}, () => {}, () => {},
        () => { w.notes.push(player.waits); player.ctl(["pick"]) },
    ]
    property int at: 0
    Timer {
        running: true; repeat: true; interval: 800
        onTriggered: {
            if (w.at < w.steps.length) { w.steps[w.at++](); return }
            console.warn("RESULT " + JSON.stringify([w.notes, w.act.radioStarting]))
            running = false
            Qt.quit()
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Held(unittest.TestCase):
    def test_held_while_starting_refused_at_the_signin(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, run, app = Path(tmp) / "home", Path(tmp) / "run", Path(tmp) / "plugin/app"
            for d in (home, run / "deck", app, app.parent / "bin"):
                d.mkdir(parents=True)
            run.chmod(0o700)
            (app / "shell.qml").write_text(SHELL)
            for name in ("Player.qml", "DeckState.qml"):
                (app / name).write_text((HERE / name).read_text())
            (home / "waits").write_text("starting\n")
            for path, text in ((home / "deck", '#!/bin/sh\nprintf "%s|" "$@" >> "$HOME/calls"; echo >> "$HOME/calls"\n'),
                               (app.parent / "bin/deck-window", '#!/bin/sh\ncat "$HOME/waits"\n')):
                path.write_text(text)
                path.chmod(0o755)
            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(run), LIVE_PID=str(os.getpid()),
                       QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            calls = (home / "calls").read_text().splitlines() if (home / "calls").exists() else []
        found = re.search(r"RESULT (\[.*\])", p.stdout + p.stderr)
        self.assertTrue(found, (p.stdout + p.stderr)[-4000:])
        self.assertEqual(json.loads(found.group(1)), [[2, True, 0, "signin", "Sign in to Spotify first"], ""])
        self.assertEqual(calls, ["ctl|queue-song|a b|$c|", "ctl|next|"], "in order, and nothing at the sign-in")


if __name__ == "__main__":
    unittest.main()
