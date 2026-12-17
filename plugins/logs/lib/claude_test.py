#!/usr/bin/env python3
"""Tests for Claude's logs_recent and logs_sources (claude.py, mcp.json; #4426) in a throwaway home: only the journal
and Logs' own files are read (the bus and any other file refused), entries come slimmed, and a Laravel fixture read
through the command. No journal and no bus are touched: journal.units is stubbed."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claude  # noqa: E402

FIXTURE = os.path.join(HERE, "testdata", "laravel.log")


class ClaudeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = {k: os.environ.get(k) for k in ("HOME", "XDG_CONFIG_HOME")}
        os.environ["HOME"] = self.tmp
        os.environ.pop("XDG_CONFIG_HOME", None)
        logs = os.path.join(self.tmp, "Projects", "shop", "storage", "logs")
        os.makedirs(logs)
        shutil.copy(FIXTURE, os.path.join(logs, "laravel.log"))
        os.makedirs(os.path.join(self.tmp, ".ssh"))
        with open(os.path.join(self.tmp, ".ssh", "config"), "w") as f:
            f.write("Host x\n")

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp)

    def test_only_the_journal_and_logs_own_files(self):
        self.assertIsNone(claude.allowed("journal:nightdrive-mail-sync.service"))
        self.assertIsNone(claude.allowed("journal:system"))
        self.assertIsNone(claude.allowed("file:~/Projects/shop/storage/logs/laravel.log"))
        self.assertIsNone(claude.allowed(f"file:{self.tmp}/Projects/shop/storage/logs/laravel.log"))
        self.assertIn("signals_recent", claude.allowed("signals"))
        self.assertIn("signals_recent", claude.allowed("signals:mail.*"))
        self.assertIn("not among Logs' files", claude.allowed("file:~/.ssh/config"))
        self.assertIn("not among Logs' files", claude.allowed("file:~/Projects/shop/storage/logs/../../../.ssh/config"))
        self.assertIn("not a source", claude.allowed("/etc/passwd"))
        self.assertIsNone(claude.allowed("docker:web"))
        self.assertIn("other machines", claude.allowed("ssh:server:journal:system"))

    def test_slim(self):
        e = {"time": "2026-12-05T10:00:00.000+02:00", "ts": 1.0, "level": "error", "source": "journal:x",
             "unit": "x.service", "topic": None, "message": "m" * (claude.MAX_MESSAGE + 5),
             "trace": "\n".join(f"#{i}" for i in range(claude.MAX_TRACE + 3)),
             "data": {"cursor": "s=…", "pid": "1", "identifier": "x", "token": "abc"}}
        s = claude.slim(e)
        self.assertEqual(set(s), {"time", "level", "unit", "message", "trace", "data"})
        self.assertTrue(s["message"].endswith(" …"))
        self.assertEqual(len(s["message"]), claude.MAX_MESSAGE + 2)
        self.assertEqual(s["trace"].splitlines()[0], "… 3 lines above")
        self.assertEqual(s["trace"].splitlines()[-1], f"#{claude.MAX_TRACE + 2}")
        self.assertEqual(json.loads(s["data"]), {"identifier": "x", "token": "abc"})   # a string the mask reads
        self.assertEqual(claude.slim({"time": None, "level": "info", "message": "hi", "data": {"pid": "2"}}),
                         {"time": None, "level": "info", "message": "hi"})

    def run_cmd(self, *args):
        return subprocess.run([sys.executable, "-I", os.path.join(HERE, "claude.py"), *args], capture_output=True,
                              text=True, timeout=30, env={**os.environ, "PATH": "/usr/bin:/bin"})

    def test_recent_reads_a_laravel_log(self):
        p = self.run_cmd("recent", "-n", "2", "--level", "error", "--", "file:~/Projects/shop/storage/logs/laravel.log")
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        self.assertEqual(out["source"], "file:~/Projects/shop/storage/logs/laravel.log")
        self.assertEqual([e["level"] for e in out["entries"]], ["critical", "error"])
        p = self.run_cmd("recent", "--grep", "undefined method", "--", "file:~/Projects/shop/storage/logs/laravel.log")
        e = json.loads(p.stdout)["entries"][0]
        self.assertIn("#1 {main}", e["trace"])
        self.assertEqual(json.loads(e["data"])["context"], {"userId": 7})

    def test_recent_refuses_with_a_reason(self):
        p = self.run_cmd("recent", "--", "file:~/.ssh/config")
        self.assertEqual(p.returncode, 1)
        self.assertIn("logs_sources lists them", p.stderr)
        self.assertEqual(p.stdout, "")

    def test_sources_has_no_signals(self):
        orig, orig_boxes = claude.journal.units, claude.containers.container_sources
        claude.journal.units = lambda: ["nightdrive-mail-sync.service", "pipewire.service"]
        claude.containers.container_sources = lambda: [{"id": "docker:web", "title": "web", "group": "Containers"}]
        orig_web = claude.sources.web_sources
        claude.sources.web_sources = lambda: [{"id": "file:/var/log/httpd/error_log", "title": "Apache · error_log",
                                               "group": "Web", "denied": True}]
        try:
            from io import StringIO
            from contextlib import redirect_stdout
            buf = StringIO()
            with redirect_stdout(buf):
                claude.list_sources()
        finally:
            claude.journal.units, claude.containers.container_sources = orig, orig_boxes
            claude.sources.web_sources = orig_web
        rows = json.loads(buf.getvalue())["sources"]
        self.assertTrue(rows[-2]["denied"])
        ids = [r["id"] for r in rows]
        self.assertEqual(ids, ["journal:nightdrive-mail-sync.service", "journal:user", "journal:pipewire.service",
                               "journal:system", "file:~/Projects/shop/storage/logs/laravel.log",
                               "file:/var/log/httpd/error_log", "docker:web"])


if __name__ == "__main__":
    unittest.main()
