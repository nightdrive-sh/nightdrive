#!/usr/bin/env python3
"""A Komplete Kontrol A's display while a knob is touched or turned (#5417): under the track and the page, the knob's
number, its name and its value in the screen's own words (a synth row's units, an effect's, the Mixer's L/C/R), and a
bar of where it stands drawn in block letters (█, its eighths, ░). A finger on the knob keeps it there; it stays 1.5 s
after the finger lifts or the last turn, then goes; a knob that turns nothing on the page shows nothing, and an engine
started again forgets it. The engine's side (the block letters drawn unbroken, only the bottom half sent as a knob
turns) is a49_test.rs, run by a49_test.py.

Song.qml and Recorder.qml run in Quickshell offscreen with a stub engine.

    .github/ci/check.py --test plugins/studio/app/a49_knob_display_test.py
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QS = shutil.which("qs")

SHELL = r'''
import QtQuick
import Quickshell
import "effects.js" as Effects
import "synthrows.js" as Rows
import "knobwords.js" as KnobWords
ShellRoot {
    id: root
    QtObject { id: eng; property bool playing: false; signal started(); function send(o) {} }
    Song { id: song; engine: eng }
    Recorder { id: rec; song: song; engine: eng }
    property var out: ({})
    property int step: 0
    function touch(k, on, mix) { rec.midi({ type: "touch", knob: k, on: on, mix: !!mix }) }
    function turn(k, d, mix) { rec.midi({ type: "turn", knob: k, delta: d, mix: !!mix }) }
    Timer {
        // Each step a while after the last: 1.5 s goes by between some
        id: steps
        interval: 50; running: true
        onTriggered: {
            root.step++
            if (root.step === 1) {
                song.open({ tracks: [{ id: 11, kind: "drums", name: "Drums", notes: [] },
                                     { id: 12, kind: "sampled", name: "Piano", program: 0, notes: [],
                                       sound: { bright: 0.5, resonance: 0.2 } },
                                     { id: 13, kind: "synth", name: "Bass", synth: { wave: 0 }, notes: [],
                                       effects: [{ type: "delay", on: true, params: { mix: 0.3 } }] }] },
                          "/nonexistent/x.studio")
                rec.midi({ type: "button", button: "nextTrack" })
                out.idle = rec.display
                touch(0, true); out.touched = rec.display
                // Turned while touched: the value follows before the throttle sends it
                turn(0, 0.1); out.turned = rec.display[2]
                touch(0, false); out.letGo = rec.display.length
                steps.interval = 1700; steps.restart()
            } else if (root.step === 2) {
                out.gone = rec.display.length
                // A turn alone shows it for a while too
                turn(1, -0.1); out.turnAlone = rec.display[2]
                steps.restart()
            } else if (root.step === 3) {
                out.turnGone = rec.display.length
                // Knob 8 has nothing to turn on a sampled track
                touch(7, true); out.nothing = rec.display.length; touch(7, false)
                // The synth: the row's knob in its own words (Loudness: Rise in seconds)
                rec.midi({ type: "button", button: "nextTrack" })
                touch(0, true)
                out.synth = rec.display[2]
                out.synthWords = Rows.ROWS[0].knobs[0].text(Rows.mapped(song.track.synth))
                touch(0, false)
                // The Effects page: the delay's Mix (knob 5) in the effect's words
                rec.effectsShown = true; rec.effect = 0
                touch(4, true); out.fx = rec.display[2]; out.fxWords = Effects.show("delay", "mix", 0.3)
                touch(4, false)
                rec.effectsShown = false
                // Shift: the track's Volume; the Mixer's knob 2 Pan, centred
                touch(0, true, true); out.volume = rec.display.slice(2)
                touch(0, false)
                rec.mixerShown = true
                touch(1, true); out.pan = rec.display[2]
                // An engine started again: forgotten
                eng.started(); out.restarted = rec.display.length
                rec.mixerShown = false
                // The drums: nothing
                song.pick(0); touch(0, true); out.drums = rec.display.length
                // The rows' signs the font lacks, in its own letters (review)
                out.plain = KnobWords.plain("\u2212" + "2.0 oct \u00b11 \u2192 Saw")
                // A drum kit's piece (#5431): Volume in dB, the font's minus; Pan as a track's
                out.pieceGain = KnobWords.words({ kind: "piece:38", k: "gain" }, null, 27 / 34, 0)
                out.piecePan = KnobWords.words({ kind: "piece:38", k: "pan" }, null, 0.75, 0)
                out.long = KnobWords.line(2, "A very long name indeed", "1.2 kHz")
                console.warn("RESULT " + JSON.stringify(out))
                Qt.exit(0)
            }
        }
    }
}
'''


def line(n, label, value):
    return f"{n} {label}".ljust(21 - len(value)) + value


@unittest.skipUnless(QS, "needs quickshell (qs)")
class KnobDisplay(unittest.TestCase):
    def test_a_knobs_name_value_and_bar(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("Song.qml", "Recorder.qml", "knobwords.js", "wavesteps.js", "pieces.js", "mix.js", "synthrows.js", "fm_presets.js",
                      "effects.js", "clips.js", "regions.js", "notefx.js"):
                shutil.copy(HERE / f, d)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertEqual(out["idle"], ["2 Piano", "Sound"], "no knob: the track and the page only")
        # Brightness at 0.5: half the bar, ten letters and a half
        self.assertEqual(out["touched"], ["2 Piano", "Sound", line(1, "Brightness", "50"), "█" * 10 + "▌" + "░" * 10])
        self.assertEqual(out["turned"], line(1, "Brightness", "60"))
        self.assertEqual(out["letGo"], 4, "kept a moment after the finger lifts")
        self.assertEqual(out["gone"], 2, "then gone")
        self.assertEqual(out["turnAlone"], line(2, "Resonance", "10"))
        self.assertEqual(out["turnGone"], 2)
        self.assertEqual(out["nothing"], 2, "a knob that turns nothing shows nothing")
        self.assertEqual(out["synth"], line(1, "Rise", out["synthWords"]))
        self.assertEqual(out["fx"], line(5, "Mix", out["fxWords"]))
        self.assertEqual(out["volume"][0], line(1, "Volume", "80"))
        self.assertEqual(out["volume"][1], "█" * 14 + "░" * 7, "0.8 of Volume's 0–1.2")
        self.assertEqual(out["pan"], line(2, "Pan", "C"))
        self.assertEqual(out["restarted"], 2)
        self.assertEqual(out["drums"], 2)
        self.assertEqual(out["plain"], "-2.0 oct +-1 > Saw")
        self.assertEqual(out["pieceGain"], {"label": "Volume", "value": "-3 dB"})
        self.assertEqual(out["piecePan"], {"label": "Pan", "value": "R50"})
        self.assertEqual(len(out["long"]), 21)
        self.assertTrue(out["long"].startswith("3 A very long ") and out["long"].endswith(" 1.2 kHz"), out["long"])


if __name__ == "__main__":
    unittest.main()
