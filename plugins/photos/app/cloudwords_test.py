#!/usr/bin/env python3
"""CloudWords.js: how Photos Cloud stands, in words. What is wrong comes before what is well, and what is under way before
both. Run in node, as the QML engine would run it (#5861)"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
WELL = {"remote": "box:Photos", "auto": True, "hold": "", "held": 0, "last_error": None, "problems": [], "wrong": [], "not_come": [], "ended": None,
        "waiting": {"count": 0, "bytes": 0}, "cloud": {"count": 1234, "bytes": 5e9}, "not_photos": {"count": 0, "bytes": 0},
        "free": False, "limit": 100e9, "uploaded": 1, "verified": 1}


@unittest.skipUnless(shutil.which("node"), "needs node")
class CloudWords(unittest.TestCase):
    def js(self, expression, *args):
        words = (HERE / "Words.js").read_text().replace(".pragma library", "")
        code = (HERE / "CloudWords.js").read_text().replace(".pragma library", "").replace('.import "Words.js" as Words', "")
        # Each file's own functions, as the QML engine keeps them apart
        run = (f"const Words = (() => {{ {words}\nreturn {{ size, number }} }})()\n"
               f"const W = (() => {{ {code}\nreturn {{ size, files, state, where, room, facts, troubles }} }})()\n"
               f"const [a, b] = {json.dumps([*args, None, None][:2])}\nconsole.log(JSON.stringify({expression}))")
        r = subprocess.run(["node", "-"], input=run, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def state(self, now=None, **other):
        return self.js("W.state(a, b)", {**WELL, **other}, now)

    def test_not_set_up_is_nothing(self):
        self.assertIsNone(self.js("W.state(a, b)", {"remote": None}))
        self.assertIsNone(self.js("W.state(a, b)"))

    def test_the_worst_comes_first(self):
        # Each is added to those before it, and is what is said
        ladder = [({}, "Up to date"), ({"waiting": {"count": 7, "bytes": 1}}, "7 to upload"), ({"wrong": ["a.jpg"]}, "Damaged in the cloud"),
                  ({"not_come": [{"file": "a.jpg", "why": "no"}]}, "1 can’t be downloaded"),
                  ({"problems": [{"file": "a.jpg", "why": "no"}]}, "1 can’t be uploaded"),
                  ({"ended": {"what": "verify", "kind": "unread", "text": "2 …"}}, "Not everything could be checked"),
                  ({"last_error": {"kind": "full", "text": "Full."}}, "The cloud is full"), ({"held": 300}, "300 gone from here"),
                  ({"error": {"kind": "state", "text": "Lost."}}, "The cloud’s record is lost")]
        s = {}
        for more, title in ladder:
            s.update(more)
            self.assertEqual(self.state(**s)["title"].replace("\xa0", " "), title)
        now = {"what": "upload", "done": 1, "of": 4, "bytes": 25, "all": 100}
        got = self.state(now, **s)
        self.assertEqual((got["title"], got["part"], got["tone"]), ("Uploading 3", 0.25, ""))

    def test_an_error_before_the_record_could_be_read(self):
        # Such a status has no counts at all
        got = self.js("W.state(a, b)", {"remote": "?", "error": {"kind": "setup", "text": "The settings can't be read."}})
        self.assertEqual((got["tone"], got["more"]), ("bad", "The settings can't be read."))

    def test_why_the_record_could_not_be_made_again(self):
        got = self.state(error={"kind": "state", "text": "It is missing."}, ended={"what": "rebuild", "kind": "unreachable", "text": "No answer."})
        self.assertIn("No answer.", got["more"])

    def test_what_waits_says_why(self):
        left = {"waiting": {"count": 2, "bytes": 1}}
        self.assertEqual([self.state(**left, **s)["note"] for s in ({}, {"hold": "offline"}, {"hold": "metered"}, {"auto": False, "hold": "metered"})],
                         ["Starts within 15 min", "Waiting to be online", "Waiting for Wi-Fi", "Uploading is off"])
        self.assertEqual(self.state(**left, every=30)["note"], "Starts within 30 min")

    def test_far(self):
        far = lambda **n: self.state({"what": "verify", "done": 0, "of": 0, "bytes": 0, "all": 0, **n})["part"]     # noqa: E731
        self.assertEqual((far(), far(of=4, done=1)), (-1, 0.25))

    def test_a_computer_that_only_looks(self):
        s = {"remote": "box:Photos", "reads": True, "writer": "desk", "auto": True, "hold": "", "ended": None, "none": False, "read": 5, "made": 4, "pictures": 0,
             "covered": [], "cloud": {"count": 1234, "bytes": 5e9}, "cached": {"count": 2, "bytes": 5e6}, "limit": 10e9}
        said = lambda **more: self.js("W.state(a, b)", {**s, **more})      # noqa: E731
        self.assertEqual((said()["title"], said()["tone"]), ("From desk", ""))
        self.assertIn("only looks at it", said()["more"])
        self.assertEqual(said(none=True)["title"], "Nothing to show yet")
        self.assertEqual(said(writer="")["title"], "From another computer")
        self.assertEqual(said(hold="metered")["note"], "Waiting for Wi-Fi")
        self.assertEqual(said(ended={"what": "refresh", "kind": "unreachable", "text": "No answer."})["tone"], "warn")
        facts = dict(self.js("W.facts(a, d => 'day ' + d)", s))
        self.assertEqual((facts["Written by"], facts["Last looked at"]), ("desk", "day 5"))
        self.assertEqual([t["file"] for t in self.js("W.troubles(a)", {**s, "covered": ["a.jpg"]})], ["a.jpg"])
        self.assertEqual(dict(self.js("W.facts(a, d => d)", {**WELL, "writer": "desk", "local": s["cloud"], "only_cloud": 0}))["Written by"], "desk (this computer)")
        self.assertEqual(dict(self.js("W.facts(a, d => d)", {**WELL, "writer": "laptop", "last_error": {"kind": "writer", "text": ""}, "local": s["cloud"], "only_cloud": 0}))["Written by"], "laptop")

    def test_freeing_up_space(self):
        room = lambda now=None, **s: self.js("W.room(a, b)", {**WELL, **s}, now)      # noqa: E731
        can = lambda r: (r["can"], r["on"], r["check"], r["value"])      # noqa: E731
        self.assertEqual(can(room()), (True, False, False, ""))
        self.assertEqual(can(room(verified=None)), (False, False, True, "Not yet"))
        self.assertIn("must check", room(verified=None)["note"])
        self.assertEqual(can(room({"what": "upload"}, verified=None)), (False, False, False, "Not yet"))        # one run at a time
        self.assertEqual(can(room({"what": "verify", "done": 1, "of": 3, "bytes": 0, "all": 0}, verified=None)), (False, False, False, "33 %"))
        self.assertEqual(can(room({"what": "verify", "done": 0, "of": 0, "bytes": 0, "all": 0}, verified=None))[3], "Checking")
        self.assertIn("everything", room(uploaded=None, verified=None)["note"])
        self.assertEqual(can(room(free=True, verified=None)), (True, True, False, ""))      # it can be turned off

    def test_where_it_is(self):
        where = lambda remote, place: self.js("W.where(a)", {"remote": remote, "place": place})      # noqa: E731
        self.assertEqual([where("storagebox:Library", "storagebox"), where("gd:", "drive"), where("odd:A", "alias"), where("safe:A", "crypt"), where("/mnt/a", "")],
                         ["Storage Box, folder Library", "Google Drive", "odd:A", "safe:A", "/mnt/a"])

    def test_sizes(self):
        self.assertEqual([self.js("W.size(a)", n) for n in (100e9, 1.5e12, 2e12, 4.2e9, 52e6)], ["100 GB", "1.5 TB", "2 TB", "4.2 GB", "52 MB"])


if __name__ == "__main__":
    unittest.main()
