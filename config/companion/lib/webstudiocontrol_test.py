"""Studio's control surface on the page (#5727, web/studiocontrol.js): Control in the Studio view's sidebar opens the song
open in Studio. A finger on a slider turns the synth's knob there and back, two fingers turn two at once, and all of it
is one step of Undo; a touch alone changes nothing and a double tap puts a value back; a preset, another track, Play and
Vary are tapped with a finger on a slider; an FM synth's, an instrument's and a kit's own pages; the song replaced in the
middle of a drag lets go of it; Record counts in and takes, in and out as the
song plays, beside the metronome; Studio closed offers Open Studio; ← goes back to the songs. All of it fits an iPad either
way up without a scroll. The page and its fingers: studiopage.py.

    .github/ci/check.py --test config/companion/lib/webstudiocontrol_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studiopage  # noqa: E402

SCRIPT = r"""
if (WHAT === "closed") {
  await until(`!!document.querySelector('.sc.bare .sc-note button')`);
  out.note = await ev(`document.querySelector('.sc-note').textContent`);
  await sleep(400);
  await shot("closed");
  await ev(`document.querySelector('.sc-note button').click()`);
  out.opened = await until(`document.querySelectorAll('.sc-track').length === 4`);
  // (No Play here: the demo's beats would tell the page that Studio is open)
  // Studio closed with a value waiting behind a slow POST, then opened with another song of the same era
  await ev(`fetch("/test/slow").then(r => r.text())`);
  await ev(`import("/studiolive.js").then(m => { m.hold(); m.set("synth", 2, { cutRest: 0.8 }); m.set("synth", 2, { cutRest: 0.9 }); m.button("click");
    setTimeout(() => { m.set("synth", 2, { cutRest: 0.95 }); m.button("click"); }, 50); })`);
  await sleep(150);
  await ev(`fetch("/test/shut").then(r => r.text())`);
  await until(`!!document.querySelector('.sc.bare')`);
  await sleep(600);
  out.before = await song();
  await ev(`fetch("/test/reopen").then(r => r.text())`);
  await until(`document.querySelectorAll('.sc-track').length === 4`);
  await tap(0, await name(".sc-track", "Keys"));
  await sleep(900);
  out.reopened = await song();
  // Nothing comes of Open Studio: it can be pressed again, and says so
  await ev(`fetch("/test/shut").then(r => r.text())`);
  await until(`!!document.querySelector('.sc-note button')`);
  await ev(`(() => { const now = Date.now; document.querySelector('.sc-note button').click(); Date.now = () => now() + 21000; })()`);
  out.gaveUp = await until(`!document.querySelector('.sc-note button').disabled && /didn't open/.test(document.querySelector('.toast')?.textContent)`);
} else {
  await until(`document.querySelectorAll('.sc-ctl').length === 6`);
  await sleep(400);
  out.fits = { synth: await fits() };
  await shot("loudness");
  await tap(0, await name(".sc-row", "Brightness"));
  await until(`document.querySelectorAll('.sc-ctl').length === 8`);
  await sleep(100);
  out.fits.bright = await fits();
  out.lines = await ev(`new Set([...document.querySelectorAll('.sc-ctl')].map(c => c.offsetTop)).size`);
  out.groove = await ev(`document.querySelector('.sc-groove').clientHeight`);
  await shot("brightness");
}
out.head = await ev(`(() => { const h = document.querySelector('.sc-head').getBoundingClientRect(), u = document.querySelector('[data-b="undo"]').getBoundingClientRect();
  return u.right <= h.right + 1 && [...document.querySelectorAll('.sc-hb')].every(b => b.offsetWidth >= 44); })()`);
if (WHAT === "take") {
  // A take with nothing else touched: Rec from a stop counts in 4 3 2 1 and records, a finger resting on a slider
  const has = (sel, c) => `document.querySelector('${sel}').classList.contains('${c}')`, where = `document.querySelector('.sc-where').textContent`;
  await tap(0, '[data-b="click"]');
  await until(has(".sc-click", "on"));
  await ev(`(() => { const w = document.querySelector('.sc-where'), c = document.querySelector('.sc-click'); window.saw = []; window.lit = 0;
    new MutationObserver(() => { if (w.classList.contains('count')) saw.push(w.textContent); }).observe(w, { childList: true, attributes: true, attributeFilter: ["class"] });
    new MutationObserver(l => { if (c.classList.contains('beat') && !/beat/.test(l[0].oldValue)) lit++; }).observe(c, { attributes: true, attributeOldValue: true, attributeFilter: ["class"] }); })()`);
  await press(1, knob("Edge"));
  await beside(".sc-rec");
  await until(has(".sc-rec", "wait"));
  await lift(1);
  await shot("counting");
  await until(has(".sc-rec", "on"));
  out.count = await ev(`[...new Set(saw)].join("")`);
  out.flashes = await ev("lit");
  await until(`${where} === "1.2"`);
  await shot("recording");
  // Out as it plays, and in again at once; Stop ends both
  await tap(0, ".sc-rec");
  await until("!" + has(".sc-rec", "on"));
  out.goesOn = await ev(has(".sc-play", "on"));
  await tap(0, ".sc-rec");
  await until(has(".sc-rec", "on"));
  out.atOnce = await ev(`!document.querySelector('.sc-where').classList.contains('count')`);
  await tap(0, ".sc-play");
  await until(`!${has(".sc-play", "on")} && !${has(".sc-rec", "on")}`);
  // A second press ends the count, recording nothing
  await tap(0, ".sc-rec");
  await until(has(".sc-rec", "wait"));
  await tap(0, ".sc-rec");
  await until(`!${has(".sc-rec", "wait")} && !${has(".sc-play", "on")}`);
  await tap(0, '[data-b="click"]');
  await until("!" + has(".sc-click", "on"));
  // No keyboard: said, and nothing starts
  await ev(`fetch("/test/nokeys").then(r => r.text())`);
  await until(has(".sc-rec", "off"));
  await tap(0, ".sc-rec");
  out.noKeys = await until(`/no MIDI keyboard/.test(document.querySelector('.toast')?.textContent)`);
  await sleep(300);
  out.still = await ev(`!${has(".sc-play", "on")} && !${has(".sc-rec", "wait")}`);
}
if (WHAT === "play") {
  // A touch alone
  await tap(0, knob("Rest"));
  await sleep(500);
  out.touched = await song();
  // Two fingers at once, the first lifted first: one step
  out.was = await words("Rest");
  await press(0, knob("Rest"));
  await press(1, knob("Edge"));
  await move(0, 0, -60);
  await move(1, 0, 50);
  await sleep(120);
  out.dragWords = await words("Rest");
  await shot("drag");
  await lift(0);
  await move(1, 0, 10);
  await lift(1);
  await sleep(300);
  out.dragged = await song();
  // The next drag right after is a step of its own
  await press(0, knob("Peak")); await move(0, 0, -30, 4); await lift(0);
  await press(0, knob("Follow")); await move(0, 0, -30, 4); await lift(0);
  await sleep(300);
  out.again = await song();
  await tap(0, '[data-b="undo"]'); await tap(0, '[data-b="undo"]');
  await sleep(500);
  out.undone2 = await song();
  // A double tap: at the preset's place again, which the song doesn't keep
  await tap(0, knob("Rest")); await tap(0, knob("Rest"));
  await sleep(300);
  out.reset = await song();
  out.resetWords = await words("Rest");
  // A finger resting longer than Studio trusts silence: still one step
  const before = (await song()).undo;
  await press(0, knob("Fall")); await move(0, 0, -20, 4);
  await sleep(1300);
  out.heldAgain = (await song()).heard;
  await move(0, 0, -20, 4); await lift(0);
  await sleep(200);
  out.rested = (await song()).undo - before;
  // The curve's point
  const p = await ev(`(async () => { const { libs: l } = await import("/studiolibs.js"), live = (await import("/studiolive.js")).live;
    const r = document.querySelector('.sc-scope').getBoundingClientRect(), a = l.Handles.at("bright", "rest", l.Rows.mapped(live.parts.sound.synth), 4, 2);
    return { x: r.x + 14 + a.t / 4 * (r.width - 28), y: r.y + 14 + (r.height - 28) - l.Scope.TOP - a.v * (r.height - 28 - l.Scope.TOP * 2) }; })()`);
  await press(0, p); await move(0, 0, -20); await lift(0);
  await sleep(200);
  out.curve = await song();
  // A preset and Play with a finger on a slider: no click comes then, only pointers
  await tap(0, ".sc-preset");
  await until(`!!document.querySelector('.sc-over')`);
  await sleep(100);
  await shot("presets");
  await press(1, knob("Edge"));
  await beside(await name(".sc-over .sc-btn", "Acid"));
  await beside(".sc-play");
  await until(`document.querySelector('.sc-play').classList.contains('on')`);
  await lift(1);
  await sleep(200);
  out.preset = await song();
  out.presetName = await ev(`document.querySelector('.sc-preset').textContent.trim().slice(0, 4)`);
  await until(`document.querySelector('.sc-where').textContent === "1.3"`);
  await tap(0, ".sc-play");
  await until(`!document.querySelector('.sc-play').classList.contains('on')`);
  await tap(0, ".sc-preset");
  // Another track, another kind of sound
  await track("Bells");
  out.fits.fm = await fits();
  out.fm = await ev(`[...document.querySelectorAll('.sc-ctl')].map(c => c.dataset.name).join()`);
  await shot("fm");
  await press(0, knob("Tone")); await move(0, 0, -40); await lift(0);
  await tap(0, await name(".sc-names .sc-btn", "Brass"));
  await sleep(200);
  out.fmPreset = await ev(`document.querySelector('.sc-names .on')?.textContent`);
  await track("Keys");
  out.fits.keys = await fits();
  await shot("instrument");
  await tap(0, await name(".sc-tabs .sc-btn", "Organ"));
  await until(`document.querySelector('.sc-names').textContent.includes("Church Organ")`);
  await tap(0, await name(".sc-names .sc-btn", "Church Organ"));
  await press(0, knob("Attack")); await move(0, 0, -60); await lift(0);
  await sleep(200);
  out.keys = (await song()).tracks[2];
  await track("Drums");
  await shot("kit");
  await tap(0, await name(".sc-names .sc-btn", "Lo-fi"));
  await sleep(200);
  out.kit = (await song()).tracks[0].kit;
  // Another song in the middle of a drag: the finger turns nothing in it
  await track("Bass");
  await press(0, knob("Edge")); await move(0, 0, 30, 4); await sleep(150);
  await ev(`fetch("/test/replace").then(r => r.text())`);
  await until(`!document.querySelector('.sc-ctl.held')`);
  out.atReplace = await song();
  await move(0, 0, 60); await lift(0);
  await sleep(300);
  out.replaced = await song();
  await ev(`document.querySelector('.sc [data-back]').click()`);
  await until(`!document.querySelector('.sc')`);
  // Forward opens it again, and ← is one step back from there too
  await ev(`history.forward()`);
  await until(`!!document.querySelector('.sc')`);
  await ev(`document.querySelector('.sc [data-back]').click()`);
  out.back = await until(`!document.querySelector('.sc') && document.querySelector('.studio .af-app').offsetHeight > 0`);
  await ev(`document.querySelector('.studio [data-control]').click()`);
  await until(`document.querySelectorAll('.sc-ctl').length > 0`);
  await ev(`document.querySelector('.studio').dispatchEvent(new CustomEvent("leave"))`);
  out.left = await until(`!document.querySelector('.studio')`);
}
"""


@unittest.skipUnless(studiopage.CHROMIUM and studiopage.NODE, "needs Chromium and Node for a headless page")
class Control(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        runs = {"play": (1180, 820, "play"), "upright": (820, 1180, "look"), "phone": (390, 844, "look"),
                "take": (1180, 820, "take"),
                "closed": (1180, 820, "closed", True)}
        cls.saw = studiopage.drive_all(SCRIPT, runs)

    def test_no_errors(self):
        for name, saw in self.saw.items():
            self.assertEqual(saw["errors"], [], name)

    def test_it_fits(self):
        self.assertEqual(self.saw["play"]["fits"], {"synth": True, "bright": True, "fm": True, "keys": True})
        self.assertEqual(self.saw["upright"]["fits"], {"synth": True, "bright": True})
        self.assertEqual((self.saw["play"]["lines"], self.saw["play"]["groove"]), (1, 210))
        self.assertEqual((self.saw["upright"]["lines"], self.saw["upright"]["groove"]), (1, 210))
        self.assertEqual(self.saw["phone"]["lines"], 2)

    def test_the_head_fits(self):
        for name in ("play", "upright", "phone"):
            self.assertTrue(self.saw[name]["head"], name)

    def test_a_take(self):
        s = self.saw["take"]
        self.assertEqual(s["count"], "4321")
        self.assertIn(s["flashes"], (4, 5))         # one a beat; the take's first may be in already
        self.assertTrue(s["goesOn"] and s["atOnce"] and s["noKeys"] and s["still"], s)

    def test_fingers(self):
        s = self.saw["play"]
        bass = lambda k: s[k]["tracks"][1]["synth"]  # noqa: E731
        self.assertEqual(s["touched"]["undo"], 0)
        self.assertNotIn("cutRest", bass("touched"))
        self.assertGreater(bass("dragged")["cutRest"], 0.5)
        self.assertLess(bass("dragged")["cutEdge"], 0.2)
        self.assertEqual(s["dragged"]["undo"], 1)
        self.assertNotEqual(s["was"], s["dragWords"])
        self.assertEqual(s["again"]["undo"], 3)
        self.assertEqual((s["undone2"]["undo"], bass("undone2")), (1, bass("dragged")))
        self.assertNotIn("cutRest", bass("reset"))
        self.assertEqual(s["resetWords"], s["was"])
        self.assertEqual(s["rested"], 1)
        self.assertGreater(bass("curve")["cutRest"], 0.3)

    def test_taps_beside_a_finger(self):
        s = self.saw["play"]
        self.assertEqual((s["preset"]["tracks"][1]["synth"]["resonance"], s["presetName"]), (0.85, "Acid"))
        self.assertNotIn("cutRest", s["preset"]["tracks"][1]["synth"])

    def test_the_other_sounds(self):
        s = self.saw["play"]
        self.assertEqual(s["fm"], "Tone,Shape,Bell,Length,Bite,Width,Motion,Glide")
        self.assertEqual(s["fmPreset"], "Brass")
        self.assertEqual(s["keys"]["program"], 19)
        self.assertGreater(s["keys"]["sound"]["attack"], 0.2)
        self.assertEqual(s["kit"], "lofi")

    def test_another_song_under_a_finger(self):
        s = self.saw["play"]
        self.assertIn("cutEdge", s["atReplace"]["tracks"][1]["synth"])
        self.assertEqual(s["atReplace"]["tracks"], s["replaced"]["tracks"])
        self.assertTrue(s["back"] and s["left"])

    def test_studio_closed(self):
        s = self.saw["closed"]
        self.assertIn("Studio isn't open", s["note"])
        self.assertTrue(s["opened"] and s["gaveUp"])
        # What waited when Studio closed never reaches the song it opens next
        cut = [s[k]["tracks"][1]["synth"]["cutRest"] for k in ("before", "reopened")]
        self.assertEqual((cut[0], s["reopened"]["heard"] - s["before"]["heard"]), (cut[1], 1))
        self.assertLess(cut[0], 0.95)


if __name__ == "__main__":
    unittest.main()
