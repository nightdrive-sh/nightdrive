#!/usr/bin/env python3
"""Selected text in every app has the kit's colour (#4112): `.github/ci/check.py --test
config/quickshell/kit/selection_test.py`.

The kit's parts (AppText, AppField, AppTextArea…) select with AppLook's textSel and textSelText, the theme's colour that
shows on any surface (#4001). An app's own TextEdit or TextInput sets them itself, and one that kept the row colour
(`c.sel`), the accent or a tint of its own selected differently from the rest, or barely at all. This reads every app's
QML and names each TextEdit and TextInput that doesn't take them. Mail's HTML on light paper has a light selection of
its own (`paperSelection`, from the theme's colour too) beside them."""

# verify-scans: plugins/*/app/**/*.qml config/quickshell/kit/*.qml config/welcome/*.qml config/settings/*.qml config/settings/access/*.qml config/settings/displays/*.qml
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

# The apps built on the kit: the plugins' windows, the kit itself and the core's own windows. The bar's menus and the
# launcher (Theme.sel) and the greeter are not apps.
APP_GLOBS = [
    "plugins/*/app/**/*.qml",
    "config/quickshell/kit/*.qml",
    "config/welcome/*.qml",
    "config/settings/access/*.qml",
    "config/settings/displays/*.qml",
    "config/settings/*.qml",
]

EDITOR = re.compile(r"\b(TextEdit|TextInput)\s*\{")
# Never shown, so no selection in it is ever seen: one only there to measure with, and the one a copy goes through
MEASURES = {"plugins/reader/app/Headline.qml", "config/quickshell/kit/AppSelection.qml"}
# What may follow `selectionColor:`: the kit's colour, or the mail paper's light one beside it
SELECTION = re.compile(r"selectionColor:[^\n;]*\b(textSel|paperSelection)\b")
SELECTED_TEXT = re.compile(r"selectedTextColor:[^\n;]*\b(textSelText|paperText)\b")


def block(text, start):
    """The braces' content from the `{` at or after start, nested braces included."""
    i = text.index("{", start)
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return text[i:j + 1]
    return text[i:]


def editors():
    """(file, line, block) for every TextEdit and TextInput in the apps' QML."""
    seen = set()
    for pattern in APP_GLOBS:
        for path in sorted(ROOT.glob(pattern)):
            if path in seen:
                continue
            seen.add(path)
            text = path.read_text(encoding="utf-8")
            for m in EDITOR.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                yield path.relative_to(ROOT), line, block(text, m.start())


class SelectionColour(unittest.TestCase):
    def test_found_some(self):
        # A moved folder would leave the scan with nothing to check and pass for that
        found = list(editors())
        self.assertGreater(len(found), 15, "the apps' QML wasn't found")

    def test_every_editor_takes_the_kits_colour(self):
        wrong = []
        for path, line, body in editors():
            if str(path) in MEASURES:
                continue
            if not SELECTION.search(body):
                wrong.append(f"{path}:{line} selectionColor is not c.textSel")
            elif not SELECTED_TEXT.search(body):
                wrong.append(f"{path}:{line} selectedTextColor is not c.textSelText")
        self.assertEqual(wrong, [], "\n" + "\n".join(wrong))


if __name__ == "__main__":
    unittest.main()
