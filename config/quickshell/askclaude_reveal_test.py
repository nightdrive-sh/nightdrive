#!/usr/bin/env python3
"""Ask Claude's answer coming in a line at a time (AskClaudeReveal.js, #5579; word by word before, #5487):
`.github/ci/check.py --test config/quickshell/askclaude_reveal_test.py`. The blocks are counted (a paragraph's lines one),
a line still being written only once it ends, and the text is cut after a whole block with nothing after it.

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
            const out = { count: {}, cut: {} }
            for (const [name, c] of Object.entries(cases.count)) out.count[name] = Reveal.count(c[0], c[1])
            for (const [name, c] of Object.entries(cases.cut)) out.cut[name] = Reveal.cut(c[0], c[1])
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

CASES = {
    "count": {
        "empty": ["", False],
        "spaces": ["  \n ", False],
        "lines": ["Done.\n\n- one\n- two", False],
        "half": ["Done.\n\n- one\n- tw", True],
        "ended": ["Done.\n\n- one\n", True],
        "blank_tail": ["Done.\n  ", True],
        "soft_break": ["One\ngoes on\n\nTwo\n===\n- a\n- b\n```\nx\ny\n```\n| a |\n| b |", False],
    },
    "cut": {
        "none": ["Done.\n\nMore", 0],
        "first": ["Done.\n\nMore", 1],
        "two": ["  \nDone.\n\n- one  \n- two", 2],
        "past": ["Done.\nMore\n\n", 9],
        "code": ["```\na\nb\n```", 2],
        "paragraph": ["One\ngoes on\n\nTwo", 1],
    },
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
        self.assertEqual(self.out["count"], {"empty": 0, "spaces": 0, "lines": 3, "half": 2, "ended": 2, "blank_tail": 1,
                                             # a paragraph's soft break and underline go with it; a list's, code's and
                                             # table's lines are blocks of their own
                                             "soft_break": 10})

    def test_cut_ends_after_a_whole_line(self):
        cut = self.out["cut"]
        self.assertEqual(cut["none"], "")
        self.assertEqual(cut["first"], "Done.")
        self.assertEqual(cut["two"], "  \nDone.\n\n- one")      # blank lines before kept, the spaces after not
        self.assertEqual(cut["past"], "Done.\nMore")
        # Half a code block: AskClaudeMarkdown's ready() closes it, as it does a streamed answer's
        self.assertEqual(cut["code"], "```\na")
        self.assertEqual(cut["paragraph"], "One\ngoes on")


if __name__ == "__main__":
    unittest.main()
