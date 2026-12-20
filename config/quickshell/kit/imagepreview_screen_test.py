#!/usr/bin/env python3
"""Every AppImagePreview opens on its app's screen (#5523): open() is given the caller's window (QsWindow.window). A
layer opened without it goes to the first screen, which is another monitor than the app's and, under `nightdrive
testwin`, the user's own desk: Forge's History preview in a test window covered the user's screen there."""

# verify-scans: plugins/**/*.qml config/**/*.qml
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
# An item made of the preview, then its open(): through a LazyLoader (preview.item.open) or an object made by hand
OPEN = re.compile(r"\b(?:preview\.item|shown)\.open\((.*)\)\s*$")


class PreviewScreenTest(unittest.TestCase):
    def callers(self):
        out = []
        for path in list(ROOT.glob("plugins/**/*.qml")) + list(ROOT.glob("config/**/*.qml")):
            if path.name == "AppImagePreview.qml" or path.is_symlink():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if "AppImagePreview" in text:
                out.append((path, text))
        return out

    def test_callers_found(self):
        # Tasks, Story, Forge and the kit's own two: a test that finds none checks nothing
        self.assertGreaterEqual(len(self.callers()), 5)

    def test_open_gets_the_window(self):
        for path, text in self.callers():
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertRegex(text, r"\b(?:preview\.item|shown)\.open\(", "AppImagePreview used, but its open() not found")
                self.assertIn("QsWindow.window", text, "open() without the caller's window: it opens on the first screen")
                # A call on one line has it there; one over more lines is held by the assertIn above
                for line in text.splitlines():
                    m = OPEN.search(line)
                    if m:
                        self.assertIn("QsWindow.window", m.group(1), "open(%s) without the caller's window" % m.group(1))


if __name__ == "__main__":
    unittest.main()
