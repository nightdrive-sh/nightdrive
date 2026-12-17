#!/usr/bin/env python3
"""What is written to a story's Claude and not sent outlives Story's window (#5048), and a text being saved a reload
of it, closing or not (#5080):
`.github/ci/check.py --test plugins/story/app/draft_test.py`."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))
import draftapp  # noqa: E402


class StoryDraft(draftapp.Editors, draftapp.Base):
    name = "story"
    fields = '''
            function type(text: string): void { claude.draft = text }
            function read(): string { return JSON.stringify({ ready: store.path !== "", open: claude.draft !== "", text: claude.draft,
                status: editor.editor.status, visible: win.visible }) }
            function drop(): void { claude.draft = "" }
            function write(text: string): void { editor.editor.insert(text) }
            function page(): string { return JSON.stringify([editor.editor.fileId, editor.text, editor.editor.status]) }'''

    def make(self):
        self.plugin("story")
        self.probe()
        self.story = self.root / "home/Documents/Stories/A story"
        self.story.mkdir(parents=True)


# story.py's next write (or create, hold's second word), held until long after the reload: before it has
# written anything, or after, its answer not given
PYTHON = """#!/bin/bash
[[ -e "{root}/hold" ]] && read -r how what < "{root}/hold"
if [[ $how && " $* " == *" ${{what:-write}} "* ]]; then
    rm "{root}/hold"; touch "{root}/held"
    [[ $how == after ]] && {{ "{python}" "$@" > "{root}/answer"; touch "{root}/wrote"; }}
    sleep 20 > /dev/null 2>&1
fi
exec "{python}" "$@"
"""


class StoryTextSaving(draftapp.Base):
    name = "story"
    fields = StoryDraft.fields

    def make(self):
        StoryDraft.make(self)
        (self.story / "Scene.md").write_text("# Scene\n")
        bin_ = self.root / "bin"
        bin_.mkdir()
        (bin_ / "python3").write_text(PYTHON.format(root=self.root, python=sys.executable))
        (bin_ / "python3").chmod(0o755)
        self.env["PATH"] = f"{bin_}:{self.env['PATH']}"

    def saving(self, how):
        """Scene open, "being saved" written in it and its save held"""
        self.start()
        self.assertTrue(draftapp.until(lambda: "Scene.md" in self.ipc("page")), self.log())
        (self.root / "hold").write_text(how + "\n")
        self.ipc("write", "being saved")
        self.assertTrue(draftapp.until((self.root / ("wrote" if how == "after" else "held")).exists), self.log())

    def texts(self):
        return {str(p.relative_to(self.story)): p.read_text() for p in self.story.rglob("*.md")}

    def closed_by_the_reload(self):
        self.ipc("quit", target="leave")
        self.ipc("reload")
        self.proc.wait(20)
        self.assertIn("Reloading configuration", self.log())
        self.no_errors()

    def test_a_reload_as_it_closes_saves_the_text_and_closes_it(self):
        self.saving("before")
        self.ipc("write", ", and more")         # after the one on its way
        self.ipc("type", "to Claude")
        self.closed_by_the_reload()
        self.assertEqual(self.texts(), {"Scene.md": "# Scenebeing saved, and more\n"})
        self.on_disk("to Claude")

    def test_one_written_but_not_answered_is_not_a_conflict(self):
        self.saving("after")
        self.ipc("write", ", and more")
        self.closed_by_the_reload()
        self.assertEqual(self.texts(), {"Scene.md": "# Scenebeing saved, and more\n"})

    def test_changed_elsewhere_meanwhile_it_is_kept_aside(self):
        self.saving("before")
        (self.story / "Scene.md").write_text("theirs\n")
        self.closed_by_the_reload()
        texts = self.texts()
        self.assertEqual(texts.pop("Scene.md"), "theirs\n")
        self.assertEqual(len(texts), 1, texts)
        self.assertIn("being saved", "".join(texts.values()))

    def test_kept_aside_as_it_reloads_it_is_in_one_file(self):
        self.start()
        self.assertTrue(draftapp.until(lambda: "Scene.md" in self.ipc("page")), self.log())
        (self.root / "hold").write_text("after create\n")      # made, its answer not heard
        self.ipc("write", " mine")
        (self.story / "Scene.md").write_text("theirs\n")
        self.ipc("quit", target="leave")
        self.assertTrue(draftapp.until((self.root / "wrote").exists), self.log())
        self.ipc("reload")
        self.proc.wait(20)
        self.assertIn("Reloading configuration", self.log())
        texts = self.texts()
        self.assertEqual(texts.pop("Scene.md"), "theirs\n")
        self.assertEqual(len(texts), 1, texts)
        self.assertIn(" mine", "".join(texts.values()))
        self.no_errors()

    def test_it_stays_out_of_sight_as_it_closes(self):
        self.saving("before")
        self.ipc("quit", target="leave")
        (self.root / "hold").write_text("before\n")            # the one asked again too
        self.ipc("reload")
        self.assertTrue(draftapp.until(lambda: self.after_reload().get("visible") is False), self.log())
        self.proc.wait(20)
        self.no_errors()

    def test_changed_elsewhere_as_it_reloads_the_text_is_not_lost(self):
        # Held in the editor as a conflict, or in a file of its own when the save is answered before the file is open
        self.saving("before")
        (self.story / "Scene.md").write_text("theirs\n")
        self.ipc("reload")
        self.assertTrue(draftapp.until(lambda: self.after_reload().get("status") == "Changed elsewhere" or any(
            "being saved" in t for t in self.texts().values())), self.log())
        self.assertEqual(self.texts()["Scene.md"], "theirs\n")

    def test_a_reload_while_it_stays_open_saves_the_text(self):
        self.saving("before")
        self.ipc("reload")
        self.assertTrue(draftapp.until(lambda: "being saved" in (self.story / "Scene.md").read_text()), self.log())
        time.sleep(1)
        self.assertIsNone(self.proc.poll())
        self.assertEqual(self.texts(), {"Scene.md": "# Scenebeing saved\n"})
        self.no_errors()


if __name__ == "__main__":
    unittest.main()
