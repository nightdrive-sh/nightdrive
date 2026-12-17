#!/usr/bin/env python3
"""A snippet saved from the launcher keeps its text as typed (#4755): Tools › Snippets ran `snippets set TRIGGER TEXT`,
and a text that is just "-" meant "read stdin", so it was saved empty. The launcher now always gives the text on stdin
(`set TRIGGER -`), through the same bash line as ToolsLevels.qml's snipadd."""

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SNIPPETS = HERE / "snippets"
LEVELS = HERE.parent.parent / "quickshell/ToolsLevels.qml"


def launcher_line():
    """The bash line ToolsLevels.qml runs to save a snippet, as it is there."""
    m = re.search(r"""snipWrite\.run\(\["bash", "-c", '([^']+)'""", LEVELS.read_text())
    if not m:
        raise AssertionError("ToolsLevels.qml doesn't save a snippet through snipWrite's bash line")
    return m.group(1)


class SnippetSet(unittest.TestCase):
    # (a text's own last line breaks are kept too: stdin's reading strips only the one the launcher's printf adds)
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.env = {"HOME": str(self.home), "PATH": os.environ.get("PATH", "/usr/bin:/bin")}

    def tearDown(self):
        self.tmp.cleanup()

    def save(self, trigger, text):
        run = subprocess.run(["bash", "-c", launcher_line(), str(SNIPPETS), trigger, text],
                             env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)

    def saved(self):
        return json.loads((self.home / ".config/nightdrive/snippets.json").read_text())

    def test_dash_is_kept(self):
        self.save("-x", "-")
        self.assertEqual(self.saved(), [{"trigger": "-x", "text": "-"}])

    def test_texts_as_typed(self):
        for trig, text in [("a", "plain"), ("b", "two\nlines"), ("c", "$HOME and \"quotes\""), ("d", "--help"),
                           ("e", "ends with a break\n"), ("f", "\n"), ("g", "two at the end\n\n")]:
            with self.subTest(trig):
                self.save(trig, text)
                self.assertIn({"trigger": trig, "text": text}, self.saved())


if __name__ == "__main__":
    unittest.main()
