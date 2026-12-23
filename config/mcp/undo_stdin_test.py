#!/usr/bin/env python3
"""An undo that reads its values on stdin, a tool's `undo_stdin` (#5833): `.github/ci/check.py --test
config/mcp/undo_stdin_test.py`. It is logged with the change and given to the undo's command; a log without it, or with
one its tool's template doesn't give, runs nothing. mail_sort's own is plugins/mail/lib/sort_undo_test.py's."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import changes  # noqa: E402
import confirm  # noqa: E402
import registry  # noqa: E402
import undo  # noqa: E402
from run import ToolError  # noqa: E402

SPEC = {"name": "x_set", "description": "x", "class": "change", "area": "notifications",
        "inputSchema": {"type": "object", "properties": {}},
        "command": ["sh", "-c", 'echo \'{"step": "- a"}\''], "undo": ["sh", "-c", "cat > undone"],
        "undo_stdin": "step={step}"}


class Stdin(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.tool = SimpleNamespace(name="x_set", cls="change", area="notifications", right="modify", dir=self.dir,
                                    spec=dict(SPEC))
        for p in (mock.patch.object(changes, "FILE", self.dir / "claude-changes.jsonl"),
                  mock.patch.object(registry.Registry, "load", side_effect=lambda: ({"x_set": self.tool}, [])),
                  mock.patch.object(undo.access, "load", side_effect=lambda *a: undo.access.Access("normal")),
                  mock.patch.object(undo, "show")):
            p.start()
            self.addCleanup(p.stop)
        self.answer = {"content": [], "structuredContent": {"step": "- a"}}
        undo.offer(self.tool, {}, self.answer)
        self.id = changes.read()[-1]["id"]

    def undone(self):
        file = self.dir / "undone"
        return file.read_text() if file.exists() else None

    def test_the_undo_reads_it(self):
        self.assertEqual(changes.get(self.id)["undo_stdin"], "step=- a")   # a dash is no option on stdin
        undo.perform(self.id, "undo")
        self.assertEqual(self.undone(), "step=- a")

    def test_a_redo_makes_it_anew(self):
        changes.mark(self.id, "undone", undo_stdin="step=old")
        undo.perform(self.id, "redo")
        self.assertEqual(changes.get(self.id)["undo_stdin"], "step=- a")

    def test_a_log_its_tool_wouldnt_give(self):
        for stdin in (None, "", "other", ["step=a"]):
            with self.subTest(stdin=stdin):
                changes.mark(self.id, "done", undo_stdin=stdin)
                with self.assertRaises(ToolError):
                    undo.perform(self.id, "undo")
        changes.mark(self.id, "done", undo_stdin="step=a")
        del self.tool.spec["undo_stdin"]     # nor one its tool doesn't take
        with self.assertRaises(ToolError):
            undo.perform(self.id, "undo")
        self.assertIsNone(self.undone())

    def test_without_its_value_there_is_no_undo(self):
        answer = {"content": [], "structuredContent": {}}
        undo.offer(self.tool, {}, answer)
        self.assertIn("can't be undone", answer["content"][0]["text"])
        self.assertEqual(len(changes.read()), 1)

    def test_changed_while_the_card_was_up(self):
        self.tool.spec["undo_asks"] = True

        def meanwhile(*_):
            changes.mark(self.id, "done", undo_stdin="step=else")
            return True
        with mock.patch.object(confirm, "ask", side_effect=meanwhile), self.assertRaises(ToolError):
            undo.perform(self.id, "undo")
        self.assertIsNone(self.undone())

    def test_the_definition(self):
        def why(**more):
            return registry.problem({**json.loads(json.dumps(SPEC)), **more}, None)
        self.assertIsNone(why())
        for bad in ("json", "", ["{step}"], True):
            self.assertIn("undo_stdin", why(undo_stdin=bad) or "", bad)
        self.assertIn("undo_stdin", why(**{"class": "act"}) or "")


if __name__ == "__main__":
    unittest.main()
