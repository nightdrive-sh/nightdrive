#!/usr/bin/env python3
"""A name that isn't UTF-8 goes from the helpers to the window and back whole (#4721): `.github/ci/check.py --test
plugins/files/app/wire_test.py`. cli.py's JSON gives such a byte as a lone surrogate (\\udcXX), JSON.parse keeps it,
and Qt drops it when Process.write sends the string out: Ops and ClipCopier write Format.wire of each argument, "%XX"
for the byte, which cli.args_from reads back into the same name. Format.url doesn't throw on it either.

Format.js is QML's JavaScript, so it runs in Quickshell (offscreen), as filemenu_test.py does."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote_to_bytes

HERE = Path(__file__).resolve().parent
LIB = HERE.parent / "lib"

# Names as bytes: Latin-1, a "%" and a "%e4" that must stay text, an emoji (a surrogate pair in JS), a dash first
NAMES = [b"/tmp/k\xe4yr\xe4.txt", b"100% %e4 done", "😀 ä".encode(), b"-x", b""]

READER = ("import sys, json, os; sys.path.insert(0, %r); import cli; "
          "print(json.dumps([os.fsencode(a).hex() for a in cli.args_from(sys.stdin.buffer)]))") % str(LIB)

RUNNER = """
import QtQuick
import Quickshell
import Quickshell.Io
import "%s" as Format
ShellRoot {
    Timer { running: true; interval: 10000; onTriggered: Qt.quit() }     // no RESULT: the test says so, not a hang
    Process {
        id: p
        running: true
        command: ["python3", "-I", "-c", %s]
        stdinEnabled: true
        stdout: StdioCollector { onStreamFinished: { console.warn("RESULT " + JSON.stringify({ back: JSON.parse(text), url: p.url, path: p.back })); Qt.quit() } }
        property string url: ""
        property string back: ""
        onStarted: {
            const names = JSON.parse(%s)
            url = Format.url(names[0])
            back = Format.wire(Format.path(url)) + "|" + Format.wire(Format.path("file:///a%%20%%C3%%A4%%E4%%F0%%9F%%98%%80%%C3"))   // wire: the log drops a lone surrogate too
            write(names.map(Format.wire).join("\\0")); stdinEnabled = false
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Wire(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = json.dumps([os.fsdecode(n) for n in NAMES])      # as cli.py emits them: ASCII, \udcXX for a byte
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp, "shell.qml")
            shell.write_text(RUNNER % (HERE / "Format.js", json.dumps(READER), json.dumps(names)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        line = next((l for l in (run.stdout + run.stderr).splitlines() if "RESULT " in l), None)
        if line is None:
            raise AssertionError("no result from qs:\n" + run.stdout + run.stderr)
        cls.out = json.loads(line.split("RESULT ", 1)[1])

    def test_each_name_comes_back_as_its_bytes(self):
        self.assertEqual([bytes.fromhex(h) for h in self.out["back"]], NAMES)

    def test_a_url_has_the_byte_escaped(self):
        self.assertEqual(self.out["url"], "file:///tmp/k%E4yr%E4.txt")

    def test_a_url_back_keeps_the_byte(self):
        """Format.path: a paste or drop of such a name (clipboard.py's URI, url()) left it out (decodeURIComponent threw)"""
        mine, mixed = (os.fsdecode(unquote_to_bytes(x)) for x in self.out["path"].split("|"))
        self.assertEqual(mine, os.fsdecode(NAMES[0]))
        self.assertEqual(mixed, os.fsdecode("/a ä".encode() + b"\xe4" + "😀".encode() + b"\xc3"))


if __name__ == "__main__":
    sys.exit(unittest.main())
