#!/usr/bin/env python3
"""A drum track's kit pieces on the Mixer page (#5431): the ▸ on its column opens a narrow column for each piece beside
it (a drum machine's every sound in a kit's order, a SoundFont kit's only those the song plays, named as General MIDI
names them), each with a Volume in dB and a Pan, kept in the song as the track's `pieces` (only those turned) with an
undo step a turn; open or folded is the song's too. A click on a piece picks it, and a MIDI keyboard's knobs 1 and 2
turn its Volume and Pan then; the track's own column picks the track again. Real mouse input (QtTest) on MixerPanel.qml
wired to Song.qml as BottomPanel.qml has it, with Recorder.qml and a stub engine, in a Quickshell window, offscreen.

    .github/ci/check.py --test plugins/studio/app/pieces_test.py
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
import qs.kit
import "pieces.js" as Pieces
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 1400; implicitHeight: 300
        AppLook { id: look }
        QtObject {
            id: eng; property bool playing: false; function send(o) { sent.push(o) }
            property var sent: []
            property var drumRows: [{ key: 49, name: "Crash" }, { key: 51, name: "Ride" }, { key: 46, name: "Open hat" },
                { key: 42, name: "Closed hat" }, { key: 56, name: "Cowbell" }, { key: 50, name: "High tom" },
                { key: 47, name: "Mid tom" }, { key: 45, name: "Low tom" }, { key: 39, name: "Clap" },
                { key: 37, name: "Rim" }, { key: 38, name: "Snare" }, { key: 36, name: "Kick" }]
        }
        Song { id: song; engine: eng }
        Recorder { id: rec; song: song; engine: eng; mixerShown: true }
        Item {
            id: all
            anchors.fill: parent
            // Wired as BottomPanel.qml has it
            MixerPanel {
                id: mixer
                anchors.fill: parent
                c: look
                tracks: song.project ? song.project.tracks : []
                project: song.project
                picked: song.picked
                piece: song.piece
                rows: eng.drumRows
                onPick: i => { song.pick(i); song.piece = -1 }
                onEdit: (i, changes) => song.setTrack(i, changes)
                onPickPiece: (i, key) => song.pickPiece(i, key)
                onEditPiece: (i, key, changes) => song.setPiece(i, key, changes)
                onTogglePieces: i => song.setPiecesOpen(i, !song.project.tracks[i].piecesOpen)
                onStarted: song.beginGesture()
                onFinished: song.endGesture()
            }
        }
        TestCase {
            id: tc; when: false; name: "pieces"
            function find(from, test) {
                if (test(from)) return from
                for (const c of from.children || []) { const hit = find(c, test); if (hit) return hit }
                return null
            }
            function column(n) { return find(mixer, x => x.objectName === "mixer:" + n) }
            function piece(n) { return find(mixer, x => x.objectName === "piece:" + n && x.visible) }
            function pieceNames() {
                const out = []
                const walk = it => {
                    if (it.objectName && it.objectName.indexOf("piece:") === 0 && it.visible && it.width > 0) out.push([it.mapToItem(all, 0, 0).x, it.objectName.slice(6)])
                    for (const c of it.children || []) walk(c)
                }
                walk(mixer)
                return out.sort((a, b) => a[0] - b[0]).map(x => x[1])
            }
            function knob(item, label) { return find(item, x => x.moved !== undefined && x.label === label) }
            function at(item, x, y) { return item.mapToItem(all, x, y) }
            function click(item, x, y) { const p = at(item, x, y); mouseClick(all, p.x, p.y); wait(50) }
            function track(n) { return song.project.tracks.find(t => t.name === n) }
            function go() {
                const out = {}
                // The JS on its own: a kit's pieces, and a piece set back left out
                out.machine = Pieces.list({ kind: "drums", kit: "909", notes: [{ key: 60 }, { key: 35 }] }, eng.drumRows).map(p => p.name)
                out.font = Pieces.list({ kind: "drums", kit: "gm:0", notes: [{ key: 51 }, { key: 36 }, { key: 54 }, { key: 38 }],
                                        pieces: [{ key: 42, pan: 0.5 }] }, eng.drumRows).map(p => p.name)
                out.synth = Pieces.list({ kind: "synth", notes: [{ key: 36 }] }, eng.drumRows).length
                out.set = Pieces.set([{ key: 42, pan: 0.5 }, { key: 38, gain: -3 }], 42, { pan: 0 })
                out.clamp = Pieces.set([], 36, { gain: 12, pan: -2 })
                out.shown = [Pieces.shown("gain", 0), Pieces.shown("gain", -3.44), Pieces.shown("gain", -14.6), Pieces.shown("gain", 2), Pieces.shown("pan", 0.5)]

                const n = (t, k) => ({ t: t, len: 0.25, key: k, vel: 100 })
                song.open({ tracks: [
                    { id: 1, kind: "drums", kit: "808", name: "Drums", volume: 0.8, pan: 0, notes: [n(0, 36), n(1, 38)] },
                    { id: 2, kind: "synth", name: "Bass", volume: 0.7, pan: 0, notes: [] },
                    { id: 3, kind: "drums", kit: "gm:0", name: "Kit", volume: 0.8, pan: 0, notes: [n(0, 36), n(0.5, 51)] }
                ] }, "/nonexistent/x.studio")
                song.pick(1)
                wait(200)
                // Only the drum tracks have the ▸
                const btn = name => find(column(name), x => x.objectName === "piecesButton")
                out.buttons = [btn("Drums").visible, btn("Bass").visible, btn("Kit").visible]
                out.closed = pieceNames().length
                // Opened by a click: the 808's twelve beside it, before the Bass
                click(btn("Drums"), 10, 10)
                out.opened = [track("Drums").piecesOpen === true, pieceNames()]
                out.order = column("Bass").mapToItem(all, 0, 0).x > piece("Crash").mapToItem(all, 0, 0).x
                const undos = song.undoStack.length
                // The Snare's Pan dragged up: right, the track still the Bass picked, one undo step
                const pan = knob(piece("Snare"), "Pan"), p = at(pan, pan.width / 2, pan.height / 2)
                mousePress(all, p.x, p.y); mouseMove(all, p.x, p.y - 20); mouseMove(all, p.x, p.y - 40)
                mouseRelease(all, p.x, p.y - 40); wait(50)
                const sn = Pieces.get(track("Drums"), 38)
                out.drag = [sn.pan > 0.3, sn.gain, song.picked, song.undoStack.length - undos]
                // The engine heard it as the track's pieces
                const last = eng.sent.filter(m => m.cmd === "track" && m.track.id === 1).pop()
                out.sent = last && last.track.pieces ? last.track.pieces.map(x => x.key) : null
                // The Kick's Volume by the wheel: down in dB
                const vol = knob(piece("Kick"), "Volume"), q = at(vol, vol.width / 2, vol.height / 2)
                mouseWheel(all, q.x, q.y, 0, -120); wait(50)
                out.wheel = Pieces.get(track("Drums"), 36).gain < 0
                // Undone: the Kick back at 0 dB, left out of the song
                song.undo(); wait(50)
                out.undo = (track("Drums").pieces || []).map(x => x.key)
                // A click on the Snare's name picks it and its track; the keyboard's knobs 1 and 2 turn it, 3 nothing
                click(piece("Snare"), piece("Snare").width / 2, 14)
                out.picked = [song.picked, song.piece, piece("Snare").picked, column("Drums").picked]
                rec.midi({ type: "turn", knob: 0, delta: -0.2 }); rec.midi({ type: "turn", knob: 1, delta: -0.6 })
                rec.midi({ type: "turn", knob: 2, delta: 0.5 })
                rec.flushKnobs(); wait(50)
                const k = Pieces.get(track("Drums"), 38)
                out.keyboard = [k.gain < -5, k.pan < 0, track("Drums").volume]
                out.display = rec.display
                // A pot far from the value: its ghost is on the piece's knob, not the track's
                rec.midi({ type: "cc", ch: 0, cc: 70, value: 127, knob: 0 })
                out.ghost = Object.keys(rec.ghosts)
                // The track's own column picks the track again; its knobs then turn its Volume
                click(column("Drums"), 30, 16)
                out.track = [song.picked, song.piece, column("Drums").picked]
                // The SoundFont kit: only what it plays
                click(btn("Kit"), 10, 10)
                out.kit = pieceNames().slice(12)
                // Folded with its piece picked: the track is picked again
                song.pickPiece(0, 36)
                click(btn("Drums"), 10, 10)
                out.folded = [track("Drums").piecesOpen, song.piece, pieceNames()]
                // A song replaced whole keeps no piece picked, though the track's index is the same (review)
                song.pickPiece(2, 36); song.undo(); wait(50)
                out.undoPick = [song.picked, song.piece]
                song.pickPiece(0, 36)
                song.open({ tracks: [{ id: 9, kind: "drums", kit: "808", name: "Other", piecesOpen: true, notes: [] }] }, "/nonexistent/y.studio")
                wait(50)
                out.openPick = [song.picked, song.piece]
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""

MACHINE = ["Kick", "Snare", "Rim", "Clap", "Closed hat", "Open hat", "Low tom", "Mid tom", "High tom", "Cowbell",
           "Ride", "Crash"]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class KitPieces(unittest.TestCase):
    def test_pieces(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name in ("kit", "qmldir"):
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=40)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(found, log[-3000:])
        out = json.loads(found.group(1))
        self.assertNotIn("error", out)
        # A drum machine: every sound in a kit's order, a key it sounds named by GM, one it doesn't left out
        self.assertEqual(out["machine"], ["Kick 2"] + MACHINE)
        # A SoundFont kit: what it plays and what was turned, in the same order
        self.assertEqual(out["font"], ["Kick", "Snare", "Closed hat", "Ride", "Tambourine"])
        self.assertEqual(out["synth"], 0)
        self.assertEqual(out["set"], [{"key": 38, "gain": -3}])
        self.assertEqual(out["clamp"], [{"key": 36, "gain": 4, "pan": -1}])
        self.assertEqual(out["shown"], ["0", "−3.4", "−15", "+2", "R50"])

        self.assertEqual(out["buttons"], [True, False, True])
        self.assertEqual(out["closed"], 0)
        self.assertEqual(out["opened"], [True, MACHINE])
        self.assertTrue(out["order"])
        pan_right, gain, picked, steps = out["drag"]
        self.assertEqual([pan_right, gain, picked, steps], [True, 0, 1, 1])
        self.assertEqual(out["sent"], [38])
        self.assertTrue(out["wheel"])
        self.assertEqual(out["undo"], [38])
        self.assertEqual(out["picked"], [0, 38, True, False])
        self.assertEqual(out["keyboard"], [True, True, 0.8])
        # Knob 2 turned last (3 turns nothing): the piece's Pan under them on the A's display (#5417)
        self.assertEqual(out["display"][:2], ["1 Drums › Snare", "Piece: 1 Volume 2 Pan"])
        self.assertEqual(out["display"][2], "2 Pan             L70")
        self.assertEqual(out["ghost"], ["piece:gain:1:38"])
        self.assertEqual(out["track"], [0, -1, True])
        self.assertEqual(out["kit"], ["Kick", "Ride"])
        self.assertEqual(out["folded"], [False, -1, ["Kick", "Ride"]])
        self.assertEqual(out["undoPick"], [2, -1])
        self.assertEqual(out["openPick"], [0, -1])
        self.assertNotRegex(log, r"binding loop|TypeError|ReferenceError")


if __name__ == "__main__":
    unittest.main()
