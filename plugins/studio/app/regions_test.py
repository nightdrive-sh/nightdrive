#!/usr/bin/env python3
"""Linked copies of notes (#5323, regions.js): ⌘V of the track's own notes makes them a pattern heard where they were
(its source) and where pasted (a copy); an edit in any of them is in all; Unlink makes one the track's own; deleting
a region's every note takes that region away; a song from before them stays as it was; and a song's notes are always
every note heard, so the engine and an export play them as they are (engine/src/regions_test.rs renders that, run
here when cargo is there). regions.js is QML's JavaScript (.pragma library); it runs here in node, its pragma line
left out. Song.qml runs in Quickshell offscreen with a stub engine that keeps what is sent: a song opened as saved,
an edit in its source, undo and Unlink, as the roll makes them.

    .github/ci/check.py --test plugins/studio/app/regions_test.py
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
CARGO = shutil.which("cargo")
HERE = Path(__file__).resolve().parent
JS = HERE / "regions.js"


def run(prog):
    """prog: JavaScript with regions.js loaded, its last line an expression whose value comes back"""
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    lines = prog.strip().split("\n")
    body = "\n".join(lines[:-1]) + "\nprocess.stdout.write(JSON.stringify(" + lines[-1] + "))\n"
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "run.js"
        f.write_text(src + "\n" + body, encoding="utf-8")
        p = subprocess.run([NODE, str(f)], capture_output=True, text=True)
        if p.returncode:
            raise AssertionError(p.stderr)
        return json.loads(p.stdout)


def n(t, key, length=0.5, vel=100):
    return {"t": t, "len": length, "key": key, "vel": vel}


# Four chords' roots and a note of their own after them
CHORDS = [n(0, 57, 1), n(1, 60, 1), n(2, 55, 1), n(3, 53, 1)]
TRACK = {"id": 1, "kind": "synth", "notes": CHORDS + [n(6, 69)]}
CLIP = {"notes": [], "track": 1, "src": CHORDS, "link": None}

# The track with the chords pasted linked at beat 8 and again at 16 (the second ⌘V links the same pattern)
SETUP = """
var tr = %s, clip = %s
var a = pasteLinked(tr, clip, 8, 1)
clip.link = a.link
var b = pasteLinked(a.track, clip, 16, 1)
var t = b.track
""" % (json.dumps(TRACK), json.dumps(CLIP))


def heard(track):
    """The notes as the engine plays them: without the window's tags, in time order"""
    return sorted(({k: v for k, v in x.items() if k != "r"} for x in track["notes"]), key=lambda x: (x["t"], x["key"]))


def expanded(track):
    """The track's own notes and each region's pattern at its start: what notes must always be"""
    pats = {p["id"]: p for p in track.get("patterns", [])}
    out = [dict(x) for x in track["notes"] if not x.get("r")]
    for g in track.get("regions", []):
        out += [dict(x, t=x["t"] + g["start"]) for x in pats[g["pattern"]]["notes"]]
    return sorted(({k: v for k, v in x.items() if k != "r"} for x in out), key=lambda x: (x["t"], x["key"]))


def at(chords, start):
    return [dict(x, t=x["t"] + start) for x in chords]


@unittest.skipUnless(NODE, "needs node")
class Linked(unittest.TestCase):
    def test_paste_links_to_the_notes_copied(self):
        t = run(SETUP + "t")
        self.assertEqual([{k: v for k, v in p.items() if k != "uid"} for p in t["patterns"]],
                         [{"id": 1, "len": 4, "notes": CHORDS}])
        self.assertTrue(t["patterns"][0]["uid"], "its own across songs, for the clipboard's link")
        self.assertEqual(t["regions"], [{"id": 1, "pattern": 1, "start": 0}, {"id": 2, "pattern": 1, "start": 8},
                                        {"id": 3, "pattern": 1, "start": 16}])
        self.assertEqual(heard(t), sorted(CHORDS + [n(6, 69)] + at(CHORDS, 8) + at(CHORDS, 16),
                                          key=lambda x: (x["t"], x["key"])))
        self.assertEqual(heard(t), expanded(t))
        # The source keeps its notes where they were in the list; the own note says it is the track's
        self.assertEqual([x["r"] for x in t["notes"][:5]], [1, 1, 1, 1, 0])

    def test_the_pasted_copy_is_selected(self):
        sel, notes = run(SETUP + "[b.sel, t.notes]")
        self.assertEqual([notes[i]["t"] for i in sel], [16, 17, 18, 19])

    def test_an_edit_in_the_source_is_heard_in_every_copy(self):
        # The second chord's root moved up a tone in the source: each copy plays it
        t = run(SETUP + """
var w = t.notes.slice(); w[1] = Object.assign({}, w[1], { key: 62 })
fold(t, w, true)""")
        self.assertEqual(t["patterns"][0]["notes"][1], n(1, 62, 1))
        for start in (0, 8, 16):
            self.assertIn(n(start + 1, 62, 1), heard(t))
            self.assertNotIn(n(start + 1, 60, 1), heard(t))
        self.assertEqual(heard(t), expanded(t))

    def test_an_edit_in_a_copy_is_the_sources_too(self):
        # A note drawn into the second copy (new, no tag) joins it, so the source and the first copy get it too; one
        # made longer there is longer everywhere
        t = run(SETUP + """
var w = t.notes.slice()
w.push({ t: 18.5, len: 0.5, key: 72, vel: 90 })
var k = w.findIndex(x => x.r === 3 && x.t === 19)
w[k] = Object.assign({}, w[k], { len: 2 })
fold(t, w, true)""")
        for start in (0, 8, 16):
            self.assertIn(n(start + 2.5, 72, 0.5, 90), heard(t))
            self.assertIn(n(start + 3, 53, 2), heard(t))
        self.assertEqual(heard(t), expanded(t))

    def test_a_recording_stays_the_tracks_own(self):
        # Without join (a MIDI recording), a note played into a copy is the track's own
        t = run(SETUP + """
var w = t.notes.concat([{ t: 9.5, len: 0.5, key: 76, vel: 100 }])
fold(t, w, false)""")
        self.assertIn(n(9.5, 76), heard(t))
        self.assertNotIn(n(1.5, 76), heard(t))

    def test_the_selection_still_points_at_its_notes(self):
        # A copy's note moved: the copies change in place, the list keeps its order and length
        before, after = run(SETUP + """
var w = t.notes.slice(); var k = w.findIndex(x => x.r === 2 && x.t === 8)
w[k] = Object.assign({}, w[k], { key: 59 })
[w.map(x => x.t), fold(t, w, true).notes.map(x => x.t)]""")
        self.assertEqual(before, after)

    def test_a_note_dragged_out_is_the_tracks_own(self):
        t = run(SETUP + """
var w = t.notes.slice(); var k = w.findIndex(x => x.r === 2 && x.t === 11)
w[k] = Object.assign({}, w[k], { t: 13 })
fold(t, w, true)""")
        self.assertIn(n(13, 53, 1), heard(t))
        self.assertEqual(t["patterns"][0]["notes"], CHORDS[:3])
        self.assertNotIn(n(3, 53, 1), heard(t))
        self.assertNotIn(n(19, 53, 1), heard(t))

    def test_unlink_makes_a_copy_its_own(self):
        t = run(SETUP + """
var u = unlink(t, [2])
var w = u.notes.slice(); var k = w.findIndex(x => x.t === 8)
w[k] = Object.assign({}, w[k], { key: 45 })
fold(u, w, true)""")
        self.assertEqual([g["id"] for g in t["regions"]], [1, 3])
        self.assertIn(n(8, 45, 1), heard(t))
        self.assertIn(n(0, 57, 1), heard(t), "the source as it was")
        self.assertIn(n(16, 57, 1), heard(t), "the other copy as it was")
        self.assertEqual(heard(t), expanded(t))

    def test_unlinking_the_last_copy_leaves_nothing_linked(self):
        # One region left is no link: the notes are the track's own, and the song as one without linked copies
        t = run(SETUP + "unlink(unlink(t, [2]), [3])")
        self.assertNotIn("patterns", t)
        self.assertNotIn("regions", t)
        self.assertTrue(all("r" not in x for x in t["notes"]))
        self.assertEqual(len(t["notes"]), 13)

    def test_deleting_the_source_makes_the_next_one_it(self):
        # Its every note deleted in the roll: the source goes, the others stay linked, the first of them the source
        t = run(SETUP + """
var w = t.notes.filter(x => x.r !== 1)
fold(t, w, true)""")
        self.assertEqual(t["regions"], [{"id": 2, "pattern": 1, "start": 8}, {"id": 3, "pattern": 1, "start": 16}])
        self.assertNotIn(n(0, 57, 1), heard(t))
        self.assertEqual(run(SETUP + "spans(fold(t, t.notes.filter(x => x.r !== 1), true))")[0]["source"], True)
        self.assertEqual(heard(t), expanded(t))

    def test_remove_takes_a_region_and_its_notes(self):
        t = run(SETUP + "remove(t, 3)")
        self.assertEqual([g["id"] for g in t["regions"]], [1, 2])
        self.assertNotIn(n(16, 57, 1), heard(t))

    def test_tagged_again_when_opened(self):
        # The engine saves the notes without their tags (and maybe in another order): opened, each is whose it was
        t, again = run(SETUP + """
var saved = Object.assign({}, t, { notes: t.notes.map(x => ({ t: x.t, len: x.len, key: x.key, vel: x.vel })).reverse() })
[t, tag(saved)]""")
        self.assertEqual(sorted(json.dumps(x, sort_keys=True) for x in again["notes"]),
                         sorted(json.dumps(x, sort_keys=True) for x in t["notes"]))

    def test_a_copy_changed_elsewhere_is_unlinked(self):
        # An older Studio changed a copy's note: opened here, that copy is the track's own notes as they were saved,
        # nothing put back or doubled; the others stay linked
        saved, t = run(SETUP + """
var notes = t.notes.map(x => ({ t: x.t, len: x.len, key: x.key, vel: x.vel }))
notes[notes.findIndex(x => x.t === 9)].key = 62
var saved = Object.assign({}, t, { notes: notes })
[saved, tag(saved)]""")
        self.assertEqual(heard(t), heard(saved))
        self.assertEqual([g["id"] for g in t["regions"]], [1, 3])
        self.assertEqual(heard(t), expanded(t))

    def test_a_note_put_in_a_copys_notes_place_takes_it(self):
        # A recording (no join) or ⌘⌥V (r 0) over a copy's note, the same key at the same beat: the pattern keeps the
        # note, now as played there, rather than losing it in every copy
        for tag_ in ("", ", r: 0"):
            t = run(SETUP + """
var w = t.notes.filter(x => !(x.t === 9 && x.key === 60))
w.push({ t: 9, len: 0.5, key: 60, vel: 70%s })
fold(t, w, false)""" % tag_)
            for start in (0, 8, 16):
                self.assertIn(n(start + 1, 60, 0.5, 70), heard(t))
            self.assertEqual(heard(t), expanded(t))

    def test_a_whole_copy_moved_moves_itself(self):
        # Its tab clicked (every note selected) and → : the copy starts a beat later, the source and pattern as they were
        t = run(SETUP + """
var w = t.notes.map(x => x.r === 2 ? Object.assign({}, x, { t: x.t + 1 }) : x)
fold(t, w, true)""")
        self.assertEqual(t["regions"][1], {"id": 2, "pattern": 1, "start": 9})
        self.assertEqual(t["patterns"][0]["notes"], CHORDS)
        self.assertIn(n(0, 57, 1), heard(t))
        self.assertIn(n(12, 53, 1), heard(t))
        self.assertEqual(heard(t), expanded(t))

    def test_a_copy_cant_go_over_its_own_or_past_the_end(self):
        # Over the notes copied (the marker still on them), over a copy of the same, or not fitting before the end: a
        # word, and nothing pasted (no note doubled)
        self.assertEqual(run("pasteLinked(%s, %s, 2, 1, 32)" % (json.dumps(TRACK), json.dumps(CLIP))),
                         {"error": "A linked copy can't overlap another of the same notes"})
        self.assertEqual(run(SETUP + "pasteLinked(t, clip, 18, 1, 32)"),
                         {"error": "A linked copy can't overlap another of the same notes"})
        self.assertEqual(run(SETUP + "pasteLinked(t, clip, 29, 1, 32)"),
                         {"error": "No room for the copy before the song's end"})
        self.assertEqual(run(SETUP + "pasteLinked(t, clip, 28, 1, 32).sel.length"), 4)

    def test_a_bars_hats_span_the_bar(self):
        # Hi-hats on a bar's 16ths, the last ending at 3.75: the copy spans the bar (whole beats), framed over the hats'
        # rows only (spans' keys), and the next copy can follow right after at the bar
        hats = [n(i * 0.5, 42, 0.25) for i in range(7)] + [n(3.5, 46, 0.25)]
        tr = {"id": 1, "kind": "drums", "notes": hats + [n(0, 36, 0.25), n(1, 38, 0.25)]}
        clip = {"notes": [], "track": 1, "src": hats, "link": None}
        out = run("""var a = pasteLinked(%s, %s, 4, 0.25, 32)
[a.track.patterns[0].len, spans(a.track)[0].keys.filter((k, i, l) => l.indexOf(k) === i).sort(), !!pasteLinked(a.track, Object.assign(%s, { link: a.link }), 8, 0.25, 32).track]"""
                  % (json.dumps(tr), json.dumps(clip), json.dumps(clip)))
        self.assertEqual(out, [4, [42, 46], True])

    def test_a_stale_link_isnt_followed(self):
        # The clipboard's link from another song (or a pattern undone): another track's pattern of the same id isn't
        # it; the notes copied are looked for instead
        t = run(SETUP + """
var other = Object.assign({}, t, { patterns: t.patterns.map(p => Object.assign({}, p, { uid: "elsewhere" })) })
var r = pasteLinked(other, { notes: [], track: 1, src: [{ t: 6, len: 0.5, key: 69, vel: 100 }], link: clip.link }, 24, 1, 32)
r.track""")
        self.assertIn(n(24, 69), heard(t))
        self.assertNotIn(n(24, 57, 1), heard(t))

    def test_another_tracks_notes_or_changed_ones_paste_unlinked(self):
        self.assertIsNone(run("pasteLinked(%s, %s, 8, 1)" % (json.dumps(TRACK), json.dumps(dict(CLIP, track=2)))))
        changed = dict(TRACK, notes=[n(0, 58, 1)] + CHORDS[1:])
        self.assertIsNone(run("pasteLinked(%s, %s, 8, 1)" % (json.dumps(changed), json.dumps(CLIP))))
        # Part of a region's notes: no pattern of their own
        self.assertIsNone(run(SETUP + "pasteLinked(t, { notes: [], track: 1, src: [%s], link: null }, 24, 1)"
                              % json.dumps(CHORDS[0])))

    def test_a_song_from_before_stays_as_it_was(self):
        self.assertEqual(run("tag(%s)" % json.dumps(TRACK)), TRACK)
        w = TRACK["notes"] + [n(7, 70)]
        self.assertEqual(run("fold(%s, %s, true)" % (json.dumps(TRACK), json.dumps(w))), dict(TRACK, notes=w))

    def test_unlink_key_finds_the_selections_regions(self):
        self.assertEqual(run(SETUP + "ofNotes(t.notes, [0, 4, b.sel[0]])"), [1, 3])


# A song as the engine saves it: the notes without their tags, a pattern heard at 0 (its source), 4 and 8
SAVED_PATTERN = [n(0, 57, 1), n(1, 60, 1)]
SAVED = {"version": 1, "name": "Loop", "tempo": 120, "bars": 4, "beatsPerBar": 4, "tracks": [{
    "id": 1, "kind": "synth", "name": "Keys",
    "notes": [n(14, 72)] + at(SAVED_PATTERN, 0) + at(SAVED_PATTERN, 4) + at(SAVED_PATTERN, 8),
    "patterns": [{"id": 1, "len": 4, "notes": SAVED_PATTERN}],
    "regions": [{"id": 1, "pattern": 1, "start": 0}, {"id": 2, "pattern": 1, "start": 4},
                {"id": 3, "pattern": 1, "start": 8}]}]}

SHELL = r'''
import QtQuick
import Quickshell
import "regions.js" as Regions
ShellRoot {
    id: root
    property var sent: []
    QtObject { id: eng; function send(o) { root.sent.push(JSON.parse(JSON.stringify(o))) } }
    Song { id: song; engine: eng }
    property var out: ({})
    // The notes the engine was last given for the track, without the window's tags, in time order
    function heard() {
        const m = sent[sent.length - 1]
        const t = m.cmd === "track" ? m.track : m.project.tracks[0]
        return t.notes.map(x => [x.t, x.key]).sort((a, b) => a[0] - b[0] || a[1] - b[1])
    }
    Timer {
        interval: 50; running: true
        onTriggered: {
            song.open(JSON.parse(Quickshell.env("SAVED")), "/nonexistent/x.studio")
            out.tagged = song.track.notes.map(x => x.r)
            // The roll's edit: the source's second note up a tone
            const w = song.track.notes.slice()
            const k = w.findIndex(x => x.r === 1 && x.t === 1)
            w[k] = Object.assign({}, w[k], { key: 62 })
            song.setNotes(0, w, true)
            out.edited = heard()
            out.editSent = sent[sent.length - 1].cmd
            song.undo()
            out.undone = heard()
            // Unlink the first copy, then change it: the others stay
            song.setLinked(0, Regions.unlink(song.track, [2]))
            const u = song.track.notes.slice()
            const j = u.findIndex(x => x.t === 4)
            u[j] = Object.assign({}, u[j], { key: 45 })
            song.setNotes(0, u, true)
            out.unlinked = heard()
            out.regions = song.track.regions.map(g => g.id)
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class InTheSong(unittest.TestCase):
    def test_an_edit_reaches_the_engine_in_every_copy(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("Song.qml", "fm_presets.js", "effects.js", "clips.js", "regions.js", "notefx.js", "pieces.js"):
                shutil.copy(HERE / f, d)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", SAVED=json.dumps(SAVED))
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertEqual(out["tagged"], [0, 1, 1, 2, 2, 3, 3])
        self.assertEqual(out["editSent"], "track", "the track alone, as any edit of notes")
        self.assertEqual(out["edited"], [[0, 57], [1, 62], [4, 57], [5, 62], [8, 57], [9, 62], [14, 72]])
        self.assertEqual(out["undone"], [[0, 57], [1, 60], [4, 57], [5, 60], [8, 57], [9, 60], [14, 72]])
        self.assertEqual(out["unlinked"], [[0, 57], [1, 60], [4, 45], [5, 60], [8, 57], [9, 60], [14, 72]])
        self.assertEqual(out["regions"], [1, 3])


class Keys(unittest.TestCase):
    def test_copy_and_paste_take_the_desktops_keys(self):
        # Hyprland sends ⌘C and ⌘V as Ctrl+Insert and Shift+Insert (config/hypr/bindings.lua), and ⌘⇧V opens the
        # desktop's clipboard history: Studio's copy and paste took neither, and ⌘V did nothing (#5323)
        src = (HERE / "StudioKeys.qml").read_text(encoding="utf-8")

        def seqs(call):
            line = next(x for x in src.splitlines() if "Shortcut {" in x and call in x)
            return re.search(r"sequences: \[([^\]]*)\]", line).group(1)
        self.assertIn('"Ctrl+Ins"', seqs("roll.copySelected()"))
        self.assertIn('"Shift+Ins"', seqs("roll.paste()"))
        self.assertNotIn("Shift+V", seqs("roll.pastePlain()"))
        self.assertIn("Alt+V", seqs("roll.pastePlain()"))


@unittest.skipUnless(CARGO, "needs cargo")
class Engine(unittest.TestCase):
    def test_an_export_plays_the_notes_as_they_are(self):
        p = subprocess.run([CARGO, "test", "--release", "--quiet", "--", "regions_test::"],
                           cwd=HERE.parent / "engine", capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
