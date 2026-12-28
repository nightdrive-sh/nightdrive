#!/usr/bin/env python3
"""DeckState.qml (#5780), what Deck says it plays for the bar's menu, the launcher's player row and Deck's window: read
from the state file as it changes; a file a killed Deck left behind shows nothing, not even for a moment; a pressed
button looks pressed till Deck answers. In Quickshell, offscreen, with a stand-in for `deck`. Run: .github/ci/check.py --test plugins/deck/deckstate_test.py"""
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
    property var out: ({ titles: [] })
    DeckState {
        id: deck
        settleTime: 600
        onInfoChanged: w.out.titles.push(info ? info.title : null)
    }
    function say(pid, title, playing) {
        const j = JSON.stringify({ pid: pid, updated_ms: Date.now(), info: title ? { title: title, playing: playing, liked: false, duration_ms: 1000, position_ms: 100, queue: [] } : null })
        Quickshell.execDetached(["sh", "-c", 'printf %s "$1" > "$2.new"; mv "$2.new" "$2"', "_", j, Quickshell.env("XDG_RUNTIME_DIR") + "/deck/state.json"])
    }
    readonly property int me: parseInt(Quickshell.env("LIVE_PID"))
    property var steps: [
        () => { out.dead = [deck.alive, out.titles.slice()]; out.waits = [deck.known, deck.waits]; say(me, "One", true) },
        () => { out.one = [deck.alive, deck.info && deck.info.title, deck.playing, deck.position >= 100]; say(me, "One", true) },
        () => say(me, "Two", true),
        () => { out.two = deck.info.title; out.waits.push(deck.waits); deck.togglePlay(); deck.toggleLike(); out.pressed = [deck.playing, deck.liked] },
        () => { out.settled = [deck.playing, deck.liked]; say(1999999999, "Three", true) },
        () => { out.killed = [deck.alive, deck.info] },
        () => { deck.togglePlay(); deck.active = false; say(me, "Four", true) },
        () => { out.inactive = deck.info; deck.active = true },
        () => { out.again = deck.info && deck.info.title },
    ]
    property int at: 0
    Timer {
        running: true; repeat: true; interval: 800
        onTriggered: {
            if (w.at < w.steps.length) { w.steps[w.at++](); return }
            console.warn("RESULT " + JSON.stringify(w.out))
            running = false
            Qt.quit()
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class DeckState(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            home, run, app = Path(tmp) / "home", Path(tmp) / "run", Path(tmp) / "app"
            for d in (home / ".local/bin", run / "deck", app):
                d.mkdir(parents=True)
            run.chmod(0o700)
            (app / "shell.qml").write_text(SHELL)
            (app / "DeckState.qml").symlink_to(HERE / "DeckState.qml")
            deck = home / ".local/bin/deck"
            deck.write_text('#!/bin/sh\necho "$*" >> "$HOME/calls"\n')
            deck.chmod(0o755)
            window = home / ".local/bin/deck-window"
            window.write_text('#!/bin/sh\n[ "$1" = waits ] && echo signin\n')
            window.chmod(0o755)
            # Left behind by a Deck that is gone
            (run / "deck/state.json").write_text(json.dumps({"pid": 1999999999, "updated_ms": 1, "info": {"title": "Ghost", "playing": True}}))
            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(run), LIVE_PID=str(os.getpid()), QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            cls.calls = (home / "calls").read_text().splitlines() if (home / "calls").exists() else []
        found = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
        if not found:
            raise AssertionError("it didn't run:\n" + (p.stdout + p.stderr)[-4000:])
        cls.r = json.loads(found.group(1))

    def test_a_killed_decks_file_never_shows(self):
        self.assertEqual(self.r["dead"], [False, []])
        self.assertNotIn("Ghost", self.r["titles"])
        self.assertNotIn("Three", self.r["titles"])
        self.assertEqual(self.r["killed"], [False, None])

    def test_a_deck_that_doesnt_answer_tells_what_it_waits_for(self):
        self.assertEqual(self.r["waits"], [True, "signin", ""], "and nothing once it answers")

    def test_it_follows_the_file(self):
        self.assertEqual(self.r["one"], [True, "One", True, True])
        self.assertEqual(self.r["two"], "Two")

    def test_a_press_shows_at_once_till_deck_answers(self):
        self.assertEqual(self.r["pressed"], [False, True])
        self.assertEqual(self.r["settled"], [True, False], "Deck said nothing new: back to what it says")
        self.assertEqual(sorted(self.calls), ["ctl like", "ctl toggle"], "nothing plays: nothing to toggle")

    def test_nothing_is_read_while_not_active(self):
        self.assertIsNone(self.r["inactive"])
        self.assertEqual(self.r["again"], "Four")


if __name__ == "__main__":
    unittest.main()
