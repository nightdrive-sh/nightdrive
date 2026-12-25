"""A view closed and opened again at once has its rows (#6028): Reader kept what it had last drawn over the close, and
wrote its list only when that changed, so the new, empty view stayed blank under its head until a story's age or the
stories did. Notes did the same. Here every view with rows of its own is opened twice with nothing changed between, on
a phone, and Reader is never blank: stories, loading, nothing new, or an error with Try again, each opened twice too.
Made-up Reader data (webreader_test.py's); READER_SHOTS=DIR keeps the pictures.

    .github/ci/check.py --test config/companion/lib/webreopen_test.py
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webreader_test as base  # noqa: E402

DRIVE = base.DRIVE.split("const out = {};")[0] + r"""
const out = { views: {}, states: {} };
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 2, mobile: true });
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await cmd("Page.enable");
// The ages on the rows stand still, or a minute that turns between the two opens draws the list and hides the fault
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `{ const at = Date.now(); Date.now = () => at; }` });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`/new/.test(document.querySelector('[data-tile="reader"] .tile-state')?.textContent || "")`);
const words = q => ev(`(document.querySelector(${JSON.stringify(q)})?.innerText || "").trim()`);
const shut = async () => {
  await ev(`document.querySelector("body > .detail").dispatchEvent(new CustomEvent("leave"))`);
  if (!await until(`!document.querySelector("body > .detail")`)) throw new Error("a view that doesn't close");
};
const open = (file, fn) => ev(`import("/${file}.js").then(m => { m.${fn}(); })`);
for (const [file, fn, rows] of [["reader", "openReader", ".rd-list"], ["notes", "openNotes", ".nrows"],
    ["inbox", "openInbox", ".irows"], ["studio", "openStudio", ".srows"], ["recorder", "openRecorder", ".rc-body"],
    ["podcasts", "openPodcasts", ".pd-list"], ["deck", "openDeck", ".dk-rows"]]) {
  const seen = out.views[file] = [];
  for (let i = 0; i < 3; i++) {
    await open(file, fn);
    await sleep(1200);
    seen.push({ rows: (await words(`.detail ${rows}`)).length,
                side: await ev(`document.querySelectorAll(".detail .af-rows > *").length`) });
    if (file === "reader" && i < 2) await shot(["stories", "reopened"][i]);
    await shut();
  }
}
// Reader's other states: the computer's answer as each has it, from a page that has none yet
const STATES = {
  loading: `new Promise(() => {})`,
  nothing: `new Response(JSON.stringify({ version: "x", now: 1, items: [], feeds: [{ id: "f", title: "Night Desk", unread: 0, fetched: 1 }] }))`,
  error: `Promise.reject(new TypeError("Failed to fetch"))`,
};
for (const [name, answer] of Object.entries(STATES)) {
  const { result } = await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `{ const real = window.fetch; window.fakes = true;
    window.fetch = (path, opts) => window.fakes && String(path).startsWith("/api/reader") ? Promise.resolve(${answer}) : real(path, opts); }` });
  await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/?${name}` });
  await until(`!!document.querySelector('[data-tile="reader"]')`);
  const seen = out.states[name] = [];
  for (let i = 0; i < 2; i++) {
    if (i) await shut();
    await open("reader", "openReader");
    await sleep(800);
    seen.push(await words(".reader .rd-list"));
  }
  await shot(name);
  if (name === "error") {
    await ev(`window.fakes = false; document.querySelector(".reader .rd-retry")?.click()`);
    out.retried = await until(`document.querySelectorAll(".reader .rd-card").length >= 4`, 4000);
  }
  await cmd("Page.removeScriptToEvaluateOnNewDocument", { identifier: result.identifier });
}
console.log(JSON.stringify(out));
process.exit(0);
"""


@unittest.skipUnless(base.CHROMIUM and base.NODE, "needs Chromium and Node for a headless page")
class ReopenTest(unittest.TestCase):
    # webreader_test's server and browser, without its tests
    setUpClass = classmethod(base.ReaderPageTest.setUpClass.__func__)
    tearDownClass = classmethod(base.ReaderPageTest.tearDownClass.__func__)
    setUp = base.ReaderPageTest.setUp
    drive = base.ReaderPageTest.drive

    def test_never_blank(self):
        with mock.patch.object(base, "DRIVE", DRIVE):
            seen = self.drive(390, 844)
        for name, opens in seen["views"].items():
            for i, s in enumerate(opens):
                with self.subTest(name, open=i + 1):
                    self.assertGreater(s["rows"], 0)
                    self.assertGreater(s["side"], 0)
        for name, text in (("loading", "Loading…"), ("nothing", "Nothing new."), ("error", "The computer didn't answer")):
            for i, said in enumerate(seen["states"][name]):
                with self.subTest(name, open=i + 1):
                    self.assertIn(text, said)
        self.assertIn("Try again", seen["states"]["error"][0])
        self.assertTrue(seen["retried"])


if __name__ == "__main__":
    unittest.main()
