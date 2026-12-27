"""The new version's pill floats (#6129, web/newversion.js): nothing on the page moves as it comes, it lies on the
bar at the top (#6145), under the notch and over nothing below the bar, on a phone and on an iPad, all of it and a little
around it is its own to tap, and it isn't over an open sheet. And the edges of its Reload's way back
(web/returnto.js): what isn't there any more leaves its list, a view that doesn't open the home, an old place too, and
the place in the address, for the app before bridge 4, is opened once.

    .github/ci/check.py --test config/companion/lib/webreturnfloat_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webreturn_drive as base  # noqa: E402

# What was open isn't there any more, or the view doesn't open: the place as it was kept, changed before the next page
# reads it. GONE: scenario → the words in it that name what is open
GONE = r"""
out.gone = {}, out.fail = null;
const next = async (name, change) => {
  await load(); await OPEN[name](); await still();
  const { result } = await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `{ const k = sessionStorage.getItem("nightdrive.return");
    if (k) sessionStorage.setItem("nightdrive.return", JSON.stringify((${change})(JSON.parse(k)))); }` });
  await press();
  await cmd("Page.removeScriptToEvaluateOnNewDocument", { identifier: result.identifier });
  await sleep(700);
  return { ...await still(), back: await back() };
};
const nope = what => `k => { const s = k.open.at(-1).saved; ${what}; return k; }`;
out.gone.note = await next("notes", nope(`s.note.id = "nope"`));
out.gone.message = await next("inbox", nope(`s.msg = "nope"`));
out.gone.story = await next("reader", nope(`s.story = "nope"`));
out.gone.recording = await next("recorder", nope(`s.open = "nope"`));
out.gone.task = await next("task", nope(`s.tasks.pages.forEach(p => { p.uid = "nope"; p.number = 999999; })`));
out.gone.session = await next("session", nope(`s.id = "nope"`));
out.errors = out.errors.filter(e => !/404/.test(e));
const before = out.errors.length;
out.fail = await next("notes", `k => { k.open[0].saved = null; return k; }`);
out.warned = out.errors.splice(before);
// Old, it is another opening's
out.old = await next("notes", `k => { k.at -= 200000; return k; }`);
"""

# In the app before bridge 4 the place goes in the address of the computer's own page (web/reload.js): from there once,
# and the address is clean, on boot.js's second try too
ADDRESS = r"""
await load(); await OPEN.notes(); await sleep(300); out.was = await still();
const kept = await ev(`import("/returnto.js").then(async m => m.inAddress(await m.place()))`);
out.url = [];
const at = path => cmd("Page.navigate", { url: "about:blank" }).then(() => cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/${path}${kept}` }));
// In a browser any site's link could have one: nothing is opened by it
await at(""); await need(`!!document.querySelector("html.ready .tile[data-app=tasks] .tk-row")`); await sleep(500);
out.link = { ...await still(), at: await ev("location.href.slice(location.origin.length)") };
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `window.nightdrive = { app: "ios", version: 3 }` });
for (const q of ["", "?retry=1"]) {
  await at(q);
  await need(`!!document.querySelector("html.ready .detail.notes")`);
  out.url.push({ now: await still(), at: await ev("location.href.slice(location.origin.length)") });
  await cmd("Page.reload"); await sleep(200); await need(`!!document.querySelector("html.ready .tile[data-app=tasks] .tk-row")`);
  out.url.at(-1).once = await still();
}
"""

# The pill as it comes: what is where on the page, before and after, and what the pill lies over
FLOAT = r"""
await cmd("Emulation.setSafeAreaInsetsOverride", { insets: PHONE ? { top: 59, bottom: 34 } : { top: 24, bottom: 20 } });
const RECTS = `JSON.stringify([...document.querySelectorAll(".top, .left, .detail, .af-head, .af-list, .log, .tp-bar, .nbody, .ibody, .dhead")]
  .filter(e => e.checkVisibility()).map(e => { const r = e.getBoundingClientRect(); return [e.className, r.top, r.left, r.width, r.height].join(" "); }))`;
const OVER = `(() => {
  const pill = document.querySelector(".update"), p = pill.getBoundingClientRect();
  const hit = r => r.width && r.height && r.left < p.right && r.right > p.left && r.top < p.bottom && r.bottom > p.top;
  const top = [...document.querySelectorAll("body > .detail:not(.leaving)")].at(-1) || document.querySelector(".left");
  const content = [...top.querySelectorAll(".tile, .af-list, .log, .nbody, .ibody, .ra-scroll, .rc-text, .tp-title, .tp-cols, .mv-body")];
  // its middle, its words, its button, and a finger's miss under it and beside it
  const y = p.top + p.height / 2, spots = [[p.left + p.width / 2, y], [p.left + 20, y], [p.right - 20, y], [p.left + 40, p.top + 1], [p.left + 40, p.bottom + 6], [p.left - 6, y], [p.right + 6, y]];
  return { over: content.filter(e => e.checkVisibility() && !e.closest(".vs-ghost") && hit(e.getBoundingClientRect())).map(e => e.className), some: content.length > 0,
    missed: spots.filter(([x, y]) => document.elementFromPoint(x, y)?.closest(".update") !== pill),
    top: p.top, left: p.left, right: innerWidth - p.right, h: p.height };
})()`;
out.float = {};
for (const name of ["home", "tasks", "task", "session", "notes", "inbox", "reader", "recorder", "deck", "maps", "sessions"]) {
  await load(); await OPEN[name](); await still();
  const was = await ev(RECTS); await shot(`${name}-before`);
  await newer(); await sleep(500);
  out.float[name] = { moved: was !== await ev(RECTS), ...await ev(OVER) }; await shot(`${name}-pill`);
}
// A sheet over the page: what is written in it has no place to be kept in
await use("tasknew", "m.openAdd()"); await need(`!!document.querySelector(".tk-new")`); out.overSheet = await ev(PILL);
await ev(`document.querySelector(".tk-new .no").click()`); out.after = await ev(PILL);
"""


class FloatTest(base.Return):
    def test_gone(self):
        s = self.drive(390, 400, [], GONE)
        for what, view, name in (("note", "detail notes", "All notes"), ("message", "detail inbox", "Inbox"), ("story", "detail reader rd-front", "New"),
                                 ("recording", "detail recorder", "All recordings")):
            with self.subTest(what):
                got = s["gone"][what]
                self.assertEqual((got["views"], got["names"], len(got["back"])), ([view], [name], 1))
        self.assertEqual((s["gone"]["task"]["app"], s["gone"]["task"]["names"]), ("app-tasks", ["Nightdrive"]))
        self.assertEqual((s["gone"]["session"]["app"], s["gone"]["session"]["views"]), ("app-sessions", []))
        for name in ("fail", "old"):
            with self.subTest(name):
                self.assertEqual((s[name]["app"], s[name]["views"], s[name]["back"]), ("at-home", [], []))
        self.assertEqual(len(s["warned"]), 1)

    def test_address(self):
        s = self.drive(390, 400, [], ADDRESS)
        self.assertEqual((s["link"]["app"], s["link"]["views"], s["link"]["at"]), ("at-home", [], "/"))
        for got in s["url"]:
            self.assertEqual((got["now"], got["at"]), (s["was"], "/"))
            self.assertEqual((got["once"]["app"], got["once"]["views"]), ("at-home", []))

    def floats(self, width, height, safe):
        s = self.drive(width, height, [], FLOAT)
        for name, got in s["float"].items():
            with self.subTest(name, width=width):
                self.assertFalse(got["moved"])
                self.assertEqual(got["over"], [])
                self.assertTrue(got["some"])
                self.assertEqual(got["missed"], [])
                self.assertEqual((got["top"], got["h"]), (safe, 44))       # the bar's own place and height
                self.assertAlmostEqual(got["left"], got["right"], delta=1)
                self.assertGreaterEqual(got["left"], 8)
        self.assertEqual((s["overSheet"], s["after"]), (False, True))

    def test_floats_phone(self):
        self.floats(390, 844, 59)

    def test_floats_narrowest(self):
        self.floats(320, 693, 59)

    def test_floats_ipad(self):
        self.floats(820, 1180, 24)


if __name__ == "__main__":
    unittest.main()
