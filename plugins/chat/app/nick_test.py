#!/usr/bin/env python3
"""A person's mark's two letters (#5206, Nick.js initials): two words' first letters, else a name's first two. Nick.js
is QML's JavaScript (.pragma library); it runs here in node, its pragma line left out.

    .github/ci/check.py --test plugins/chat/app/nick_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "Nick.js"


def initials(names):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + json.dumps(names) + ".map(initials)))\n",
                        encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True).stdout)


@unittest.skipUnless(NODE, "needs node")
class Initials(unittest.TestCase):
    def check(self, cases):
        self.assertEqual(initials(list(cases)), list(cases.values()))

    def test_one_word_gives_its_first_two(self):
        self.check({"jvoisin": "JV", "otso": "OT", "nova_": "NO", "x": "X"})

    def test_two_words_give_their_first_letters(self):
        self.check({"JamesCalligeros": "JC", "juniper_k": "JK", "ChanServ": "CS", "jari-lehtinen": "JL",
                    "aurora|away": "AA"})

    def test_a_bridge_tag_and_irc_characters_are_left_out(self):
        self.check({"JamesCalligeros[m]": "JC", "[Ärrä]": "ÄR", "_otso_": "OT", "^^": "^"})

    def test_capitals_in_a_row_are_one_word(self):
        self.check({"NASA": "NA", "IRCop": "IR"})


if __name__ == "__main__":
    unittest.main()
