#!/usr/bin/env python3
"""Studio's Control keeps the screen on while it has a song, and only then (web/studioawake.js, #5731): by the browser's
Wake Lock, or by the app's own bridge where there is one. Skipped without Chromium or Node."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studiopage  # noqa: E402

# Its Wake Lock and the app's bridge are stand-ins that say what is held; the minute of grace is a second here
SCRIPT = r"""
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `(() => {
  const later = window.setTimeout;
  window.setTimeout = (f, ms, ...a) => later(f, ms === 60000 ? 1000 : ms, ...a);
  window.locks = []; window.refuse = ${WHAT === "refused"}; window.told = []; window.hid = false;
  Object.defineProperty(document, "visibilityState", { get: () => window.hid ? "hidden" : "visible" });
  Object.defineProperty(navigator, "wakeLock", { value: { request: async () => {
    if (window.refuse) throw new DOMException("no", "NotAllowedError");
    const l = new EventTarget();
    l.released = false;
    l.release = async () => { if (!l.released) { l.released = true; l.dispatchEvent(new Event("release")); } };
    window.locks.push(l);
    return l;
  } } });
  if (${WHAT === "app"}) window.nightdrive = Object.freeze({ app: "ios", version: 7, awake: on => window.told.push(on) });
})()` });
const enter = async () => {
  await until(`!!document.querySelector('.studio [data-control]')`);
  await ev(`document.querySelector('.studio [data-control]').click()`);
  await until(`!!document.querySelector('.sc')`);
};
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/?again` });
await until(`/song/.test(document.querySelector('[data-tile="studio"] .tile-state')?.textContent || "")`, 10000);
await ev(`document.querySelector('[data-tile="studio"]').click()`);
await until(`!!document.querySelector('.studio [data-control]')`);
const held = () => ev(`${WHAT === "app"} ? window.told.at(-1) === true : window.locks.filter(l => !l.released).length`);
const get = path => ev(`fetch("${path}").then(r => r.text())`);
out.songs = await held();
await enter();
await sleep(500);
out.closed = await held();
await get("/test/reopen");
await until(`!document.querySelector('.sc.bare')`);
await sleep(200);
out.song = await held();
if (WHAT === "refused") {
  await ev(`window.refuse = false`);
  await tap(0, '[data-page="mixer"]');
  await sleep(200);
  out.touched = await held();
}
if (WHAT === "browser") {
  // The browser lets go of a hidden page's
  await ev(`window.hid = true, window.locks.at(-1).release(), document.dispatchEvent(new Event("visibilitychange"))`);
  out.hidden = await held();
  await ev(`window.hid = false, document.dispatchEvent(new Event("visibilitychange"))`);
  await sleep(300);
  out.shown = await held();
  await get("/test/reopen");
  await until(`!document.querySelector('.sc.bare')`);
}
await get("/test/shut");
await until(`!!document.querySelector('.sc.bare')`);
out.grace = await held();
await sleep(1500);
out.late = await held();
await get("/test/reopen");
await until(`!document.querySelector('.sc.bare')`);
await sleep(200);
out.again = await held();
await ev(`history.back()`);
await until(`!document.querySelector('.sc')`);
await sleep(100);
out.left = await held();
out.locks = await ev(`window.locks.length`);
out.told = await ev(`window.told`);
"""


@unittest.skipUnless(studiopage.CHROMIUM and studiopage.NODE, "needs Chromium and Node for a headless page")
class Awake(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saw = studiopage.drive_all(SCRIPT, {n: (1180, 820, n, True) for n in ("browser", "refused", "app")})

    def test_no_errors(self):
        for name, saw in self.saw.items():
            self.assertEqual(saw["errors"], [], name)

    def test_only_while_it_has_a_song(self):
        for name, saw in self.saw.items():
            self.assertFalse(saw["songs"] or saw["closed"], name)
            self.assertEqual((bool(saw["grace"]), bool(saw["late"]), bool(saw["again"]), bool(saw["left"])),
                             (True, False, True, False), name)
        self.assertEqual((self.saw["browser"]["song"], self.saw["app"]["song"]), (1, True))

    def test_hidden_and_shown_again(self):
        self.assertEqual((self.saw["browser"]["hidden"], self.saw["browser"]["shown"]), (0, 1))

    def test_refused_it_is_asked_again_with_a_touch(self):
        self.assertEqual((self.saw["refused"]["song"], self.saw["refused"]["touched"]), (0, 1))

    def test_the_app_does_it_itself(self):
        self.assertEqual((self.saw["app"]["locks"], self.saw["app"]["told"]), (0, [True, False, True, False]))


if __name__ == "__main__":
    unittest.main()
