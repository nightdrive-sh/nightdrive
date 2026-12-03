#!/usr/bin/env python3
"""The lines' height in rich text (LineHeight.js, #4344): AppText's Markdown and Mail's and Inbox's message text get
CSS line-height in each block's own style, as Qt reads it there and a nested block doesn't inherit it. Each case is
the HTML given and what it becomes; then a TextEdit shows a mail's lines at 1.35 as tall as Notes' reading view.

LineHeight.js is QML's JavaScript, so it runs in Quickshell (offscreen), as markdown_test.py runs Markdown.js."""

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
import "%s" as LineHeight
ShellRoot {
    TextEdit { id: plain; width: 300; textFormat: TextEdit.RichText; font.pixelSize: 15; text: "a<br>b<br>c<br>d" }
    TextEdit { id: roomy; width: 300; textFormat: TextEdit.RichText; font.pixelSize: 15
               text: LineHeight.whole("<table><tr><td>a<br>b<br>c<br>d</td></tr></table>", LineHeight.READ) }
    Timer {
        running: true; interval: 200
        onTriggered: {
            const out = {}
            for (const [name, c] of Object.entries(%s))
                out[name] = c.whole ? LineHeight.whole(c.html, c.h) : LineHeight.styled(c.html, c.h)
            out.heights = [plain.implicitHeight, roomy.implicitHeight]
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

S = 'style="line-height:135%;'
# name: (whole, h, html, after)
CASES = {
    "own_p": (False, 1.35, "<p>a</p>", "<p " + S + '">a</p>'),
    "own_keeps_style": (False, 1.35, '<li style="color:red">a</li>', "<li " + S + 'color:red">a</li>'),
    "own_not_div": (False, 1.35, "<div>a</div>", "<div>a</div>"),
    "own_not_pre": (False, 1.35, "<pre>a</pre>", "<pre>a</pre>"),
    "one_adds_nothing": (False, 1, "<p>a</p>", "<p>a</p>"),
    "whole_plain": (True, 1.35, "a<br>b", "<div " + S + '">a<br>b</div>'),
    "whole_blocks": (True, 1.35, '<div class="x"><td>a</td><pre>b</pre></div>',
                     "<div " + S + '"><div style="line-height:135%;" class="x"><td ' + S + '">a</td><pre '
                     + S + '">b</pre></div></div>'),
    "whole_quote_style": (True, 1.35, "<p class=a style='margin:0'>a</p>",
                          "<div " + S + "\"><p class=a style='line-height:135%;margin:0'>a</p></div>"),
    "whole_not_span": (True, 1.35, "<span>a</span>", "<div " + S + '"><span>a</span></div>'),
}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class LineHeight(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases = {name: {"whole": w, "h": h, "html": html} for name, (w, h, html, _) in CASES.items()}
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "LineHeight.js").as_uri(), json.dumps(cases)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("LineHeight.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_cases(self):
        for name, (_, _, _, after) in CASES.items():
            with self.subTest(name):
                self.assertEqual(self.out[name], after)

    def test_lines_taller(self):
        # A table's cell is the case a wrapping div alone misses: its four lines must still come out ~1.35 as tall
        plain, roomy = self.out["heights"]
        self.assertGreater(roomy / plain, 1.25)


if __name__ == "__main__":
    unittest.main()
