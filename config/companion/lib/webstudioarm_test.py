"""Control with an audio track (#5767): its Sound page and the Mixer's column arm it, the input's level moves then, Record
is dim and says why until it is armed and takes after, and what went wrong in Studio stays on the page until it is touched
again. The page and its fingers: studiopage.py.

    .github/ci/check.py --test config/companion/lib/webstudioarm_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studiopage  # noqa: E402

SCRIPT = r"""
const has = (sel, c) => `!!document.querySelector('${sel}')?.classList.contains('${c}')`;
const read = sel => ev(`document.querySelector('${sel}').textContent`);
const bar = `parseFloat(document.querySelector('.sc-audio .sc-meter i').style.clipPath.split(" ")[1])`;
await until(`document.querySelectorAll('.sc-track').length === 4`);
await sleep(400);
await ev(`fetch("/test/voice").then(r => r.text())`);
await until(`!!document.querySelector('.sc-audio')`);
out.fits = [await fits()];
out.unarmed = [await ev(has(".sc-rec", "off")), await read(".sc-audio .sc-none")];
await shot("unarmed");
await tap(0, ".sc-rec");
out.why = await until(`/Voice isn't armed/.test(document.querySelector('.toast')?.textContent)`);
await tap(0, ".sc-audio .sc-arm");
await until(has(".sc-audio .sc-arm", "on"));
out.armed = [await ev(has(".sc-rec", "off")), await ev(`document.querySelectorAll('.sc-track.on i.armed').length`),
             await read(".sc-audio .sc-none"), (await song()).undo];
// It takes, the input's level moving, and the disk is full in the middle: said until the page is touched
await tap(0, ".sc-rec");
await until(has(".sc-rec", "on"));
out.heard = await until(`${bar} < 60`);
await ev(`document.querySelector('.toast')?.remove(), fetch("/test/say").then(r => r.text())`);
await until(`/No space left/.test(document.querySelector('.sc-bad').textContent)`);
await shot("take-error");
await tap(0, ".sc-where");
out.soon = await read(".sc-bad");
await sleep(3000);
out.stays = await read(".sc-bad");
await tap(0, ".sc-play");
out.gone = await until(`!document.querySelector('.sc-bad').textContent && !${has(".sc-play", "on")}`);
// The Mixer's column: only the audio track has Arm, and the columns stay level
await tap(0, '[data-page="mixer"]');
await until(`document.querySelectorAll('.sc-col').length === 6`);
await sleep(200);
out.fits.push(await fits());
out.arms = await ev(`[...document.querySelectorAll('.sc-col')].map(c => c.querySelectorAll('.sc-arm').length).join("")`);
out.level = await ev(`new Set([...document.querySelectorAll('.sc-col')].slice(0, 5).map(c => c.querySelectorAll('.sc-btn')[1].getBoundingClientRect().top)).size`);
await shot("mixer-arm");
await ev(`document.querySelector('.sc-arm').scrollIntoView({ inline: "center" })`);
await tap(0, ".sc-arm");
out.off = await until(`!${has(".sc-arm", "on")} && ${has(".sc-rec", "off")}`);
"""


@unittest.skipUnless(studiopage.CHROMIUM and studiopage.NODE, "needs Chromium and Node for a headless page")
class Arm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saw = studiopage.drive_all(SCRIPT, {"wide": (1180, 820, ""), "upright": (820, 1180, ""), "phone": (390, 844, "")})

    def test_it(self):
        for name, s in self.saw.items():
            with self.subTest(name):
                self.assertEqual(s["errors"], [])
                self.assertEqual(s["fits"], [True, True])
                self.assertEqual(s["unarmed"], [True, "Arm the track to record onto it. Its input is picked in Studio"])
                self.assertEqual(s["armed"], [False, 1, "Record takes a take onto this track", 0])
                self.assertTrue(s["why"] and s["heard"] and s["gone"] and s["off"])
                self.assertEqual((s["soon"], s["stays"]), ("The take can't be written: No space left on device",) * 2)
                self.assertEqual((s["arms"], s["level"]), ("000010", 1))


if __name__ == "__main__":
    unittest.main()
