#!/usr/bin/env python3
"""The master's effects (#5382), in place of the shared reverb and delay every track sent to: the Mixer's Master column
lists them and its button asks for the Master's page; the Effects page there adds and turns them as a track's, each
change one undo step that sends the engine the master's effects alone ({cmd: "master"}), never a track; a MIDI
keyboard's knobs turn the master's picked effect there; undo takes them back, for the engine too. A song from before
loses its shared reverb and delay and its tracks' sends on open, and isn't changed by that (Revert).

MixerPanel.qml, EffectsPanel.qml, Song.qml and Recorder.qml run in Quickshell offscreen with a stub engine that keeps
what it is sent, in a copy of the app with its links followed (the kit, the theme).

    .github/ci/check.py --test plugins/studio/app/master_fx_test.py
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
import qs.kit
ShellRoot {
    // The engine as the window talks to it: the last song and the master's messages it was sent, and any track's
    QtObject {
        id: eng
        property bool playing: false
        property var last: null
        property var masters: []
        property int tracks: 0
        function send(o) {
            if (o.cmd === "project") last = JSON.parse(JSON.stringify(o.project))
            if (o.cmd === "master") masters.push(JSON.parse(JSON.stringify(o.effects)))
            if (o.cmd === "track") tracks++
        }
    }
    Song { id: song; engine: eng }
    Recorder { id: rec; song: song; engine: eng; masterShown: true }
    property bool asked: false
    FloatingWindow {
        implicitWidth: 1000; implicitHeight: 560
        AppLook { id: look }
        Column {
            anchors.fill: parent
            MixerPanel {
                id: mixer
                width: parent.width; height: 240
                c: look
                tracks: song.project ? song.project.tracks : []
                project: song.project
                onMasterEffects: asked = true
            }
            EffectsPanel {
                id: panel
                width: parent.width; height: 300
                c: look
                song: song
                master: true
                track: ({ id: -1, effects: song.project ? song.project.effects || [] : [] })
            }
        }
    }
    property var out: ({})
    function find(item, name) {
        if (item.objectName === name) return item
        for (let i = 0; i < item.children.length; i++) { const f = find(item.children[i], name); if (f) return f }
        return null
    }
    function types(list) { return (list || []).map(f => f.type) }
    function turn(n, v) { rec.midi({ type: "cc", ch: 15, cc: 21 + n, value: v, knob: n }); rec.flushKnobs() }
    Timer {
        interval: 200; running: true
        onTriggered: {
            // A song from before: the shared reverb and delay, and its track's sends to them
            song.open({ tracks: [{ id: 1, kind: "synth", synth: { wave: 0.5 }, volume: 0.8, reverb: 0.3, delay: 0.2, notes: [] }],
                        reverb: { size: 0.2, tone: 0.5 }, delay: { time: 0.5, feedback: 0.3, tone: 0.5 } },
                      "/nonexistent/x.studio")
            out.oldKeys = ["reverb", "delay"].filter(k => k in song.project || k in song.project.tracks[0] || k in eng.last)
            out.differs = song.differsFromOpened()
            const master = find(find(mixer, "mixer:master"), "masterEffects")
            out.emptyButton = master ? master.text : ""
            master.clicked()
            out.asked = asked
            const undo0 = song.undoStack.length
            panel.add("compressor")
            panel.add("reverb")
            out.added = types(song.project.effects)
            out.sent = eng.masters.map(types)
            out.trackFx = song.project.tracks[0].effects === undefined
            out.button = master.text
            out.listed = find(mixer, "mixer:master").fxList.length
            // The Reverb picked: its fourth knob (Mix) caught at its value, then turned all the way
            rec.effect = panel.picked
            const mix = Math.round(song.project.effects[1].params.mix * 127)
            turn(3, mix); turn(3, 127)
            out.midiMix = song.project.effects[1].params.mix
            out.midiSent = eng.masters[eng.masters.length - 1][1].params.mix
            // The turn's gesture over, as Recorder's knobIdle ends it a moment later
            song.endGesture()
            // A track's Reverb turn waiting for the throttle when its track was deleted: dropped, not put on the
            // master's effect at the same place (trackIndex's −1 is the master's index: the review's finding)
            const before = song.project.effects[1].params.mix
            rec.pending = { id: 99, era: song.era, kind: "fx:1:reverb", changes: { mix: 0.1 } }
            rec.flushKnobs()
            out.goneTrack = song.project.effects[1].params.mix === before
            panel.song.setEffectOn(panel.target, 0, false)
            out.off = song.project.effects[0].on
            out.tracksSent = eng.tracks
            out.steps = song.undoStack.length - undo0
            while (song.undoStack.length > undo0) song.undo()
            out.undone = [song.project.effects === undefined, eng.last.effects === undefined]
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class MasterFx(unittest.TestCase):
    def test_master_effects_reach_the_engine(self):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d) / "app"
            shutil.copytree(HERE, app, symlinks=False,
                            ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "wordmarks"))
            (app / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(app)], env=env, capture_output=True, text=True, timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertEqual(out["oldKeys"], [], "an old song's sends and shared reverb stay")
        self.assertFalse(out["differs"], "dropping them made the song differ from the one opened")
        self.assertEqual(out["emptyButton"], "+ Effect")
        self.assertTrue(out["asked"])
        self.assertEqual(out["added"], ["compressor", "reverb"])
        self.assertEqual(out["sent"], [["compressor"], ["compressor", "reverb"]], "the engine got the master's effects")
        self.assertTrue(out["trackFx"], "a track got the master's effects")
        self.assertEqual(out["button"], "Effects")
        self.assertEqual(out["listed"], 2)
        self.assertAlmostEqual(out["midiMix"], 1.0, places=5)
        self.assertAlmostEqual(out["midiSent"], 1.0, places=5)
        self.assertTrue(out["goneTrack"], "a deleted track's knob turn landed on the master")
        self.assertFalse(out["off"])
        self.assertEqual(out["tracksSent"], 0, "a track was sent for the master's change")
        # Two added, the knob's turn (one gesture), Off
        self.assertEqual(out["steps"], 4)
        self.assertEqual(out["undone"], [True, True])


if __name__ == "__main__":
    unittest.main()
