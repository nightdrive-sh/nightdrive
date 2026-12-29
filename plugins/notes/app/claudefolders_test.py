#!/usr/bin/env python3
"""A folder Claude uses without asking, given and taken away in Notes' sidebar (#6069): a right click on a folder, its switch,
the question before it is given and none before it is taken away, the mark, and a folder inside an allowed one. In the
whole window as window_test.py runs it, with the mouse; what it writes is Access's own file in a throwaway home. And nothing
of the app's IPC or the `notes` command gives it."""

import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import window_test  # noqa: E402

# A click where the item is, and what the window shows found by its text or type
HANDS = r'''
                const all = (top, found) => { for (const i of top.children) { found.push(i); all(i, found) } return found }
                const top = () => all(nav.Window.window.contentItem, [])
                const row = path => all(nav, []).find(i => i.modelData && i.modelData.path === path && i.countInset !== undefined)
                const words = text => top().find(i => i.text === text && i.visible)
                const click = (i, button) => events.mouseClick(i, i.width / 2, i.height / 2, button || Qt.LeftButton, Qt.NoModifier, -1)
                // Clicked only once a frame has been drawn with it, as for a person. A menu's words are there the moment
                // it opens but get their places in the next frame: a step 2 ms after the opening clicked where the row
                // wasn't yet, and nothing was picked (#6229). afterAnimating comes before a frame's layout, so the
                // second one after the item was first seen tells that a whole frame has had it
                let frames = 0
                const press = (find, button) => {
                    let seen = -1
                    then(() => {
                        if (!find()) { seen = -1; return false }
                        if (seen < 0) seen = frames
                        nav.Window.window.requestUpdate()       // nothing else may need drawing any more
                        return frames >= seen + 2
                    }, () => click(find(), button))
                }
                const menu = path => press(() => row(path), Qt.RightButton)
                const pick = () => press(() => words("Claude: full access"))
                win.width = 1300
                then(() => nav.Window.window, () => nav.Window.window.afterAnimating.connect(() => frames++))
                // A Claude, on a machine without one too: only once the window's own question is answered, as a late no
                // would take the switch away again (#6166)
                then(() => claude.canInfo.can !== undefined, () => { claude.canArgs = []; claude.can = true })
'''


class Sidebar(unittest.TestCase):
    FILES = {"Shared/Topics/Fonts.md": "# Fonts\n\nInter.\n", "Work/Plan.md": "# Plan\n\nThe week.\n"}

    def play(self, steps):
        w = window_test.Window()
        out, _ = w.play(HANDS + steps, self.FILES)
        return out, w.access

    def setUp(self):
        if not window_test.shutil.which("qs"):
            self.skipTest("needs Quickshell (qs)")

    def test_given_after_a_yes_and_taken_away(self):
        out, access = self.play('''
            menu("Shared"); pick()
            then(() => words("Allow"), () => { out.asked = !!words("Let Claude use Shared without asking?")
                                               out.before = freeFolders.paths.length })
            press(() => words("Allow"))
            then(() => freeFolders.paths.length, () => { out.given = freeFolders.paths; out.marked = [row("Shared").free, row("Shared/Topics").free, row("Work").free] })
            menu("Shared/Topics")
            then(() => words("Comes from Shared, the folder above"), () => {})
            pick()
            then(() => toast.shown, () => { out.inner = freeFolders.paths; out.asks = !!words("Allow") })
            menu("Shared"); pick()
            then(() => !freeFolders.paths.length, () => { out.unmarked = !row("Shared").free; out.askedAgain = !!words("Allow") })''')
        self.assertEqual(out, {"asked": True, "before": 0, "given": ["Shared"], "marked": [True, False, False],
                               "inner": ["Shared"], "asks": False, "unmarked": True, "askedAgain": False})
        # Taken away: the level's (none) again
        self.assertNotIn("options", access)

    def test_the_mark_after_the_name_and_the_counts_on_one_edge(self):
        long = "A long name that has no room in the sidebar"
        self.FILES = {f"{at}/N.md": "# N\n\nText.\n" for at in ("Shared", long, f"{long}/{long}", "Work")}
        out, _ = self.play('''
            const LONG = "%s", paths = ["Shared", LONG, LONG + "/" + LONG, "Work"]
            const part = (r, found) => all(r, []).find(i => i.text !== undefined && found(i))
            const at = (r, i, x) => i.mapToItem(nav, x, 0).x
            // Given in Access itself: paths set here were lost when the window's own read of Access came after them (#6166)
            then(() => paths.every(p => row(p)), () => paths.slice(0, 3).forEach(p => freeFolders.set(p, true)))
            then(() => still && paths.slice(0, 3).every(p => row(p) && row(p).free), () => {
                const seen = paths.map(p => {
                    const r = row(p), name = part(r, i => i.text === r.label), count = part(r, i => i.text === r.count)
                    const mark = part(r, i => i.text === Icons.g("bot"))
                    return { cut: name.truncated, edge: Math.round(at(r, count, count.width)), marked: mark.visible,
                             after: Math.round(at(r, mark, 0) - at(r, name, name.contentWidth)),
                             clear: at(r, mark, mark.width) <= at(r, count, 0) }
                })
                out.cut = seen.map(s => s.cut); out.marked = seen.map(s => s.marked)
                out.edges = new Set(seen.map(s => s.edge)).size
                out.after = seen.slice(0, 3).map(s => s.after); out.clear = seen.slice(0, 3).every(s => s.clear)
            })''' % long)
        self.assertEqual(out, {"cut": [False, True, True, False], "marked": [True, True, True, False], "edges": 1,
                               "after": [6, 6, 6], "clear": True})

    def test_what_it_writes_and_a_no(self):
        out, access = self.play('''
            menu("Work"); pick()
            press(() => words("Cancel"))
            then(() => !words("Cancel"), () => { out.after = freeFolders.paths.length })
            menu("Shared"); pick()
            press(() => words("Allow"))
            then(() => freeFolders.paths.length, () => {})''')
        self.assertEqual(out, {"after": 0})
        self.assertEqual(access["options"], {"notes": {"folders": ["Shared"]}})
        self.assertRegex(access["bound"]["notes"]["folders"]["Shared"], r"^\d+:")

    def test_not_on_all_notes_nor_a_tag(self):
        nav = (HERE / "NavSidebar.qml").read_text()
        self.assertEqual(nav.count("AppRightTap"), 1)
        self.assertLess(nav.index("id: folderRows"), nav.index("AppRightTap"))
        self.assertLess(nav.index("AppRightTap"), nav.index("model: root.store.tags"))


class NoOtherWay(unittest.TestCase):
    def test_no_ipc_nor_command(self):
        shell = (HERE / "shell.qml").read_text()
        ipc = re.search(r"IpcHandler \{(.*?)\n        \}", shell, re.S)[1]
        self.assertNotRegex(ipc, r"(?i)folder|access|menu")
        for f in HERE.glob("*.qml"):
            if f.name not in ("shell.qml", "ClaudeFolders.qml", "FolderMenu.qml", "NavSidebar.qml"):
                self.assertNotIn("freeFolders", f.read_text(), f.name)
        used = subprocess.run(["bash", str(HERE.parent / "bin/notes"), "help"], capture_output=True, text=True, timeout=30).stdout
        self.assertNotIn("without asking", used)


if __name__ == "__main__":
    unittest.main()
