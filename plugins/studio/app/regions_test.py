#!/usr/bin/env python3
"""Linked copies of notes (#5323, regions.js): ⌘V of the track's own notes makes them a pattern heard where they were
(its source) and where pasted (a copy); an edit in any of them is in all; Unlink makes one the track's own; deleting
a region's every note takes that region away; a song from before them stays as it was; and a song's notes are always
every note heard, so the engine and an export play them as they are (engine/src/regions_test.rs renders that).
regions.js is QML's JavaScript (.pragma library); it runs here in node, its pragma line left out.

    .github/ci/check.py --test plugins/studio/app/regions_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "regions.js"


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
        self.assertEqual(t["patterns"], [{"id": 1, "len": 4, "notes": CHORDS}])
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

    def test_an_older_studios_edit_is_mended(self):
        # A copy's note taken away elsewhere comes back; a note changed there stays as the track's own
        t = run(SETUP + """
var saved = Object.assign({}, t, { notes: t.notes.filter(x => !(x.t === 8 && x.key === 57)) })
tag(saved)""")
        self.assertIn(n(8, 57, 1), heard(t))
        self.assertEqual(heard(t), expanded(t))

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


if __name__ == "__main__":
    unittest.main()
