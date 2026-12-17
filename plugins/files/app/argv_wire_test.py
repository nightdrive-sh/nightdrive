#!/usr/bin/env python3
"""A search hit's name that isn't UTF-8 opens, peeks and shows its info (#4895): `.github/ci/check.py --test
plugins/files/app/argv_wire_test.py`. The window has such a name as lone surrogates (\\udcXX, #4721), and Qt drops
them when it puts a string in a process's argv, so the helpers that take a path there (Launch, InfoPanel, Preview,
QuickLook, OpenWith's list, Archive, Thumbs, Print) got the name without its byte and answered not-found. They now
get `--wire` and each argument as Format.wire writes it ("%XX" the byte), which the helper reads back.

Each command runs from Quickshell (offscreen), so the argv goes through Qt as in the window; the names are real files
in a throwaway folder."""

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = HERE.parent / "lib"

RUNNER = """
import QtQuick
import Quickshell
import Quickshell.Io
import "%s" as Format
ShellRoot {
    id: root
    property var jobs: %s           // [argv with "@" for the path]
    property string name: %s        // as cli.py's JSON gives it: \\udcXX for the byte
    property var out: []
    Timer { running: true; interval: 20000; onTriggered: Qt.quit() }     // no RESULT: the test says so, not a hang
    Component.onCompleted: next()
    function next() {
        if (out.length === jobs.length) { console.warn("RESULT " + JSON.stringify(out)); Qt.quit(); return }
        p.command = jobs[out.length].map(a => a === "@" ? Format.wire(name) : a)
        p.running = true
    }
    Process {
        id: p
        stdout: StdioCollector { id: so }      // the helpers write JSON as ASCII: \\udcXX stays in the text
        onExited: code => { root.out = root.out.concat([{ code: code, text: so.text }]); root.next() }
    }
}
"""


def png():
    """A 1×1 PNG, for thumbs.py to draw"""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))


def paths(text):
    """Each JSON line's "path" (or a program's), as bytes"""
    found = []
    for line in text.splitlines():
        d = json.loads(line)
        d = d.get("program", d)
        found.append(os.fsencode(d["path"]))
    return found


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class ArgvWire(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        base = os.fsencode(cls.tmp)
        cls.script = base + b"/100% k\xe4yr\xe4.sh"        # a "%" too: wire's "%25" must come back as it
        cls.picture = base + b"/k\xe4yr\xe4.png"
        with open(cls.script, "wb") as f:
            f.write(b"#!/bin/sh\n")
        os.chmod(cls.script, 0o755)
        with open(cls.picture, "wb") as f:
            f.write(png())
        py = ["python3", "-I"]
        cli, launch, thumbs = str(LIB / "cli.py"), str(LIB / "launch.py"), str(LIB / "thumbs.py")
        cls.out = {}
        for path, jobs in ((cls.script, {"info": py + [cli, "--wire", "info", "@"],
                                         "peek": py + [cli, "--wire", "peek", "@", "--long"],
                                         "open": py + [launch, "--wire", "open", "@"]}),
                           (cls.picture, {"thumbs": ["python3", thumbs, "--wire", "large", "@"]})):
            shell = Path(cls.tmp, "shell.qml")
            shell.write_text(RUNNER % (HERE / "Format.js", json.dumps(list(jobs.values())),
                                       json.dumps(os.fsdecode(path))))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_CACHE_HOME=cls.tmp + "/cache")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60)
            line = next((l for l in (run.stdout + run.stderr).splitlines() if "RESULT " in l), None)
            if line is None:
                raise AssertionError("no result from qs:\n" + run.stdout + run.stderr)
            cls.out.update(zip(jobs, json.loads(line.split("RESULT ", 1)[1])))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def check(self, verb, path):
        r = self.out[verb]
        self.assertEqual(r["code"], 0, r)
        self.assertEqual(paths(r["text"]), [path])

    def test_info(self):
        self.check("info", self.script)

    def test_peek(self):
        self.check("peek", self.script)

    def test_open_finds_it(self):
        """launch.py open: the program question, not "No such file" (a script: nothing opens)"""
        self.check("open", self.script)

    @unittest.skipUnless(shutil.which("python3") and subprocess.run(
        ["python3", "-c", "import gi; gi.require_version('GdkPixbuf', '2.0')"], capture_output=True).returncode == 0,
        "needs GdkPixbuf")
    def test_thumbnail(self):
        self.check("thumbs", self.picture)


if __name__ == "__main__":
    sys.exit(unittest.main())
