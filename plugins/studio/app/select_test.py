#!/usr/bin/env python3
"""The roll's selected notes (#5278, select.js): what a box takes, and where moving, deleting, pasting and duplicating
put the notes. select.js is QML's JavaScript (.pragma library); it runs here in node, its pragma line left out.

    .github/ci/check.py --test plugins/studio/app/select_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "select.js"
MINOR = [0, 2, 3, 5, 7, 8, 10]


def run(call):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True).stdout)


def n(t, key, length=0.25, vel=100):
    return {"t": t, "len": length, "key": key, "vel": vel}


NOTES = [n(0, 60), n(0.5, 62, 1), n(1, 64), n(4, 60)]


@unittest.skipUnless(NODE, "needs node")
class Select(unittest.TestCase):
    def test_box_takes_what_it_touches(self):
        # From beat 0.25 to 1.1 on rows 62 and 64: the long note reaching in counts, the one before it doesn't
        self.assertEqual(run("inBox(%s, 1.1, 0.25, [62, 64])" % json.dumps(NOTES)), [1, 2])
        self.assertEqual(run("inBox(%s, 0, 8, [60])" % json.dumps(NOTES)), [0, 3])

    def test_toggle(self):
        self.assertEqual(run("toggle([0, 3], 2)"), [0, 2, 3])
        self.assertEqual(run("toggle([0, 2, 3], 2)"), [0, 3])

    def test_shift_in_time_and_pitch(self):
        out = run("shift(%s, [0, 2], 0.25, k => k + 2, 32)" % json.dumps(NOTES))
        self.assertEqual(out, [n(0.25, 62), NOTES[1], n(1.25, 66), NOTES[3]])

    def test_shift_stops_whole_at_an_edge(self):
        # The first note can't go before the start, so neither moves
        self.assertIsNone(run("shift(%s, [0, 2], -0.25, null, 32)" % json.dumps(NOTES)))
        self.assertIsNone(run("shift(%s, [3], 28, null, 32)" % json.dumps(NOTES)))
        self.assertIsNone(run("shift(%s, [0], 0, k => null, 32)" % json.dumps(NOTES)))

    def test_scale_step(self):
        # A minor: from A (69) up is B (71), down G (67); C♯ (61), out of the scale, goes up to D (62)
        self.assertEqual(run("stepKey(69, 1, 9, %s, 24, 96)" % MINOR), 71)
        self.assertEqual(run("stepKey(69, -1, 9, %s, 24, 96)" % MINOR), 67)
        self.assertEqual(run("stepKey(61, 1, 9, %s, 24, 96)" % MINOR), 62)
        self.assertEqual(run("stepKey(96, 1, 9, %s, 24, 96)" % MINOR), -1)

    def test_remove(self):
        self.assertEqual(run("remove(%s, [1, 2])" % json.dumps(NOTES)), [NOTES[0], NOTES[3]])

    def test_copy_and_paste_at_the_marker(self):
        clip = run("copy(%s, [1, 2])" % json.dumps(NOTES))
        self.assertEqual(clip, [n(0, 62, 1), n(0.5, 64)])
        out = run("paste(%s, %s, 8, 32)" % (json.dumps(NOTES), json.dumps(clip)))
        self.assertEqual(out["notes"], NOTES + [n(8, 62, 1), n(8.5, 64)])
        self.assertEqual(out["sel"], [4, 5])

    def test_paste_replaces_a_note_in_the_same_place_and_ends_at_the_song(self):
        clip = [n(0, 60, 2), n(1, 64)]
        out = run("paste(%s, %s, 4, 5)" % (json.dumps(NOTES), json.dumps(clip)))
        # The old note at 4 on 60 goes; the long one is cut at the end (5); the one past it is left out
        self.assertEqual(out["notes"], NOTES[:3] + [n(4, 60, 1)])
        self.assertEqual(out["sel"], [3])

    def test_paste_on_drums_leaves_out_keys_without_a_row(self):
        clip = [n(0, 36), n(0.5, 61)]
        out = run("paste([], %s, 0, 32, [36, 38, 42])" % json.dumps(clip))
        self.assertEqual(out["notes"], [n(0, 36)])
        self.assertEqual(out["sel"], [0])

    def test_marker_after_paste_goes_to_the_next_bar(self):
        # #5421: a four-bar phrase pasted three times from bar 5 lands at bars 5, 9 and 13, the marker then at bar 17
        phrase = [n(0, 60, 1), n(6, 64, 2), n(15, 67, 1)]
        notes, at = [], 16
        for start in (16, 32, 48):
            self.assertEqual(at, start)
            out = run("paste(%s, %s, %s, 128)" % (json.dumps(notes), json.dumps(phrase), at))
            notes = out["notes"]
            at = run("afterPaste(%s, %s, %s, 4, 128)" % (json.dumps(notes), json.dumps(out["sel"]), at))
        self.assertEqual(at, 64)
        # A phrase ending mid-bar goes on at the next bar's start
        self.assertEqual(run("afterPaste(%s, [0, 1], 4, 4, 128)" % json.dumps([n(4, 60, 1), n(5.5, 62, 0.5)])), 8)
        # In 3/4 the bars are three beats
        self.assertEqual(run("afterPaste(%s, [0], 3, 3, 128)" % json.dumps([n(3, 60, 4)])), 9)

    def test_marker_after_paste_stays_in_the_song(self):
        # Notes cut at the song's end (32) leave the marker there, not past it; nothing pasted leaves it where it was
        self.assertEqual(run("afterPaste(%s, [0], 30, 4, 32)" % json.dumps([n(30, 60, 2)])), 32)
        self.assertEqual(run("afterPaste(%s, [0], 30, 4, 34)" % json.dumps([n(30, 60, 3)])), 34)
        self.assertEqual(run("afterPaste([], [], 12, 4, 32)"), 12)

    def test_duplicate_right_after_on_the_grid(self):
        # Notes 0.5–1.5 and 1–1.25: a span of 1, so the copies start at 1.5
        out = run("duplicate(%s, [1, 2], 0.25, 32)" % json.dumps(NOTES))
        self.assertEqual(out["notes"], NOTES + [n(1.5, 62, 1), n(2, 64)])
        self.assertEqual(out["sel"], [4, 5])
        # A span off the grid rounds up: 0–0.3 on a grid of 0.25 goes on at 0.5
        out = run("duplicate(%s, [0], 0.25, 32)" % json.dumps([n(0, 60, 0.3)]))
        self.assertEqual(out["notes"][1]["t"], 0.5)


if __name__ == "__main__":
    unittest.main()
