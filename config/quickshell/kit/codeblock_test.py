#!/usr/bin/env python3
"""A fenced block's text without the indent its list gave it (CodeBlock.js, #6216), in the reading view (Markdown.js) and
as Claude's reply shows and copies it (ClaudeReply.qml's parts). They are QML, so they run in Quickshell (offscreen).
Companion's page uses the same file (config/companion/lib/webmarkdown_test.py).

    .github/ci/check.py --test config/quickshell/kit/codeblock_test.py
"""

import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# name: (Markdown, its one block's text)
CASES = {
    "numbered": ("1. Run:\n\n   ```bash\n   sudo dnf upgrade\n   ```\n2. Then", "sudo dnf upgrade"),
    "bullet": ("- Run:\n  ~~~\n  a\n  b\n  ~~~", "a\nb"),
    "python": ("1. Run:\n   ```python\n   for a in b:\n       c(a)\n\n   d()\n   ```", "for a in b:\n    c(a)\n\nd()"),
    "yaml": ("   ```\n   a:\n     - b: 1\n       c: 2\n   ```", "a:\n  - b: 1\n    c: 2"),
    "continued": ("  ```\n  rsync -a \\\n    --delete a b\n  ```", "rsync -a \\\n  --delete a b"),
    # Indented past its fence, as a whole
    "shared": ("```\n    a\n      b\n```", "a\n  b"),
    # The first line further in than the rest keeps what it has over them
    "first_in": ("```\n    a\n  b\n```", "  a\nb"),
    # A line with less than the fence's indent loses only what it has
    "less": ("   ```\n   a\n b\nc\n     d\n   ```", "a\nb\nc\n  d"),
    "blank_lines": ("   ```\n   a\n\n \n     \n   b\n   ```", "a\n\n\n  \nb"),
    "tab_fence": ("\t```\n\ta\n\t\tb\n    c\n\t```", "a\n\tb\nc"),
    "tab_past_the_fence": ("  ```\n  a\n\tb\n  ```", "a\n  b"),
    "tabs_and_spaces": ("```\n\ta\n    b\n```", "\ta\n    b"),      # nothing in common to take
    "plain": ("```\na\n  b\n```", "a\n  b"),
    "unclosed": ("1. Run:\n   ```\n   a\n     b", "a\n  b"),
    "empty": ("   ```\n   ```", ""),
}

RUNNER = """
import QtQuick
import Quickshell
import qs.kit
import "kit/Markdown.js" as Markdown
ShellRoot {
    id: root
    readonly property var look: ({ primary: Qt.rgba(0, 0, 1, 1), accent: "green", line: "gray", dim: "gray", title: "white",
                                   faint: "gray", body: "white", mono: "JetBrains Mono", font: "Inter", codeBlock: "black",
                                   textSel: "blue", textSelText: "white" })
    ClaudeReply { id: reply; c: root.look }
    Timer {
        running: true; interval: 1
        onTriggered: {
            const out = {}
            for (const [name, md] of Object.entries(CASES))
                out[name] = { read: Markdown.html(md, root.look), reply: reply.parts(md).filter(p => p.code).map(p => p.text) }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class CodeBlock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "kit").symlink_to(HERE)              # an app's layout: the kit and the look beside its shell.qml
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml", "AppEnv.qml"):
                (Path(tmp) / name).symlink_to(HERE.parent / name)
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER.replace("CASES", json.dumps({k: md for k, (md, _) in CASES.items()})))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("The readers didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_reply(self):
        for name, (_, text) in CASES.items():
            with self.subTest(name):
                self.assertEqual(self.out[name]["reply"], [text])

    def test_reading_view(self):
        for name, (_, text) in CASES.items():
            with self.subTest(name):
                blocks = re.findall(r"<pre[^>]*>(.*?)</pre>", self.out[name]["read"], re.S)
                self.assertEqual([html.unescape(b) for b in blocks], [text])


if __name__ == "__main__":
    unittest.main()
