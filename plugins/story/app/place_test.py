#!/usr/bin/env python3
"""Story's place over a crash, a restart and the user's close (StoryKeep.qml, #5906; kit/placeapp.py runs it): a story
that isn't the first one, a file deep in its tree written in, its cursor and scroll, a group folded and the tree
scrolled. The user's close leaves the story and its file; a file gone meanwhile leaves its story, and a story gone the
first one."""
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402

PICKED = "Part 2/Scene 30.md"


class Story(placeapp.Case):
    name = "story"
    fields = """
            function read(): string {
                const e = editor.editor
                return JSON.stringify({ ready: keeper.live && store.loaded && (!store.file || e.open && e.fileId === store.file.doc), story: store.project, picked: store.picked, file: e.fileId,
                    folded: Object.keys(store.folded), top: tree.view.indexAt(100, tree.view.contentY + 3), rows: store.shown.length,
                    cursor: e.cursor, y: Math.round(e.scrollY), at: panes.at, tree: panes.treeWanted }) }
            function go(): void { win.openStory("Second") }
            function put(): void { store.pick("%s"); store.fold("Part 1", true) }
            function text(): void { win.toText(); editor.editor.moveTo(700); editor.editor.scroll(900 - editor.editor.scrollY); tree.view.positionViewAtIndex(12, ListView.Beginning) }
            function hide(): void { win.turnTree() }
            function shut(): void { win.closed() }""" % PICKED

    def make(self):
        self.plugin("story")
        self.probe()
        self.stories = self.root / "home/Documents/Stories"
        for story in ("First", "Second"):
            for part in ("Part 1", "Part 2"):
                (self.stories / story / part).mkdir(parents=True)
                for i in range(40):
                    (self.stories / story / part / f"Scene {i:02}.md").write_text(f"# Scene {i}\n\n" + "A line of it.\n\n" * 200)

    def there(self, now):
        return now.get("story") == "Second" and now["rows"] > 40 and now["ready"]

    def went(self):
        super().went()
        self.ipc("put")
        self.assertTrue(until(lambda: self.read().get("file") == PICKED), self.read())
        self.still(0.3)
        self.ipc("text")
        now = self.still()
        self.assertEqual((now["folded"], now["cursor"], now["y"], now["at"]), (["Part 1"], 700, 900, "text"))
        self.assertGreater(now["top"], 5)
        return now

    def rest(self, now):
        return (now["story"], now["picked"], now["folded"], now["y"] > 5000, now["at"]) == ("Second", PICKED, [], True, "tree")   # its end

    def test_a_file_gone_leaves_its_story(self):
        self.went()
        self.restart()
        (self.stories / "Second" / PICKED).unlink()
        self.start()
        now = self.still()
        self.assertEqual((now["story"], now["y"] > 5000, now["at"]), ("Second", True, "tree"))
        self.assertNotEqual(now["file"], PICKED)
        self.assertTrue(now["file"])
        self.no_errors()

    def test_a_story_gone_leaves_the_first(self):
        self.went()
        self.restart()
        shutil.rmtree(self.stories / "Second")
        self.start()
        self.assertEqual(self.still()["story"], "First")
        self.no_errors()

    def test_another_story_asked_for_as_story_starts(self):
        self.went()
        self.restart()
        subprocess.run([sys.executable, str(ROOT / "plugins/story/lib/story.py"), "-p", "First", "pick"], env=self.env, check=True, capture_output=True)
        self.launch()
        self.assertTrue(until(self.read))
        self.ipc("pick", "First", target="story")
        self.assertTrue(until(lambda: self.read().get("story") == "First" and self.read()["ready"]), self.read())
        now = self.still()
        self.assertEqual((now["story"], now["y"] > 5000), ("First", True))
        self.no_errors()

    def test_the_tree_hidden(self):
        self.went()
        self.ipc("hide")
        now = self.still()
        self.assertFalse(now["tree"])
        self.restart()
        self.start()
        self.assertFalse(self.still()["tree"])


if __name__ == "__main__":
    unittest.main()
