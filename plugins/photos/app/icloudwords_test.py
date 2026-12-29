#!/usr/bin/env python3
"""ICloudWords.js: how fetching from iCloud stands, in words, and what of it the sidebar says. Run in node, as the QML engine would run it (#6224)"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
WELL = {"signed": "yes", "account": "me@example.com", "installed": True, "setUp": True, "since": "2026-12-27", "auto": True, "running": None,
        "last": {"at": 1, "photos": 2, "known": 0, "bytes": 5}, "fetched": 7, "failed": [], "trouble": None, "hold": ""}


@unittest.skipUnless(shutil.which("node"), "needs node")
class ICloudWords(unittest.TestCase):
    def js(self, expression, *args):
        def code(name):
            return "\n".join(line for line in (HERE / name).read_text().splitlines() if not line.startswith("."))
        run = (f"const Words = (() => {{ {code('Words.js')}\nreturn {{ size, number, photos }} }})()\n"
               f"const CloudWords = (() => {{ {code('CloudWords.js')}\nreturn {{ size, HOLDS }} }})()\n"
               f"const W = (() => {{ {code('ICloudWords.js')}\nreturn {{ state, row, looked, last, fetched, every }} }})()\n"
               f"const [a, b] = {json.dumps([*args, None, None][:2])}\nconsole.log(JSON.stringify({expression}))")
        r = subprocess.run(["node", "-"], input=run, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def state(self, now=None, **other):
        return self.js("W.state(a, b)", {**WELL, **other}, now)

    def row(self, now=None, **other):
        return self.js("W.row(a, b)", {**WELL, **other}, now)

    def test_nothing_before_it_is_used(self):
        self.assertIsNone(self.js("W.state(a, b)"))
        self.assertIsNone(self.state(signed="no", setUp=False))

    def test_the_worst_comes_first(self):
        ladder = [({}, "Up to date"), ({"hold": "metered"}, "Waiting for Wi-Fi"), ({"auto": False}, "Downloading is off"), ({"failed": [{"file": "a", "why": "no"}]}, "1 photo can’t be downloaded"),
                  ({"trouble": {"kind": "full", "text": "Full."}}, "This computer’s disk is full"), ({"signed": "expired"}, "Sign in to iCloud again")]
        s = {}
        for more, title in ladder:
            s.update(more)
            self.assertEqual(self.state(**s)["title"], title)
        self.assertEqual(self.state({"what": "auto"}, **s)["title"], "Downloading from iCloud")

    def test_the_sidebar_says_only_what_matters(self):
        self.assertIsNone(self.row())
        self.assertIsNone(self.row(hold="offline"))
        self.assertIsNone(self.row({"what": "auto"}))                       # the timer's look, with nothing found
        self.assertIsNone(self.row({"what": "look", "done": 9, "bytes": 9}))
        self.assertIsNone(self.row(signed="no"))                            # signed out by the user
        self.assertEqual(self.row({"what": "auto", "done": 3, "bytes": 4e6})["note"], "3 photos  ·  4 MB")
        self.assertEqual(self.row(signed="expired")["tone"], "warn")
        self.assertEqual(self.row(trouble={"kind": "denied", "text": "No."})["tone"], "bad")

    def test_trouble_says_whether_it_is_tried_again(self):
        t = {"trouble": {"kind": "network", "text": "iCloud can't be reached."}}
        self.assertIn("tries again", self.state(**t)["more"])
        self.assertNotIn("tries again", self.state(auto=False, **t)["more"])

    def test_what_came_of_a_fetch(self):
        def got(**other):
            return self.js("W.fetched(a)", {**WELL, "failed": [], "trouble": None, **other})
        self.assertEqual(got(last={"photos": 0}), {"text": "Nothing new in iCloud", "bad": False})
        self.assertEqual(got(last={"photos": 1}), {"text": "1 photo downloaded from iCloud", "bad": False})
        self.assertEqual(got(last={"photos": 2}, failed=[{}]), {"text": "2 photos downloaded from iCloud, 1 photo can’t be downloaded", "bad": True})
        self.assertEqual(got(trouble={"kind": "apple", "text": "No."}), {"text": "No.", "bad": True})
        self.assertEqual(got(trouble={"kind": "apple", "text": "No."}, came=4)["text"], "4 photos downloaded from iCloud. No.")
        self.assertTrue(got(signed="expired")["signIn"])

    def test_how_often(self):
        self.assertEqual([self.js("W.every(a)", n) for n in (15, 30, 60)], ["every 15 minutes", "every 30 minutes", "once an hour"])

    def test_what_a_look_found(self):
        got = self.js("W.looked(a)", {"photos": 1200, "bytes": 45e9, "known": 1, "free": 500e9})
        self.assertEqual((got["text"].replace("\u202f", " "), got["short"]), ("1 200 photos to download (45 GB). 1 is already on this computer. You have 500 GB of free space.", False))
        self.assertTrue(self.js("W.looked(a)", {"photos": 1, "bytes": 9e9, "known": 0, "free": 10e9})["short"])
        self.assertFalse(self.js("W.looked(a)", {"photos": 0, "bytes": 0, "known": 3, "free": 1})["short"])

    def test_the_last_time(self):
        self.assertEqual(self.js("W.last(a, d => 'day ' + d)", WELL), "Last checked day 1. 7 photos downloaded so far.")
        self.assertEqual(self.js("W.last(a, d => d)", {**WELL, "last": None}), "")


if __name__ == "__main__":
    unittest.main()
