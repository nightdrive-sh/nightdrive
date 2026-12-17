#!/usr/bin/env python3
"""A turn's own rules (#5078, system_prompt.py): run with
`.github/ci/check.py --test plugins/tasks/lib/system_prompt_test.py`. Which flags a Claude Code gets, by what its --help
says; chat_test.py and ask_test.py run whole turns with them."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # python3 -I leaves the script's folder out

import system_prompt  # noqa: E402
import turn  # noqa: E402

OFF = ["--system-prompt-snapshot", "off"]


class SystemPrompt(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def script(self, name, text):
        f = self.dir / name
        f.write_text(text)
        f.chmod(0o755)
        return str(f)

    def args(self, claude, path="/usr/bin:/bin", **spec):
        return system_prompt.args({"claude": claude, **spec}, {"PATH": path})

    def test_by_its_help(self):
        rules = ["--append-system-prompt", "R"]
        new = self.script("new", "#!/bin/sh\necho '  --system-prompt-snapshot <on|off>  Record'\n")
        self.assertEqual(self.args(new, system="R"), rules + OFF)
        self.assertEqual(self.args(new, unruled=True), OFF)
        self.assertEqual(self.args(new), [])
        for name, text in (("old", "echo '  --system-prompt <prompt>'"), ("other", "echo '  --system-prompt-snapshots'"),
                           ("failed", "echo '  --system-prompt-snapshot'; exit 1")):
            self.assertEqual(self.args(self.script(name, f"#!/bin/sh\n{text}\n"), system="R"), rules, name)
        self.assertEqual(self.args(str(self.dir / "gone"), system="R"), rules)

    def test_run_by_a_shell(self):
        """ask-claude.d/setup.sh reads the flags one a line, nothing when there are none"""
        new = self.script("new", "#!/bin/sh\necho ' --system-prompt-snapshot <on|off>'\n")
        for claude, flags in ((new, OFF), (self.script("old", "#!/bin/sh\n"), [])):
            out = subprocess.run([sys.executable, "-I", system_prompt.__file__, claude], capture_output=True, text=True,
                                 check=True).stdout
            self.assertEqual(out.split(), flags)

    def test_asked_with_the_turns_path(self):
        """An npm install's node may be on the caller's PATH alone, which the turn has"""
        (self.dir / "bin").mkdir()
        self.script("bin/madeupnode", "#!/bin/sh\necho ' --system-prompt-snapshot <on|off>'\n")
        claude = self.script("npm", "#!/usr/bin/env madeupnode\n")
        self.assertEqual(self.args(claude, f"{self.dir}/bin:/usr/bin:/bin", system="R")[2:], OFF)
        self.assertEqual(self.args(claude, system="R")[2:], [])

    def test_rules_written_while_held(self):
        """A new process of the same turn.py takes the rules the spec has now, not those it read as it started"""
        spec = self.dir / "s.json"
        spec.write_text(json.dumps({"system": "new"}))
        self.assertEqual(turn.current(spec, "system", "old"), "new")
        spec.unlink()
        self.assertEqual(turn.current(spec, "system", "old"), "old")


if __name__ == "__main__":
    unittest.main()
