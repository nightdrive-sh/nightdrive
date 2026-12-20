#!/usr/bin/env python3
"""A Komplete Kontrol A49 in host mode (#5416): the engine's events for its buttons and endless knobs (as
`nightstudio-engine serve` sends them for its HID reports) reach the window. A knob's `turn` moves what it turns from
its value, without picking up, clamped at the ends; with Shift (`mix`) the track's Volume; Undo and Redo go to the
window's transport; and the display's lines name the picked track and what the knobs turn on each page. A knob touched (`touch`, #5424) rings
the control it turns there (`touched`, by the pick-up markers' keys), and nothing where it turns nothing. The engine's
side (the reports read into those events, host mode, the lights, the display's picture and the keyboard given back,
CC 14–21 as knobs without the HID) is its own Rust test (a49::, midi::), run here when cargo is there.

Song.qml and Recorder.qml run in Quickshell offscreen with a stub engine.

    .github/ci/check.py --test plugins/studio/app/a49_test.py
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
CARGO = shutil.which("cargo")

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    id: root
    property var transport: []
    QtObject { id: eng; property bool playing: false; function send(o) {} }
    Song { id: song; engine: eng }
    Recorder { id: rec; song: song; engine: eng; onTransport: b => root.transport.push(b) }
    property var out: ({})
    function turn(k, d, mix) { rec.midi({ type: "turn", knob: k, delta: d, mix: !!mix }); rec.flushKnobs() }
    Timer {
        interval: 50; running: true
        onTriggered: {
            song.open({ tracks: [{ id: 11, kind: "drums", name: "Drums", notes: [] },
                                 { id: 12, kind: "sampled", name: "Piano", program: 0, notes: [],
                                   sound: { bright: 0.5, resonance: 0.2 } },
                                 { id: 13, kind: "synth", name: "Bass", synth: { wave: 0 }, notes: [],
                                   effects: [{ type: "eq", on: true, params: {} },
                                             { type: "delay", on: true, params: { mix: 0.3 } }] }],
                        effects: [{ type: "delay", on: true, params: {} }] },
                      "/nonexistent/x.studio")
            out.drums = rec.display
            rec.midi({ type: "button", button: "nextTrack" })
            out.piano = rec.display
            // Knob 1 on the sampled track (Brightness, 0.5): it moves from the value at once, no pick-up needed
            turn(0, 0.1); out.bright1 = song.track.sound.bright
            turn(0, -0.3); out.bright2 = song.track.sound.bright
            // Past the ends: clamped
            turn(1, -0.5); out.resonance = song.track.sound.resonance
            // Many small steps add up, the throttle's waiting value counted (#5295)
            for (let i = 0; i < 10; i++) rec.midi({ type: "turn", knob: 0, delta: 0.008, mix: false })
            rec.flushKnobs(); out.bright3 = song.track.sound.bright
            out.ghosts = Object.keys(rec.ghosts).length
            // With Shift (mix): knob 1 the track's Volume
            const vol = song.track.volume !== undefined ? song.track.volume : 1
            turn(0, -0.05, true); out.volumeDown = song.track.volume < vol
            // Undo and Redo, as the window's transport
            rec.midi({ type: "button", button: "undo" }); rec.midi({ type: "button", button: "redo" })
            out.transport = root.transport
            // The synth: its row's name; on the Effects page the picked effect, and Shift ◀ ▶ (the 4-way knob turned)
            // the next one
            rec.midi({ type: "button", button: "nextTrack" })
            out.synth = rec.display.slice(0, 2)   // the knob's lines under them: a49_knob_display_test.py
            rec.midi({ type: "button", button: "rowDown" }); out.row = rec.display[1]
            rec.effectsShown = true; rec.effect = 1
            out.effect = rec.display.slice(0, 2)
            turn(4, 0.2); out.delayMix = Math.round(song.track.effects[1].params.mix * 100)
            rec.effectsShown = false; rec.mixerShown = true
            out.mixer = rec.display[1]
            // Touch (#5424): what a touched knob turns, by the ghosts' keys, following the page and track
            const touch = (k, on, mix) => rec.midi({ type: "touch", knob: k, on: on, mix: !!mix })
            const ringed = () => Object.keys(rec.touched).sort()
            touch(0, true); touch(1, true); touch(4, true)
            out.touchMixer = ringed()
            rec.mixerShown = false; rec.effectsShown = true; rec.effect = 1
            out.touchEffect = ringed()
            rec.effectsShown = false
            out.touchSynth = ringed()
            touch(0, false); touch(1, false); touch(4, false)
            out.touchLetGo = ringed()
            rec.midi({ type: "button", button: "prevTrack" })
            touch(0, true); out.touchSampled = ringed()
            touch(7, true); out.touchNoTarget = ringed()
            touch(0, true, true); out.touchMix = ringed()
            touch(0, false); touch(7, false)
            rec.midi({ type: "button", button: "prevTrack" })
            touch(0, true); out.touchDrums = ringed()
            touch(0, false)
            // The Master's page: its picked effect's knob, none where no effect is in that place
            rec.masterShown = true
            touch(1, true); out.touchMasterNone = ringed()
            rec.effect = 0; out.touchMaster = ringed()
            touch(1, false); out.touchMasterLetGo = ringed()
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Window(unittest.TestCase):
    def test_knobs_buttons_and_display(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("Song.qml", "Recorder.qml", "knobwords.js", "wavesteps.js", "mix.js", "synthrows.js", "fm_presets.js", "effects.js", "clips.js",
                      "regions.js", "notefx.js", "pieces.js"):
                shutil.copy(HERE / f, d)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertEqual(out["drums"], ["1 Drums", "Sound"])
        self.assertEqual(out["piano"], ["2 Piano", "Sound"])
        self.assertAlmostEqual(out["bright1"], 0.6, places=5)
        self.assertAlmostEqual(out["bright2"], 0.3, places=5)
        self.assertEqual(out["resonance"], 0)
        self.assertAlmostEqual(out["bright3"], 0.38, places=5)
        self.assertEqual(out["ghosts"], 0, "an endless knob leaves no pick-up marker")
        self.assertTrue(out["volumeDown"])
        self.assertEqual(out["transport"], ["undo", "redo"])
        self.assertEqual(out["synth"], ["3 Bass", "Sound: Loudness"])
        self.assertEqual(out["row"], "Sound: Brightness")
        self.assertEqual(out["effect"], ["3 Bass", "FX 2/2 Delay"])
        self.assertEqual(out["mixer"], "Mixer: 1 Volume 2 Pan")
        # Touch (#5424): on the Mixer knobs 1–2 ring the picked track's Volume and Pan, knob 5 nothing
        self.assertEqual(out["touchMixer"], ["mix:pan:13", "mix:volume:13"])
        # The Effects page: the picked effect's (Delay) knobs 1, 2 and 5 as it lists them
        self.assertEqual(out["touchEffect"], ["feedback", "mix", "time"])
        self.assertEqual(len(out["touchSynth"]), 3, out["touchSynth"])
        self.assertEqual(out["touchLetGo"], [])
        self.assertEqual(out["touchSampled"], ["bright"])
        self.assertEqual(out["touchNoTarget"], ["bright"], "knob 8 has nothing on a sampled track")
        self.assertEqual(out["touchMix"], ["mix:volume:12"], "with Shift the track's Volume")
        self.assertEqual(out["touchDrums"], [], "a drum track's knobs turn nothing")
        self.assertEqual(out["touchMasterNone"], [])
        self.assertEqual(out["touchMaster"], ["feedback"])
        self.assertEqual(out["touchMasterLetGo"], [])


@unittest.skipUnless(CARGO, "needs cargo")
class Engine(unittest.TestCase):
    def test_reports_host_mode_and_display(self):
        p = subprocess.run([CARGO, "test", "--release", "--quiet", "--", "a49", "midi::"],
                           cwd=HERE.parent / "engine", capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
