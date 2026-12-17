#!/usr/bin/env python3
"""The playhead drawn at the screen's rate (#5324, smoothbeat.js): fed the engine's pos ~30 times a second, arriving a
few ms early or late, and asked for a beat each frame of a 120 Hz screen, it stays within a few ms of where the song is,
moves by about the same each frame (where pos alone moves it every fourth frame), never back but for a jump, draws the
loop coming round and a locate at once, follows a new tempo, and shows the marker while stopped. smoothbeat.js is QML's
JavaScript (.pragma library); it runs here in node, its pragma line left out.

    .github/ci/check.py --test plugins/studio/app/smoothbeat_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
HERE = Path(__file__).resolve().parent
JS = HERE / "smoothbeat.js"

# A song at 120 BPM played for `secs`: pos every 1/30 s give or take 6 ms (a seeded wobble), frames at 120 Hz. Each
# frame's drawn beat and the beat the song was truly at. `events` are [time, what] changes: a loop back to beat 0
# ("loop"), a new tempo ({"bps": B}), a stop ("stop").
SIM = r"""
function sim(secs, events) {
    let seed = 7
    const wobble = () => { seed = (seed * 16807) % 2147483647; return (seed / 2147483647 - 0.5) * 0.012 }
    const s = make()
    let bps = 2, origin = 0, base = 0, playing = true
    const truth = t => base + (t - origin) * bps
    const out = []
    let nextPos = 0, ev = 0
    for (let f = 0; f * (1 / 120) < secs; f++) {
        const t = f / 120
        while (ev < events.length && events[ev][0] <= t) {
            const e = events[ev++][1]
            if (e === "loop") { base = 0; origin = events[ev - 1][0] }
            else if (e.back) { base = truth(events[ev - 1][0]) - e.back; origin = events[ev - 1][0] }
            else if (e === "stop") { playing = false; base = truth(events[ev - 1][0]); origin = events[ev - 1][0] }
            else { base = truth(events[ev - 1][0]); origin = events[ev - 1][0]; bps = e.bps }
            heard(s, playing ? truth(events[ev - 1][0]) : 3, playing, events[ev - 1][0])
        }
        while (playing && nextPos <= t) {
            // The engine's beat when it sent the pos; it arrives a little later, by a varying few ms
            const sent = nextPos
            heard(s, truth(sent), true, sent + 0.006 + wobble())
            nextPos += 1 / 30
        }
        out.push([t, frame(s, t), playing ? truth(t) : 3])
    }
    return out
}
"""


def run(expr):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "run.js"
        f.write_text(src + SIM + "\nprocess.stdout.write(JSON.stringify(" + expr + "))\n", encoding="utf-8")
        p = subprocess.run([NODE, str(f)], capture_output=True, text=True)
        if p.returncode:
            raise AssertionError(p.stderr)
        return json.loads(p.stdout)


@unittest.skipUnless(NODE, "needs node")
class SmoothBeat(unittest.TestCase):
    def test_it_glides_close_to_the_song(self):
        frames = run("sim(4, [])")
        settled = [f for f in frames if f[0] > 0.5]
        # Within 15 ms of the song (0.03 beat at 2 beats a second); pos alone lags by up to a pos's 33 ms and more
        worst = max(abs(drawn - truth) for _, drawn, truth in settled)
        self.assertLess(worst, 0.03, worst)
        steps = [b[1] - a[1] for a, b in zip(settled, settled[1:])]
        self.assertTrue(all(st >= 0 for st in steps), "never back")
        # Each frame about a 120th of a second's beats: no frame stands still, none leaps
        mean = sum(steps) / len(steps)
        self.assertAlmostEqual(mean, 2 / 120, delta=0.001)
        self.assertGreater(min(steps), mean * 0.4, min(steps))
        self.assertLess(max(steps), mean * 1.8, max(steps))

    def test_the_loop_coming_round_and_a_new_tempo(self):
        frames = run('sim(6, [[2.0, "loop"], [3.5, {"bps": 3}]])')
        # The loop: drawn back at beat 0 at once, not slid there
        at = next(i for i, f in enumerate(frames) if f[0] >= 2.0)
        self.assertLess(frames[at][1], 0.05, frames[at])
        # A new tempo is followed within two seconds
        late = [f for f in frames if f[0] > 5.6]
        self.assertLess(max(abs(d - t) for _, d, t in late), 0.05)

    def test_a_grid_step_back_while_playing_is_drawn_back(self):
        # ← moves the marker a 16th (#5354) and playback locates there: the playhead steps back with it (review)
        frames = run('sim(3, [[2.0, {"back": 0.25}]])')
        before = next(f for f in reversed(frames) if f[0] < 2.0)
        at = next(f for f in frames if f[0] >= 2.0 + 1 / 30 + 0.02)
        # Drawn back, under where it was a few frames before, and on the song (never back, it would have stood still)
        self.assertLess(at[1], before[1], (before, at))
        self.assertLess(abs(at[1] - at[2]), 0.03, at)

    def test_a_small_step_back_is_drawn_back_at_any_tempo(self):
        # ← goes to the grid step before, which may be near: a stall until the song caught up showed (review)
        for bps, back in ((2, 0.11), (2, 0.07), (0.5, 0.09)):
            frames = run('sim(5, [[0, {"bps": %s}], [3.0, {"back": %s}]])' % (bps, back))
            after = [f for f in frames if f[0] >= 3.0 + 1 / 30 + 0.02]
            # Never more than 40 ms of the song ahead of it
            ahead = max(d - t for _, d, t in after)
            self.assertLess(ahead, bps * 0.04, (bps, back, ahead))

    def test_stopped_it_shows_the_marker(self):
        frames = run('sim(3, [[2.0, "stop"]])')
        self.assertTrue(all(d == 3 for t, d, _ in frames if t >= 2.0))

    def test_a_play_starts_where_it_was_asked(self):
        # The first pos of a play is drawn as it is, before any pace is known
        self.assertEqual(run("(() => { const s = make(); heard(s, 8, true, 1); return frame(s, 1) })()"), 8)


if __name__ == "__main__":
    unittest.main()
