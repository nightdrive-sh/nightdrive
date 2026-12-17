#!/usr/bin/env python3
"""toggle (#4812): a right click on Tailscale's icon tells why `tailscale up` failed, the permission's fix or tailscale's
last line, with stand-ins for tailscale and notify-send: `.github/ci/check.py --test plugins/tailscale/toggle_test.py`."""
import os
import shutil
import subprocess
import tempfile
import unittest

TOGGLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "toggle")
# status: $FAKE/state; up/down: $FAKE/out on stderr, exit $FAKE/rc
TAILSCALE = """#!/bin/sh
case $1 in
  status) printf '{"BackendState": "%s"}\\n' "$(cat "$FAKE/state")" ;;
  *) cat "$FAKE/out" >&2; exit "$(cat "$FAKE/rc")" ;;
esac
"""
NOTIFY = '#!/bin/sh\nprintf "%s|%s\\n" "$1" "$2" >> "$FAKE/notes"\n'


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class Toggle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        os.mkdir(self.path("bin"))
        for name, text in (("bin/tailscale", TAILSCALE), ("bin/notify-send", NOTIFY)):
            with open(self.path(name), "w") as f:
                f.write(text)
            os.chmod(self.path(name), 0o755)
        self.env = {"HOME": self.dir, "FAKE": self.dir, "PATH": self.path("bin") + ":" + os.environ["PATH"]}

    def path(self, name):
        return os.path.join(self.dir, name)

    def toggle(self, out, rc, state="Stopped"):
        for name, text in (("state", state), ("out", out), ("rc", str(rc))):
            with open(self.path(name), "w") as f:
                f.write(text)
        subprocess.run([TOGGLE], env=self.env, check=True, timeout=10)
        try:
            with open(self.path("notes")) as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def test_tailscaled_stopped_says_so(self):
        out = "failed to connect to local tailscaled; it doesn't appear to be running (sudo systemctl start tailscaled ?)\n"
        self.assertEqual(self.toggle(out, 1), ["Tailscale|" + out.strip()])

    def test_permission(self):
        notes = self.toggle("Access denied: prefs write access denied\n", 1)
        self.assertEqual(len(notes), 1)
        self.assertIn("sudo tailscale set --operator", notes[0])

    def test_success_says_nothing(self):
        self.assertEqual(self.toggle("", 0, state="Running"), [])


if __name__ == "__main__":
    unittest.main()
