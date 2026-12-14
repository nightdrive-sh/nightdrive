#!/usr/bin/env python3
"""Story's window at three widths (#5135): the tree, the text and Claude beside each other, the tree and Claude in turn
beside the text, and one at a time. What shows follows the keys, so none reaches a part out of sight, and a turn in a
narrow window leaves the wide one's choice (story prefs) alone. The whole window, run offscreen on a story in a
throwaway folder, with a Claude that is said to be there."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent          # plugins/story/app
END = "Component.onCompleted: tree.forceActiveFocus()"

# In the window: each step waits for its condition (polled), then acts. see() notes the parts showing, the one with the
# keys in capitals
STEPS = r'''
        Item {
            id: t
            property var out: []
            property var steps: []
            TestCase { id: mouse; when: false }
            function then(cond, act) { steps.push([cond, act]) }
            function see() {
                const p = []
                if (tree.visible) p.push(tree.activeFocus ? "TREE" : "tree")
                if (editor.visible) p.push(editor.writing ? "TEXT" : "text")
                if (claude.visible) p.push(claude.activeFocus ? "CLAUDE" : "claude")
                out.push(p.join(" "))
            }
            // act, and what shows once it has settled
            function after(act) { then(() => true, act); for (let i = 0; i < 5; i++) then(() => true, () => {}); then(() => true, see) }
            function size(w) { win.implicitWidth = w; panes.width = w }
            Timer {
                interval: 20; running: true; repeat: true
                onTriggered: {
                    if (!t.steps.length) { console.warn("RESULT " + JSON.stringify(t.out)); Qt.quit() }
                    else if (t.steps[0][0]()) t.steps.shift()[1]()
                }
            }
            Timer { running: true; interval: 20000; onTriggered: { console.warn("RESULT " + JSON.stringify(["stuck", t.steps.length])); Qt.quit() } }
            Component.onCompleted: {
                then(() => store.loaded && store.rows.length > 0, () => store.pick("Scene.md"))
                then(() => editor.editor.fileId === "Scene.md", () => {})
                %s
            }
        }
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Panes(unittest.TestCase):
    def play(self, steps):
        """The parts seen after each step, and the choice kept about Claude (None when none was made)"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = tmp / "story/app"
            (app / "kit").mkdir(parents=True)
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name not in ("shell.qml", "StoryClaude.qml", "CharacterImages.qml"):
                    (app / f.name).symlink_to(f.resolve())
            # The big pictures are a layer over the screen, which offscreen has none of
            for f in (HERE / "kit").iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f.resolve())
            (app / "kit/AppImagePreview.qml").write_text(
                "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n")
            (app / "CharacterImages.qml").write_text(
                "import QtQuick\nItem { property var c; property var store; property int margin; property string node\n"
                "property bool shown: false; property bool any: false; signal message(string text, bool danger) }\n")
            claude = (HERE / "StoryClaude.qml").read_text()
            self.assertIn('canArgs: ["chat", "can"]', claude)
            (app / "StoryClaude.qml").write_text(claude.replace('canArgs: ["chat", "can"]', "canArgs: []"))
            for d in ("bin", "lib"):
                (app.parent / d).symlink_to(HERE.parent / d)
            shell = (HERE / "shell.qml").read_text()
            self.assertEqual(shell.count(END), 1)
            (app / "shell.qml").write_text("import QtTest\n" + shell.replace(END, END + STEPS % steps))
            (tmp / "run").mkdir(mode=0o700)
            (tmp / "home").mkdir()
            env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
            env.update(QT_QPA_PLATFORM="offscreen", NO_COLOR="1", STORIES_DIR=str(tmp / "Stories"),
                       HOME=str(tmp / "home"), XDG_STATE_HOME=str(tmp / "state"), XDG_RUNTIME_DIR=str(tmp / "run"))
            story = [sys.executable, str(HERE.parent / "lib/story.py")]
            for args in (["new", "One"], ["-p", "One", "create", "Scene"]):
                subprocess.run([*story, *args], env=env, check=True, capture_output=True, stdin=subprocess.DEVNULL)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            prefs = json.loads(subprocess.run([*story, "prefs", "--json"], env=env, check=True, capture_output=True,
                                              text=True, stdin=subprocess.DEVNULL).stdout)
        found = re.search(r"RESULT (\[.*\])", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        return json.loads(found.group(1)), prefs.get("claude")

    def test_wide_all_three_stay(self):
        seen, _ = self.play('''
            after(() => size(1400)); after(() => win.write()); after(() => win.toClaude()); after(() => win.toTree())
            after(() => win.turnTree()); after(() => win.turnTree())''')
        self.assertEqual(seen, ["TREE text claude", "tree TEXT claude", "tree text CLAUDE", "TREE text claude",
                                "text claude", "TREE text claude"])

    def test_narrow_the_tree_and_claude_take_turns(self):
        seen, claude = self.play('''
            after(() => size(720)); after(() => win.toClaude()); after(() => win.write()); after(() => win.toTree())
            after(() => win.toClaude()); after(() => win.turnTree()); after(() => size(1400))''')
        self.assertEqual(seen, ["TREE text", "text CLAUDE", "TEXT claude", "TREE text", "text CLAUDE", "TREE text",
                                "TREE text claude"])
        self.assertNotEqual(claude, "hidden")

    def test_one_pane_at_a_time(self):
        seen, claude = self.play('''
            after(() => size(420)); after(() => win.write()); after(() => win.toClaude()); after(() => win.showClaude(false))
            after(() => win.toTree()); after(() => win.toClaude()); after(() => win.showClaude(false))
            after(() => win.turnTree()); after(() => win.toClaude()); after(() => win.turnTree())
            after(() => win.toClaude()); after(() => size(1400))''')
        self.assertEqual(seen, ["TREE", "TEXT", "CLAUDE", "TEXT", "TREE", "CLAUDE", "TREE", "TEXT", "CLAUDE", "TREE",
                                "CLAUDE", "tree text CLAUDE"])
        self.assertNotEqual(claude, "hidden")

    def test_hidden_claude_stays_hidden_after_a_look_at_it_in_one_pane(self):
        seen, claude = self.play('''
            after(() => size(1400)); after(() => win.showClaude(false)); after(() => size(420)); after(() => win.toClaude())
            after(() => win.showClaude(false)); after(() => win.toClaude()); after(() => size(1400))''')
        self.assertEqual(seen, ["TREE text claude", "TREE text", "TREE", "CLAUDE", "TREE", "CLAUDE", "TREE text"])
        self.assertEqual(claude, "hidden")

    def test_narrow_the_keys_never_stay_in_a_hidden_tree(self):
        seen, _ = self.play('''
            after(() => size(720)); after(() => win.turnTree()); after(() => win.toTree()); after(() => win.write())
            after(() => size(1400))''')
        self.assertEqual(seen, ["TREE text", "TEXT claude", "TREE text", "TEXT claude", "TEXT claude"])

    def test_a_prompt_keeps_the_keys(self):
        seen, _ = self.play('''
            after(() => size(420)); after(() => win.write())
            then(() => true, () => win.rename())
            then(() => namePanel.visible, () => out.push(win.asking))
            then(() => true, () => { namePanel.answer(false) })
            after(() => {})''')
        self.assertEqual(seen, ["TREE", "TEXT", True, "TEXT"])

    def test_a_folds_click_stays_in_the_tree(self):
        seen, _ = self.play('''
            then(() => true, () => win.whenSaved(() => actions.create("Inner", "Scene.md", "", r => store.follow(r.id), win.failed)))
            then(() => store.rows.some(r => r.id === "Scene" && r.doc), () => {})
            after(() => size(420))
            const tap = x => {
                const row = store.shown.findIndex(r => r.id === "Scene"), it = tree.view.itemAtIndex(row)
                mouse.mouseClick(it, x, it.height / 2)
            }
            after(() => tap(24)); then(() => true, () => out.push(!!store.folded.Scene)); after(() => tap(120))''')
        self.assertEqual(seen, ["TREE", "TREE", True, "TEXT"])

    def test_a_new_file_in_one_pane_is_written_in(self):
        seen, _ = self.play('''
            after(() => size(420))
            then(() => true, () => win.whenSaved(() => actions.create("Next", "", "Scene.md", r => {
                editor.focusNext = true; store.follow(r.id) }, win.failed)))
            then(() => editor.editor.fileId === "Next.md", () => {})
            after(() => {})''')
        self.assertEqual(seen, ["TREE", "TEXT"])


if __name__ == "__main__":
    unittest.main()
