#!/usr/bin/env python3
"""What a word finds in the project look's icon picker (IconSearch.js, under Node, #4814): any of the font's icons,
the usual ones first with an empty search, the best fits first, an old name finding its icon, and fast enough to run
on every key over all ~1900."""

import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(HERE, "kit")      # the picker is the apps' kit's (#5068); the icons offered first are a project's
SEARCH = os.path.join(KIT, "IconSearch.js")
WORDS = os.path.join(KIT, "icon-words.json")
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import look  # noqa: E402

NODE = shutil.which("node")

# The library as Node runs it, the .pragma line taken off: each query on stdin comes back as the names it finds, and
# how long the slowest one took over the whole list
RUN = """
const fs = require("fs")
const src = fs.readFileSync(process.argv[1], "utf8").replace(".pragma library", "")
const S = new Function(src + "; return { entries, filter }")()
const data = JSON.parse(fs.readFileSync(process.argv[2], "utf8"))
const ask = JSON.parse(fs.readFileSync(0, "utf8"))
const list = S.entries(data, ask.suggested)
let slowest = 0
const found = {}
for (const q of ask.queries) {
    const t = process.hrtime.bigint()
    found[q] = S.filter(list, q)
    slowest = Math.max(slowest, Number(process.hrtime.bigint() - t) / 1e6)
}
console.log(JSON.stringify({ found, slowest }))
"""


@unittest.skipUnless(NODE, "needs node")
class Search(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.queries = ["", "  ", "ship", "email", "mail", "shopping cart", "shopping-cart", "album", "SHIP",
                       "xyzzy", "boat sail", "s", "e"]
        out = subprocess.run([NODE, "-e", RUN, SEARCH, WORDS], check=True, capture_output=True, text=True,
                             input=json.dumps({"suggested": look.ICONS, "queries": cls.queries}))
        cls.out = json.loads(out.stdout)
        cls.found = cls.out["found"]
        with open(WORDS, encoding="utf-8") as f:
            cls.names = [i[0] for i in json.load(f)["icons"]]

    def test_empty_is_the_usual_then_every_other_by_name(self):
        every = self.found[""]
        self.assertEqual(every[:len(look.ICONS)], look.ICONS)
        rest = every[len(look.ICONS):]
        self.assertEqual(rest, sorted(rest))
        self.assertEqual(sorted(every), sorted(self.names))      # each icon once
        self.assertEqual(self.found["  "], every)

    def test_a_word_finds_by_name_and_by_lucide_tags(self):
        ship = self.found["ship"]
        self.assertEqual(ship[0], "ship")
        self.assertIn("sailboat", ship)          # by its tags only
        self.assertIn("anchor", ship)
        self.assertEqual(self.found["SHIP"], ship)

    def test_best_fits_first(self):
        email = self.found["email"]
        self.assertIn("voicemail", email)        # holds the letters
        self.assertLess(email.index("mail"), email.index("voicemail"))
        self.assertEqual(self.found["mail"][0], "mail")      # one of the usual ones, an exact name

    def test_every_word_must_fit_and_a_name_s_parts_count(self):
        self.assertEqual(self.found["shopping cart"][0], "shopping-cart")
        self.assertEqual(self.found["shopping-cart"], self.found["shopping cart"])
        self.assertIn("sailboat", self.found["boat sail"])
        self.assertNotIn("anchor", self.found["boat sail"])

    def test_an_old_name_finds_its_icon(self):
        self.assertIn("square-bookmark", self.found["album"])

    def test_nothing_found(self):
        self.assertEqual(self.found["xyzzy"], [])

    def test_fast_over_every_icon(self):
        # One letter matches most of the list: the slowest search. Generous for a busy CI machine
        self.assertLess(self.out["slowest"], 100)


if __name__ == "__main__":
    unittest.main()
