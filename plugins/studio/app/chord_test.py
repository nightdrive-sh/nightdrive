#!/usr/bin/env python3
"""The triad an Alt click draws in the roll (#5325, music.js chord): the clicked key, its third and its fifth from the
song's scale. music.js is QML's JavaScript (.pragma library); it runs here in node, its pragma line left out.

    .github/ci/check.py --test plugins/studio/app/chord_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "music.js"
HIGHEST = 96


def chords(root, scale, keys, hi=HIGHEST):
    """Each key's chord, in the scale named scale (music.js SCALES) on root"""
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    call = "%s.map(k => chord(k, %d, scaleOf(%s).steps, %d))" % (json.dumps(keys), root, json.dumps(scale), hi)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True).stdout)


@unittest.skipUnless(NODE, "needs node")
class Chord(unittest.TestCase):
    def test_c_major_each_degree(self):
        # C Dm Em F G Am B°, from C4
        self.assertEqual(chords(0, "major", [60, 62, 64, 65, 67, 69, 71]), [
            [60, 64, 67], [62, 65, 69], [64, 67, 71], [65, 69, 72], [67, 71, 74], [69, 72, 76], [71, 74, 77]])

    def test_a_minor_each_degree(self):
        # Am B° C Dm Em F G, from A3
        self.assertEqual(chords(9, "minor", [57, 59, 60, 62, 64, 65, 67]), [
            [57, 60, 64], [59, 62, 65], [60, 64, 67], [62, 65, 69], [64, 67, 71], [65, 69, 72], [67, 71, 74]])

    def test_dorian(self):
        # D dorian: Dm, and its major IV (G)
        self.assertEqual(chords(2, "dorian", [62, 67]), [[62, 65, 69], [67, 71, 74]])

    def test_chromatic_is_major(self):
        self.assertEqual(chords(9, "chromatic", [61, 62, 63]), [[61, 65, 68], [62, 66, 69], [63, 67, 70]])

    def test_pentatonic_degree_without_a_third_is_suspended(self):
        # C pentatonic (C D E G A): C major, and D with no F or F♯ takes G, a Dsus4
        self.assertEqual(chords(0, "pentatonic", [60, 62]), [[60, 64, 67], [62, 67, 69]])

    def test_out_of_scale_key_gets_the_major_triad(self):
        # C♯ in C major, a row kept for an older note: its own major triad, not C♯ F G
        self.assertEqual(chords(0, "major", [61]), [[61, 65, 68]])

    def test_notes_above_the_top_are_left_out(self):
        self.assertEqual(chords(0, "major", [93, 96]), [[93, 96], [96]])


if __name__ == "__main__":
    unittest.main()
