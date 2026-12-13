#!/usr/bin/env python3
"""The conversation beside Home's pages (#5070): `.github/ci/check.py --test plugins/home/layout_chat_test.py`.
- What `tasks chat` is given: the three tools of the pages and no more, a folder of its own, the page on show in the rules,
  and what is written as it was written.
- `chat can`: no without Claude Code, with why.
Nothing here starts Claude (plugins/tasks/lib/chat_test.py has the turn)."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
import layout  # noqa: E402
import layout_chat  # noqa: E402


class Chat(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.claude = Path(tmp.name, "claude")
        self.claude.write_text("#!/bin/sh\n")
        self.claude.chmod(0o755)
        patch = mock.patch.dict(os.environ, {"HOME": tmp.name, "XDG_STATE_HOME": f"{tmp.name}/state",
                                             "NIGHTDRIVE_CLAUDE": str(self.claude)})
        patch.start()
        self.addCleanup(patch.stop)
        layout.save([{"id": "r1", "name": "Kitchen", "lights": []}])

    def option(self, a, name):
        return a[a.index(name) + 1]

    def test_say(self):
        a = layout_chat.argv("say", ["--json", "--room=r1", "--", "--room=r2", "here"])
        self.assertEqual(a[-4:], ["home:pages", "--", "--room=r2", "here"])
        self.assertEqual(a[-5], "say")
        self.assertEqual(self.option(a, "--only-tools"), "home_devices,home_layout,home_layout_set")
        self.assertTrue(os.path.isdir(self.option(a, "--dir")))
        self.assertIn('{"id": "r1", "name": "Kitchen"}', self.option(a, "--system"))
        self.assertNotIn("--room=r1", a)
        # A page that isn't there (any more) isn't told of
        self.assertNotIn("shows this page", self.option(layout_chat.argv("say", ["--room=gone", "--", "Hi"]), "--system"))

    def test_its_tools_are_the_pages(self):
        tools = json.loads((HERE / "mcp.json").read_text())["tools"]
        self.assertEqual({t["name"] for t in tools}, set(layout_chat.TOOLS))

    def test_the_rest_is_tasks_own(self):
        a = layout_chat.argv("permit", ["--json", "--answer=Yes", "--", "allow"])
        self.assertEqual(a[3:], ["--json", "--answer=Yes", "permit", "home:pages", "--", "allow"])
        with self.assertRaises(layout.Refused):
            layout_chat.argv("list", [])

    def can(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            layout_chat.main(["can"])
        return json.loads(out.getvalue())

    def test_can(self):
        self.assertEqual(self.can(), {"can": True, "why": ""})
        self.claude.unlink()
        self.assertFalse(self.can()["can"])
        self.assertIn("Claude Code", self.can()["why"])
        with self.assertRaises(layout.Refused):
            layout_chat.argv("say", ["--", "Hi"])


if __name__ == "__main__":
    unittest.main()
