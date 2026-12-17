#!/usr/bin/env python3
"""The notes' own effects in the window (#5367): selected notes given an effect are one undo step and the engine gets
their group; each of their notes shows its tile, a note too short for one a stripe; a real click on a tile opens its
group and selects its notes without drawing a note there; with the group open the effect functions change its chain
and leave the track's, and with none open the track's; deleting a group's last note takes the group along, Undo brings
both back; a knob's change naming the track's chain (a MIDI keyboard's, from the Effects page) reaches it with a
group open; and the bin takes the effect off its notes. PianoRoll.qml, Song.qml and NoteFxTiles.qml with a stub engine,
in a Quickshell window, offscreen, clicked with QtTest.

    .github/ci/check.py --test plugins/studio/app/notefx_app_test.py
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

RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 1000; implicitHeight: 320
        property var sent: null
        property var opened: []
        QtObject { id: eng; property bool playing: false; function send(o) { if (o.cmd === "track") win.sent = o.track } }
        Song { id: song; engine: eng }
        PianoRoll {
            id: roll
            anchors.fill: parent
            c: Theme
            track: song.project ? song.project.tracks[0] : null
            root: 0; scale: "chromatic"; grid: 0.25; beats: song.beats
            fxOpen: song.noteFx
            onCommit: notes => song.setNotes(0, notes, true)
            onOpenFx: id => { win.opened.push(id); song.noteFx = id }
        }
        TestCase {
            id: tc; when: false; name: "notefx"
            function find(from, name) {
                if (from.objectName === name && from.visible) return from
                for (const c of from.children || []) { const hit = find(c, name); if (hit) return hit }
                return null
            }
            function fxs() { return song.track.notes.map(n => n.fx || 0) }
            function groups() { return (song.track.noteFx || []).map(g => g.id + ":" + g.effects.map(e => e.type).join("+")) }
            function trackFx() { return (song.track.effects || []).map(e => e.type) }
            function go() {
                const out = {}
                song.open({ bars: 2, beatsPerBar: 4, tracks: [{ id: 1, kind: "synth", notes: [
                    { t: 0, len: 1, key: 60, vel: 100 }, { t: 2, len: 1, key: 62, vel: 100 },
                    { t: 4, len: 1, key: 64, vel: 100 }, { t: 6, len: 0.1, key: 65, vel: 100 }] }] }, "/nonexistent/x.studio")
                wait(100)
                // Notes 1, 2 and 3 given a Drive: one undo step, the engine sent their group with the notes
                const undos = song.undoStack.length
                const id = song.addNoteFx(0, [1, 2, 3], "drive", "")
                wait(100)
                out.made = [id, fxs(), groups(), song.undoStack.length - undos,
                            JSON.stringify(win.sent.noteFx) === JSON.stringify(song.track.noteFx),
                            win.sent.notes.map(n => n.fx || 0)]
                // Tiles on the two long notes, a stripe on the short one
                out.tiles = [!!find(roll, "noteFxTile:1"), !!find(roll, "noteFxTile:2"), !!find(roll, "noteFxTile:3"),
                             !!find(roll, "noteFx:3")]
                // A real click on note 2's tile: its group opened, its notes selected, no note drawn
                const tile = find(roll, "noteFxTile:2")
                const p = tile.mapToItem(roll, tile.width / 2, tile.height / 2)
                mouseClick(roll, p.x, p.y); wait(100)
                out.clicked = [win.opened, roll.sel, song.track.notes.length]
                // Open: the effect functions are the group's; closed: the track's
                song.addEffect(0, "reverb")
                out.inGroup = [groups(), trackFx()]
                song.setEffectParam(0, 1, "mix", 0.9)
                out.knob = song.track.noteFx[0].effects[1].params.mix
                // A MIDI knob's change turned on the Effects page names the track's chain (own), the tab open or not
                song.noteFx = 0; song.addEffect(0, "chorus"); song.noteFx = id
                song.setEffectParams(0, 0, { mix: 0.33 }, true)
                out.own = [song.track.effects[0].params.mix, song.track.noteFx[0].effects[0].params.mix === 0.33]
                song.undo(); song.undo()
                song.noteFx = 0
                song.addEffect(0, "eq")
                out.inTrack = [groups(), trackFx()]
                song.undo()
                // The group's notes deleted: the group goes with them; Undo brings both
                song.setNotes(0, [song.track.notes[0]], true)
                out.deleted = [groups(), song.track.noteFx === undefined]
                song.undo()
                out.undone = [fxs(), groups()]
                // The bin: the notes are the track's again
                song.removeNoteFx(0, id)
                out.removed = [fxs(), song.track.noteFx === undefined]
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class NoteFxApp(unittest.TestCase):
    def test_tiles_tab_and_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name == "kit":
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=40)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(found, log[-3000:])
        self.assertEqual(json.loads(found.group(1)), {
            "made": [1, [0, 1, 1, 1], ["1:drive"], 1, True, [0, 1, 1, 1]],
            "tiles": [True, True, False, True],
            "clicked": [[1], [1, 2, 3], 4],
            "inGroup": [["1:drive+reverb"], []],
            "knob": 0.9,
            "own": [0.33, False],
            "inTrack": [["1:drive+reverb"], ["eq"]],
            "deleted": [[], True],
            "undone": [[0, 1, 1, 1], ["1:drive+reverb"]],
            "removed": [[0, 0, 0, 0], True],
        })
        self.assertNotRegex(log, r"binding loop|TypeError|ReferenceError")


if __name__ == "__main__":
    unittest.main()
