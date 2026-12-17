#!/usr/bin/env python3
"""A song's sections (#5329, sections.js): a new song's frame (Intro 4, Verse 8, Chorus 8, Verse 8, Chorus 8, Outro 4
bars); moving a section moves its notes on every track and its audio clips (cut at its edges), the rest closing up
behind it and making room ahead; Alt-drag's duplicate copies them all, the song longer by it; a linked copy moved whole
stays linked, one pulled apart is unlinked; stretching, renaming and deleting move no note; a loop on a section follows
it. sections.js is QML's JavaScript (.pragma library, with clips.js and regions.js imported); it runs here in node, each
import wrapped as the namespace QML gives it. Song.qml and the strip run in Quickshell offscreen with a stub engine:
the window's new song has the frame, a section moved and duplicated is one undo step, and a section loops.

    .github/ci/check.py --test plugins/studio/app/sections_test.py
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
QS = shutil.which("qs")
HERE = Path(__file__).resolve().parent


def lib(name, ns, names):
    """A QML JavaScript library as node runs it: in a function of its own, its functions under ns as QML imports them"""
    src = (HERE / name).read_text(encoding="utf-8")
    src = "\n".join(x for x in src.split("\n") if not x.startswith((".pragma", ".import")))
    return "var %s = (function () {\n%s\nreturn { %s }\n})()\n" % (ns, src, ", ".join("%s: %s" % (n, n) for n in names))


def run(prog):
    """prog: JavaScript with sections.js loaded, its last line an expression whose value comes back"""
    src = (lib("clips.js", "Clips", ["at", "split", "sorted", "end"])
           + lib("regions.js", "Regions", ["linked", "unlink", "fold", "pasteLinked", "spans"])
           + "\n".join(x for x in (HERE / "sections.js").read_text(encoding="utf-8").split("\n")
                       if not x.startswith((".pragma", ".import"))))
    lines = prog.strip().split("\n")
    body = "\n".join(lines[:-1]) + "\nprocess.stdout.write(JSON.stringify(" + lines[-1] + "))\n"
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "run.js"
        f.write_text(src + "\n" + body, encoding="utf-8")
        p = subprocess.run([NODE, str(f)], capture_output=True, text=True)
        if p.returncode:
            raise AssertionError(p.stderr)
        return json.loads(p.stdout)


def n(t, key, length=0.5):
    return {"t": t, "len": length, "key": key, "vel": 100}


# Three sections of 2 bars (8 beats) each, A B C, a note at the start of each on two tracks, and an audio clip over
# the end of A and the start of B (beats 6–10 at 120 bpm: 2 s)
SONG = {
    "version": 1, "name": "S", "tempo": 120, "bars": 6, "beatsPerBar": 4, "loopStart": 0, "loopEnd": 0,
    "sections": [{"name": "A", "start": 0, "len": 8}, {"name": "B", "start": 8, "len": 8},
                 {"name": "C", "start": 16, "len": 8}],
    "tracks": [
        {"id": 1, "kind": "synth", "notes": [n(0, 60), n(8, 62), n(16, 64)]},
        {"id": 2, "kind": "drums", "notes": [n(1, 36), n(9, 38), n(17, 42)]},
        {"id": 3, "kind": "audio", "clips": [{"file": "a.wav", "start": 6, "offset": 0, "len": 2}]},
    ]}
P = "var p = %s\n" % json.dumps(SONG)


def times(track):
    return sorted((x["t"], x["key"]) for x in track["notes"])


def names(p):
    return [(s["name"], s["start"], s["len"]) for s in p["sections"]]


@unittest.skipUnless(NODE, "needs node")
class Frame(unittest.TestCase):
    def test_a_new_songs_frame(self):
        f = run("frame(4)")
        self.assertEqual([(s["name"], s["start"] / 4, s["len"] / 4) for s in f],
                         [("Intro", 0, 4), ("Verse", 4, 8), ("Chorus", 12, 8), ("Verse", 20, 8), ("Chorus", 28, 8),
                          ("Outro", 36, 4)])
        self.assertEqual(run("frameBars()"), 40)

    def test_the_same_name_the_same_colour(self):
        h = run("[hueOf('Verse'), hueOf('Chorus'), hueOf('Verse'), hueOf('Intro'), hueOf('Bridge 2')]")
        self.assertEqual(h[0], h[2])
        self.assertEqual(len({h[0], h[1], h[3], h[4]}), 4)


@unittest.skipUnless(NODE, "needs node")
class Move(unittest.TestCase):
    def test_moving_a_section_moves_its_notes_on_every_track(self):
        # C before A: C's notes to 0, A's and B's along by its length
        q = run(P + "move(p, 2, 0)")
        self.assertEqual(names(q), [("C", 0, 8), ("A", 8, 8), ("B", 16, 8)])
        self.assertEqual(times(q["tracks"][0]), [(0, 64), (8, 60), (16, 62)])
        self.assertEqual(times(q["tracks"][1]), [(1, 42), (9, 36), (17, 38)])
        self.assertEqual(q["bars"], 6, "a move keeps the song's length")

    def test_moving_later_closes_up_behind_it(self):
        q = run(P + "move(p, 0, nearest(p, 0, 15))")
        self.assertEqual(names(q), [("B", 0, 8), ("C", 8, 8), ("A", 16, 8)])
        self.assertEqual(times(q["tracks"][0]), [(0, 62), (8, 64), (16, 60)])

    def test_a_clip_is_cut_at_the_edges_and_each_piece_goes_its_way(self):
        q = run(P + "move(p, 0, 16)")
        clips = [(c["start"], c["offset"], c["len"]) for c in q["tracks"][2]["clips"]]
        # A's part (beats 6–8, the clip's first second) goes with A to 22; B's (8–10) with B to 0
        self.assertEqual(clips, [(0, 1, 1), (22, 0, 1)])

    def test_the_places_it_can_go_cut_no_other_section(self):
        # Between B and C (its own place without it is 8: B at 0), never inside B or C
        self.assertEqual(run(P + "[nearest(p, 0, 5), nearest(p, 0, 10), nearest(p, 0, 13)]"), [8, 8, 16])

    def test_no_move_to_its_own_place(self):
        self.assertIsNone(run(P + "move(p, 1, 8)"))

    def test_what_the_drag_shows_is_where_it_lands(self):
        self.assertEqual(run(P + "move(bare(p), 2, 0).sections"), run(P + "move(p, 2, 0).sections"))

    def test_a_loop_on_a_section_follows_it(self):
        q = run(P + "p.loopStart = 16; p.loopEnd = 24\nmove(p, 2, 0)")
        self.assertEqual((q["loopStart"], q["loopEnd"]), (0, 8))


@unittest.skipUnless(NODE, "needs node")
class Duplicate(unittest.TestCase):
    def test_a_duplicate_copies_every_tracks_notes(self):
        # B copied after C: its notes on both tracks again at 24, the song two bars longer
        q = run(P + "duplicate(p, 1, nearestCopy(p, 1, 23))")
        self.assertEqual(names(q), [("A", 0, 8), ("B", 8, 8), ("C", 16, 8), ("B", 24, 8)])
        self.assertEqual(times(q["tracks"][0]), [(0, 60), (8, 62), (16, 64), (24, 62)])
        self.assertEqual(times(q["tracks"][1]), [(1, 36), (9, 38), (17, 42), (25, 38)])
        self.assertEqual(q["bars"], 8)

    def test_a_duplicate_between_makes_room(self):
        # A copied between A and B: B and C along by 8
        q = run(P + "duplicate(p, 0, 8)")
        self.assertEqual(names(q), [("A", 0, 8), ("A", 8, 8), ("B", 16, 8), ("C", 24, 8)])
        self.assertEqual(times(q["tracks"][0]), [(0, 60), (8, 60), (16, 62), (24, 64)])
        clips = [(c["start"], c["offset"], c["len"]) for c in q["tracks"][2]["clips"]]
        self.assertEqual(clips, [(6, 0, 1), (14, 0, 1), (16, 1, 1)])

    def test_copies_of_linked_notes_are_the_tracks_own(self):
        q = run(P + Linked.PRE + """
t.notes = [N(0, 60, 1), N(8, 60, 2), N(16, 64, 0)]
t.patterns = [{ id: 1, len: 1, notes: [{ t: 0, len: 0.5, key: 60, vel: 100 }] }]
t.regions = [{ id: 1, pattern: 1, start: 0 }, { id: 2, pattern: 1, start: 8 }]
duplicate(p, 0, 24).tracks[0]""")
        self.assertEqual(sorted((x["t"], x["r"]) for x in q["notes"]), [(0, 1), (8, 2), (16, 0), (24, 0)])
        self.assertEqual([g["start"] for g in q["regions"]], [0, 8])


@unittest.skipUnless(NODE, "needs node")
class Linked(unittest.TestCase):
    PRE = """
function N(t, k, r) { return { t: t, len: 0.5, key: k, vel: 100, r: r } }
var t = p.tracks[0]
"""

    def test_a_copy_moved_whole_stays_linked(self):
        q = run(P + self.PRE + """
t.notes = [N(0, 60, 1), N(1, 62, 1), N(8, 60, 2), N(9, 62, 2), N(16, 64, 0)]
t.patterns = [{ id: 1, len: 2, notes: [{ t: 0, len: 0.5, key: 60, vel: 100 }, { t: 1, len: 0.5, key: 62, vel: 100 }] }]
t.regions = [{ id: 1, pattern: 1, start: 0 }, { id: 2, pattern: 1, start: 8 }]
move(p, 1, 16).tracks[0]""")
        self.assertEqual(sorted((g["id"], g["start"]) for g in q["regions"]), [(1, 0), (2, 16)])
        self.assertEqual(sorted((x["t"], x["r"]) for x in q["notes"]), [(0, 1), (1, 1), (8, 0), (16, 2), (17, 2)])

    def test_a_copy_pulled_apart_is_unlinked(self):
        # A pattern from beat 6 to 10 reaches over A's end into B: moving B takes half of it away
        q = run(P + self.PRE + """
t.notes = [N(6, 60, 1), N(9, 62, 1), N(16, 60, 2), N(19, 62, 2)]
t.patterns = [{ id: 1, len: 4, notes: [{ t: 0, len: 0.5, key: 60, vel: 100 }, { t: 3, len: 0.5, key: 62, vel: 100 }] }]
t.regions = [{ id: 1, pattern: 1, start: 6 }, { id: 2, pattern: 1, start: 16 }]
move(p, 1, 16).tracks[0]""")
        self.assertNotIn("regions", q, "a pattern with one region left is the track's own")
        self.assertEqual(sorted(x["t"] for x in q["notes"]), [6, 8, 11, 17])


@unittest.skipUnless(NODE, "needs node")
class Markers(unittest.TestCase):
    def test_stretch_rename_delete_move_no_note(self):
        q = run(P + "[stretch(p, 0, 0, 4), rename(p, 1, ' Hook '), remove(p, 2)]")
        self.assertEqual(names(q[0])[0], ("A", 0, 4))
        self.assertEqual(names(q[1])[1], ("Hook", 8, 8))
        self.assertEqual(names(q[2]), [("A", 0, 8), ("B", 8, 8)])
        for x in q:
            self.assertEqual(x["tracks"], SONG["tracks"])

    def test_stretched_past_the_next_it_makes_room(self):
        # A to 3 bars: B and C and their notes a bar later, the song a bar longer
        q = run(P + "stretch(p, 0, 0, 12)")
        self.assertEqual(names(q), [("A", 0, 12), ("B", 12, 8), ("C", 20, 8)])
        self.assertEqual(times(q["tracks"][0]), [(0, 60), (12, 62), (20, 64)])
        self.assertEqual(q["bars"], 7)

    def test_the_last_section_past_a_shortened_song_moves_no_note(self):
        # The song made 5 bars (20 beats) under C [16, 24): C shorter or longer only moves its marker
        q = run(P + "p.bars = 5\n[stretch(p, 2, 16, 20), stretch(p, 2, 16, 28)]")
        for x, length in zip(q, (4, 12)):
            self.assertEqual(names(x)[2], ("C", 16, length))
            self.assertEqual(x["tracks"], SONG["tracks"])
            self.assertEqual(x["bars"], 5)

    def test_the_last_section_longer_grows_the_song(self):
        q = run(P + "stretch(p, 2, 16, 32)")
        self.assertEqual((names(q)[2], q["bars"]), (("C", 16, 16), 8))
        self.assertEqual(q["tracks"], SONG["tracks"])

    def test_the_start_stays_after_the_one_before(self):
        self.assertIsNone(run(P + "stretch(p, 1, 2, 16)"), "B's start can't go into A")
        self.assertEqual(names(run(P + "stretch(p, 1, 12, 16)"))[1], ("B", 12, 4))

    def test_add_in_a_gap_or_after_the_last(self):
        q = run(P + "p.bars = 10\n[add(remove(p, 1), 9), add(p, 26), add(p, 5)]")
        self.assertEqual(names(q[0])[1], ("Intro", 8, 8))
        self.assertEqual(names(q[1])[3], ("Intro", 24, 16))
        self.assertIsNone(q[2], "not inside another")

    def test_add_section_after_makes_room(self):
        # 8 bars after A: B and C and their notes along by them
        q = run(P + "insertAfter(p, 0)")
        self.assertEqual(names(q), [("A", 0, 8), ("Intro", 8, 32), ("B", 40, 8), ("C", 48, 8)])
        self.assertEqual(times(q["tracks"][0]), [(0, 60), (40, 62), (48, 64)])
        self.assertEqual(q["bars"], 14)

    def test_the_last_section_gone_takes_the_key(self):
        q = run(P + "remove(remove(remove(p, 0), 0), 0)")
        self.assertNotIn("sections", q)


# The window as it is, its engine not running (STUDIO_ENGINE nowhere: what it would be sent is dropped): ⌘N's new song,
# notes in the first chorus on two tracks, then the strip's Alt-drag, its undo, a move, a click and L as the strip and
# keys call them
SHELL = r'''
import QtQuick
import QtTest
import Quickshell
ShellRoot {
    id: root
    FloatingWindow {
        implicitWidth: 1400; implicitHeight: 900
        Engine { id: engine }
        Studio { id: studio; anchors.fill: parent; engine: engine; folder: Quickshell.env("SONGS") }
        TestCase { id: tc; when: false; name: "strip" }
    }
    property var out: ({})
    property int finishedCount: 0
    Connections { target: studio.sections; function onFinished() { root.finishedCount++ } }
    function at(i, t) { return studio.project.tracks[i].notes.filter(n => n.t === t).map(n => n.key) }
    Timer {
        interval: 300; running: true
        onTriggered: {
            const song = studio.songModel
            studio.newSong()
            out.bars = studio.project.bars
            out.frame = studio.project.sections.map(s => [s.name, s.start / 4, s.len / 4])
            song.setNotes(0, [{ t: 48, len: 0.25, key: 36, vel: 100 }])
            song.setNotes(2, [{ t: 50, len: 1, key: 57, vel: 100 }])
            // A click on the first chorus: its notes on the picked track selected, the marker at its start
            studio.sections.pick(2)
            out.picked = [studio.marker, studio.pianoRoll.sel.length]
            // L: the section the marker is in loops
            studio.sections.loopAt(studio.marker)
            out.loop = [studio.project.loopStart, studio.project.loopEnd]
            const steps = song.undoStack.length
            // Alt-drag of the first chorus past the second: a copy there, every track's notes in it
            studio.sections.testDrag(2, 150, true, true)
            out.copied = [studio.project.bars, at(0, 144), at(2, 146), studio.project.sections[5].name]
            out.oneStep = song.undoStack.length - steps
            song.undo()
            out.undone = [studio.project.bars, at(0, 144), studio.project.sections.length]
            // The second chorus dragged to the song's start: it there, the rest along by its length, the loop with
            // its chorus
            studio.sections.testDrag(4, 0, false, true)
            out.moved = [studio.project.sections.map(s => s.name), at(0, 80), at(2, 82),
                         studio.project.loopStart, studio.project.loopEnd]
            // ⌘Z under a drag: the drag is let go, not finished on another section
            studio.sections.testDrag(0, 64, false, false)
            song.undo()
            const before = JSON.stringify(studio.project.sections)
            studio.sections.finish()
            out.undoUnderDrag = JSON.stringify(studio.project.sections) === before
            // A clip picked on an audio track lets go when a move sorts the clips anew
            song.addTrack("audio")
            song.setClips(song.picked, [{ file: "a.wav", start: 0, offset: 0, len: 1 }, { file: "b.wav", start: 50, offset: 0, len: 1 }])
            studio.audioLane.sel = 0
            studio.sections.testDrag(1, 64, false, true)
            out.clipSel = studio.audioLane.sel
            // A double click on the empty strip past the last section: one there
            song.setSong({ bars: 48 })
            const strip = studio.sections
            strip.doubleClickAt(strip.xOf(165))
            out.added = studio.project.sections.slice(-1).map(s => [s.name, s.start, s.len])[0]
            // A real double click on a section: its name field opens and stays, its release not taken for a click
            const strip2 = studio.sections
            tc.mouseDoubleClickSequence(strip2, strip2.xOf(20), strip2.height / 2)
            tc.wait(100)
            out.doubleClick = strip2.editing
            // A name typed: the keys back to the window
            studio.sections.rename(0, "Start")
            out.renamed = [studio.project.sections[0].name, finishedCount]
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class InTheWindow(unittest.TestCase):
    def test_a_new_song_its_frame_and_the_strip(self):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d) / "app"
            shutil.copytree(HERE, app, symlinks=False,
                            ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "wordmarks"))
            (app / "shell.qml").write_text(SHELL, encoding="utf-8")
            (Path(d) / "songs").mkdir()
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", HOME=d, XDG_CONFIG_HOME=d + "/config",
                       XDG_STATE_HOME=d + "/state", XDG_DATA_HOME=d + "/data", SONGS=d + "/songs",
                       STUDIO_ENGINE=d + "/no-engine")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(app)], env=env, capture_output=True, text=True, timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertEqual(out["bars"], 40)
        self.assertEqual(out["frame"], [["Intro", 0, 4], ["Verse", 4, 8], ["Chorus", 12, 8], ["Verse", 20, 8],
                                        ["Chorus", 28, 8], ["Outro", 36, 4]])
        self.assertEqual(out["picked"], [48, 1])
        self.assertEqual(out["loop"], [48, 80])
        self.assertEqual(out["copied"], [48, [36], [57], "Chorus"])
        self.assertEqual(out["oneStep"], 1, "an Alt-drag is one undo step")
        self.assertEqual(out["undone"], [40, [], 6])
        self.assertTrue(out["undoUnderDrag"], "a drag across an undo moved a section")
        self.assertEqual(out["clipSel"], -1)
        self.assertEqual(out["doubleClick"], 1, "the name field closed as it opened")
        self.assertEqual(out["added"], ["Pre-chorus", 164, 28])
        self.assertEqual(out["renamed"], ["Start", 1])
        self.assertEqual(out["moved"], [["Chorus", "Intro", "Verse", "Chorus", "Verse", "Outro"], [36], [57], 80, 112])


if __name__ == "__main__":
    unittest.main()
