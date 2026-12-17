#!/usr/bin/env python3
"""A run's first prompt as a tile in its thread (#5383): Companion's transcript.said_line knows Tasks' Do task and
Create plan prompts (prompts.py) and gives the task's number, title and note apart, the whole prompt still its text.
Run with `.github/ci/check.py --test plugins/tasks/lib/prompt_tile_test.py`."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # python3 -I leaves the script's folder out

import prompts  # noqa: E402
import work  # noqa: E402

said_line = work.reader().said_line


def task(title, note=""):
    return {"SUMMARY": title, "DESCRIPTION": note}


class PromptTile(unittest.TestCase):
    def test_do_task_with_its_note(self):
        text = prompts.prompt("do", 5383, task("Tasks: a tile", "First line.\n\nSecond: `code`."), in_worktree=True)
        text += prompts.WORKTREE.format(wt="/wt", branch="task/5383", base="dev", top="/top", n=5383, land="")
        line = said_line(text)
        self.assertEqual(line["text"], text, "opened, the tile shows the prompt as Claude got it")
        self.assertEqual(line["from"], {"kind": "prompt", "verb": "Do", "task": 5383, "title": "Tasks: a tile",
                                        "note": "First line.\n\nSecond: `code`."})

    def test_without_a_note(self):
        line = said_line(prompts.prompt("do", 7, task("Bare")))
        self.assertEqual((line["from"]["title"], line["from"]["note"]), ("Bare", ""))

    def test_create_plan(self):
        line = said_line(prompts.prompt("plan", 12, task("Plan it", "Why.")))
        self.assertEqual((line["from"]["verb"], line["from"]["task"], line["from"]["note"]), ("Plan", 12, "Why."))

    def test_a_long_notes_beginning(self):
        line = said_line(prompts.prompt("do", 3, task("Long", "x" * 5000)))
        self.assertEqual(line["from"]["note"], "x" * work.reader().PROMPT_NOTE)

    def test_what_you_wrote_stays_yours(self):
        # The same first line without the instructions after it, or another task's, is a message of yours
        for text in ("Do task #5: x\n\nplease", "Do task #5: x\n\nThis is task #6 of Nightdrive Tasks (`tasks show 6`)"):
            self.assertNotIn("from", said_line(text))


if __name__ == "__main__":
    unittest.main()
