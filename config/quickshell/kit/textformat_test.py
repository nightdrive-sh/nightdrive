#!/usr/bin/env python3
"""Every Text and TextEdit in the apps' kit says its textFormat (#4712).

A Text's default is AutoText: a string that looks like HTML is read as such, and Qt fetches an <img>'s src from the
network. The kit's parts show what apps hand them, which is often what someone else wrote (a mail's subject in a
menu's title, a link's address in its hint, a file's name in a chip), so a sender's `<img src="http://…">` there was a
request to their server: the message was opened. Each says what it shows, PlainText unless it is meant to be rich
(then its text is built and escaped where it is made, as AppText's Markdown is). TextInput is always plain.

Run through `.github/ci/check.py --test config/quickshell/kit/textformat_test.py`."""

# verify-scans: config/quickshell/kit/*.qml
import re
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent
ELEMENT = re.compile(r"(?m)^[ \t]*(?:[\w.]+\s*:\s*)?\b(Text|TextEdit)\s*\{")


def blocks(src):
    """Each Text or TextEdit's whole block, with the line it starts on"""
    for m in ELEMENT.finditer(src):
        i, depth = m.end(), 1
        while depth and i < len(src):
            depth += {"{": 1, "}": -1}.get(src[i], 0)
            i += 1
        yield src.count("\n", 0, m.start()) + 1, m.group(1), src[m.start():i]


def own(block):
    """The block without the blocks inside it, so a nested Text's textFormat doesn't count for its parent"""
    body, out, depth = block[block.index("{") + 1:], [], 0
    for ch in body:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return "".join(out)


class TextFormat(unittest.TestCase):
    def test_every_text_says_its_format(self):
        missing = []
        for path in sorted(KIT.glob("*.qml")):
            for line, kind, block in blocks(path.read_text()):
                if not re.search(r"\btextFormat\s*:", own(block)):
                    missing.append(f"{path.name}:{line} {kind}")
        self.assertEqual(missing, [], "add textFormat: Text.PlainText (or the rich format it builds) to these")

    def test_finds_the_kit_texts(self):
        # The pattern still sees the kit's Texts (a rewrite of the files' style would make the test pass on nothing)
        found = sum(1 for p in KIT.glob("*.qml") for _ in blocks(p.read_text()))
        self.assertGreater(found, 50)

    def test_nested_text_does_not_count_for_its_parent(self):
        src = "Text {\n    text: a\n    Text { textFormat: Text.PlainText; text: b }\n}\n"
        found = [(kind, bool(re.search(r"\btextFormat\s*:", own(b)))) for _, kind, b in blocks(src)]
        self.assertEqual(found, [("Text", False), ("Text", True)])


if __name__ == "__main__":
    unittest.main()
