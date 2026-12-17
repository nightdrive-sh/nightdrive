#!/usr/bin/env python3
"""The load menu's song files (#5301): songfiles.py duplicates a song (the copy loads the same, under its own name),
renames it with its WAV, moves it and its WAV to the trash (freedesktop's, in a throwaway XDG_DATA_HOME) and back.
SongFiles.qml, in Quickshell offscreen with a stub engine that saves slowly, trashes the open song only after a save
sent just before it is done, so the save doesn't bring it back, and nothing saves it afterwards (quitting flushes).

    .github/ci/check.py --test plugins/studio/app/songfiles_test.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "songfiles.py"
QS = shutil.which("qs")

SONG = {"version": 1, "name": "Tune", "tempo": 110, "bars": 8, "beatsPerBar": 4,
        "tracks": [{"id": 1, "kind": "synth", "name": "Lead", "notes": [{"t": 0, "key": 60, "len": 1, "vel": 100}]}]}


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.folder = self.root / "Studio"
        self.folder.mkdir()
        self.env = dict(os.environ, XDG_DATA_HOME=str(self.root / "data"), HOME=str(self.root))

    def tearDown(self):
        self.tmp.cleanup()

    def song(self, name, project=None):
        p = self.folder / (name + ".studio")
        p.write_text(json.dumps(dict(project or SONG, name=name)), encoding="utf-8")
        return p

    def run_it(self, *args, ok=True):
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)], env=self.env, capture_output=True,
                           text=True, timeout=30)
        out = json.loads(p.stdout)
        self.assertEqual(p.returncode == 0, ok, p.stdout + p.stderr)
        return out

    def test_duplicate_loads_the_same_under_its_own_name(self):
        src = self.song("Tune")
        r = self.run_it("duplicate", src)
        self.assertEqual(r["name"], "Tune copy")
        copy = json.loads(Path(r["path"]).read_text())
        self.assertEqual(copy["tracks"], SONG["tracks"])
        self.assertEqual(copy["tempo"], 110)
        self.assertEqual(copy["name"], "Tune copy")
        # Again: the next free name, the first copy untouched
        self.assertEqual(self.run_it("duplicate", src)["name"], "Tune copy 2")
        self.assertTrue((self.folder / "Tune copy.studio").is_file())

    def test_rename_takes_the_wav_along(self):
        src = self.song("Tune")
        (self.folder / "Tune.wav").write_bytes(b"RIFF")
        r = self.run_it("rename", src, "  Night ride ")
        self.assertEqual(r["name"], "Night ride")
        self.assertFalse(src.exists())
        self.assertEqual(json.loads(Path(r["path"]).read_text())["name"], "Night ride")
        self.assertTrue((self.folder / "Night ride.wav").is_file())
        self.assertFalse((self.folder / "Tune.wav").exists())

    def test_rename_refuses_a_taken_or_bad_name(self):
        src = self.song("Tune")
        self.song("Other")
        self.assertIn("already", self.run_it("rename", src, "Other", ok=False)["error"])
        self.run_it("rename", src, "a/b", ok=False)
        self.run_it("rename", src, ".hidden", ok=False)
        self.assertTrue(src.is_file())
        self.assertEqual(json.loads((self.folder / "Other.studio").read_text())["name"], "Other")

    def test_a_wav_another_song_may_own_stays(self):
        # The demo written again: "First song 2.studio" is called First song inside, as the first is
        self.song("First song")
        twin = self.song("First song 2", dict(SONG, name="First song"))
        twin.write_text(json.dumps(dict(SONG, name="First song")), encoding="utf-8")
        wav = self.folder / "First song.wav"
        wav.write_bytes(b"RIFF")
        r = self.run_it("trash", twin)
        self.assertEqual(len(r["items"]), 1)
        self.assertTrue(wav.is_file())
        twin.write_text(json.dumps(dict(SONG, name="First song")), encoding="utf-8")
        self.run_it("rename", twin, "Groove")
        self.assertTrue(wav.is_file())
        self.assertFalse((self.folder / "Groove.wav").exists())

    def test_rename_names_the_wav_as_export_does(self):
        src = self.song("Tune")
        (self.folder / "Tune.wav").write_bytes(b"RIFF")
        self.run_it("rename", src, "a\\b")
        self.assertTrue((self.folder / "a-b.wav").is_file())

    def test_trash_and_back(self):
        src = self.song("Tune")
        (self.folder / "Tune.wav").write_bytes(b"RIFF")
        trash = self.root / "data/Trash"
        r = self.run_it("trash", src)
        self.assertEqual([i["origin"] for i in r["items"]], [str(src), str(self.folder / "Tune.wav")])
        self.assertFalse(src.exists())
        self.assertFalse((self.folder / "Tune.wav").exists())
        self.assertTrue((trash / "files/Tune.studio").is_file())
        info = (trash / "info/Tune.studio.trashinfo").read_text()
        self.assertIn("Path=" + str(src).replace(" ", "%20"), info)
        # A second song of the same name trashed: its own name there, the first kept
        self.song("Tune")
        r2 = self.run_it("trash", src)
        self.assertTrue((trash / "files/Tune (2).studio").is_file())
        # Undo brings the first back, with its WAV
        self.run_it("restore", *[i["id"] for i in r["items"]])
        self.assertEqual(json.loads(src.read_text())["tracks"], SONG["tracks"])
        self.assertTrue((self.folder / "Tune.wav").is_file())
        # The second can't come back over it
        self.assertIn("already", self.run_it("restore", r2["items"][0]["id"], ok=False)["error"])

    def test_restore_takes_only_home_trash_ids(self):
        other = self.root / "x.trashinfo"
        other.write_text("[Trash Info]\nPath=/tmp/x\n")
        self.run_it("restore", other, ok=False)


SHELL = r'''
import QtQuick
import Quickshell
import Quickshell.Io
ShellRoot {
    id: root
    property string folder: ""
    property var out: ({ opened: "", toasts: [] })
    property var undo: null
    // The engine, slow: one command at a time, each after a pause, a save written to the disk as serve.rs does
    QtObject {
        id: eng
        property bool ready: true
        property var queue: []
        function send(o) { queue.push(o); if (!work.running && !writer.running) work.start() }
    }
    Timer {
        id: work; interval: 150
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
    Process { id: probe; onExited: code => root.out.goneAfterQuit = code !== 0 }
    Process { id: writer; onExited: if (eng.queue.length) work.start() }
    Item {
        id: studio
        property var songList: []
        property bool recording: false
        function stop() {}
        function openOther(gone) { root.out.opened = gone }
        function reopen(path) { root.out.reopened = path }
        property QtObject toast: QtObject { function show(t, o) { root.out.toasts.push(t); if (o && o.run && !root.undo) root.undo = o.run } }
    }
    Song { id: song; engine: eng }
    SongFiles { id: files; engine: eng; song: song; studio: studio; folder: root.folder
                onFailed: t => root.out.toasts.push("failed: " + t) }
    function step(i) {
        const a = root.folder + "/A.studio", b = root.folder + "/B.studio"
        if (i === 0) {
            song.open({ name: "A", tempo: 110, tracks: [{ id: 1, kind: "synth", notes: [] }] }, a)
            // An edit, its save sent, and at once the song to the trash: the save must land first
            song.setSong({ tempo: 99 })
            song.flush()
            files.trash(a)
            out.heldPath = song.path
        } else if (i === 1) {
            // Edits after it went, and quitting: none may write it back
            out.openedForA = out.opened
            song.setSong({ tempo: 120 })
            song.flush()
            song.save()
            files.duplicate(b)
            // Another trash of the open song, and another song opened before it is done: that one stays open
            const c = root.folder + "/C.studio"
            song.open({ name: "C", tempo: 100, tracks: [{ id: 1, kind: "synth", notes: [] }] }, c)
            song.save()
            root.out.opened = ""
            files.trash(c)
            song.open({ name: "B", tempo: 90, tracks: [{ id: 1, kind: "synth", notes: [] }] }, b)
        } else if (i === 2) {
            out.openedForC = out.opened
            out.pathAfterC = song.path
            // Gone from the folder after the edits and the quit's saves
            out.trashToast = out.toasts.slice()
            probe.command = ["test", "-e", a]
            probe.running = true
        } else if (i === 3) {
            root.undo()
        } else {
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
    property int at: 0
    Timer { interval: 2500; running: true; repeat: true; onTriggered: { root.step(root.at); root.at++ } }
    Component.onCompleted: folder = Quickshell.env("SONGS")
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Window(unittest.TestCase):
    def test_trashing_the_open_song_after_its_last_save(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            app, songs = d / "app", d / "Studio"
            app.mkdir()
            songs.mkdir()
            for f in ("Song.qml", "SongFiles.qml", "songfiles.py", "fm_presets.js", "effects.js", "clips.js"):
                shutil.copy(HERE / f, app)
            (app / "shell.qml").write_text(SHELL, encoding="utf-8")
            (songs / "A.studio").write_text(json.dumps(dict(SONG, name="A")), encoding="utf-8")
            (songs / "B.studio").write_text(json.dumps(dict(SONG, name="B")), encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", SONGS=str(songs), XDG_DATA_HOME=str(d / "data"))
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(app / "shell.qml")], env=env, capture_output=True, text=True, timeout=60)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
            trashed = d / "data/Trash/files/A.studio"
            self.assertEqual(out["heldPath"], "")
            self.assertEqual(out["openedForA"], str(songs / "A.studio"))
            self.assertIn("Moved A to the trash", out["trashToast"])
            self.assertIn("Duplicated as B copy", out["trashToast"])
            # The save sent before the trash landed in the trashed file, and the edits after it nowhere
            self.assertEqual(json.loads(trashed.read_text() if trashed.exists() else
                                        (songs / "A.studio").read_text())["tempo"], 99)
            self.assertTrue(out["goneAfterQuit"])
            self.assertEqual(out["openedForC"], "")
            self.assertEqual(out["pathAfterC"], str(songs / "B.studio"))
            self.assertTrue((songs / "B copy.studio").is_file())
            # Undo brought it back as it went, and asked the window to open it again
            self.assertEqual(out["reopened"], str(songs / "A.studio"))
            self.assertFalse(trashed.exists())
            self.assertEqual(json.loads((songs / "A.studio").read_text())["tempo"], 99)


if __name__ == "__main__":
    unittest.main()
