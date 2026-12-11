#!/usr/bin/env python3
"""Doc.qml wraps between words (#5016): a word is cut only when it is longer than the line, and a text with a huge
word wraps anywhere, as that is quick (Wrap.js). Quickshell offscreen, no window."""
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
import qs.kit
ShellRoot {
    AppLook { id: look }
    Doc { id: doc; c: look; script: ""; width: 719; height: 600 }
    // Where each line on the screen starts in the text
    function starts(text) {
        doc.load({ path: "", name: "", dir: "", crlf: false, writable: true, text: text })
        const at = []
        let y = -1
        for (let i = 0; i < text.length; i++) {
            const r = doc.area.positionToRectangle(i)
            if (r.y !== y) { at.push(i); y = r.y }
        }
        return at
    }
    // The wrap mode once the text is this: loaded, then typed
    function modes(texts) {
        doc.load({ path: "", name: "", dir: "", crlf: false, writable: true, text: texts[0] })
        return texts.map(t => { doc.area.text = t; return doc.area.wrapMode === TextEdit.Wrap ? "words" : "anywhere" })
    }
    Timer {
        running: true; interval: 1
        onTriggered: {
            const p = JSON.parse(Quickshell.env("PROBE"))
            const huge = "x".repeat(20000)
            console.warn("GOT " + JSON.stringify({ starts: p.map(starts),
                modes: [modes(["a b", huge, "a b", "a " + huge + " b", "c"]), modes([huge, huge.slice(1) + " x", "\\n" + huge]),
                        modes([("word ".repeat(9) + "\\n").repeat(5000)])] }))
            Qt.quit()
        }
    }
}
"""

LETTER = ("Aino, tulin juhlaan! Ne rummut! Joka kerta kun löit, tonttulakin tupsu hyppäsi. Bum bum, hyppy hyppy! " * 4
          + "\nJoku vieressä sanoi ”terveydeksi”, ja minä vastasin ”kiitos”. " * 9)
LONG = "ennen " + "x" * 400 + " jälkeen"


@unittest.skipUnless(shutil.which("qs"), "needs qs")
class WrapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            for f in HERE.iterdir():
                if f.name != "shell.qml" and (f.suffix in (".qml", ".js") or f.name == "kit"):
                    (Path(d) / f.name).symlink_to(f.resolve())
            (Path(d) / "shell.qml").write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", PROBE=json.dumps([LETTER, LONG]))
            r = subprocess.run(["qs", "-p", d], env=env, capture_output=True, text=True, timeout=60)
        m = re.search(r"GOT (\{.*\})", r.stdout + r.stderr)
        assert m, r.stdout + r.stderr
        cls.got = json.loads(m.group(1))

    def test_between_words(self):
        starts = self.got["starts"][0]
        self.assertGreater(len(starts), 8)
        for i in starts[1:]:
            self.assertIn(LETTER[i - 1], " \n", LETTER[i - 10:i] + "|" + LETTER[i:i + 10])

    def test_a_word_longer_than_the_line_is_cut(self):
        starts = self.got["starts"][1]
        inside = [i for i in starts if LONG[i - 1:i + 1] == "xx"]
        self.assertGreater(len(inside), 2)

    def test_a_huge_word_wraps_anywhere(self):
        self.assertEqual(self.got["modes"], [["words", "anywhere", "words", "anywhere", "words"],
                                             ["anywhere", "words", "anywhere"], ["words"]])


if __name__ == "__main__":
    unittest.main()
