#!/usr/bin/env python3
"""The floating bar's formats in the kit's Markdown editor (ListEdit.js: heading, lines, code; MarkdownFormatBar.qml, #4090): each case is the
text with the selection marked by [ and ], and the text and selection the button leaves. The changes are made here in
order, as MarkdownHelp.apply makes them in the TextEdit, so a change in the wrong order shows as a wrong text.

ListEdit.js is QML's JavaScript, so it runs in Quickshell (offscreen), as markdown_test.py runs Markdown.js."""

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
import "%s" as ListEdit
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const out = {}
            for (const [name, c] of Object.entries(%s)) {
                const r = c.kind === "heading" ? ListEdit.heading(c.text, c.from, c.to)
                        : c.kind === "code" ? ListEdit.code(c.text, c.from, c.to)
                        : ListEdit.lines(c.text, c.from, c.to, c.kind)
                out[name] = r
            }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

# name: (kind, text with «selection», the text and selection after)
CASES = {
    "heading_on": ("heading", "Title\n\nsome «words» here", "Title\n\n# some «words» here"),
    "heading_smaller": ("heading", "# «Plan»", "## «Plan»"),
    "heading_third": ("heading", "## «Plan»", "### «Plan»"),
    "heading_off": ("heading", "### «Plan»", "«Plan»"),
    "heading_from_line_start": ("heading", "«Plan»", "# «Plan»"),
    "heading_lines": ("heading", "«one\n\ntwo»", "# «one\n\n# two»"),
    "bullet_on": ("bullet", "«milk\neggs»", "- «milk\n- eggs»"),
    "bullet_off": ("bullet", "- «milk\n- eggs»", "«milk\neggs»"),
    "bullet_from_numbers": ("bullet", "1. «milk\n2. eggs»", "- «milk\n- eggs»"),
    "number_on": ("number", "«a\nb\nc»", "1. «a\n2. b\n3. c»"),
    "number_keeps_indent": ("number", "- «a\n  - b»", "1. «a\n  2. b»"),
    "task_on": ("task", "- «milk»", "- [ ] «milk»"),
    "task_off_ticked": ("task", "- [x] «milk»", "«milk»"),
    "task_mixed_on": ("task", "- [ ] «a\nb»", "- [ ] «a\n- [ ] b»"),
    "quote_on": ("quote", "«said\n\nthis»", "> «said\n\n> this»"),
    "quote_off": ("quote", "> «said»", "«said»"),
    "whole_lines": ("bullet", "«a\nb\n»c", "- «a\n- b\n»c"),
    "blank_line": ("bullet", "a\n«»\nb", "a\n- «»\nb"),
    # #4775: an empty first line is its own line (left alone, as blank lines are), not the next one
    "blank_first_line": ("heading", "«»\n- a\nb", "«»\n- a\nb"),
    "code_inline": ("code", "run «ls» now", "run `«ls»` now"),
    "code_inline_off": ("code", "run `«ls»` now", "run «ls» now"),
    "code_block": ("code", "a\n«x = 1\ny = 2»\nb", "a\n```\n«x = 1\ny = 2»\n```\nb"),
    "code_block_off": ("code", "a\n```\n«x = 1\ny = 2»\n```\nb", "a\n«x = 1\ny = 2»\nb"),
    "code_block_at_end": ("code", "«x\ny»", "```\n«x\ny»\n```"),
}


def parse(marked):
    start, end = marked.index("«"), marked.index("»")
    return marked[:start] + marked[start + 1:end] + marked[end + 1:], start, end - 1


def apply(text, changes):
    for at, what in changes:
        text = text[:at] + what + text[at:] if isinstance(what, str) else text[:at] + text[at - what:]
    return text


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Formats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases = {}
        for name, (kind, before, _) in CASES.items():
            text, start, end = parse(before)
            cases[name] = {"kind": kind, "text": text, "from": start, "to": end}
        cls.cases = cases
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "ListEdit.js").as_uri(), json.dumps(cases)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("ListEdit.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_cases(self):
        for name, (_, _, after) in CASES.items():
            with self.subTest(name):
                r = self.out[name]
                text = apply(self.cases[name]["text"], r["changes"])
                a, b = r["select"]
                self.assertEqual(text[:a] + "«" + text[a:b] + "»" + text[b:], after)


if __name__ == "__main__":
    unittest.main()
