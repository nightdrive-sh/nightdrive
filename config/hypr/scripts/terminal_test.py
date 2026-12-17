#!/usr/bin/env python3
"""The last line of a window that ran an install or an update (`terminal --wait`, #4567): Done only when the command
succeeded, otherwise Failed with its exit code. xdg-terminal-exec is a stand-in that runs the command without a window."""

import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = HERE.parent.parent
STUB = """#!/bin/bash
[[ $1 == --print-id ]] && { echo kitty.desktop; exit; }
while [[ $1 != -- ]]; do shift; done
shift
exec "$@"
"""


class Wait(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bin = Path(tmp.name)
        self.stub("xdg-terminal-exec", STUB)

    def stub(self, name, text):
        (self.bin / name).write_text(text)
        (self.bin / name).chmod(0o755)

    def run_(self, *args):
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}"}
        return subprocess.run([str(HERE / "terminal"), *args], input="\n", capture_output=True, text=True, env=env,
                              timeout=20)

    def test_success_says_done(self):
        p = self.run_("--class", "floating-tui", "--wait", "--", "bash", "-c", 'echo "got $1"', "_", "a b")
        self.assertEqual(p.returncode, 0)
        self.assertIn("got a b\n", p.stdout)
        self.assertTrue(p.stdout.endswith("Done."), p.stdout)

    def test_failure_says_failed_and_never_done(self):
        p = self.run_("--wait", "--", "bash", "-c", "exit 3")
        self.assertEqual(p.returncode, 3)
        self.assertIn("Failed", p.stdout)
        self.assertIn("(exit code 3)", p.stdout)
        self.assertNotIn("Done", p.stdout)

    def test_the_update_notification(self):
        """Its Update button, as system.json has it: a failed update says so"""
        catalogue = json.loads((CONFIG / "signals/system.json").read_text())
        runs = [b["run"] for s in catalogue["signals"] for b in (s.get("notify") or {}).get("actions", [])
                if b["label"] == "Update" and "terminal" in b["run"]]
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0][:2], ["nightdrive", "terminal"])
        self.stub("nightdrive", '#!/bin/bash\necho "ran $*"; exit 1\n')
        p = self.run_(*runs[0][2:])
        self.assertIn("ran update\n", p.stdout)
        self.assertIn("Failed", p.stdout)

    def test_claudes_plugin_install(self):
        """software-apply plugin-install, beside a stand-in `software` and `nightdrive`: the window says it failed, and
        Claude gets the exit code"""
        scripts = self.bin / "config/hypr/scripts"
        scripts.mkdir(parents=True)
        (self.bin / "bin").mkdir()
        for name in ("software-apply", "software-claude", "terminal"):
            (scripts / name).write_text((HERE / name).read_text())
            (scripts / name).chmod(0o755)
        plugins = {"plugins": [{"id": "x", "name": "X", "installed": False, "on": False, "from": "Nightdrive"}]}
        self.stub("config/hypr/scripts/software", f"#!/bin/bash\necho '{json.dumps(plugins)}'\n")
        self.stub("bin/nightdrive", "#!/bin/bash\nexit 4\n")
        window = self.bin / "window"
        self.stub("xdg-terminal-exec", STUB.replace('exec "$@"', f'"$@" >{window}.part; mv {window}.part {window}'))
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "WAYLAND_DISPLAY": "none",
               "XDG_RUNTIME_DIR": str(self.bin)}
        p = subprocess.run([str(scripts / "software-apply"), "plugin-install", "x"], capture_output=True, text=True,
                           env=env, timeout=30)
        self.assertIn("installer failed (4)", p.stdout + p.stderr)
        end = time.monotonic() + 10
        while not window.exists() and time.monotonic() < end:
            time.sleep(0.05)
        self.assertIn("(exit code 4)", window.read_text())

    def test_no_window_has_a_fixed_done(self):
        """The launcher's and Claude's installs go through --wait too, not a Done of their own"""
        for f in ("quickshell/Launcher.qml", "hypr/scripts/software-apply"):
            text = (CONFIG / f).read_text()
            self.assertIn('"--wait"', text, f)
            self.assertNotIn("Press Enter to close", text, f)


if __name__ == "__main__":
    unittest.main()
