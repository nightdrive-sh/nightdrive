#!/usr/bin/env python3
"""Your notes' words in Mail's search (notes.js, #5670): which words of the query a note answers, and what stays as
notmuch's. Run with `.github/ci/check.py --test plugins/mail/app/notes_test.py`."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
NODE = shutil.which("node")
RUN = """
const fs = require("fs")
const N = new Function(fs.readFileSync(process.argv[1], "utf8").replace(".pragma library", "") + "; return { query, stops }")()
const ask = JSON.parse(fs.readFileSync(0, "utf8"))
console.log(JSON.stringify({ q: ask.queries.map(q => N.query(q, ask.notes, id => "id:" + id)),
    stops: N.stops([{ id: "a" }, { id: "b" }], m => ask.notes.filter(n => n.message === m)) }))
"""
NOTES = [{"id": "1", "message": "a", "text": "Maksettu 22.12. kortilla"}, {"id": "2", "message": "b", "text": "Kysy Äidiltä: ei ole maksettu"}]

CASES = {
    "": "",
    "invoice": "invoice",
    "kortilla": "(kortilla or id:a)",
    "MAKS": "(MAKS or id:b or id:a)",               # from a word's start, the newest note first
    "settu": "settu",
    "maksettu*": "(maksettu* or id:b or id:a)",
    "äidiltä": "(äidiltä or id:b)",
    "22.12.": "(22.12. or id:a)",
    "matti kortilla": "matti (kortilla or id:a)",
    "from:kysy kysy": "from:kysy (kysy or id:b)",
    'subject:"kysy ei" kysy': 'subject:"kysy ei" (kysy or id:b)',
    "subject:(kysy or ei) kysy": "subject:(kysy or ei) (kysy or id:b)",
    "path:/kysy ei/ kysy": "path:/kysy ei/ (kysy or id:b)",
    '"ei ole"': '("ei ole" or id:b)',
    '"ei ol"': '"ei ol"',
    '"ole ei"': '"ole ei"',
    '"ei ole': '"ei ole',                            # not closed yet
    "not kysy": "not (kysy or id:b)",
    "(kysy or lasku) and tag:inbox": "((kysy or id:b) or lasku) and tag:inbox",
    "-kysy": "-kysy",
    "kysy near ei": "kysy near ei",
    "kysy ADJ/3 ei": "kysy ADJ/3 ei",
    "*": "*",
    "thread:0000000000000005": "thread:0000000000000005",
}


@unittest.skipUnless(NODE, "needs node")
class Query(unittest.TestCase):
    def ask(self, queries, notes):
        r = subprocess.run([NODE, "-e", RUN, HERE / "notes.js"], input=json.dumps({"queries": queries, "notes": notes}),
                           capture_output=True, text=True, check=True)
        return json.loads(r.stdout)

    def test_words(self):
        for (q, want), got in zip(CASES.items(), self.ask(list(CASES), NOTES)["q"]):
            with self.subTest(q):
                self.assertEqual(got, want)

    def test_without_notes_nothing_changes(self):
        self.assertEqual(self.ask(list(CASES), [])["q"], list(CASES))

    def test_many_notes(self):
        got, = self.ask(["a"], [{"id": str(i), "message": f"m{i}", "text": "a"} for i in range(1000)])["q"]
        self.assertEqual(got.count("id:"), 300)

    def test_stops(self):
        self.assertEqual(self.ask([], NOTES)["stops"], [{"message": "a", "note": ""}, {"message": "a", "note": "1"},
                                                        {"message": "b", "note": ""}, {"message": "b", "note": "2"}])


if __name__ == "__main__":
    unittest.main()
