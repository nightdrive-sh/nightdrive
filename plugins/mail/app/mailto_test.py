#!/usr/bin/env python3
"""mailto: links as the writing window's fields (mailto.js, RFC 6068, #4711). It is QML's JavaScript, so it runs in
Quickshell (offscreen) and its results are read back here. Run it with `.github/ci/check.py --test`."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
import "%s" as M
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: { console.warn("RESULT " + JSON.stringify(%s.map(u => M.fields(u)))); Qt.quit() }
    }
}
"""

CASES = [
    ("mailto:", {"to": ""}),
    ("MAILTO:a@example.com", {"to": "a@example.com"}),
    # + is itself in an address, and %20 the space
    ("mailto:a@example.com?cc=user+tag@example.org&subject=1+1%20is%202",
     {"to": "a@example.com", "cc": "user+tag@example.org", "subject": "1+1 is 2"}),
    # Written by hand: a % that isn't an escape, and Latin-1
    ("mailto:a@example.com?subject=100%", {"to": "a@example.com", "subject": "100%"}),
    ("mailto:a@example.com?subject=50%%20off", {"to": "a@example.com", "subject": "50% off"}),
    ("mailto:a@example.com?subject=Hyv%E4", {"to": "a@example.com", "subject": "Hyvä"}),
    ("mailto:a@example.com?subject=Hyv%C3%A4", {"to": "a@example.com", "subject": "Hyvä"}),
    ("mailto:?to=a@example.com&to=b@example.com&cc=c@example.com&cc=d@example.com",
     {"to": "a@example.com, b@example.com", "cc": "c@example.com, d@example.com"}),
    ("mailto:a@example.com?body=Who?%0D%0AMe%3D1&attach=/etc/passwd&bcc=x@example.com&odd",
     {"to": "a@example.com", "body": "Who?\nMe=1"}),
]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Links(unittest.TestCase):
    def test_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "mailto.js").as_uri(), json.dumps([u for u, _ in CASES])))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        found = re.search(r"RESULT (\[.*\])", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        for (url, want), got in zip(CASES, json.loads(found.group(1)), strict=True):
            with self.subTest(url):
                self.assertEqual(got, want)


if __name__ == "__main__":
    unittest.main()
