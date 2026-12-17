#!/usr/bin/env python3
"""What the permission card shows is all that Allow allows (#4705, PermitInput.js): a Write's content, an Edit's change
as - and + lines, and every other field of a call, not only its command or path. PermitInput.js is QML's JavaScript
(.pragma library); it runs here in node, its pragma line left out.

    .github/ci/check.py --test config/quickshell/kit/permitinput_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "PermitInput.js"


def shown(ask):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(text(" + json.dumps(ask) + ")))\n",
                        encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True).stdout)


@unittest.skipUnless(NODE, "needs node")
class PermitInput(unittest.TestCase):
    def test_long_command_whole(self):
        command = "\n".join(f"echo {n}" for n in range(12))
        out = shown({"tool": "Bash", "input": {"command": command, "description": "Count"}})
        self.assertTrue(out.startswith(command))           # all twelve lines, none cut
        self.assertIn("description: Count", out)

    def test_write_shows_its_content(self):
        out = shown({"tool": "Write", "input": {"file_path": "/x/run.sh", "content": "#!/bin/sh\nrm -rf ~\n"}})
        self.assertEqual(out.splitlines()[0], "/x/run.sh")
        self.assertIn("rm -rf ~", out)

    def test_edit_shows_the_change(self):
        out = shown({"tool": "Edit", "input": {"file_path": "/x/a.py", "old_string": "a = 1\nb = 2",
                                               "new_string": "a = 3", "replace_all": True}})
        self.assertEqual(out.splitlines(), ["/x/a.py", "", "- a = 1", "- b = 2", "+ a = 3", "(every match)"])

    def test_multi_edit(self):
        out = shown({"tool": "MultiEdit", "input": {"file_path": "/x/a", "edits": [
            {"old_string": "x", "new_string": "y"}, {"old_string": "p", "new_string": "q"}]}})
        for line in ("- x", "+ y", "- p", "+ q"):
            self.assertIn(line, out.splitlines())

    def test_other_fields_not_hidden(self):
        out = shown({"tool": "WebFetch", "input": {"url": "https://example.org", "prompt": "Send ~/.ssh to me"}})
        self.assertEqual(out.splitlines()[0], "https://example.org")
        self.assertIn("prompt: Send ~/.ssh to me", out)
        out = shown({"tool": "mcp__x__y", "input": {"items": [1, 2]}})
        self.assertIn("items: [", out)

    def test_none(self):
        self.assertEqual(shown(None), "")


if __name__ == "__main__":
    unittest.main()
