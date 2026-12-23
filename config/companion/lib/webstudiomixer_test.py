"""Control's Mixer page (#5730, web/studiomixer.js): two tracks' volumes dragged at once in one step of Undo, also with
another track picked meanwhile; Pan by its knob and back by a double tap; Mute and Solo beside a held slider; meters that
move with the song and stop with it, their levels asked for only while the page shows, and again once Studio is back; a
track removed under a finger. The page and its fingers: studiopage.py.

    .github/ci/check.py --test config/companion/lib/webstudiomixer_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studiopage  # noqa: E402

SCRIPT = r"""
const col = n => `.sc-col:nth-child(${n})`, ctl = (n, k) => `${col(n)} .sc-ctl[data-name="${k}"]`;
const has = (sel, c) => `document.querySelector('${sel}').classList.contains('${c}')`;
const mix = async () => (await song()).tracks.map(t => [t.volume, t.pan, t.mute, t.solo]);
const metered = () => ev(`fetch("/test/metered").then(r => r.json())`);
// How high each column's meter is, 0–100
const bars = () => ev(`[...document.querySelectorAll('.sc-meter i')].map(i => 100 - parseFloat(i.style.clipPath.slice(6)))`);
if (WHAT === "closed") {
  await until(`!!document.querySelector('.sc.bare .sc-note button')`);
  await sleep(400);
  await ev(`document.querySelector('.sc-note button').click()`);
}
await until(`document.querySelectorAll('.sc-track').length === 4`);
await sleep(400);
if (WHAT === "closed") {
  await tap(0, '[data-page="mixer"]');
  await until(`document.querySelectorAll('.sc-col').length === 5`);
  await sleep(300);
  out.first = await metered();
  await ev(`fetch("/test/shut").then(r => r.text())`);
  await until(`!!document.querySelector('.sc.bare')`);
  await ev(`fetch("/test/reopen").then(r => r.text())`);
  await until(`document.querySelectorAll('.sc-col').length === 5`);
  await sleep(300);
  out.again = await metered();
} else {
  out.before = await metered();
  await tap(0, '[data-page="mixer"]');
  await until(`document.querySelectorAll('.sc-col').length === 5`);
  await sleep(200);
  out.fits = await fits();
  out.names = await ev(`[...document.querySelectorAll('.sc-mn')].map(e => e.textContent).join(" ")`);
  out.master = await ev(`[...document.querySelectorAll('.sc-mfx span')].map(e => e.textContent + (e.className && " " + e.className)).join(", ")`);
  out.strip = await ev(`getComputedStyle(document.querySelector('.sc-tracks')).display`);
  out.asked = await metered();
  out.still = await bars();
  // Two volumes at once, one of them of a track not picked, and a third track picked in between: both fingers go on
  await press(0, ctl(1, "Volume")); await press(1, ctl(2, "Volume"));
  await move(0, 0, 40); await move(1, 0, -30);
  await ev(`fetch("/test/bells").then(r => r.text())`);
  await until(has(col(4), "on"));
  out.halfway = await mix();
  await move(0, 0, 40); await move(1, 0, -30);
  await beside(`${col(3)} .sc-btn`);                       // Mute, beside held sliders
  await until(has(col(3), "quiet"));
  await shot("mixer-drag");
  await lift(0); await lift(1);
  await sleep(250);
  out.dragged = await song();
  out.says = await ev(`[...document.querySelectorAll('.sc-ctl[data-name="Volume"] .sc-cv')].map(e => e.textContent).join(" ")`);
  // Pan, there and back
  await press(0, ctl(2, "Pan")); await move(0, 0, -50); await lift(0);
  await sleep(200);
  out.panned = (await mix())[1][1];
  out.panSays = await ev(`document.querySelector('${ctl(2, "Pan")} .sc-cv').textContent`);
  await sleep(400);
  await tap(0, ctl(2, "Pan")); await tap(0, ctl(2, "Pan"));
  await sleep(200);
  out.centred = (await mix())[1][1];
  // Playing, the meters move; soloed, only its own does; stopped, none
  await tap(0, '[data-b="play"]');
  const seen = []; for (let i = 0; i < 12; i++) { seen.push(await bars()); await sleep(90); }
  out.moved = seen[0].map((_, n) => new Set(seen.map(s => s[n])).size);
  await shot("mixer");
  await tap(0, `${col(1)} .sc-btn:last-child`);
  await until(has(col(2), "quiet"));
  await sleep(400);
  out.solo = [(await mix()).map(t => t[3]), await bars()];
  await tap(0, '[data-b="play"]');
  await sleep(400);
  out.stopped = await bars();
  // The name picks the track
  await tap(0, `${col(1)} .sc-mn`);
  out.picks = await until(has(col(1), "on"));
  // Removed in Studio under a finger
  await press(0, ctl(4, "Volume")); await move(0, 0, 20, 3);
  await ev(`fetch("/test/removed").then(r => r.text())`);
  await until(`document.querySelectorAll('.sc-col').length === 4`);
  await move(0, 0, 40); await lift(0);
  await sleep(200);
  out.left = await ev(`document.querySelectorAll('.sc-col.on').length`);
  out.toast = await ev(`document.querySelector('.toast')?.textContent || ""`);
  // Its POST taken but the answer lost, and the page changed back before the next: what Studio has is put right
  const lost = async (from, to) => {
    await ev(`(() => { const real = window.fetch; window.fetch = async (u, o) => { const r = await real(u, o);
      if (!/"levels"/.test(o?.body || "")) return r; window.fetch = real; window.lost = (window.lost || 0) + 1; throw new TypeError("lost"); }; })()`);
    const n = await ev(`window.lost || 0`);
    await tap(0, `[data-page="${from}"]`);
    await until(`window.lost > ${n}`);
    await tap(0, `[data-page="${to}"]`);
    await sleep(900);
    return metered();
  };
  out.lost = [await lost("sound", "mixer")];
  await tap(0, '[data-page="sound"]');
  await sleep(300);
  out.after = await metered();
  out.lost.push(await lost("mixer", "sound"));
}
"""


@unittest.skipUnless(studiopage.CHROMIUM and studiopage.NODE, "needs Chromium and Node for a headless page")
class Mixer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saw = studiopage.drive_all(SCRIPT, {"mixer": (1180, 820, "mixer"), "upright": (820, 1180, "mixer"),
                                                "phone": (390, 844, "mixer"), "closed": (1180, 820, "closed", True)})

    def test_no_errors(self):
        for name, saw in self.saw.items():
            self.assertEqual(saw["errors"], [], name)

    def test_the_columns(self):
        for name in ("mixer", "upright", "phone"):
            s = self.saw[name]
            self.assertTrue(s["fits"], name)
            self.assertEqual((s["names"], s["strip"]), ("Drums Bass Keys Bells Master", "none"), name)
            self.assertTrue(s["picks"], name)
            self.assertEqual(s["master"], "Compressor, EQ off", name)

    def test_two_volumes_at_once(self):
        for name in ("mixer", "upright", "phone"):
            s = self.saw[name]
            half, (drums, bass, keys, _) = s["halfway"], s["dragged"]["tracks"]
            self.assertTrue(drums["volume"] < half[0][0] < 0.8 < half[1][0] < bass["volume"], (name, half, drums, bass))
            # Muted with the fingers down, it is in their step
            self.assertEqual((keys["mute"], s["dragged"]["undo"]), (True, 1), name)
            self.assertEqual(s["says"], f"{drums['volume'] * 100:.0f} {bass['volume'] * 100:.0f} 80 80", name)

    def test_pan(self):
        s = self.saw["mixer"]
        self.assertGreater(s["panned"], 0.2)
        self.assertEqual((s["panSays"], s["centred"]), (f"R{s['panned'] * 100:.0f}", 0))

    def test_meters(self):
        for name in ("mixer", "upright", "phone"):
            s = self.saw[name]
            self.assertEqual((s["before"], s["asked"], s["after"]), ([False], [True], [False]), name)
            self.assertEqual((s["still"], s["stopped"]), ([0] * 5, [0] * 5), name)
            self.assertEqual(s["lost"], [[True], [False]], name)
            drums, bass, keys, bells, master = s["moved"]
            self.assertTrue(min(drums, bass, bells, master) > 3 and keys == 1, (name, s["moved"]))
            solo, bars = s["solo"]
            self.assertEqual((solo, bars[1:4]), ([True, False, False, False], [0, 0, 0]), name)

    def test_asked_for_again_once_studio_is_back(self):
        self.assertEqual((self.saw["closed"]["first"], self.saw["closed"]["again"]), ([True], [True]))

    def test_a_track_removed_under_a_finger(self):
        s = self.saw["mixer"]
        self.assertEqual((s["left"], s["toast"]), (1, ""))


if __name__ == "__main__":
    unittest.main()
