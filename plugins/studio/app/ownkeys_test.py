#!/usr/bin/env python3
"""What Studio's keys do in each place (#5707), beside appkeys_test.py: on the song with and without notes or a clip selected,
in Songs, over a panel, while a track is renamed, in a count-in and with the key sheet up. Every key is
pressed inside one window, offscreen, the song and the window put back before each, with a stand-in for the sound engine that
writes down what it is told. Passes on the handlers before AppKeys too (APPKEYS_ROOT=<checkout>), but for test_sheet_up,
test_renaming_keeps_the_track and test_return_takes_the_name."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(os.environ.get("APPKEYS_ROOT") or Path(__file__).resolve().parents[3])
HERE = ROOT / "plugins/studio/app"

SHELL = r'''
import QtQuick
import QtTest
import Quickshell
import qs
import qs.kit
ShellRoot {
    id: root
    QtObject {
        id: eng
        property bool ready: true
        property int engineProtocol: 14
        property bool playing: false
        property bool counting: false
        property real beat: 0
        property var midiPorts: ["keys"]
        property var drumRows: []
        property var programs: []
        property var kits: []
        property var inputs: []
        property var levels: ({})
        property int armed: -1
        property real inputPeak: 0
        property real peak: 0
        property string soundfont: ""
        property var sent: []
        signal midi(var m)
        signal songs(var list)
        // Not what follows by itself, when it happens to: the song after an edit, the hardware's lights, a clip's picture
        function send(o) { if (["project", "track", "surface", "metronome", "midiTarget", "songs", "peaks"].indexOf(o.cmd) < 0) sent.push(o.cmd + (o.beat !== undefined ? " " + o.beat : o.from !== undefined ? " " + o.from : "")) }
        function quit() { sent.push("quit") }
    }
    readonly property string folder: Quickshell.env("HOME") + "/songs"
    FloatingWindow {
        id: win
        implicitWidth: 900; implicitHeight: 600
        Studio { id: studio; anchors.fill: parent; engine: eng; folder: root.folder }
        AppTestKeys {}
        TestEvent { id: events }
    }
    function find(o, pick) {
        if (pick(o)) return o
        for (const list of [o.children, o.resources]) {
            let n = 0
            try { n = list ? list.length : 0 } catch (e) { continue }
            for (let i = 0; i < n; i++) { const f = find(list[i], pick); if (f) return f }
        }
        return null
    }
    property var songs: null
    property var tracks: null
    property var strip: null
    property var sheet: null
    property var files: null

    readonly property var named: ({ Return: Qt.Key_Return, Escape: Qt.Key_Escape, Tab: Qt.Key_Tab, Up: Qt.Key_Up, Down: Qt.Key_Down,
        Left: Qt.Key_Left, Right: Qt.Key_Right, Home: Qt.Key_Home, End: Qt.Key_End, Delete: Qt.Key_Delete, BackSpace: Qt.Key_Backspace,
        F2: Qt.Key_F2, Space: Qt.Key_Space, Insert: Qt.Key_Insert, Shift: Qt.Key_Shift })
    function press(chord) {
        const parts = chord === "+" ? ["+"] : chord.split("+"), name = parts.pop()
        let mods = Qt.NoModifier
        for (const m of parts) mods |= { ctrl: Qt.ControlModifier, meta: Qt.MetaModifier, shift: Qt.ShiftModifier, alt: Qt.AltModifier }[m]
        const key = named[name]
        if (key === undefined && !(mods & ~Qt.ShiftModifier))
            events.keyClickChar(mods ? name.toUpperCase() : name, mods, -1)
        else events.keyClick(key !== undefined ? key : name.toUpperCase().charCodeAt(0), mods, -1)
    }

    readonly property var places: ({
        song: () => {},
        notes: () => { studio.pianoRoll.sel = [0, 1] },
        copied: () => { studio.pianoRoll.sel = [0]; studio.pianoRoll.copySelected(); studio.pianoRoll.sel = []; studio.marker = 8 },
        clip: () => { studio.songModel.pick(3); studio.audioLane.sel = 0 },
        audio: () => { studio.songModel.pick(3) },
        playing: () => { eng.playing = true; eng.beat = 6 },
        count: () => { studio.counting = true },
        songs: () => { studio.showSongs = true; root.songs.cursor = 1 },
        "song menu": () => { studio.showSongs = true; root.songs.cursor = 1; studio.songMenu(1) },
        "settings over songs": () => { studio.showSongs = true; root.songs.cursor = 1; studio.showSettings = true },
        "song name": () => { studio.showSongs = true; root.songs.cursor = 1; root.songs.editing = 1 },
        settings: () => { studio.showSettings = true },
        scale: () => { studio.showScale = true },
        "track name": () => { root.tracks.editing = 1 },
        "section name": () => { root.strip.editing = 0 },
        sheet: () => { root.sheet.shown = true }
    })
    function reset() {
        root.sheet.shown = false
        studio.showSettings = studio.showScale = studio.showSongs = false
        root.songs.editing = root.tracks.editing = root.strip.editing = -1
        studio.stop()
        eng.playing = eng.counting = false
        const note = (t, key) => ({ t: t, len: 1, key: key, vel: 100 })
        const track = (id, kind) => Object.assign({ id: id, kind: kind, name: "Track " + id, mute: false, solo: false, volume: 0.8, pan: 0 },
            kind === "audio" ? { clips: [{ file: "a.wav", start: 0, offset: 0, len: 4 }] } : { synth: {}, notes: [note(2.1, 60), note(5, 64)] })
        studio.songModel.open({ version: 1, name: "One", tempo: 120, bars: 16, beatsPerBar: 4, loopStart: 0, loopEnd: 8,
            scale: { root: 0, mode: "major" }, sections: [{ name: "A", start: 0, len: 16 }],
            tracks: [track(1, "synth"), track(2, "synth"), track(3, "synth"), track(4, "audio")] }, folder + "/One.studio")
        studio.songModel.saveTimer.stop()       // the key before's edit, saved a while after it
        studio.songModel.pick(1)
        studio.songList = ["One", "Three", "Two"].map(n => ({ name: n, path: folder + "/" + n + ".studio", modified: 0 }))
        root.files.queue = []
        studio.pianoRoll.sel = []; studio.pianoRoll.clip = []
        studio.pianoRoll.fitBars()
        studio.audioLane.sel = -1
        studio.panelPage = "sound"; studio.pageBeforeMixer = "sound"
        studio.grid = 0.25; studio.marker = 4; studio.message = ""
        studio.setTool("select")
        studio.forceActiveFocus()
    }
    function state() {
        const p = studio.project, roll = studio.pianoRoll, t = p.tracks
        const at = studio.Window.activeFocusItem
        const field = !!at && typeof at.cursorPosition === "number"
        return {
            name: p.name, named: t.map(x => x.name).concat(p.sections.map(x => x.name)).join("|"), tracks: t.map(x => x.id).join(" "), picked: studio.songModel.picked,
            notes: t.map(x => (x.notes || x.clips || []).map(n => n.key ? Math.round(n.t * 100) / 100 + ":" + n.key + (n.r ? "r" : "") : n.start + "+" + n.len).join(" ")).join(" | "),
            mix: t.map(x => (x.mute ? "m" : "") + (x.solo ? "s" : "") + (x.hidden ? "h" : "")).join("|"), loop: p.loopStart + "-" + p.loopEnd,
            marker: studio.marker, grid: studio.grid, tool: studio.tool, metronome: studio.metronome, page: studio.panelPage,
            selected: roll.sel.join(" "), copied: roll.clip.length, clip: studio.audioLane.sel, armed: studio.audioTakes.armed,
            zoom: Math.round((studio.audioTrack ? studio.audioLane : roll).zoom * 100) / 100,
            recording: studio.recording, counting: studio.counting, said: studio.message,
            jobs: root.files.queue.map(j => j.args[0] + " " + root.files.nameOf(j.args.find(a => a.endsWith(".studio")))).join(", "), panels: [studio.showSongs && "songs", studio.showSettings && "settings", studio.showScale && "scale"].filter(x => x).join(" "),
            sheet: root.sheet.shown, song: root.songs.visible ? root.songs.cursor : -1,
            renaming: root.songs.editing >= 0 ? "song " + root.songs.editing : root.tracks.editing >= 0 ? "track " + root.tracks.editing : root.strip.editing >= 0 ? "section " + root.strip.editing : "",
            typed: field ? at.text : null, sent: eng.sent.join(", ")
        }
    }
    property var todo: JSON.parse(Quickshell.env("KEYS"))        // [[place, keys], …]
    property int at: 0
    property int phase: 0
    property var before: null
    property var out: []
    Timer {
        // One at a time: a key pressed runs the event loop, and a repeating timer went off inside it
        id: tick; interval: 1
        onTriggered: { root.step(); if (root.at <= root.todo.length) restart() }
    }
    function step() {
        if (root.at >= root.todo.length) { root.at++; console.warn("RESULT " + JSON.stringify(root.out)); Qt.exit(0); return }
        const [place, keys] = root.todo[root.at]
        if (root.phase === 0) { root.reset(); root.places[place](); root.phase = 1 }
        else if (root.phase === 1) {
            eng.sent = []
            root.before = root.state()
            for (const k of keys.split(" ")) root.press(k)
            root.phase = 2
        } else {
            const now = root.state(), did = {}
            for (const k in now) if (now[k] !== root.before[k]) did[k] = now[k]
            root.out.push(did)
            root.at++; root.phase = 0
        }
    }
    Timer {
        interval: 400; running: true
        onTriggered: {
            root.songs = root.find(studio, o => o.editing !== undefined && o.wanted !== undefined)
            root.tracks = root.find(studio, o => o.editing !== undefined && o.midiPorts !== undefined)
            root.strip = root.find(studio, o => o.editing !== undefined && o.leftW !== undefined)
            root.files = root.find(studio, o => o.objectName === "songFiles")
            root.sheet = root.find(studio, o => o.groups !== undefined && o.shown !== undefined)
            root.reset()
            tick.start()
        }
    }
}
'''


def pressed(todo, limit=110):
    """What each of [(place, keys), …] did: {what of the window changed: what it is now}."""
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as home:
        for f in HERE.iterdir():
            if f.name != "shell.qml" and not f.name.endswith(".py"):
                os.symlink(f, Path(d) / f.name)
        (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
        (Path(home) / "songs").mkdir()
        env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
        env.update(QT_QPA_PLATFORM="offscreen", QT_QPA_PLATFORMTHEME="generic", HOME=home, XDG_CONFIG_HOME=home + "/.config",
                   XDG_STATE_HOME=home + "/.local/state", XDG_DATA_HOME=home + "/.local/share", XDG_CACHE_HOME=home + "/.cache",
                   XDG_RUNTIME_DIR=home, NIGHTDRIVE_TESTWIN="TESTWIN-studio", KEYS=json.dumps(todo))
        p = subprocess.run(["qs", "-p", d + "/shell.qml"], env=env, capture_output=True, text=True, timeout=limit)
    m = re.search(r"RESULT (\[.*\])", p.stdout + p.stderr)
    if not m:
        raise AssertionError((p.stdout + p.stderr)[-4000:])
    return json.loads(m.group(1)), p.stdout + p.stderr


NOTES = "2.1:60 5:64"
ALL = "%s | %s | %s | 0+4"
SONG = {
    "j": {"picked": 2}, "Up": {"picked": 0}, "shift+Down": {"picked": 2}, "Home": {"marker": 0, "sent": "locate 0"},
    "c": {"metronome": True}, "d": {"tool": "draw"}, "e": {"page": "effects"}, "h": {"mix": "|h||"}, "l": {"loop": "0-0"},
    "shift+l": {"loop": "0-16"}, "m": {"mix": "|m||"}, "s": {"mix": "|s||"}, "x": {"page": "mixer"}, "1": {"grid": 1}, "4": {"grid": 0.125},
    "+": {"zoom": 5.1}, "-": {"zoom": 3.26}, "r": {"counting": True, "sent": "play 4"},
    "Space": {"sent": "play 4"}, "shift+Space": {"sent": "play 4"}, "Return": {"marker": 0, "sent": "play 0"},
    "Left": {"marker": 3.75}, "shift+Left": {"marker": 0}, "ctrl+Right": {"marker": 8}, "ctrl+shift+Right": {"marker": 8},
    "ctrl+a": {"selected": "0 1"}, "meta+BackSpace": {"tracks": "1 3 4", "notes": "%s | %s | 0+4" % (NOTES, NOTES), "mix": "||",
                                                            "named": "Track 1|Track 3|Track 4|A"},
    "ctrl+o": {"panels": "songs", "song": 0}, "ctrl+,": {"panels": "settings", "typed": "One"}, "ctrl+e": {"said": "Exporting…", "sent": "export"},
    "m ctrl+z": {}, "m ctrl+z ctrl+shift+z": {"mix": "|m||"}, "?": {"sheet": True},
    # The shared keys that mean nothing in a roll; ⌘ + an arrow is the desktop's
    **dict.fromkeys(["o", "p", "u", "f", "5", "/", "F2", "End", "g g", "shift+g", "Delete", "BackSpace", "Escape", "ctrl+c", "ctrl+x",
                     "ctrl+v", "ctrl+f", "ctrl+b", "ctrl+j", "ctrl+Up", "ctrl+Return", "meta+Left"], {}),
}
GONE = {"notes": ALL % (NOTES, "", NOTES), "selected": ""}
SELECTED = {
    "Up": {"notes": ALL % (NOTES, "2.1:62 5:65", NOTES), "sent": "noteOn"},
    "shift+Down": {"notes": ALL % (NOTES, "2.1:48 5:52", NOTES), "sent": "noteOn"},
    "Left": {"notes": ALL % (NOTES, "1.85:60 4.75:64", NOTES)}, "ctrl+Left": {"marker": 0}, "j": {"picked": 2, "selected": ""},
    "Delete": GONE, "BackSpace": GONE, "ctrl+x": {**GONE, "copied": 2}, "ctrl+c": {"copied": 2}, "ctrl+Insert": {"copied": 2},
    "Escape": {"selected": ""}, "u": {"said": "No linked copy selected"}, "f": {"page": "notes", "typed": ""}, "p": {},
}
LINKED = {"notes": ALL % (NOTES, "2.1:60r 5:64 8:60r", NOTES), "marker": 12, "selected": "2"}
COPIED = {"ctrl+v": LINKED, "shift+Insert": LINKED, "p": {}, "v": {},
          "ctrl+alt+v": {**LINKED, "notes": ALL % (NOTES, NOTES + " 8:60", NOTES)}}
CLIP = {"Delete": {"notes": " | ".join([NOTES] * 3 + [""]), "clip": -1}, "Escape": {"clip": -1}, "ctrl+c": {},
        "b": {"notes": " | ".join([NOTES] * 3 + ["0+2 4+2"]), "clip": 1}, "a": {"armed": 4, "sent": "arm, arm"}}
PLAYING = {"Space": {"sent": "stop"}, "Left": {"marker": 5.75, "sent": "locate 5.75"}, "Return": {"marker": 0, "sent": "locate 0"}}
SONGS = {
    "j": {"song": 2}, "Up": {"song": 0}, "End": {"song": 2}, "g g": {"song": 0}, "o": {"sent": "save, load"}, "Return": {"sent": "save, load"},
    "r": {"renaming": "song 1", "typed": "Three"}, "Escape": {"panels": "", "song": -1}, "Space": {"sent": "play 4"}, "ctrl+Right": {"marker": 8},
    "ctrl+d": {"jobs": "duplicate Three"}, "meta+BackSpace": {"jobs": "trash Three"}, "d": {"jobs": "trash Three"},
    # Not the song's behind it
    **dict.fromkeys(["h", "s", "x", "m", "e", "1", "Right", "Left", "ctrl+a", "ctrl+v", "/"], {}),
}
SCALE = {"Space": {"sent": "play 4"}, "ctrl+Right": {"marker": 8}, "Escape": {"panels": ""}, "Return": {"panels": ""},
         **dict.fromkeys(["j", "n", "h", "s", "Up", "Delete", "ctrl+a", "ctrl+d", "meta+BackSpace"], {})}
# A song's menu, or Song's settings with the keys in the name, over the songs: not the songs' behind them
OVER = {"song menu": dict.fromkeys(["ctrl+d", "meta+BackSpace", "d", "j", "Down"], {}),
        "settings over songs": {"ctrl+d": {}, "Down": {}, "j": {"typed": "Onej"}, "Escape": {"panels": "songs", "typed": None}}}
RENAMING = {"s": {"typed": "s"}, "Escape": {"renaming": ""}, "Delete": {"typed": ""}, "meta+z": {}}
# ⏎ takes the name and does no more: it went on to the window, which played the song from its start (#5717)
NAMED = {"s Return": {"named": "Track 1|s|Track 3|Track 4|A", "renaming": "", "typed": None},
         "Return": {"renaming": "", "typed": None}, "s Return Space": {"named": "Track 1|s|Track 3|Track 4|A", "renaming": "", "typed": None, "sent": "play 4"}}
SECTION = {"s Return": {"named": "Track 1|Track 2|Track 3|Track 4|s", "renaming": "", "typed": None},
           "Return": {"renaming": "", "typed": None}, "s Escape": {"renaming": "", "typed": None}}
TABLE = {"song": SONG, "notes": SELECTED, "copied": COPIED, "clip": CLIP, "playing": PLAYING, "count": {"Escape": {"counting": False, "sent": "stop"}},
         "songs": SONGS, **OVER, "scale": SCALE, "track name": RENAMING, "settings": {"Escape": {"panels": "", "typed": None}, "s": {"typed": "Ones"}, "meta+z": {}}}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    maxDiff = None

    def check(self, table):
        todo = [(place, key) for place in table for key in table[place]]
        did = dict(zip(todo, pressed(todo)[0]))
        self.assertEqual({k: v for k, v in did.items() if v != table[k[0]][k[1]]},
                         {k: table[k[0]][k[1]] for k, v in did.items() if v != table[k[0]][k[1]]})

    def test_what_each_does(self):
        self.check(TABLE)

    def test_sheet_up(self):
        """With the key sheet up a key closes it and does nothing else, a ⌘ key too."""
        self.check({"sheet": dict.fromkeys(["s", "shift+r", "ctrl+Right", "shift+?", "ctrl+n", "ctrl+d", "ctrl+e", "ctrl+o", "ctrl+shift+z",
                                            "meta+BackSpace"], {"sheet": False})})

    def test_return_takes_the_name(self):
        self.check({"track name": NAMED, "section name": SECTION})

    def test_renaming_keeps_the_track(self):
        """⌘⌫ in a track's name deletes in the name, not the track."""
        self.check({"track name": {"meta+BackSpace": {"typed": ""}}})


if __name__ == "__main__":
    unittest.main()
