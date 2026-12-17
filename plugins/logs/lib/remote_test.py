#!/usr/bin/env python3
"""Tests for another computer's logs over ssh (remote.py), with a stand-in `ssh` on PATH that runs the remote command
here, in a throwaway home: ids and what HOST may be, the commands' quoting, a file's end and then following it past the
marker, an ssh that can't get in, and logs.json's remote list kept beside the files. No real ssh is run."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import remote   # noqa: E402
import sources  # noqa: E402

LOGS = os.path.join(HERE, "..", "bin", "logs")
FAKE_SSH = """#!/bin/bash
while [[ $1 != -- ]]; do shift; done
shift; host=$1; shift
[[ $host == down ]] && { echo "ssh: connect to host down port 22: Connection refused" >&2; exit 255; }
cd "$REMOTE_HOME" && exec sh -c "$1"
"""


class IdsTest(unittest.TestCase):
    def test_split_and_titles(self):
        self.assertEqual(remote.split("ssh:web1"), ("web1", "journal:system"))
        self.assertEqual(remote.canonical("ssh:me@web1"), "ssh:me@web1:journal:system")
        self.assertEqual(remote.split("ssh:web1:file:/var/log/a b.log"), ("web1", "file:/var/log/a b.log"))
        self.assertEqual(remote.title_of("ssh:web1:journal:system:nginx.service"), "web1 · nginx.service")
        self.assertEqual(remote.title_of("ssh:web1:file:~/app/storage/logs/laravel.log"), "web1 · laravel.log")
        self.assertEqual(remote.title_of("ssh:web1"), "web1 · System")
        self.assertTrue(remote.mixed("ssh:web1:journal:system"))
        self.assertFalse(remote.mixed("ssh:web1:journal:system:nginx.service"))
        for bad in ("ssh:", "ssh:-oProxyCommand=x", "ssh:web1:signals", "ssh:web1:file:", "ssh:web1:file:/x/*.log",
                    "ssh:a b", "file:/x"):
            with self.assertRaises(ValueError, msg=bad):
                remote.split(bad)

    def test_commands_are_quoted_and_read_only(self):
        argv = remote.file_argv("ssh:web1:file:/var/log/a b;rm -rf x.log", 10)
        self.assertEqual(argv[:argv.index("--")], remote.SSH)
        self.assertEqual(argv[-2:], ["web1", "tail -n 200 -- '/var/log/a b;rm -rf x.log'"])
        argv = remote.journal_argv("ssh:web1:journal:system:nginx.service", 5, grep="it's")
        self.assertEqual(argv[-2], "web1")
        self.assertIn("-u nginx.service", argv[-1])
        self.assertIn("-g 'it'\"'\"'s'", argv[-1])
        self.assertNotIn("--user", argv[-1])
        self.assertIn("BatchMode=yes", remote.SSH)


class OverSshTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin, self.home = os.path.join(self.tmp, "bin"), os.path.join(self.tmp, "there")
        os.makedirs(self.bin)
        os.makedirs(self.home)
        with open(os.path.join(self.bin, "ssh"), "w") as f:
            f.write(FAKE_SSH)
        os.chmod(os.path.join(self.bin, "ssh"), 0o755)
        self.log = os.path.join(self.home, "app.log")
        with open(self.log, "w") as f:
            f.write("2026-12-06 10:00:00 INFO start\n2026-12-06 10:00:01 ERROR it broke\n  at x\n")
        self.env = {**os.environ, "PATH": self.bin + os.pathsep + "/usr/bin:/bin", "REMOTE_HOME": self.home,
                    "HOME": self.tmp, "XDG_CONFIG_HOME": os.path.join(self.tmp, "config")}

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def logs(self, *args, **kw):
        return subprocess.run([LOGS, *args], capture_output=True, text=True, env=self.env, timeout=30, **kw)

    def test_a_files_end(self):
        p = self.logs("show", "ssh:web1:file:~/app.log", "-n", "5", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = json.loads(p.stdout)["entries"]
        self.assertEqual([(r["level"], r["trace"]) for r in rows], [("info", None), ("error", "  at x")])
        self.assertEqual(rows[0]["source"], "ssh:web1:file:~/app.log")

    def test_cant_get_in(self):
        p = self.logs("show", "ssh:down:file:app.log")
        self.assertEqual(p.returncode, 1)
        self.assertIn("Connection refused", p.stderr)

    def test_following_past_the_marker(self):
        proc = subprocess.Popen([LOGS, "show", "ssh:web1:file:app.log", "-n", "1", "-f", "--json"],
                                stdout=subprocess.PIPE, text=True, env=self.env)
        try:
            first = json.loads(proc.stdout.readline())
            self.assertEqual(first["message"], "ERROR it broke")     # only the last row: -n 1
            time.sleep(0.5)
            with open(self.log, "a") as f:
                f.write("2026-12-06 10:00:05 WARN later\n")
            later = json.loads(proc.stdout.readline())
            self.assertEqual((later["level"], later["message"]), ("warning", "WARN later"))
        finally:
            proc.terminate()
            proc.wait(5)

    def test_added_beside_the_files(self):
        with mock.patch.dict(os.environ, HOME=self.tmp, XDG_CONFIG_HOME=self.env["XDG_CONFIG_HOME"]):
            open(os.path.join(self.tmp, "mine.log"), "w").close()
            sources.add(os.path.join(self.tmp, "mine.log"))
            self.assertEqual(sources.add("ssh:web1"), ("ssh:web1:journal:system", True))
            self.assertEqual(sources.add("ssh:web1:journal:system"), ("ssh:web1:journal:system", False))
            self.assertEqual(sources.load(), ["~/mine.log"])
            rows = sources.listing([], discover=(), web=[])
            self.assertEqual([r["id"] for r in rows if r["group"] == "Remote"], ["ssh:web1:journal:system"])
            self.assertEqual(sources.kind_of("ssh:web1"), "ssh")
            self.assertTrue(sources.remove("ssh:web1"))
            self.assertFalse(sources.remove("ssh:web1"))
            self.assertEqual(sources.load("remote"), [])
            self.assertEqual(sources.load(), ["~/mine.log"])


if __name__ == "__main__":
    unittest.main()
