#!/usr/bin/env python3
"""Where a bare web address in text starts and ends (WebAddress.js, #6206), the same in the kit's three readers: the reading
view (Markdown.js), the editor (LiveMarkdown.js) and plain text (AppText.qml). Companion's pages have the same rule
(config/companion/lib/webmarkdown_test.py). They are QML, so they run in Quickshell (offscreen).

    .github/ci/check.py --test config/quickshell/kit/webaddress_test.py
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
MERCURY = "https://en.wikipedia.org/wiki/Mercury_(planet)"

# text: its addresses, the same in all three readers
SAME = {
    MERCURY: [MERCURY],
    f"(see {MERCURY}).": [MERCURY],
    "**https://a.b/c**": ["https://a.b/c"],
    "**See https://a.b/c_d.**": ["https://a.b/c_d"],
    "_https://a.b/c_d_ and ~~https://a.b/e~~": ["https://a.b/c_d", "https://a.b/e"],
    '"https://a.b/c"': ["https://a.b/c"],
    "'https://a.b/c'": ["https://a.b/c"],
    "<https://a.b/c>": ["https://a.b/c"],
    "x <https://a.b/c?d=1&e=2>, https://a.b/f.": ["https://a.b/c?d=1&e=2", "https://a.b/f"],
    "(https://a.b/c).": ["https://a.b/c"],
    **{f"See https://a.b/c{mark} x": ["https://a.b/c"] for mark in (").", ",", ";", "?!", "...", "]", "…")},
    "https://a.b/?a=1&b=2; https://a.b/_foo_ https://a.b/it's": ["https://a.b/?a=1&b=2", "https://a.b/_foo_", "https://a.b/it's"],
    "https://ääni.fi/ö and HTTP://A.B/c": ["https://ääni.fi/ö", "HTTP://A.B/c"],
    "xhttps://a.b https:// https://… ftp://a.b": [],
}
# Markdown alone, which plain text has none of
MARKDOWN = {
    "[M](https://c.d) https://a.b": ["https://c.d", "https://a.b"],
    "[https://a.b](https://c.d)": ["https://c.d"],
    "[see https://a.b/_x_ now](https://c.d)": ["https://c.d"],
    "`https://a.b` and `<https://a.b>`": [],
}

RUNNER = """
import QtQuick
import Quickshell
import qs.kit
import "kit/Markdown.js" as Markdown
import "kit/LiveMarkdown.js" as Live
ShellRoot {
    id: root
    readonly property var look: ({ primary: Qt.rgba(0, 0, 1, 1), accent: "green", line: "gray", dim: "gray", title: "white",
                                   faint: "gray", body: "white", mono: "JetBrains Mono", font: "Inter", textSel: "blue", textSelText: "white" })
    AppText { id: plain; c: root.look; links: true }
    TextEdit { id: edit; textFormat: TextEdit.RichText }
    Timer {
        running: true; interval: 1
        onTriggered: {
            const out = {}
            for (const text of TEXTS) {
                plain.content = text
                const live = Live.render(text, root.look, {})
                edit.text = live.html
                out[text] = { plain: plain.linked(text), read: Markdown.html(text, root.look), live: live.html,
                              runs: live.runs, length: edit.length }
            }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""


def links(rich):
    """The addresses that are links, each once where one is drawn in pieces"""
    out = []
    for href in re.findall(r'<a href="([^"]*)"', rich):
        if not out or out[-1] != html.unescape(href):
            out.append(html.unescape(href))
    return out


def words(rich):
    return html.unescape(re.sub(r"<[^>]*>", "", rich))


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Readers(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            (Path(tmp) / "kit").symlink_to(HERE)              # an app's layout: the kit and the look beside its shell.qml
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml", "AppEnv.qml"):
                (Path(tmp) / name).symlink_to(HERE.parent / name)
            shell.write_text(RUNNER.replace("TEXTS", json.dumps([*SAME, *MARKDOWN])))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("The readers didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_reading_view(self):
        for text, urls in {**SAME, **MARKDOWN}.items():
            self.assertEqual(links(self.out[text]["read"]), urls, text)

    def test_editor(self):
        for text, urls in {**SAME, **MARKDOWN}.items():
            self.assertEqual(links(self.out[text]["live"]), urls, text)
            self.assertEqual(words(self.out[text]["live"]), text)          # every character still at its place
            self.assertEqual(self.out[text]["length"], len(text), text)

    def test_plain_text(self):
        for text, urls in SAME.items():
            self.assertEqual(links(self.out[text]["plain"]), urls, text)
            self.assertEqual(words(self.out[text]["plain"]), text)

    def test_marks_around_an_address(self):
        """Bold stays bold around it, the brackets of <…> go, quotes stay"""
        def read(text):
            return self.out[text]["read"]
        self.assertRegex(read("**https://a.b/c**"), r'<span style="font-weight:600"><a [^>]*>https://a\.b/c</a></span>')
        self.assertEqual(words(read("<https://a.b/c>")), "https://a.b/c")
        self.assertEqual(words(read('"https://a.b/c"')), '"https://a.b/c"')
        self.assertEqual(self.out["<https://a.b/c>"]["runs"], [])         # in sight in the editor

    def test_an_address_in_a_links_text(self):
        """It is no link of its own, and its _ no italic"""
        text = "[see https://a.b/_x_ now](https://c.d)"
        self.assertEqual(self.out[text]["read"].count("<a "), 1)
        self.assertEqual(words(self.out[text]["read"]), "see https://a.b/_x_ now")
        self.assertNotIn("italic", self.out[text]["live"])


if __name__ == "__main__":
    unittest.main()
