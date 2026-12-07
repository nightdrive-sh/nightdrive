#!/usr/bin/env python3
"""A change tool's `reply` (#3963): Claude gets back only the fields it names, while undo and the notice read the whole
output. tasks_edit's note_append to a release task sent the task's whole note (~50k characters) back every time, and once
the note was past run.OUTPUT_MAX, as cut text (#4462).
Run with `.github/ci/check.py --test config/mcp/reply_test.py`."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))

import mask  # noqa: E402
import registry  # noqa: E402
import run  # noqa: E402

TOOLS = {t["name"]: t for t in json.loads((REPO / "plugins/tasks/mcp.json").read_text())["tools"]}


class Brief(unittest.TestCase):
    def test_keeps_the_named_fields_and_the_notes_after(self):
        answer = run.result(json.dumps({"id": "a", "title": "T", "note": "x" * 5000, "undo": "u"}))
        answer["content"].append({"type": "text", "text": "(Change 7: you can undo it with undo_change.)"})
        short = run.brief(answer, ["id", "title", "undo", "missing"])
        self.assertEqual(short["structuredContent"], {"id": "a", "title": "T", "undo": "u"})
        self.assertEqual(json.loads(short["content"][0]["text"]), {"id": "a", "title": "T", "undo": "u"})
        self.assertEqual(short["content"][1]["text"], "(Change 7: you can undo it with undo_change.)")
        self.assertIn("note", answer["structuredContent"])   # the answer undo read is left as it was

    def test_text_that_isnt_an_object_stays(self):
        answer = run.result("Done: the thing")
        self.assertIs(run.brief(answer, ["id"]), answer)

    def test_output_past_the_cut_still_answers_short(self):
        """#4462: a note past OUTPUT_MAX made the output plain cut text, which brief left as it was."""
        out = json.dumps({"id": "a", "number": 7, "title": "T", "note": "x" * (run.OUTPUT_MAX + 10), "undo": "u"})
        answer = run.result(out)
        self.assertEqual(answer["structuredContent"]["id"], "a")   # undo and the notice still read it whole
        short = run.finish(answer, ["id", "number", "title", "undo"])
        self.assertEqual(short, {"content": [{"type": "text", "text": '{"id": "a", "number": 7, "title": "T", '
                                                                      '"undo": "u"}'}],
                                 "structuredContent": {"id": "a", "number": 7, "title": "T", "undo": "u"}})

    def test_output_past_the_cut_without_a_reply_stays_cut(self):
        answer = run.result(json.dumps({"note": "x" * (run.OUTPUT_MAX + 10)}))
        answer["content"].append({"type": "text", "text": "(Change 7)"})
        sent = run.finish(answer)
        self.assertEqual(set(sent), {"content"})
        self.assertLess(len(sent["content"][0]["text"]), run.OUTPUT_MAX + 100)
        self.assertIn("more characters left out", sent["content"][0]["text"])
        self.assertEqual(sent["content"][1]["text"], "(Change 7)")
        masked = mask.answer(run.result(json.dumps({"note": "x" * (run.OUTPUT_MAX + 10)})), ["note"])
        self.assertEqual(set(run.finish(masked)), {"content"})
        self.assertLess(len(run.finish(masked)["content"][0]["text"]), run.OUTPUT_MAX + 100)

    def test_a_short_answer_is_as_it_was(self):
        answer = run.result(json.dumps({"id": "a"}))
        self.assertEqual(run.finish(answer), answer)

    def test_a_bad_reply_is_refused(self):
        spec = dict(TOOLS["tasks_edit"], reply="id")
        self.assertIn("reply", registry.problem(spec, "tasks"))
        self.assertIsNone(registry.problem(TOOLS["tasks_edit"], "tasks"))


class TasksReply(unittest.TestCase):
    """What the tasks command prints has every field a tool's reply names, and the reply leaves the note out."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name)
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))},
                    "HOME": str(home), "NIGHTDRIVE_TASKS_DIR": str(home / "tasks"),
                    "XDG_STATE_HOME": str(home / "s")}

    def tearDown(self):
        self.tmp.cleanup()

    def tasks(self, *argv):
        p = subprocess.run([sys.executable, str(REPO / "plugins/tasks/lib/cli.py"), *argv],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return run.result(p.stdout)

    def test_note_append_answers_short(self):
        made = self.tasks("add", "--json", "--note", "- [ ] a line\n" * 4000, "--", "Release")
        uid = made["structuredContent"]["id"]
        answers = {
            "tasks_add": made,
            "tasks_edit": self.tasks("edit", "--json", "--note-append", "- [ ] one more", "--", uid),
            "tasks_snooze": self.tasks("snooze", "--json", "--", uid),
            "tasks_move": self.tasks("move", "--json", "--to", "top", "--", uid),
            "tasks_done": self.tasks("done", "--json", "--", uid),
            "tasks_undone": self.tasks("undone", "--json", "--", uid),
            "tasks_trash": self.tasks("trash", "--json", "--", uid),
        }
        for name, answer in answers.items():
            fields = TOOLS[name]["reply"]
            self.assertLessEqual(set(fields), set(answer["structuredContent"]), name)
            short = run.brief(answer, fields)
            self.assertNotIn("note", short["structuredContent"], name)
            self.assertLess(len(short["content"][0]["text"]), 300, name)
        self.assertEqual(TOOLS["tasks_attach"]["reply"][:4], ["id", "number", "title", "undo"])

    def test_note_append_to_a_note_past_100k_answers_short(self):
        """#4462: the release task's note grew past run.OUTPUT_MAX, and tasks_edit answered with ~100k characters."""
        made = self.tasks("add", "--json", "--note", "- [ ] a release line for users\n" * 4000, "--", "Release")
        self.assertGreater(len(made["structuredContent"]["note"]), 100_000)
        edited = self.tasks("edit", "--json", "--note-append", "- [ ] one more", "--", made["structuredContent"]["id"])
        self.assertTrue(edited["structuredContent"]["note"].endswith("- [ ] one more"))
        sent = run.finish(edited, TOOLS["tasks_edit"]["reply"])
        self.assertEqual(set(sent["structuredContent"]), {"id", "number", "title", "undo", "carried"}
                         & set(edited["structuredContent"]))
        self.assertNotIn("note", sent["structuredContent"])
        self.assertLess(len(json.dumps(sent)), 600)


if __name__ == "__main__":
    unittest.main()
