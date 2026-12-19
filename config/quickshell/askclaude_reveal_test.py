#!/usr/bin/env python3
"""Ask Claude's answer coming in word by word (AskClaudeReveal.js, #5487): `.github/ci/check.py --test
config/quickshell/askclaude_reveal_test.py`. The words are cut from the Markdown source with nothing after the last,
and the newest fade in the HTML by their age: each gets its colour (the tag's around it, or the text's) with an alpha,
while tags, entities and a background colour are left alone.

The .js is QML's JavaScript, so it runs in Quickshell (offscreen), as askclaude_markdown_test.py does."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Reveal
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const cases = %s
            const out = { count: {}, cut: {}, fade: {}, alpha: {} }
            for (const [name, c] of Object.entries(cases.count)) out.count[name] = Reveal.count(c)
            for (const [name, c] of Object.entries(cases.cut)) out.cut[name] = Reveal.cut(c[0], c[1])
            for (const [name, c] of Object.entries(cases.fade)) out.fade[name] = Reveal.fade(c[0], c[1], c[2])
            for (const [name, c] of Object.entries(cases.alpha)) out.alpha[name] = Reveal.withAlpha(c[0], c[1])
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

CASES = {
    "count": {"empty": "", "spaces": "  \n ", "words": "Done. The **three** pictures\n\n- one"},
    "cut": {
        "none": ["Done. The three", 0],
        "first": ["Done. The three", 1],
        "two": ["Done.  The\n\nthree", 2],
        "all": ["Done. The three  ", 3],
        "past": ["Done. The three\n", 9],
        "bold_half": ["went to **Pictures/Web now**.", 3],
    },
    "fade": {
        "none": ["<p>One two</p>", "#c9bdd3", []],
        "last": ["<p>One two</p>", "#c9bdd3", [0.5]],
        "two": ["<p>One two three</p>", "#c9bdd3", [0, 1]],
        "tag_colour": ['<p>See <a href="x" style="color:#c071eb; text-decoration:none">the docs</a></p>', "#c9bdd3", [0.5, 0.5]],
        "after_tag": ['<p><b style="color:#e0bff2">bold</b> plain</p>', "#c9bdd3", [0.5, 0.5]],
        "background": ['<p style="background-color:#111111">code</p>', "#c9bdd3", [0.5]],
        "entity": ["<p>a &amp; b<br>c</p>", "#c9bdd3", [0.5, 0.5, 0.5]],
        "more_than_words": ["<p>one</p>", "#c9bdd3", [0.5, 0.5, 0.5]],
    },
    "alpha": {"half": ["#c9bdd3", 0.5], "own": ["#80c9bdd3", 0.5], "short": ["#abc", 1], "none": ["red", 0.5]},
}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class AskClaudeReveal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "AskClaudeReveal.js").as_uri(), json.dumps(CASES)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("AskClaudeReveal.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_count(self):
        self.assertEqual(self.out["count"], {"empty": 0, "spaces": 0, "words": 6})

    def test_cut_ends_at_a_word(self):
        cut = self.out["cut"]
        self.assertEqual(cut["none"], "")
        self.assertEqual(cut["first"], "Done.")
        self.assertEqual(cut["two"], "Done.  The")       # the space between kept, none after
        self.assertEqual(cut["all"], "Done. The three")
        self.assertEqual(cut["past"], "Done. The three")
        # Half a bold: AskClaudeMarkdown's ready() closes it, as it does a streamed answer's
        self.assertEqual(cut["bold_half"], "went to **Pictures/Web")

    def test_nothing_fading_is_left_alone(self):
        self.assertEqual(self.out["fade"]["none"], "<p>One two</p>")

    def test_the_newest_words_fade(self):
        fade = self.out["fade"]
        self.assertEqual(fade["last"], '<p>One <span style="color:#80c9bdd3">two</span></p>')
        # alphas[0] is the newest word, the last one
        self.assertEqual(fade["two"], '<p>One <span style="color:#ffc9bdd3">two</span> <span style="color:#00c9bdd3">three</span></p>')

    def test_a_word_keeps_its_tags_colour(self):
        fade = self.out["fade"]
        self.assertIn('<span style="color:#80c071eb">the</span> <span style="color:#80c071eb">docs</span>', fade["tag_colour"])
        # After the tag closes, the text's own again
        self.assertIn('<span style="color:#80e0bff2">bold</span></b> <span style="color:#80c9bdd3">plain</span>', fade["after_tag"])
        # A background colour isn't the text's
        self.assertIn('<span style="color:#80c9bdd3">code</span>', fade["background"])

    def test_tags_and_entities_stay_whole(self):
        fade = self.out["fade"]
        self.assertEqual(fade["entity"], '<p>a <span style="color:#80c9bdd3">&amp;</span> <span style="color:#80c9bdd3">b</span>'
                                         '<br><span style="color:#80c9bdd3">c</span></p>')
        self.assertEqual(fade["more_than_words"], '<p><span style="color:#80c9bdd3">one</span></p>')

    def test_alpha(self):
        alpha = self.out["alpha"]
        self.assertEqual(alpha["half"], "#80c9bdd3")
        self.assertEqual(alpha["own"], "#40c9bdd3")      # on top of the colour's own
        self.assertEqual(alpha["short"], "#ffaabbcc")
        self.assertIsNone(alpha["none"])                # a named colour: the word isn't wrapped


if __name__ == "__main__":
    unittest.main()
