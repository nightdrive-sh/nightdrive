#!/usr/bin/env python3
"""The place being read stays as lines come (#5716): `.github/ci/check.py --test plugins/chat/app/awayplace_test.py`.

ConversationView runs in Quickshell (offscreen) on made-up channels, on followend_test.py's stand-in for the chat.
Scrolled up, the view stays on its line whatever comes. At the end with the user there, it follows. At the end with the
user away, a New line marks where they were and the view follows only until that line is in its middle; it stays there
when they are back, the ↓ goes to the end, and lines are followed again."""

import os
import shutil
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import followend_test as base

STEPS = r'''
        const s = [], net = "net/#c2"
        let clock = Date.now(), count = 0
        const add = (from, text, kind) => chat.log[net].lines.push({ id: "m" + count++, from: from, kind: kind || "msg",
                                                                     time: new Date(clock += 5000).toISOString(), text: text })
        const kinds = {
            other: i => add(i %% 2 ? "uma" : "mika", words(3 + rnd(60))),
            same: i => add("uma", words(3 + rnd(60))),
            join: i => add("j" + i, "", "join"),
            burst: i => { for (let k = 0; k < 6; k++) { clock -= 4900; add("uma", words(9)) } },
        }
        const say = kind => { kinds[kind](count); chat.revision++; chat.seen(net) }
        // Every line read again, as a reconnect does: other objects
        const reread = () => { const l = chat.log[net]; l.lines = l.lines.map(m => Object.assign({}, m)) }
        const step = (wait, act) => s.push({ name: "", wait: wait, act: act })
        const note = name => step(1, () => {
            const n = conv.lines.findIndex(l => l.type === "new"), row = n < 0 ? null : list.itemAtIndex(n)
            out.pages.push({ name: name, key: top().key, off: top().off, gap: gap(), ball: ball.shown, news: conv.lines.filter(l => l.type === "new").length,
                             after: n < 0 ? "" : conv.lines[n + 1].text, middle: row ? row.y + row.height / 2 - list.contentY - list.height / 2 : null })
        })
        step(4, () => store.pick(net))
        for (const back of [0.3, 1.5, 5]) for (const kind in kinds) {
            step(8, () => conv.toLatest())
            step(3, () => { for (let x = back; x > 0; x -= 1) conv.scroll(-Math.min(1, x)) })
            note("up")
            for (let i = 0; i < 4; i++) step(2, () => { conv.userAway = i > 1; say(kind) })
            step(2, () => { reread(); say(kind) })
            note("stayed")
        }
        step(8, () => { conv.userAway = false; conv.toLatest() })
        for (let i = 0; i < 4; i++) { step(3, () => say("other")); note("followed") }
        for (const again of [1, 2]) {
            step(3, () => { conv.userAway = true; say("join") })
            step(3, () => { add("uma", "first while away " + again); chat.revision++; chat.seen(net) })
            note("first" + again)
            for (let i = 0; i < 12; i++) step(2, () => { if (i === 8) reread(); say(["other", "burst", "same"][i %% 3]) })
            note("held" + again)
            step(3, () => { conv.userAway = false; say("other") })
            note("back" + again)
            step(8, () => conv.toLatest())
            step(3, () => say("other"))
            note("latest" + again)
        }
'''


def shell():
    """followend_test's stand-in with these steps in place of its own."""
    s = base.SHELL
    a, b = s.rindex("        const s = []\n"), s.index("        steps = s\n")
    s = s[:a] + STEPS + s[b:]
    s = s.replace("return { i: i, off:", 'return { key: conv.lines[i] ? conv.lines[i].key : "", i: i, off:')
    return s.replace("interval: 60;", "interval: 40;")


def run(size):
    return base.run(*size, shell=shell())["pages"]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class KeepsThePlace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor(len(base.RUNS)) as pool:
            cls.results = list(pool.map(run, base.RUNS))

    def named(self, *names):
        """Every size's notes by these names, each with its size for a failure's message."""
        got = [dict(n, size=size) for size, notes in zip(base.RUNS, self.results) for n in notes if n["name"] in names]
        self.assertEqual({n["name"] for n in got}, set(names))
        return got

    def test_scrolled_up_stays_on_its_line(self):
        for size, notes in zip(base.RUNS, self.results):
            ups, stayed = ([n for n in notes if n["name"] == k] for k in ("up", "stayed"))
            self.assertEqual((len(ups), len(stayed)), (12, 12))
            for a, b in zip(ups, stayed):
                with self.subTest(size=size):
                    self.assertEqual(a["key"], b["key"])
                    self.assertAlmostEqual(a["off"], b["off"], delta=1.5)
                    self.assertTrue(b["ball"], "no ↓")

    def test_at_the_end_follows(self):
        for n in self.named("followed", "latest1", "latest2"):
            self.assertLessEqual(abs(n["gap"]), 1, n)
            self.assertFalse(n["ball"], n)

    def test_away_marks_where_the_user_was(self):
        for again in "12":
            for n in self.named("first" + again, "held" + again, "back" + again):
                self.assertEqual(n["news"], 1, n)
                self.assertEqual(n["after"].split("\n")[0], "first while away " + again, n)

    def test_away_stops_at_the_new_line(self):
        for n in self.named("held1", "held2", "back1", "back2"):
            self.assertIsNotNone(n["middle"], "the New line isn't on screen")
            self.assertAlmostEqual(n["middle"], 0, delta=2, msg=n)
            self.assertTrue(n["ball"], n)
            self.assertGreater(n["gap"], 1, n)


if __name__ == "__main__":
    unittest.main()
