#!/usr/bin/env python3
"""A page header's buttons are the kit's, of one size and on one line (#5682). In the source: no app builds one from
AppIconButton (26 px) in an AppPageHeader or in a file that is a header of the app's own (HEADERS), or by giving an
AppIconButton a header's size, and the pills there are large; the way back is AppPageHeader's `back`, left of the name,
never an arrow among its buttons (#5909).
In Quickshell, offscreen: AppPageHeader centres what it is given, and ClaudeButton is a bare glyph among bare glyphs,
a pill beside pills and while Claude asks.
Run it with `.github/ci/check.py --test config/quickshell/kit/headerglyph_test.py`."""

# verify-scans: plugins/**/*.qml config/**/*.qml
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SMALL = re.compile(r"\b(AppIconButton|AppBarButton)\s*\{")
BACK_ARROW = re.compile(r'\bglyph:\s*"arrow-left"')
BY_HAND = re.compile(r"\bimplicit(?:Width|Height):\s*(?:3[2-9]|4[0-4])\b")

# The apps' own headers and page bars, whole files: a new one goes here
HEADERS = ["plugins/calendar/app/Header.qml", "plugins/deck/app/ViewHeader.qml", "plugins/deck/app/HeaderButtons.qml",
           "plugins/disk-usage/app/FolderView.qml", "plugins/files/app/PathHeader.qml", "plugins/inbox/app/MessageBar.qml",
           "plugins/notes/app/NoteBar.qml", "plugins/reader/app/ArticleView.qml", "plugins/reader/app/BookView.qml",
           "plugins/reader/app/PdfView.qml", "plugins/studio/app/Transport.qml", "plugins/tasks/app/TaskPageBar.qml",
           "plugins/viewer/app/ViewerBar.qml"]


def blocks(src, name, raw=False):
    """Each `name { … }` in the source: (its line, its text), strings and comments blanked so their braces don't count
    (raw: the text as written, strings and all)."""
    whole = src
    src = re.sub(r'"(?:\\.|[^"\\\n])*"|//[^\n]*', lambda m: " " * len(m[0]), src)
    for m in re.finditer(r"\b%s\s*\{" % name, src):
        depth, i = 1, m.end()
        while depth and i < len(src):
            depth += {"{": 1, "}": -1}.get(src[i], 0)
            i += 1
        yield src.count("\n", 0, m.start()) + 1, (whole if raw else src)[m.end():i - 1]


def findings(src, header=False):
    out = []
    if header:
        out += [f"{line}: AppIconButton in a header: AppHeaderButton" for line, _ in blocks(src, "AppIconButton")]
        out += [f"{line}: {name} in a header without large: true" for name in ("AppButton", "AppBarButton")
                for line, b in blocks(src, name) if not re.search(r"\blarge:\s*true\b", b)]
    for line, body in blocks(src, "AppPageHeader"):
        out += [f"{line}: {m[1]} in AppPageHeader: AppHeaderButton" for m in SMALL.finditer(body)]
        out += [f"{line}: AppButton in AppPageHeader without large: true" for _, b in blocks(body, "AppButton")
                if not re.search(r"\blarge:\s*true\b", b)]
    out += [f"{line}: a back arrow among AppPageHeader's buttons, at its right end: its back: true (#5909)"
            for line, body in blocks(src, "AppPageHeader", raw=True) if BACK_ARROW.search(body)]
    out += [f"{line}: AppIconButton with a header's size: AppHeaderButton" for line, body in blocks(src, "AppIconButton")
            if BY_HAND.search(body)]
    return out


RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win; implicitWidth: 900; implicitHeight: 400
        AppLook { id: look }
        AppPageHeader {
            id: bare; width: 900; c: look; title: "Bare"; back: true
            property int backs: 0
            onBackClicked: backs++
            AppHeaderButton { id: glyph; c: look; glyph: "pencil" }
            AppIconButton { id: small; c: look; glyph: "x" }
            ClaudeButton { id: robot; c: look }
        }
        AppPageHeader {
            id: pills; y: 200; width: 900; c: look; title: "Pills"
            AppHeaderButton { c: look; glyph: "search" }
            AppButton { id: pill; c: look; large: true; glyph: "plus"; label: "New" }
            AppButton { id: dots; c: look; large: true; glyph: "ellipsis" }
            ClaudeButton { id: robotPill; c: look }
        }
        TestCase { id: hand; when: false; name: "header" }
        function mid(item, head) { return item.mapToItem(head, 0, item.height / 2).y - head.nameItem.y - head.nameItem.height / 2 }
        Timer {
            running: true; interval: 300
            onTriggered: { try { measure() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) })) } Qt.quit() }
            function measure() {
                const out = {
                    off: [win.mid(glyph, bare), win.mid(small, bare), win.mid(robot, bare), win.mid(pill, pills), win.mid(robotPill, pills), win.mid(bare.backItem, bare)],
                    back: [bare.backItem.visible, pills.backItem.visible, bare.nameItem.x - pills.nameItem.x, bare.backItem.x + bare.backItem.width <= bare.nameItem.x],
                    sizes: [glyph, robot, dots, robotPill].map(b => [b.width, b.height]),
                    full: dots.fullWidth,
                    glyphs: [glyph.glyphSize, dots.glyphSize, robotPill.glyphSize],
                    bare: [robot.bare && robot.quiet, robotPill.bare]
                }
                hand.mouseClick(bare.backItem)
                out.backs = bare.backs
                robot.asks = true
                out.asking = !robot.quiet && robot.strong && robot.labelShown
                out.askingOff = win.mid(robot, bare)
                console.warn("RESULT " + JSON.stringify(out))
            }
        }
    }
}
"""


class Source(unittest.TestCase):
    def test_headers_take_the_kit(self):
        files = [f for d in ("plugins", "config") for f in (ROOT / d).rglob("*.qml") if not f.is_symlink()]
        found = [f"{f.relative_to(ROOT)}:{x}" for f in sorted(set(files)) if HERE not in f.parents
                 for x in findings(f.read_text(), str(f.relative_to(ROOT)) in HEADERS)]
        self.assertEqual(found, [])
        self.assertEqual([h for h in HEADERS if not (ROOT / h).is_file()], [])

    def test_what_it_finds(self):
        self.assertEqual(len(findings('AppPageHeader { title: "}"\n AppIconButton { c: c } }')), 1)
        self.assertEqual(len(findings("AppPageHeader { AppButton { c: c } AppButton { large: true } }")), 1)
        self.assertEqual(len(findings("AppIconButton { implicitWidth: 36; implicitHeight: 36 }")), 1)
        self.assertEqual(len(findings("AppIconButton { c: c } AppBarButton { c: c }", True)), 2)
        self.assertEqual(len(findings('AppPageHeader { title: "}"; AppHeaderButton { glyph: "arrow-left" } }')), 1)
        self.assertEqual(findings("AppPageHeader { AppHeaderButton {} } AppIconButton { implicitWidth: 26 }"), [])


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Drawn(unittest.TestCase):
    def test_one_line_one_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "kit").symlink_to(HERE)
            for f in ("Theme.qml", "Icons.qml"):
                (Path(tmp) / f).symlink_to(HERE.parent / f)
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=20)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertTrue(found, "Quickshell gave no result:\n" + log)
        r = json.loads(found[1])
        self.assertNotIn("error", r)
        for off in r["off"] + [r["askingOff"]]:
            self.assertLessEqual(abs(off), 0.5, r)       # an odd height is half a pixel off
        self.assertEqual(r["sizes"], [[36, 36]] * 4)
        self.assertEqual(r["glyphs"], [18, 18, 18])
        self.assertEqual(r["back"], [True, False, 44, True])     # the arrow before the name, which makes room
        self.assertEqual(r["backs"], 1)
        self.assertEqual(r["full"], 36)      # what a bar measures is what is drawn
        self.assertEqual(r["bare"], [True, False])
        self.assertTrue(r["asking"])


if __name__ == "__main__":
    unittest.main()
