#!/usr/bin/env python3
"""Whether a notification is one Notifs.qml has seen already (NotifSame.js, under Node), #4758. A webapp's row (Slack
in Chromium) shows its text without the site line Chromium puts first; comparing that to the raw body the server hands
over again after every Quickshell reload called it new: notification.received went to the bus again (a "Slack mention
→ alarm" rule rang again) and its popup came back. The row keeps rawBody and that is compared."""

import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAME = os.path.join(HERE, "NotifSame.js")
NODE = shutil.which("node")

# The library as Node runs it, the .pragma line taken off; each case on stdin gives the server's notification, the
# history and whether it is the server's own replacement; out comes what Notifs.qml would do
RUN = """
const fs = require("fs")
const src = fs.readFileSync(process.argv[1], "utf8").replace(".pragma library", "")
const S = new Function(src + "; return { same, twin, decide }")()
const out = JSON.parse(fs.readFileSync(0, "utf8")).map(c => {
    const prev = c.history.find(h => h.nid === c.n.id)
    const isSame = S.same(prev, c.n, c.shown)
    const row = Object.assign({ uid: prev ? prev.uid : 99, image: "", tag: "" }, c.row)
    const tw = S.twin(c.history, row)
    return Object.assign({ same: isSame, twin: tw ? tw.uid : null }, S.decide(c.old, prev, isSame, tw, row, c.shownAtReload || []))
})
console.log(JSON.stringify(out))
"""

RAW = "app.slack.com\n\nAnna: are you there?"
SHOWN = "Anna: are you there?"
SLACK = {"uid": 7, "nid": 41, "app": "Slack", "summary": "Anna", "body": SHOWN, "rawBody": RAW, "image": "", "tag": ""}


@unittest.skipUnless(NODE, "needs node")
class Same(unittest.TestCase):
    def run_cases(self, *cases):
        p = subprocess.run([NODE, "-e", RUN, SAME], input=json.dumps(list(cases)), capture_output=True, text=True,
                           timeout=30, check=True)
        return json.loads(p.stdout)

    def test_a_webapps_notification_after_a_reload_is_no_news(self):
        n = {"id": 41, "summary": "Anna", "body": RAW}
        row = {"app": "Slack", "summary": "Anna", "body": SHOWN}
        hidden, showing = self.run_cases(dict(n=n, shown=SHOWN, history=[SLACK], old=False, row=row),
                                         dict(n=n, shown=SHOWN, history=[SLACK], old=False, row=row, shownAtReload=[7]))
        self.assertEqual((hidden["same"], hidden["announce"], hidden["chime"], hidden["popup"]), (True, False, False, False))
        # One that was showing gets its popup back, still not announced again
        self.assertEqual((showing["announce"], showing["popup"]), (False, True))

    def test_a_row_saved_before_rawbody_is_still_the_same(self):
        old = {k: v for k, v in SLACK.items() if k != "rawBody"}
        r, = self.run_cases(dict(n={"id": 41, "summary": "Anna", "body": RAW}, shown=SHOWN, history=[old], old=False,
                                 row={"app": "Slack", "summary": "Anna", "body": SHOWN}))
        self.assertTrue(r["same"])
        self.assertFalse(r["announce"])

    def test_a_changed_text_is_news(self):
        raw = "app.slack.com\n\nAnna: hello?"
        r, = self.run_cases(dict(n={"id": 41, "summary": "Anna", "body": raw}, shown="Anna: hello?", history=[SLACK],
                                 old=True, row={"app": "Slack", "summary": "Anna", "body": "Anna: hello?"}))
        self.assertEqual((r["same"], r["announce"], r["chime"], r["popup"]), (False, True, False, True))

    def test_a_new_one_chimes_and_pops_up(self):
        r, = self.run_cases(dict(n={"id": 50, "summary": "Mikko", "body": "Lunch?"}, shown="Lunch?", history=[SLACK],
                                 old=False, row={"app": "Telegram", "summary": "Mikko", "body": "Lunch?"}))
        self.assertEqual((r["same"], r["announce"], r["chime"], r["popup"], r["twin"]), (False, True, True, True, None))

    def test_a_stack_tag_replaces_quietly(self):
        vol = {"uid": 3, "nid": 10, "app": "Volume", "summary": "Volume", "body": "40 %", "rawBody": "40 %",
               "image": "", "tag": "Volume\nvol"}
        r, = self.run_cases(dict(n={"id": 11, "summary": "Volume", "body": "45 %"}, shown="45 %", history=[vol],
                                 old=False, row={"app": "Volume", "summary": "Volume", "body": "45 %", "tag": "Volume\nvol"}))
        self.assertEqual((r["twin"], r["announce"], r["chime"], r["popup"]), (3, True, False, True))

    def test_the_same_text_again_moves_its_row(self):
        r, = self.run_cases(dict(n={"id": 60, "summary": "Anna", "body": RAW}, shown=SHOWN, history=[SLACK], old=False,
                                 row={"app": "Slack", "summary": "Anna", "body": SHOWN}))
        # A new id with the same words: the earlier row is its twin; it is news to the bus (a new message)
        self.assertEqual((r["same"], r["twin"], r["announce"], r["chime"]), (False, 7, True, True))


if __name__ == "__main__":
    unittest.main()
