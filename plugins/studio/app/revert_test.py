#!/usr/bin/env python3
"""Revert and renaming the open song (#5310). Songs are saved as you go; Revert takes the open one back to how it was
opened, so after edits and a Revert the file holds the song as it was. Renaming it in the song's settings (⌘,) goes
the same way as the songs' Rename (SongFiles.rename): the file and its WAV take the new name, and a Revert after it
keeps that name, as the file is now called so.

Song.qml and SongFiles.qml run in Quickshell offscreen with a stub engine that writes its saves (as the real one, in
order); songfiles.py does the rename.

    .github/ci/check.py --test plugins/studio/app/revert_test.py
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

SONG = {"version": 1, "name": "Tune", "tempo": 110, "bars": 8, "beatsPerBar": 4,
        "scale": {"root": 9, "mode": "minor"},
        "tracks": [{"id": 1, "kind": "synth", "name": "Lead", "notes": [{"t": 0, "key": 60, "len": 1, "vel": 100}]}]}

SHELL = r'''
import QtQuick
import Quickshell
import Quickshell.Io
ShellRoot {
    id: root
    property string folder: ""
    property var out: ({ toasts: [] })
    // The engine's saves, written one after another in the order sent; "songs" answered in turn
    QtObject {
        id: eng
        property bool ready: true
        property var queue: []
        function send(o) { queue.push(o); if (!work.running && !writer.running) work.start() }
    }
    Timer {
        id: work; interval: 20
        onTriggered: {
            const o = eng.queue.shift()
            if (!o) return
            if (o.cmd === "save") {
                writer.command = ["python3", "-c", "import sys; open(sys.argv[1], 'w').write(sys.argv[2])", o.path, JSON.stringify(o.project)]
                writer.running = true
                return
            }
            if (o.cmd === "songs") files.songsCame()
            if (eng.queue.length) work.start()
        }
    }
    Process { id: writer; onExited: if (eng.queue.length) work.start() }
    Process { id: reader; stdout: StdioCollector { id: readOut } }
    Item {
        id: studio
        property var songList: []
        property bool recording: false
        function stop() {}
        function openOther(gone) {}
        function reopen(path) {}
        property QtObject toast: QtObject { function show(t, o) { root.out.toasts.push(t) } }
    }
    Song { id: song; engine: eng }
    SongFiles { id: files; engine: eng; song: song; studio: studio; folder: root.folder
                onFailed: t => root.out.toasts.push("failed: " + t) }

    function step(i) {
        if (i === 0) {
            song.open(JSON.parse(Quickshell.env("OPENED")), root.folder + "/Tune.studio")
            out.differsOnOpen = song.differsFromOpened()
            // Edits, saved as you go
            song.setSong({ tempo: 99 })
            song.setNotes(0, [])
            song.addTrack("drums")
            song.flush()
            out.differsAfterEdits = song.differsFromOpened()
        } else if (i === 1) {
            song.revert()
            song.flush()
            out.differsAfterRevert = song.differsFromOpened()
            out.tracksAfterRevert = song.project.tracks.length
        } else if (i === 2) {
            // The file as the Revert's save left it (it holds the same through what follows until the rename)
            reader.command = ["cat", root.folder + "/Tune.studio"]
            reader.running = true
            // Undo takes the Revert back; Revert again
            song.undo()
            out.tempoAfterUndo = song.project.tempo
            song.revert()
            song.flush()
            // The settings' name field: the same rename as the songs' Rename
            files.rename(song.path, "Night tune")
        } else if (i === 3) {
            out.fileAfterRevert = JSON.parse(readOut.text)
            out.pathAfterRename = song.path
            out.nameAfterRename = song.project.name
            song.setSong({ tempo: 140 })
            song.flush()
        } else if (i === 4) {
            song.revert()
            song.flush()
            out.nameAfterRevert = song.project.name
            out.tempoAfterRevert = song.project.tempo
            // A name already taken is refused, and the song keeps its own
            files.rename(song.path, "Other")
        } else {
            out.pathAfterRefused = song.path
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
    property int at: 0
    Timer { interval: 700; running: true; repeat: true; onTriggered: { root.step(root.at); root.at++ } }
    Component.onCompleted: folder = Quickshell.env("SONGS")
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Revert(unittest.TestCase):
    def test_revert_and_rename(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            app, songs = d / "app", d / "Studio"
            app.mkdir()
            songs.mkdir()
            for f in ("Song.qml", "SongFiles.qml", "songfiles.py", "fm_presets.js", "effects.js", "clips.js", "regions.js", "notefx.js", "pieces.js"):
                shutil.copy(HERE / f, app)
            (app / "shell.qml").write_text(SHELL, encoding="utf-8")
            (songs / "Tune.studio").write_text(json.dumps(SONG), encoding="utf-8")
            (songs / "Tune.wav").write_bytes(b"RIFF")
            (songs / "Other.studio").write_text(json.dumps(dict(SONG, name="Other")), encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", SONGS=str(songs), XDG_DATA_HOME=str(d / "data"),
                       OPENED=json.dumps(SONG))
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(app / "shell.qml")], env=env, capture_output=True, text=True, timeout=60)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))

            self.assertFalse(out["differsOnOpen"])
            self.assertTrue(out["differsAfterEdits"])
            self.assertFalse(out["differsAfterRevert"])
            self.assertEqual(out["tracksAfterRevert"], 1)
            self.assertEqual(out["fileAfterRevert"], SONG)      # edited, saved, reverted: the file as it was opened
            self.assertEqual(out["tempoAfterUndo"], 99)

            # Renamed: the file and its WAV under the new name, the old ones gone
            new = songs / "Night tune.studio"
            self.assertEqual(out["pathAfterRename"], str(new))
            self.assertEqual(out["nameAfterRename"], "Night tune")
            self.assertFalse((songs / "Tune.studio").exists())
            self.assertFalse((songs / "Tune.wav").exists())
            self.assertEqual((songs / "Night tune.wav").read_bytes(), b"RIFF")

            # Reverted after the rename: the song as it was opened, under its new name
            self.assertEqual(out["nameAfterRevert"], "Night tune")
            self.assertEqual(out["tempoAfterRevert"], 110)
            self.assertEqual(json.loads(new.read_text()), dict(SONG, name="Night tune"))

            # A taken name: refused, the song where it was, the other song untouched
            self.assertEqual(out["pathAfterRefused"], str(new))
            self.assertTrue(any(t.startswith("failed: There is a song called Other") for t in out["toasts"]), out["toasts"])
            self.assertEqual(json.loads((songs / "Other.studio").read_text())["name"], "Other")


if __name__ == "__main__":
    unittest.main()
