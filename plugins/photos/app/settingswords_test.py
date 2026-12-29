#!/usr/bin/env python3
"""SettingsWords.js: what Settings' Overview says first, its numbers and bars, and what a limit would mean. Run in node, as the QML engine
would run it (#6259)"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
G = 10**9
CLOUD = {"remote": "box:Photos", "every": 15, "auto": True, "hold": "", "held": 0, "last_error": None, "problems": [], "wrong": [], "not_come": [], "ended": None,
         "waiting": {"count": 0, "bytes": 0}, "cloud": {"count": 1234, "bytes": 700 * G}, "cloud_not_photos": {"count": 9, "bytes": 500 * G},
         "here": {"count": 1234, "bytes": 700 * G}, "not_photos": {"count": 9, "bytes": 500 * G}, "only_cloud": 0, "only_cloud_bytes": 0,
         "free": False, "limit": 100 * G, "uploaded": 1, "verified": 1}
APPLE = {"signed": "yes", "account": "me@example.com", "setUp": True, "since": None, "auto": True, "last": {"at": 5, "photos": 2}, "fetched": 7, "failed": [],
         "trouble": None, "hold": ""}
OUT = {**APPLE, "signed": "no", "setUp": False, "last": None, "fetched": 0}
READS = {"remote": "box:Photos", "reads": True, "writer": "desk", "every": 15, "auto": True, "hold": "", "ended": None, "none": False, "read": 5, "limit": 10 * G,
         "cloud": {"count": 9, "bytes": 5 * G}, "cached": {"count": 2, "bytes": 5 * 10**6}}


@unittest.skipUnless(shutil.which("node"), "needs node")
class SettingsWords(unittest.TestCase):
    def js(self, expression, cloud=None, apple=None):
        def code(name):
            return "\n".join(line for line in (HERE / name).read_text().splitlines() if not line.startswith("."))
        run = (f"const Words = (() => {{ {code('Words.js')}\nreturn {{ size, number, photos }} }})()\n"
               f"const CloudWords = (() => {{ {code('CloudWords.js')}\nreturn {{ size, files, photos, state, HOLDS }} }})()\n"
               f"const ICloudWords = (() => {{ {code('ICloudWords.js')}\nreturn {{ state, last }} }})()\n"
               f"const W = (() => {{ {code('SettingsWords.js')}\nreturn {{ first, tiles, bars, limit, split }} }})()\n"
               f"const [s, i] = {json.dumps([cloud, apple])}, c = CloudWords.state(s, null), a = ICloudWords.state(i, null), day = d => 'day ' + d\n"
               f"console.log(JSON.stringify({expression}))")
        r = subprocess.run(["node", "-"], input=run, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def first(self, cloud, apple):
        got = self.js("W.first(s, c, i, a, day)", cloud, apple)
        return got["page"], got["title"]

    def test_the_worst_is_said_first(self):
        full, again = {**CLOUD, "last_error": {"kind": "full", "text": "Full."}}, {**APPLE, "signed": "expired"}
        self.assertEqual(self.first(CLOUD, APPLE), ("cloud", "Up to date"))
        self.assertEqual(self.first(full, again), ("cloud", "The cloud is full"))
        self.assertEqual(self.first(CLOUD, again), ("icloud", "Sign in to iCloud again"))
        self.assertEqual(self.first({"remote": None}, APPLE), ("icloud", "Up to date"))
        self.assertEqual(self.first({"remote": None}, OUT), ("", "Only on this computer"))
        self.assertEqual(self.first(None, None), ("", "Only on this computer"))

    def test_when_it_was_last(self):
        self.assertIn("Last upload: day 1.", self.js("W.first(s, c, i, a, day)", CLOUD, APPLE)["text"])
        self.assertIn("Last checked day 5.", self.js("W.first(s, c, i, a, day)", None, APPLE)["text"])

    def tiles(self, cloud, apple):
        return {t["page"]: (t["number"], t["unit"], t["note"]) for t in self.js("W.tiles(s, c, i, a, false, 12, day)", cloud, apple)}

    def test_the_numbers(self):
        self.assertEqual(self.tiles(CLOUD, APPLE), {"icloud": ("7", "photos", "Checked day 5"), "cloud": ("700", "GB", "1\u202f234 files"), "room": ("700", "GB", "Everything is here")})
        self.assertEqual(self.tiles({"remote": None}, OUT), {"icloud": ("Off", "", "Not signed in"), "cloud": ("Off", "", "Not set up"), "room": ("12", "photos", "")})
        self.assertEqual(self.tiles({**CLOUD, "waiting": {"count": 3, "bytes": 1}}, APPLE)["cloud"][2], "3 to upload")
        self.assertEqual(self.tiles({**CLOUD, "free": True}, APPLE)["room"][2], "Limit 100 GB")
        self.assertEqual(self.tiles(READS, OUT), {"cloud": ("5", "GB", "9 files"), "room": ("5", "MB", "Photos you have opened")})
        # Such a status has no counts at all
        self.assertEqual(self.tiles({"remote": "box:Photos", "error": {"kind": "state", "text": "Lost."}}, APPLE)["cloud"][0], "?")

    def test_the_bars_are_of_one_scale(self):
        bars = self.js("W.bars(s, '')", {**CLOUD, "here": {"count": 1, "bytes": 600 * G}, "only_cloud": 9, "only_cloud_bytes": 100 * G})
        self.assertEqual(bars["all"], 700 * G)
        self.assertEqual([[(p["look"], p["value"] / G) for p in r["parts"]] for r in bars["rows"]],
                         [[("quiet", 500), ("main", 200), ("next", 0)], [("quiet", 500), ("main", 100), ("ghost", 100)]])
        self.assertEqual([k for k, _ in bars["keys"]], ["quiet", "main", "ghost"])
        self.assertIsNone(self.js("W.bars(s, '')", {"remote": None}))
        self.assertIsNone(self.js("W.bars(s, '')", READS))
        self.assertIsNone(self.js("W.bars(s, '')", {"remote": "?", "error": {"kind": "setup", "text": ""}}))

    def test_the_limit_proposed_can_be_met(self):
        limit = lambda **s: self.js("W.limit(s)", {**CLOUD, **s})      # noqa: E731
        self.assertEqual(limit(), 600 * G)                           # 100 GB is under what always stays
        self.assertEqual(limit(limit=650 * G), 650 * G)
        self.assertEqual(limit(free=True), 100 * G)                  # the user's own
        self.assertEqual(limit(limit=1000, not_photos={"count": 0, "bytes": 0}), 1000)

    def test_what_a_limit_would_mean(self):
        split = lambda n, **s: self.js(f"W.split(s, {n * G})", {**CLOUD, **s})      # noqa: E731
        self.assertEqual(split(600), {"fixed": 500 * G, "stay": 100 * G, "go": 100 * G, "low": False, "now": True})
        self.assertEqual(split(100), {"fixed": 500 * G, "stay": 0, "go": 200 * G, "low": True, "now": True})
        self.assertEqual(split(600, here={"count": 1, "bytes": 600 * G}, only_cloud_bytes=100 * G), {"fixed": 500 * G, "stay": 100 * G, "go": 100 * G, "low": False, "now": False})


if __name__ == "__main__":
    unittest.main()
