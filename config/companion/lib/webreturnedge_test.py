"""The edges of the page's own Reload (#6129, web/returnto.js), beside webreturnfloat_test.py's: a step whose view is closed,
a load that didn't come, a user who goes on by themselves before all is back, and answers that come late or not at all.

    .github/ci/check.py --test config/companion/lib/webreturnedge_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webreturn_drive as base  # noqa: E402

# In the next page: what is asked for at PATH answered MS later; TAP: a finger on the screen before anything has come back,
# again and again until returnto.js no longer listens to it: a slow machine took longer to begin than any time given here
LATE = r"""
const inNext = async (source, act) => {
  const { result } = await cmd("Page.addScriptToEvaluateOnNewDocument", { source });
  await act();
  await cmd("Page.removeScriptToEvaluateOnNewDocument", { identifier: result.identifier });
};
const late = (path, ms) => `{ const real = window.fetch; window.fetch = async (...a) => { if (${path}.test(a[0])) await new Promise(r => setTimeout(r, ${ms})); return real(...a); }; }`;
const TAP = `{ const t = setInterval(() => dispatchEvent(new PointerEvent("pointerdown")), 20), real = window.removeEventListener;
  window.removeEventListener = (type, heard, how) => { if (type === "pointerdown" && how === true) clearInterval(t); real.call(window, type, heard, how); }; }`;
"""

STEPS = LATE + r"""
// Forward goes to the step of a view closed since: the reload comes all the same, to what shows, the home
await load(); await use("notes", "m.openNotes()"); await has(".nrow"); await ev("history.back()"); await sleep(300); await ev("history.forward()"); await sleep(300);
out.step = await ev("!!history.state?.notes && !document.querySelector('.detail.notes')");
await press(); out.closed = await still();
// ... and under a view opened over it
await load(); await use("notes", "m.openNotes()"); await has(".nrow"); await ev("history.back()"); await sleep(300); await ev("history.forward()"); await sleep(300);
await use("inbox", "m.openInbox()"); await has(".irow"); await press(); out.over = await still();
// A load that didn't come, asked for again
await load(); await OPEN.reader(); await still();
out.twice = await ev(`import("/returnto.js").then(async m => { const a = await m.place(), b = await m.place(); return [a.open, b.open]; })`);
// A phone's side panel over the home: the pill isn't over it
await load(); await newer();
await use("sidepanel", "m.toggleSide()"); out.panel = await ev(PILL); await use("sidepanel", "m.toggleSide()"); out.shut = await ev(PILL);
"""

WORDS = LATE + r"""
// Half a message to a task: there though the user touched the page before the tasks had come
await load(); await OPEN.thread(); await still();
await inNext(late("/api\\/tasks/", 700) + TAP, press);
await sleep(1500); out.touched = await still();
await task(4103); await has(".tk-page .tp-title"); await click('.tk-page [data-pane="1"]'); await has(".tk-page .wrow textarea"); out.words = (await still()).fields;
// A folder's note isn't opened over what the user went to meanwhile
await load(); await OPEN.notes();
await inNext(late("/api\\/notes/", 700) + TAP + `{ const k = JSON.parse(sessionStorage.getItem("nightdrive.return") || "null");
  if (k) { k.open[0].saved.scope = { kind: "folder", value: "x" }; sessionStorage.setItem("nightdrive.return", JSON.stringify(k)); } }`, press);
await sleep(1500); out.note = await still();
// A new note whose save got no answer: the next page saves it, and it is open again
await load(); await use("notes", "m.openNotes()"); await has(".nrow"); await click(".nnew"); await has(".ntext");
await ev(`{ const real = window.fetch; window.fetch = (u, o) => o?.method === "POST" ? Promise.reject(new TypeError("no")) : real(u, o); }`);
await type(".ntext", "# Half a note\n\nwith words\n"); await press(); await has(".ntext"); out.unsaved = await still();
"""

# A message in the archive, open: its list's answer comes after the inbox's own and after the message's
ARCHIVE = LATE + r"""
await load(); await use("inbox", "m.openInbox()"); await has(".irow");
await ev(`import("/inboxdata.js").then(m => fetch("/api/inbox/" + m.data.messages[0].id + "/archive", { method: "POST", body: "{}", headers: { "Content-Type": "application/json", "X-Companion": "1" } })).then(r => r.status)`);
await ev(`document.querySelector('.inbox [data-scope="archive"]').click()`); await need(`import("/inboxdata.js").then(m => m.data.archived && m.data.messages.length > 0)`);
await click(".irow"); await has(".ihead"); out.was = await still();
await inNext(late("/api\\/inbox(\\?|$)/", 600), press);
await sleep(1500); out.now = await still(); out.back = await back();
"""


class EdgeTest(base.Return):
    def test_steps(self):
        s = self.drive(390, 400, [], STEPS)
        self.assertTrue(s["step"])
        self.assertEqual((s["closed"]["app"], s["closed"]["views"]), ("at-home", []))
        self.assertEqual(s["over"]["views"], ["detail inbox"])
        self.assertEqual([o["name"] for o in s["twice"][0]], ["reader"])
        self.assertEqual(s["twice"][1], s["twice"][0])
        self.assertEqual((s["panel"], s["shut"]), (False, True))

    def test_words(self):
        s = self.drive(390, 400, [], WORDS)
        self.assertEqual(s["touched"]["fields"], [])
        self.assertEqual(s["words"], ["for this task only"])
        self.assertEqual((s["note"]["views"], s["note"]["names"]), (["detail notes"], ["All notes"]))
        self.assertEqual(s["unsaved"]["fields"], ["# Half a note\n\nwith words\n"])

    def test_archive(self):
        s = self.drive(390, 400, [], ARCHIVE)
        self.assertEqual(s["now"], s["was"])
        self.assertEqual(len(s["back"]), 2)


if __name__ == "__main__":
    unittest.main()
