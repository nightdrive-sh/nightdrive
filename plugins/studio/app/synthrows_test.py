#!/usr/bin/env python3
"""The synth's rows in the window (#5364, synthrows.js): each knob a song hasn't set stands where the engine says the
macros put it, for every preset and for a song's synth from before the rows (engine/src/synth_rows_fixture.json, which
the engine's own test holds to its synth_rows.rs), and the fixture's presets are presets.js's as they are now. A knob
set wins over the macros; a preset picked takes every knob back; Vary nudges the knobs and leaves them in 0–1; every
row has at most the eight knobs a keyboard has, in the order its lane shows them. synthrows.js runs here in node, its
pragma line left out.

    .github/ci/check.py --test plugins/studio/app/synthrows_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
JS = HERE / "synthrows.js"
PRESETS = HERE / "presets.js"
FIXTURE = HERE.parent / "engine" / "src" / "synth_rows_fixture.json"
NODE = shutil.which("node")


def run(expr):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    presets = PRESETS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "run.js"
        f.write_text(src + "\nconst P = new Function(" + json.dumps(presets) + " + '; return { LIST: LIST }')()\n"
                     + "process.stdout.write(JSON.stringify(" + expr + "))\n", encoding="utf-8")
        p = subprocess.run([NODE, str(f)], capture_output=True, text=True)
        if p.returncode:
            raise AssertionError(p.stderr)
        return json.loads(p.stdout)


@unittest.skipUnless(NODE, "needs node")
class SynthRows(unittest.TestCase):
    maxDiff = None

    def test_the_knobs_stand_where_the_engine_says(self):
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        got = run("%s.map(e => knobsOf(mapped(e.synth)))" % json.dumps([{"synth": e["synth"]} for e in fixture]))
        for e, knobs in zip(fixture, got):
            self.assertEqual(sorted(knobs), sorted(e["knobs"]), e["name"])
            for k, v in e["knobs"].items():
                self.assertAlmostEqual(knobs[k], v, delta=1e-3, msg=f"{e['name']} {k}")

    def test_the_fixture_has_the_presets_as_they_are(self):
        fixture = [e for e in json.loads(FIXTURE.read_text(encoding="utf-8")) if not e["name"].startswith("(")]
        presets = run("P.LIST.map(p => ({ name: p.name, synth: p.synth }))")
        self.assertEqual([{"name": e["name"], "synth": e["synth"]} for e in fixture], presets,
                         "a preset changed: run the engine's test with STUDIO_UPDATE_FIXTURE=1 after making the fixture anew")

    def test_a_knob_set_wins_and_a_preset_takes_them_back(self):
        out = run("""(() => {
            const s = Object.assign({}, P.LIST[0].synth)
            const before = value(s, "cutRest")
            s.cutRest = 0.9
            const set = [value(s, "cutRest"), mapped(s).cutoff, turned(s)]
            const back = Object.assign({}, s); for (const k of ROW_KEYS) delete back[k]
            return { before: before, set: set, back: [value(back, "cutRest"), turned(back)] }
        })()""")
        self.assertNotAlmostEqual(out["before"], 0.9, places=2)
        self.assertAlmostEqual(out["set"][0], 0.9)
        self.assertAlmostEqual(out["set"][1], 60 * 2 ** (0.9 * 8.3), delta=1)
        self.assertTrue(out["set"][2])
        self.assertAlmostEqual(out["back"][0], out["before"])
        self.assertFalse(out["back"][1])

    def test_a_double_click_puts_a_knob_back_to_its_preset(self):
        # The reset is the preset's place, not where the knob stands now, and a knob turned back there is let go (null),
        # so the preset list marks its preset again (#5364 review)
        out = run("""(() => {
            const s = Object.assign({}, P.LIST[0].synth)
            const was = value(s, "cutRest")
            s.cutRest = 0.9
            const reset = presetKnobs(s).cutRest
            return { was: was, reset: reset, back: keep(s, "cutRest", reset), other: keep(s, "cutRest", 0.2),
                     wave: keep(s, "wave", DEFAULTS.wave) }
        })()""")
        self.assertAlmostEqual(out["reset"], out["was"])
        self.assertIsNone(out["back"])
        self.assertAlmostEqual(out["other"], 0.2)
        self.assertAlmostEqual(out["wave"], 0.67)

    def test_vary_nudges_the_knobs_within_range(self):
        out = run("""(() => {
            const s = P.LIST[2].synth, v = vary(s, 0.1), k = knobsOf(mapped(s))
            return Object.keys(v).map(key => [key, v[key], value(s, key, k)])
        })()""")
        self.assertGreater(len(out), 20)
        for key, v, was in out:
            self.assertTrue(0 <= v <= 1, key)
            self.assertLessEqual(abs(v - was), 0.1 + 1e-9, key)
        self.assertNotIn("widthVoices", [k for k, _, _ in out])

    def test_rows_fit_the_keyboard(self):
        rows = run("ROWS.map(r => [r.name, r.knobs.map(k => k.k), rowKeys(ROWS.indexOf(r))])")
        self.assertEqual([r[0] for r in rows], ["Loudness", "Brightness", "Pitch", "Tone", "Width"])
        known = set(run("ROW_KEYS")) | {"wave", "sub", "glide"}
        for name, keys, by in rows:
            self.assertLessEqual(len(keys), 8, name)
            self.assertEqual(keys, by, name)
            self.assertLessEqual(set(keys), known, name)
        # Every row key is on some row
        self.assertEqual(set(run("ROW_KEYS")), {k for _, keys, _ in rows for k in keys} - {"wave", "sub", "glide"})

    def test_every_knob_says_its_value(self):
        texts = run("(() => { const m = mapped(P.LIST[4].synth); return ROWS.map(r => r.knobs.map(k => k.text(m)).concat([r.summary(m)])) })()")
        for row in texts:
            for t in row:
                self.assertTrue(t and "NaN" not in t and "undefined" not in t, row)


if __name__ == "__main__":
    unittest.main()
