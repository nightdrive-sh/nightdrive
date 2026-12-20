#!/usr/bin/env python3
"""A Launchkey MK3 in its DAW mode (#5288): the engine's events for its buttons and knobs (as `nightstudio-engine
serve` sends them for the device's own messages) reach the window: Play, Stop, Record and Shift+Play go to the
window's transport, Track ◀ ▶ pick the track before and after, a knob (CC 21 on channel 16) turns the picked
track's first knob, and the eight in the panel's order on a synth. The engine's side (DAW mode on and off only to a Launchkey MK3's DAW port, the port's messages to
those events, a pad to the drum track) is its own Rust test (launchkey::, lights::, serve::; the pads' and ▶'s lights, #5298), run here when cargo is there.

Song.qml and Recorder.qml run in Quickshell offscreen with a stub engine.

    .github/ci/check.py --test plugins/studio/app/launchkey_test.py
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
    QtObject { id: eng; property bool playing: false; property int sends: 0; function send(o) { if (o.cmd === "track") sends++ }
               property var kits: [{ id: "tr808", name: "808" }, { id: "tr909", name: "909" }, { id: "gm", name: "Studio" }] }
    Song { id: song; engine: eng }
    property int pages: 0
    Recorder { id: rec; song: song; engine: eng; onTransport: b => root.transport.push(b); onStepPage: d => root.pages += d; pickup: false }   // the knobs as they map; pick-up: pickup_test.py
    property var out: ({})
    function ev(button) { rec.midi({ type: "button", button: button }) }
    Timer {
        interval: 50; running: true
        onTriggered: {
            song.open({ tracks: [{ id: 11, kind: "drums", notes: [] },
                                 { id: 12, kind: "sampled", program: 0, notes: [] },
                                 { id: 13, kind: "synth", synth: { wave: 0 }, notes: [] }] }, "/nonexistent/x.studio")
            ev("play"); ev("stop"); ev("record"); ev("restart"); ev("quantize"); ev("humanize")
            ev("nextTrack"); out.next = song.track.id
            // The first knob, CC 21 on channel 16, on the sampled track: Brightness
            rec.midi({ type: "cc", ch: 15, cc: 21, value: 0, knob: 0 })
            out.bright = song.track.sound.bright
            ev("nextTrack"); ev("nextTrack"); out.last = song.track.id   // stays on the last
            // On the synth: the picked row's knobs in the page's order (#5364), Loudness first; ▼ by the pads the row
            // below (Brightness), ▲ back and ▲ again round to the last (Width)
            function turnAll() {
                const names = []
                for (let k = 0; k < 8; k++) {
                    const before = JSON.stringify(song.track.synth)
                    rec.midi({ type: "cc", ch: 15, cc: 21 + k, value: 127, knob: k })
                    rec.flushKnobs()    // what the throttle would apply a moment later
                    const now = song.track.synth
                    names.push(Object.keys(now).filter(n => now[n] === 1 && JSON.parse(before)[n] !== 1)[0] || null)
                }
                return names
            }
            out.synthKnobs = turnAll()
            const shown = []
            rec.rowShown.connect((name, n, of) => shown.push(name + " " + n + "/" + of))
            ev("rowDown"); out.brightKnobs = turnAll()
            ev("rowUp"); ev("rowUp"); out.lastRow = rec.synthRow
            out.shown = shown
            rec.synthRow = 0
            ev("prevTrack"); ev("prevTrack"); ev("prevTrack"); out.first = song.track.id
            // On the drum track ▲ ▼ pick its kit (#5374): ▼ from none the first, ▲ round to the last, ▲ the one before;
            // and none of them plays or stops
            const kits = []
            rec.kitShown.connect((name, n, of) => kits.push(name + " " + n + "/" + of))
            ev("rowDown"); ev("rowUp"); ev("rowUp")
            out.kits = kits; out.kit = song.track.kit
            // ▶ by the pads: the window's next page, nothing else
            ev("nextPage"); out.pages = root.pages
            // Stop/Solo/Mute: the picked track muted and back, soloed (Capture MIDI held)
            ev("mute"); out.muted = song.track.mute; ev("mute"); out.unmuted = !song.track.mute
            ev("solo"); out.soloed = song.track.solo; ev("solo")
            ev("unknown")
            out.transport = root.transport
            // A quick turn of the sampled track's Resonance: a hundred messages at once (#5295)
            ev("nextTrack")
            rec.knobThrottle.stop()
            const before = eng.sends
            for (let v = 0; v < 100; v++) rec.midi({ type: "cc", ch: 15, cc: 22, value: v, knob: 1 })
            out.burstAtOnce = eng.sends - before
            out.burstFirst = song.track.sound.resonance
            burstDone.before = before
            burstDone.start()
        }
    }
    Timer {
        id: burstDone
        property int before: 0
        interval: 200
        onTriggered: {
            out.burstSends = eng.sends - before
            out.burstLast = Math.round(song.track.sound.resonance * 127)
            // A turn waiting while its track moves up: it lands on that track, found by its id, not on the one now in
            // its place (the drum track)
            rec.knobThrottle.stop()
            rec.midi({ type: "cc", ch: 15, cc: 21, value: 10, knob: 0 })
            rec.midi({ type: "cc", ch: 15, cc: 21, value: 20, knob: 0 })
            song.moveTrack(1, -1)
            rec.flushKnobs()
            const ts = song.project.tracks
            out.movedIds = [ts[0].id, ts[1].id]
            out.movedBright = Math.round(ts[0].sound.bright * 127)
            out.drumsUntouched = ts[1].sound === undefined
            // And one waiting as another song opens: dropped, not put on the new song's track
            rec.knobThrottle.stop()
            rec.midi({ type: "cc", ch: 15, cc: 21, value: 30, knob: 0 })
            rec.midi({ type: "cc", ch: 15, cc: 21, value: 40, knob: 0 })
            song.open({ tracks: [{ id: 12, kind: "sampled", program: 0, notes: [] }] }, "/nonexistent/y.studio")
            rec.flushKnobs()
            out.openedUntouched = song.project.tracks[0].sound === undefined
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Window(unittest.TestCase):
    def test_buttons_and_knobs(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("Song.qml", "Recorder.qml", "knobwords.js", "wavesteps.js", "mix.js", "synthrows.js", "fm_presets.js", "effects.js", "clips.js", "regions.js", "notefx.js", "pieces.js"):
                shutil.copy(HERE / f, d)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertEqual(out["transport"], ["play", "stop", "record", "restart", "quantize", "humanize"])
        self.assertEqual(out["next"], 12)
        self.assertEqual(out["bright"], 0)
        self.assertEqual(out["last"], 13)
        self.assertEqual(out["synthKnobs"], ["ampRise", "ampFall", "ampHold", "ampTail", "ampWobble", "ampSpeed", None, None])
        self.assertEqual(out["brightKnobs"], ["cutRest", "cutEdge", "cutPeak", "cutRise", "cutFall", "cutFollow",
                                              "cutWobble", "cutSpeed"])
        self.assertEqual(out["lastRow"], 4)
        self.assertEqual(out["shown"], ["Brightness 2/5", "Loudness 1/5", "Width 5/5"])
        self.assertEqual(out["first"], 11)
        self.assertEqual(out["kits"], ["808 1/3", "Studio 3/3", "909 2/3"])
        self.assertEqual(out["kit"], "tr909")
        self.assertEqual(out["pages"], 1)
        self.assertTrue(out["muted"] and out["unmuted"] and out["soloed"])
        # The first message at once, the rest as one change a throttle step later, at the last value
        self.assertEqual(out["burstAtOnce"], 1)
        self.assertEqual(out["burstFirst"], 0)
        self.assertEqual(out["burstSends"], 2)
        self.assertEqual(out["burstLast"], 99)
        self.assertEqual(out["movedIds"], [12, 11])
        self.assertEqual(out["movedBright"], 20)
        self.assertTrue(out["drumsUntouched"])
        self.assertTrue(out["openedUntouched"])


@unittest.skipUnless(CARGO, "needs cargo")
class Engine(unittest.TestCase):
    def test_daw_mode_and_messages(self):
        p = subprocess.run([CARGO, "test", "--release", "--quiet", "--", "launchkey::", "lights::", "serve::"],
                           cwd=HERE.parent / "engine", capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
