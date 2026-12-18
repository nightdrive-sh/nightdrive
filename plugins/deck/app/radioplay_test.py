#!/usr/bin/env python3
"""Deck › Radio › a genre: Enter or a double click on a track of the playing radio plays it (#5435). activate() had
no case for a radio track, so both did nothing; the window now sends `deck ctl radio-play <genre> <track uri>`, which
plays the same station from that track (Deck 0.3.2), rather than `radio <genre> <uri>`, which starts a new one. p
plays it as Enter does; l still never plays. Actions.qml runs in Quickshell offscreen against a stub window whose
player only records the `deck ctl` calls, which come back as JSON."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    Item {
        id: w
        property var calls: []
        // What Actions.qml reads of the window: the station view of the playing Synthwave radio
        property var nav: ({ view: { kind: "station", genre: { id: "synthwave", name: "Synthwave" } } })
        property var page: ({ albumOf: row => null })
        property var lib: ({ shelfUris: {}, curatedUris: {}, favorites: [] })
        property var toast: ({ show: (text, opts) => {} })
        property QtObject player: QtObject {
            property var radio: ({ genre: "synthwave", name: "Synthwave", tracks: [] })
            function ctl(args) { w.calls = w.calls.concat([args]) }
            function playQueued(i) {}
        }
        Actions { id: act; win: w }
        function row(n) {
            return { kind: "radiotrack", title: "Song " + n, data: { uri: "spotify:track:r" + n, title: "Song " + n,
                     album_uri: "spotify:album:a" + n } }
        }
        // After the start, as Qt.quit() in Component.onCompleted doesn't end Quickshell
        Timer { running: true; interval: 200; onTriggered: w.run() }
        function run() {
            const out = {}
            act.activate(row(3)); out.enter = calls; calls = []
            act.play(row(4)); out.p = calls; calls = []
            act.open(row(5)); out.l = calls; calls = []
            act.play(null); out.playButton = calls; calls = []
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class RadioPlay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / "Actions.qml").symlink_to(HERE / "Actions.qml")
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("Actions.qml didn't run:\n" + log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_enter_and_double_click_play_the_track_in_the_same_station(self):
        self.assertEqual(self.r["enter"], [["radio-play", "synthwave", "spotify:track:r3"]])

    def test_p_plays_it_as_enter_does(self):
        self.assertEqual(self.r["p"], [["radio-play", "synthwave", "spotify:track:r4"]])

    def test_l_never_plays(self):
        self.assertEqual(self.r["l"], [])

    def test_play_button_leaves_the_playing_radio_alone(self):
        self.assertEqual(self.r["playButton"], [])


if __name__ == "__main__":
    unittest.main()
