#!/usr/bin/env python3
"""Claude beside the open note, in Notes' whole window (#5131), run as window_test.py runs it and with no Claude: its
changes come as any from outside the window. A change shows at once and is one step of ⌘Z, the steps before it kept; what
the user hasn't saved is never written over by it; a line to it goes once the note is saved, with the note and what is
selected in it; a note's link opens it wherever the list is; and the list makes way for it in a narrow window. `.github/ci/check.py --test plugins/notes/app/claude_window_test.py`"""

import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "lib"))
import note_chat  # noqa: E402
import window_test  # noqa: E402

PLAN = "# Plan\n\nFirst 🎉 part.\n\nSecond part.\n"
FILES = {"Work/Plan.md": PLAN, "Other.md": "# Other\n\nAnother note.\n"}
PATH = "store.root + '/Work/Plan.md'"


@unittest.skipUnless(shutil.which("qs") and shutil.which("jq"), "needs Quickshell (qs) and jq")
class ClaudeBeside(unittest.TestCase):
    assertTrue, assertNotIn = unittest.TestCase.assertTrue, unittest.TestCase.assertNotIn

    def play(self, steps, files=None):
        return window_test.Window.play(self, steps, files or FILES)

    def test_a_change_is_one_step_of_undo(self):
        out, files = self.play('''
            then(() => true, () => { ed.moveTo(ed.text.length - 1); ed.insert(" Mine."); ed.flush() })
            then(() => !ed.dirty && still, () => {
                out.mine = ed.text
                sh("sh", "-c", 'printf "# Plan\\n\\nShort.\\n" > "$1"', "sh", ''' + PATH + ''') })
            then(() => ed.text.includes("Short."), () => { out.shown = ed.text; out.took = view.undoOutside(false) })
            then(() => !ed.dirty && still, () => { out.back = ed.text; out.again = view.undoOutside(true) })
            then(() => !ed.dirty && still, () => { out.redone = ed.text; view.undoOutside(false); out.own = view.undoOutside(false); ed.doc.undo() })
            then(() => !ed.dirty && still, () => { out.first = ed.text })
        ''')
        mine = PLAN.rstrip("\n") + " Mine.\n"
        self.assertEqual((out["mine"], out["shown"], out["took"], out["back"]), (mine, "# Plan\n\nShort.\n", True, mine))
        self.assertEqual((out["again"], out["redone"]), (True, "# Plan\n\nShort.\n"))
        # The user's own step isn't taken back from Claude's field, but is from the text
        self.assertEqual((out["own"], out["first"]), (False, PLAN))
        self.assertEqual(files["Work/Plan.md"], PLAN)

    def test_unsaved_text_is_never_written_over(self):
        out, files = self.play('''
            then(() => true, () => {
                ed.insert("typed "); ed.stopSaving()
                sh("sh", "-c", 'printf "# Plan\\n\\nShort.\\n" > "$1"', "sh", ''' + PATH + ''') })
            then(() => ed.conflicted, () => {
                out.text = ed.text; out.undo = view.undoOutside(false); out.about = claude.about(); view.noteEditor.keepMine() })
            then(() => !ed.conflicted && !ed.dirty && still, () => {})
        ''')
        self.assertIn("typed ", out["text"])
        self.assertFalse(out["undo"])
        self.assertEqual(out["about"], ["--note=Work/Plan.md", "--conflict=1"])
        self.assertEqual(files["Work/Plan.md"], out["text"])

    def test_a_heading_changed_elsewhere_stays(self):
        """The list has the old title a moment longer: the new heading isn't text of the note, so ⌘Z doesn't take it out"""
        out, files = self.play('''
            then(() => true, () => { out.old = view.titleLength("# Plan\\n\\nx"); out.fresh = view.titleLength("# Better\\n\\nx")
                                     out.none = view.titleLength("#tag\\nx")
                sh("sh", "-c", 'printf "# Better\\n\\nShort.\\n" > "$1"', "sh", ''' + PATH + ''') })
            then(() => ed.text.includes("Short."), () => { out.head = ed.head; view.undoOutside(false) })
            then(() => !ed.dirty && still, () => {})
        ''')
        self.assertEqual(out, {"old": 8, "fresh": 10, "none": 0, "head": "# Better\n\n"})
        self.assertEqual(files["Work/Plan.md"], PLAN.replace("# Plan", "# Better"))

    def test_a_file_written_in_two_goes_is_one_step(self):
        """Emptied and then filled, as a program that writes in place does it: ⌘Z never stops at the empty text"""
        out, files = self.play('''
            then(() => true, () => { ed.outside(""); ed.outside("# Plan\\n\\nShort.\\n"); out.now = ed.text
                                     view.undoOutside(false); out.back = ed.text; ed.keepMine() })
            then(() => !ed.dirty && still, () => {})
        ''')
        self.assertEqual(out, {"now": "# Plan\n\nShort.\n", "back": PLAN})
        self.assertEqual(files["Work/Plan.md"], PLAN)

    def test_a_line_goes_once_the_note_is_saved(self):
        out, files = self.play('''
            then(() => true, () => {
                view.edit(); ed.insert(" More."); out.dirty = ed.dirty
                claude.ahead(() => { out.saved = !ed.dirty; out.cursor = claude.about()
                                     const at = ed.text.indexOf("Second"); ed.doc.select(at - ed.head.length, at - ed.head.length + 6)
                                     out.about = claude.about() }) })
            then(() => out.about !== undefined, () => {})
        ''')
        self.assertEqual((out["dirty"], out["saved"]), (True, True))
        text = files["Work/Plan.md"]
        note, selection = out["about"]
        self.assertEqual(note, "--note=Work/Plan.md")
        start, end = note_chat.placed(selection.removeprefix("--selection="), text, 2)
        self.assertEqual(text[start:end], "Second")
        at = note_chat.placed(out["cursor"][1].removeprefix("--cursor="), text, 1)[0]
        self.assertEqual(text[:at][-6:], " More.")

    def test_a_notes_link_opens_it(self):
        out, _ = self.play('''
            then(() => true, () => { store.pickFolder("Work"); win.openNote("Other.md") })
            then(() => ed.fileId === "Other.md", () => { out.folder = store.scopeFolder; win.openNote("plan") })
            then(() => ed.fileId === "Work/Plan.md", () => { win.openNote("Gone.md"); out.still = ed.fileId })
        ''')
        self.assertEqual(out, {"folder": "", "still": "Work/Plan.md"})

    def test_a_link_by_claudes_own_id_of_a_note(self):
        """A note whose name tells a code has another id for Claude (lib/aliases.py), which its links have"""
        out, _ = self.play('''
            then(() => true, () => {
                sh("sh", "-c", 'mkdir -p "$1"; printf %s "$2" > "$1/aliases.json"', "sh",
                   Quickshell.env("HOME") + "/.local/state/nightdrive/notes/claude",
                   JSON.stringify({ "hidden-abcdefghijkl": "Gate PIN 4821.md" }))
                win.openNote("Work/hidden-pppppppppppp.md"); out.still = ed.fileId })
            then(() => still, () => { win.openNote("hidden-abcdefghijkl.md") })
            then(() => ed.fileId === "Gate PIN 4821.md", () => { out.opened = true })
        ''', {**FILES, "Gate PIN 4821.md": "# Gate PIN 4821\n"})
        self.assertEqual(out, {"still": "Work/Plan.md", "opened": True})

    def test_the_list_makes_way(self):
        # 900 px, Notes' own width: the list makes way for Claude, and the search brings it back in Claude's place
        out, _ = self.play('''
            then(() => true, () => { out.before = win.sidebarShown; win.claudeShown = true
                                     out.with = [win.crowded, win.sidebarShown, win.navShown]; win.find()
                                     out.found = [win.claudeShown, win.sidebarShown] })
        ''')
        self.assertEqual(out, {"before": True, "with": [True, False, False], "found": [False, True]})


if __name__ == "__main__":
    unittest.main()
