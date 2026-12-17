#!/usr/bin/env python3
"""An audio track's clips (#5318): clips.js's split, move, delete and a take put down over others, as the lane and the
recording use them. clips.js is QML's JavaScript (.pragma library); it runs here in node, its pragma line left out.
The sound is the engine's own Rust tests, run here when cargo is there: a take recorded from the null input lands on
its beats within a few ms and exports there (tests/take.rs), a split clip renders sample for sample as the whole, the
track's effects and mute act on clips (clips_test.rs), and the WAV writer, the ring and the clock.

    .github/ci/check.py --test plugins/studio/app/audio_clips_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
NODE = shutil.which("node")
CARGO = shutil.which("cargo")
TEMPO = 120  # two beats a second


def js(expr):
    """expr evaluated with clips.js loaded"""
    src = (HERE / "clips.js").read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + expr + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True).stdout)


def clip(start, offset, length, file="Audio/a.wav"):
    return {"file": file, "start": start, "offset": offset, "len": length}


@unittest.skipUnless(NODE, "needs node")
class Clips(unittest.TestCase):
    def test_a_split_gives_two_pieces_that_meet(self):
        # A 2 s clip at beat 1, 0.5 s into its file, cut at beat 2 (0.5 s in at 120 bpm)
        out = js("split([%s], 0, 2, %d)" % (json.dumps(clip(1, 0.5, 2)), TEMPO))
        self.assertEqual(out, [clip(1, 0.5, 0.5), clip(2, 1.0, 1.5)])

    def test_a_split_at_or_near_an_edge_is_nothing(self):
        for b in [1, 1.01, 5, 4.99, 0, 7]:
            self.assertIsNone(js("split([%s], 0, %s, %d)" % (json.dumps(clip(1, 0, 2)), b, TEMPO)), b)

    def test_a_clip_moved_over_another_cuts_away_what_it_covers(self):
        # B (1 s, beats 2–4) moved to beat 5 lands in the middle of A (beats 4–8): A's left and right pieces stay
        a, b = clip(4, 0, 2, "Audio/a.wav"), clip(2, 0, 1, "Audio/b.wav")
        out = js("move([%s, %s], 0, 5, %d)" % (json.dumps(b), json.dumps(a), TEMPO))
        self.assertEqual(out, [clip(4, 0, 0.5, "Audio/a.wav"), clip(5, 0, 1, "Audio/b.wav"), clip(7, 1.5, 0.5, "Audio/a.wav")])

    def test_a_clip_moves_not_before_the_start(self):
        self.assertEqual(js("move([%s], 0, -3, %d)" % (json.dumps(clip(2, 0, 1)), TEMPO)), [clip(0, 0, 1)])

    def test_a_take_over_a_whole_clip_replaces_it(self):
        old = clip(2, 0, 0.5, "Audio/old.wav")
        out = js("place([%s], %s, %d)" % (json.dumps(old), json.dumps(clip(1, 0, 2, "Audio/new.wav")), TEMPO))
        self.assertEqual(out, [clip(1, 0, 2, "Audio/new.wav")])

    def test_a_take_ends_at_the_loop_and_is_named_from_the_folder(self):
        m = {"path": "/m/Studio/Audio/Song - Voice.wav", "start": 2.0, "len": 10.0}
        self.assertEqual(js("fromTake(%s, '/m/Studio', 8, %d)" % (json.dumps(m), TEMPO)), clip(2, 0, 3.0, "Audio/Song - Voice.wav"))
        # Nothing recorded (the song never played), or all of it past the loop
        self.assertIsNone(js("fromTake({path: '/x.wav', start: 0, len: 0}, '/m', 8, %d)" % TEMPO))
        self.assertIsNone(js("fromTake({path: '/x.wav', start: 9, len: 1}, '/m', 8, %d)" % TEMPO))

    def test_a_new_tempo_keeps_a_split_take_whole(self):
        # A 4 s take at beat 0, cut at 2 s (beat 4 at 120 bpm), and a clip of its own at beat 12 (review)
        clips = json.dumps([clip(0, 0, 2), clip(4, 2, 2), clip(12, 0, 1, "Audio/b.wav")])
        # At 60 bpm the first piece ends at beat 2: the second follows it there; the other keeps its bar
        self.assertEqual(js("retime(%s, 120, 60)" % clips), [clip(0, 0, 2), clip(2, 2, 2), clip(12, 0, 1, "Audio/b.wav")])
        # At 240 bpm the pieces still meet, rather than overlapping and playing the middle twice
        self.assertEqual(js("retime(%s, 120, 240)" % clips), [clip(0, 0, 2), clip(8, 2, 2), clip(12, 0, 1, "Audio/b.wav")])

    def test_delete_and_find(self):
        clips = json.dumps([clip(0, 0, 1), clip(4, 0, 1)])
        self.assertEqual(js("[at(%s, 1.5, %d), at(%s, 3, %d), at(%s, 4, %d)]" % (clips, TEMPO, clips, TEMPO, clips, TEMPO)), [0, -1, 1])
        self.assertEqual(js("remove(%s, 0)" % clips), [clip(4, 0, 1)])

    def test_a_take_is_named_safely(self):
        self.assertEqual(js("[safe('a/b'), safe('..x'), safe('')]"), ["a-b", "x", "Take"])

    def test_a_clips_gain_is_kept_to_a_tenth_within_its_range_and_0_is_no_key(self):
        out = js("[setGain([%s], 0, 3.14159)[0], setGain([%s], 0, 99)[0].gain, setGain([%s], 0, -200)[0].gain,"
                 " setGain([Object.assign(%s, {gain: 4})], 0, 0)[0]]" % ((json.dumps(clip(0, 0, 1)),) * 4))
        self.assertEqual(out[0]["gain"], 3.1)
        self.assertEqual(out[1:3], [24, -60])
        self.assertNotIn("gain", out[3])

    def test_a_split_and_a_move_keep_the_gain(self):
        c = dict(clip(0, 0, 2), gain=-4.5)
        out = js("[split([%s], 0, 2, %d), move([%s], 0, 3, %d)]" % (json.dumps(c), TEMPO, json.dumps(c), TEMPO))
        self.assertEqual([x["gain"] for x in out[0] + out[1]], [-4.5, -4.5, -4.5])

    def test_normalize_brings_the_clips_own_peak_to_minus_1(self):
        # 10 ms a peak: the clip is 1.0–1.5 s into the file, its loudest there 0.25; a louder one outside it doesn't count
        wave = {"every": 0.01, "peaks": [0.9] * 100 + [0.1] * 20 + [0.25] + [0.1] * 29 + [0.9] * 50}
        out = js("[peakOf(%s, %s), normalizeGain(peakOf(%s, %s)), normalizeGain(0), peakOf(%s, null)]"
                 % ((json.dumps(clip(0, 1.0, 0.5)), json.dumps(wave)) * 2 + (json.dumps(clip(0, 0, 1)),)))
        self.assertEqual(out[0], 0.25)
        self.assertEqual(out[1], 11.0)         # −1 − 20·log10(0.25) = 11.04
        self.assertIsNone(out[2])
        self.assertEqual(out[3], -1)
        # 5.95 dB to go is 5.9, not 6.0, which would put the peak at −0.95 dBFS
        self.assertEqual(js("normalizeGain(0.449107)"), 5.9)

    def test_gain_text(self):
        self.assertEqual(js("[gainText(0), gainText(3), gainText(-6.54), gainText(0.04)]"),
                         ["0 dB", "+3.0 dB", "−6.5 dB", "0 dB"])


@unittest.skipUnless(CARGO, "needs cargo")
class Engine(unittest.TestCase):
    def test_takes_land_on_time_and_clips_play_as_recorded(self):
        p = subprocess.run([CARGO, "test", "--release", "--quiet", "--", "clips", "gain", "wav::", "ring::", "clock::", "take::",
                            "capture::"], cwd=HERE.parent / "engine", capture_output=True, text=True, timeout=900)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        p = subprocess.run([CARGO, "test", "--release", "--quiet", "--test", "take", "--", "--nocapture"],
                           cwd=HERE.parent / "engine", capture_output=True, text=True, timeout=900)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        # The numbers, for the log: how far each note landed from its beat
        print("\n".join(line for line in p.stderr.splitlines() if line.startswith(("take:", "export:"))))


if __name__ == "__main__":
    unittest.main()
