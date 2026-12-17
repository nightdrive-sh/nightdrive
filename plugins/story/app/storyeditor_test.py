#!/usr/bin/env python3
"""Story's editor left with a conflict unsettled (#4772): another file or another story picked keeps what was written in
a "(not saved)" file, in the story it was written in, named after its own file. Run in Quickshell offscreen: StoryEditor
and Store beside the plugin's real story.py, on stories in a throwaway folder (STORIES_DIR)."""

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

SHELL = r'''
import QtQuick
import Quickshell
import qs
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 900; implicitHeight: 600
        AppLook { id: look }
        Store { id: store }
        StoryEditor { id: view; anchors.fill: parent; c: look; store: store }
        readonly property var ed: view.editor
        property var steps: []
        function then(cond, act) { steps.push([cond, act]) }
        function end(how) { console.warn("RESULT " + JSON.stringify(how)); Qt.quit() }
        Timer {
            interval: 50; running: true; repeat: true
            onTriggered: {
                if (!w.steps.length) { w.end("done"); return }
                if (w.steps[0][0]()) w.steps.shift()[1]()
            }
        }
        Timer { running: true; interval: 20000; onTriggered: w.end("stuck, steps left: " + w.steps.length) }
        // Written in, and the file changed elsewhere meanwhile: a conflict
        function conflict(text) { ed.insert(text); ed.outside("theirs"); if (!ed.conflicted) end("no conflict") }
        Component.onCompleted: {
            then(() => store.loaded && store.project !== "", () => { if (store.project !== "One") store.open("One") })
            then(() => store.project === "One" && store.rows.length > 0, () => store.pick("Scene.md"))
            then(() => ed.fileId === "Scene.md", () => { conflict("first"); store.pick("Overview.md") })
            then(() => ed.fileId === "Overview.md" && !view.busy, () => { conflict("second"); store.open("Two") })
            then(() => store.project === "Two" && ed.open && !view.busy, () => {})
        }
    }
}
'''

# A character's pictures: theirs opens them in a layer-shell window, which Qt's offscreen platform has none of
PICTURES = """
import QtQuick
Item {
    property var c; property var store; property int margin; property string node
    property bool shown: false; property bool any: false
    signal message(string text, bool danger)
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class StoryEditor(unittest.TestCase):
    def test_a_conflict_left_is_kept_in_its_own_story(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app, stories, run_dir = tmp / "story/app", tmp / "Stories", tmp / "run"
            app.mkdir(parents=True)
            run_dir.mkdir(mode=0o700)
            for f in HERE.iterdir():
                if f.name == "kit" or f.suffix in (".qml", ".js") and f.name not in ("shell.qml", "CharacterImages.qml"):
                    (app / f.name).symlink_to(f.resolve())
            for d in ("bin", "lib"):
                (tmp / "story" / d).symlink_to(HERE.parent / d)
            (app / "shell.qml").write_text(SHELL)
            (app / "CharacterImages.qml").write_text(PICTURES)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", STORIES_DIR=str(stories),
                       XDG_STATE_HOME=str(tmp / "state"), XDG_RUNTIME_DIR=str(run_dir))
            for args in (["new", "Two"], ["new", "One"], ["-p", "One", "create", "Scene"]):
                subprocess.run([sys.executable, str(HERE.parent / "lib/story.py"), *args], env=env, check=True,
                               capture_output=True, stdin=subprocess.DEVNULL)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            log = run.stdout + run.stderr
            kept = {str(p.relative_to(stories)): p.read_text() for p in stories.rglob("*(not saved)*.md")}
        found = re.search(r"RESULT (.*)", log)
        self.assertTrue(found, log)
        self.assertEqual(json.loads(found.group(1)), "done", log)
        self.assertEqual(sorted(kept), ["One/Overview (not saved).md", "One/Scene (not saved).md"])
        self.assertIn("first", kept["One/Scene (not saved).md"])
        self.assertIn("second", kept["One/Overview (not saved).md"])


if __name__ == "__main__":
    unittest.main()
