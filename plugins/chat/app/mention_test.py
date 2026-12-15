#!/usr/bin/env python3
"""@ + a name's start (#5226, Mention.js): what the field offers, what a pick writes, and the line sent: an "@nick" of
someone here loses its @ ("nick: " at the start, the bare nick elsewhere), anything else stays. Mention.js is QML's
JavaScript (.pragma library); it runs here in node, its pragma line left out.

    .github/ci/check.py --test plugins/chat/app/mention_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "Mention.js"
NICKS = ["jari", "jari_", "otso", "[Ärrä]", "nova[m]", "back\\slash", "Aurora"]


def run(expr):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + expr + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True).stdout)


def rewrite(texts):
    return run(json.dumps(texts) + ".map(t => rewrite(t, " + json.dumps(NICKS) + "))")


@unittest.skipUnless(NODE, "needs node")
class Rewrite(unittest.TestCase):
    def check(self, cases):
        self.assertEqual(rewrite(list(cases)), list(cases.values()))

    def test_at_the_start_it_is_nick_colon(self):
        self.check({"@jari hi": "jari: hi", "@jari": "jari:", "@JARI hi": "jari: hi", "@jari: hi": "jari: hi",
                    "@jari, hi": "jari, hi", "first\n@otso there": "first\notso: there"})

    def test_elsewhere_it_is_the_bare_nick(self):
        self.check({"ask @jari about it": "ask jari about it", "thanks @otso!": "thanks otso!",
                    "(@aurora)": "(Aurora)", "@jari and @otso": "jari: and otso"})

    def test_the_longest_name_that_fits(self):
        self.check({"hi @jari_ there": "hi jari_ there", "hi @jari there": "hi jari there"})

    def test_a_nick_not_here_stays(self):
        self.check({"@home now": "@home now", "hi @jar": "hi @jar", "@jarix hi": "@jarix hi", "@": "@", "a @ b": "a @ b"})

    def test_an_address_stays(self):
        self.check({"mail jari@feature.example": "mail jari@feature.example", "x@jari": "x@jari", "@@jari": "@@jari"})

    def test_a_link_or_handle_stays(self):
        # #5226's review: an @ after / . or : is a link's, and @jari@elsewhere a handle on another server
        self.check({"see https://mastodon.social/@jari": "see https://mastodon.social/@jari",
                    "@jari@mastodon.social hi": "@jari@mastodon.social hi", "x.@otso": "x.@otso", "a:@otso": "a:@otso"})

    def test_irc_characters_in_a_nick(self):
        self.check({"@[Ärrä] moi": "[Ärrä]: moi", "hi @nova[m]": "hi nova[m]", "@back\\slash hi": "back\\slash: hi",
                    "cc @back\\slash.": "cc back\\slash."})


@unittest.skipUnless(NODE, "needs node")
class Typing(unittest.TestCase):
    def test_query_finds_the_at_before_the_cursor(self):
        cases = [["@ja", 3], ["hi @ja", 6], ["hi @", 4], ["mail a@b", 8], ["hi ja", 5], ["@ja x", 5], ["@[Är", 4]]
        self.assertEqual(run(json.dumps(cases) + ".map(c => query(c[0], c[1]))"),
                         [{"start": 0, "prefix": "ja"}, {"start": 3, "prefix": "ja"}, {"start": 3, "prefix": ""},
                          None, None, None, {"start": 0, "prefix": "[Är"}])

    def test_pick_writes_it_the_irc_way(self):
        cases = [["@ja", 0, 3], ["hi @ja", 3, 6], ["@ja there", 0, 3], ["hi @ja, ok", 3, 6], ["@jaxx", 0, 3]]
        self.assertEqual(run(json.dumps(cases) + ".map(c => pick(c[0], c[1], c[2], 'jari'))"),
                         [{"text": "jari: ", "cursor": 6}, {"text": "hi jari ", "cursor": 8},
                          {"text": "jari: there", "cursor": 5}, {"text": "hi jari, ok", "cursor": 7},
                          {"text": "jari: ", "cursor": 6}])

    def test_candidates_here_then_latest_then_name_not_oneself(self):
        people = [{"nick": "jaana", "here": True}, {"nick": "Jari", "here": True, "self": True},
                  {"nick": "jarmo", "here": False}, {"nick": "jake", "here": True}, {"nick": "jallu", "here": True},
                  {"nick": "otso", "here": True}]
        spoke = {"jallu": 2000, "jaana": 1000}
        self.assertEqual(run("candidates(" + json.dumps(people) + ", 'JA', " + json.dumps(spoke) + ", 'jari', 6)"),
                         ["jallu", "jaana", "jake", "jarmo"])
        self.assertEqual(run("candidates(" + json.dumps(people) + ", '', {}, 'jari', 2)"), ["jaana", "jake"])

    def test_address_from_the_menu_puts_the_cursor_after_it(self):
        # #5227: Mention from a name's menu; the cursor at the end, after what was written already
        cases = ["", "hello", "  hello", "jari: hi", "Jari, hi", "jari_: hi", "@jari hi"]
        self.assertEqual(run(json.dumps(cases) + ".map(t => address(t, 'jari'))"),
                         [{"text": "jari: ", "cursor": 6}, {"text": "jari: hello", "cursor": 11},
                          {"text": "jari: hello", "cursor": 11}, {"text": "jari: hi", "cursor": 8},
                          {"text": "Jari, hi", "cursor": 8}, {"text": "jari: jari_: hi", "cursor": 15},
                          {"text": "jari: @jari hi", "cursor": 14}])


if __name__ == "__main__":
    unittest.main()
