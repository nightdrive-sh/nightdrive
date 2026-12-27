"""send-capture as Launcher › Tools › Ask Claude about this window runs it (#6104): the picture is of the active window
itself (grim -T its stableId, never the screen's area, which has whatever is over it), Ask Claude is asked to attach
it, and without one meta.json says so. Every program it calls is a stand-in in a throwaway home: no window, clipboard
or Quickshell is touched."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

CMD = Path(__file__).resolve().parent / "send-capture"
WINDOW = {"address": "0xabc", "class": "kitty", "title": "Notes", "at": [10, 20], "size": [300, 200], "stableId": "18000001"}
STUBS = {
    "hyprctl": 'cat "$HOME/window.json"',
    # As grim: its last argument is the file, unless the test wants it to fail
    "grim": 'echo "$*" >>"$HOME/grim.log"; [[ -e $HOME/no-picture ]] && exit 1; echo picture >"${@: -1}"',
    "wl-paste": '[[ $* == *--primary* ]] && exit 1; [[ $* == *--list-types* ]] && { echo text/plain; exit; }; echo copied words',
    "wl-copy": ":",
    "qs": 'echo "$*" >>"$HOME/qs.log"',
    "notify-send": 'echo "$*" >>"$HOME/notify.log"',
}


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class AboutThisWindow(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)
        (self.home / "bin").mkdir()
        scripts = self.home / ".config/hypr/scripts"
        scripts.mkdir(parents=True)
        for path, body in [(self.home / "bin" / n, b) for n, b in STUBS.items()] + \
                [(scripts / "claude-write", '[[ -e $HOME/blocked ]] && exit 0; exit 1')]:
            path.write_text(f"#!/bin/bash\n{body}\n")
            path.chmod(0o755)
        self.window(WINDOW)

    def window(self, win):
        (self.home / "window.json").write_text(json.dumps(win))

    def run_it(self, *args):
        env = {"PATH": f"{self.home}/bin:{os.environ['PATH']}", "HOME": str(self.home), "XDG_RUNTIME_DIR": str(self.home)}
        subprocess.run(["bash", str(CMD), *args], env=env, capture_output=True, text=True, timeout=30, check=False)
        self.work = self.home / "nightdrive/send"
        meta = self.work / "meta.json"
        return json.loads(meta.read_text()) if meta.exists() else None

    def log(self, name):
        p = self.home / f"{name}.log"
        return p.read_text() if p.exists() else ""

    def test_the_picture_is_the_windows_own(self):
        meta = self.run_it()
        self.assertEqual((meta["shot"], meta["title"], meta["addr"], meta["id"]), (True, "Notes", "abc", "18000001"))
        self.assertTrue((self.work / "window.png").is_file())
        self.assertIn("-T 18000001", self.log("grim"))
        self.assertNotIn("-g", self.log("grim"))
        self.assertIn(f"askClaude attach {self.work}", self.log("qs"))

    def test_no_picture_is_told_and_not_made_up(self):
        (self.home / "no-picture").touch()
        meta = self.run_it()
        self.assertFalse(meta["shot"])
        self.assertFalse((self.work / "window.png").exists())
        self.assertNotIn("-g", self.log("grim"))

    def test_a_window_claude_never_sees(self):
        (self.home / "blocked").touch()
        self.assertIsNone(self.run_it())
        self.assertEqual(self.log("grim"), "")
        self.assertIn("nothing was attached", self.log("notify"))

    def test_no_window(self):
        self.window({})
        self.assertIsNone(self.run_it())
        self.assertIn("nothing was attached", self.log("notify"))


if __name__ == "__main__":
    unittest.main()
