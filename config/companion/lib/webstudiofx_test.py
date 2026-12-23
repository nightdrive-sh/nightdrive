"""Control's Effects page (#5729, web/studiofx.js): the track's chain, one picked, switched and set by a preset, two knobs
turned at once; every knob of every effect turned to what Studio's words say of the song's own value; an effect this
Studio doesn't know, and one taken away under a finger. The page and its fingers: studiopage.py.

    .github/ci/check.py --test config/companion/lib/webstudiofx_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studiopage  # noqa: E402

SCRIPT = r"""
await until(`document.querySelectorAll('.sc-ctl').length === 6`);
await sleep(400);
const fx = n => `.sc-fx:nth-of-type(${2 * n - 1})`, chain = async t => (await song()).tracks[t].effects;
// Into sight first: on a phone the chain scrolls
const tapFx = async (n, part) => { await ev(`document.querySelector('${fx(n)}').scrollIntoView({ inline: "center" })`); await sleep(60); await tap(0, fx(n) + part); };
const says = () => ev(`[...document.querySelectorAll('.sc-fx')].map(e => e.innerText.trim().replace(/\\s*\\n\\s*/g, ": ") + (e.classList.contains('on') ? " <" : "")).join(" | ")`);
// Tapped with a finger resting on a slider: no click then
await press(1, ".sc-ctl");
await beside('[data-page="effects"]');
await until(`document.querySelectorAll('.sc-fx').length === 2`);
await lift(1);
out.bass = await says();
out.fits = await fits();
await shot("effects");
// The switch turns it on without picking it; undone in one
await tapFx(2, " .sc-switch");
await sleep(200);
out.switched = await song();
out.switchedSays = await says();
await tapFx(2, " .sc-switch"); await tapFx(2, " .sc-switch");
await sleep(200);
out.twice = await song();
// Another picked, a preset of its, two of its knobs at once and one put back by a double tap
await tapFx(2, " .sc-fn");
await until(`document.querySelectorAll('.sc-ctl').length === 5`);
await tap(0, await name(".sc-presets .sc-btn", "Dub"));
await sleep(200);
out.dub = await chain(1);
out.dubSays = await says();
const steps = (await song()).undo;
await press(0, knob("Time")); await press(1, knob("Mix"));
await move(0, 0, 40); await move(1, 0, -50);
await shot("effects-drag");
await lift(0); await lift(1);
await sleep(200);
out.turned = await chain(1);
out.steps = (await song()).undo - steps;
out.near = await ev(`document.querySelector('.sc-presets .near')?.textContent`);
await tap(0, knob("Mix")); await tap(0, knob("Mix"));
await sleep(200);
out.putBack = (await chain(1))[1].params.mix;
// Another track picked in Studio while a finger moves, its next step before the page is drawn anew: nothing is turned
await ev(`fetch("/test/both").then(r => r.text())`);
await sleep(200);
await press(0, knob("Mix")); await move(0, 0, 30, 4); await sleep(150);
out.late = await ev(`(async () => {
  const { live, setEffect } = await import("/studiolive.js"), slide = document.querySelector('${knob("Mix")}');
  const y = slide.getBoundingClientRect().y, drawn = window.requestAnimationFrame, waits = [];
  window.requestAnimationFrame = f => { waits.push(f); return 0; };     // the drawing doesn't come first
  await fetch("/test/bells").then(r => r.text());
  for (let i = 0; i < 100 && live.parts.picked !== 4; i++) await new Promise(r => setTimeout(r, 10));
  for (let id = 0; id < 20; id++) slide.dispatchEvent(new PointerEvent("pointermove", { pointerId: id, clientY: y - 300, bubbles: true }));
  setEffect({ op: "effect", track: 2, index: 1, type: "delay" }, { mix: 1 });
  await new Promise(r => setTimeout(r, 200));
  window.requestAnimationFrame = drawn;
  waits.forEach(f => drawn(f));
  return live.parts.picked; })()`);
await lift(0);
out.lateSong = await song();
out.lateToast = await ev(`document.querySelector('.toast')?.textContent || ""`);
await track("Drums"); await track("Bass");
// The pick stays while another track is looked at
await track("Keys");
out.empty = await ev(`document.querySelector('.sc-none').textContent`);
await track("Bass");
out.kept = await says();
// Every effect there is, and one this Studio doesn't know: each knob turned says what Studio says of the song's value
await track("Drums");
await ev(`fetch("/test/every").then(r => r.text())`);
await until(`document.querySelectorAll('.sc-fx').length === 11`);
await shot("effects-every");
out.wrong = []; out.turns = 0;
for (let n = 1; n <= 10; n++) {
  await tapFx(n, " .sc-fn");
  await until(`document.querySelector('${fx(n)}').classList.contains('on')`);
  await sleep(60);
  const names = await ev(`[...document.querySelectorAll('.sc-ctl')].map(c => c.dataset.name)`);
  const was = (await chain(0))[n - 1];
  for (const k of names) { await press(0, knob(k)); await move(0, 0, was.params[Object.keys(was.params)[names.indexOf(k)]] > 0.5 ? 45 : -45, 4); await lift(0); }
  await sleep(150);
  const f = (await chain(0))[n - 1];
  const seen = await ev(`import("/studiolibs.js").then(({ libs: { Effects: E } }) => { const f = ${JSON.stringify(f)};
    return E.byType(f.type).knobs.map((k, i) => [k.label, k.k, E.show(f.type, k.k, f.params[k.k]), document.querySelectorAll('.sc-cv')[i].textContent]); })`);
  for (const [label, k, want, got] of seen) {
    out.turns++;
    if (want !== got || f.params[k] === was.params[k]) out.wrong.push([f.type, label, want, got]);
  }
  // Its words in their own cell, not over the next one's (measured, as they don't wrap)
  const wide = await ev(`[...document.querySelectorAll('.sc-cv')].filter(c => { const r = document.createRange(); r.selectNodeContents(c); return r.getBoundingClientRect().width > c.parentNode.clientWidth; }).map(c => c.textContent)`);
  if (wide.length) out.wrong.push([f.type, "too wide", ...wide]);
  if (!await fits()) out.wrong.push([f.type, "doesn't fit"]);
}
await tapFx(11, " .sc-fn");
out.unknown = await until(`/newer Studio/.test(document.querySelector('.sc-page > .sc-none')?.textContent)`);
out.unknownSwitch = await ev(`!!document.querySelector('${fx(11)} .sc-switch')`);
// Taken out of the chain in Studio under a finger: it is let go, and the pick is the last there is
await tapFx(10, " .sc-fn");
await until(`!!document.querySelector('${knob("Decay")}')`);
await press(0, knob("Decay"));
await ev(`fetch("/test/fewer").then(r => r.text())`);
await until(`document.querySelectorAll('.sc-fx').length === 1`);
await move(0, 0, -60); await lift(0);
await sleep(200);
out.fewer = await says();
out.fewerSong = await chain(0);
"""


@unittest.skipUnless(studiopage.CHROMIUM and studiopage.NODE, "needs Chromium and Node for a headless page")
class Effects(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saw = studiopage.drive_all(SCRIPT, {"effects": (1180, 820, "effects"), "upright": (820, 1180, "effects"),
                                                "phone": (390, 844, "effects")})

    def test_no_errors(self):
        for name, saw in self.saw.items():
            self.assertEqual(saw["errors"], [], name)

    def test_effects(self):
        s = self.saw["effects"]
        self.assertTrue(s["fits"])
        self.assertEqual(s["bass"], "Drive: Warm < | Delay: Off")
        bass = s["switched"]["tracks"][1]["effects"]
        self.assertEqual(([f["on"] for f in bass], s["switched"]["undo"]), ([True, True], 1))
        self.assertEqual(s["switchedSays"], "Drive: Warm < | Delay: Eighths")
        self.assertTrue(s["twice"]["tracks"][1]["effects"][1]["on"])       # off and on again, not off twice
        self.assertEqual(s["dub"][1]["params"], {"time": 0.6, "feedback": 0.75, "tone": 0.25, "spread": 0.6, "mix": 0.4})
        self.assertEqual((s["dub"][0], s["dubSays"]), (bass[0], "Drive: Warm | Delay: Dub <"))
        self.assertLess(s["turned"][1]["params"]["time"], 0.5)
        self.assertGreater(s["turned"][1]["params"]["mix"], 0.5)
        self.assertEqual((s["steps"], s["putBack"]), (1, 0.3))
        self.assertTrue(s["near"])
        self.assertIn("No effects on this track", s["empty"])
        self.assertEqual(s["kept"], "Drive: Warm | Delay: Your own <")

    def test_every_effect_says_what_studio_says(self):
        for name in ("effects", "upright"):
            s = self.saw[name]
            self.assertEqual((s["wrong"], s["turns"]), ([], 41), name)
        self.assertEqual([w for w in self.saw["phone"]["wrong"] if len(w) > 2], [])
        self.assertTrue(s["unknown"] and not s["unknownSwitch"])

    def test_another_track_picked_under_a_moving_finger(self):
        s = self.saw["effects"]
        bells = s["lateSong"]["tracks"][3]["effects"]
        self.assertEqual((s["late"], [f["params"]["mix"] for f in bells]), (4, [0.3, 0.3]))
        self.assertLess(s["lateSong"]["tracks"][1]["effects"][1]["params"]["mix"], 1)
        self.assertEqual(s["lateToast"], "")

    def test_an_effect_taken_away_under_a_finger(self):
        s = self.saw["effects"]
        self.assertTrue(s["fewer"].endswith("<"), s["fewer"])
        self.assertEqual([f["type"] for f in s["fewerSong"]], ["eq"])


if __name__ == "__main__":
    unittest.main()
