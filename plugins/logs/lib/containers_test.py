#!/usr/bin/env python3
"""Tests for containers as Logs' sources (containers.py): `ps` of both engines with podman-docker's twins left out,
`logs --timestamps` lines (the engine's time, a program's own taken out, an indented line folded only right after the
one above), and the commands. No engine is run: `ps` is a stand-in."""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import containers  # noqa: E402
import entry       # noqa: E402
import sources     # noqa: E402

PODMAN_PS = json.dumps([
    {"Names": ["db"], "Id": "c398c7691ae1f616307ec7def20c86dee5e73d31b408e83025763036c8860433", "State": "exited",
     "Image": "mariadb:11"},
    {"Names": ["web"], "Id": "aa11bb22cc33dd44", "State": "running", "Image": "nginx"}])
DOCKER_PS = "\n".join(json.dumps(x) for x in [
    {"Names": "app-1", "ID": "96ae106e5641", "State": "running", "Image": "dashboard-app"},
    {"Names": "db", "ID": "c398c7691ae1", "State": "exited", "Image": "mariadb:11"}])   # podman's db, through its shim

LINES = """2026-12-05T21:09:20.875431000Z 2026-12-05 21:09:20 0 [Note] InnoDB: ready
2026-12-05T21:09:21.000000000Z ERROR something broke
2026-12-05T21:09:21.000100000Z     at Foo.bar(Foo.java:1)
2026-12-05T21:09:24.000000000Z   2026-12-05 21:09:24 GET / ........ ~ 0.1ms
2026-12-05T21:09:26.000000000Z   2026-12-05 21:09:26 GET /x ....... ~ 0.1ms
2026-12-05T21:09:27.000000000Z [Warning] Aborted connection
"""


def fake_run(outputs):
    def run(argv, **kw):
        engine = argv[0]
        if engine not in outputs:
            raise FileNotFoundError(engine)
        code, out = outputs[engine]
        return subprocess.CompletedProcess(argv, code, out, "")
    return run


class ContainersTest(unittest.TestCase):
    def test_both_engines_running_first_twins_once(self):
        rows = containers.container_sources(fake_run({"podman": (0, PODMAN_PS), "docker": (0, DOCKER_PS)}))
        self.assertEqual([r["id"] for r in rows], ["docker:app-1", "podman:web", "podman:db"])
        self.assertEqual(rows[0]["group"], "Containers")
        self.assertTrue(rows[1]["running"])
        self.assertFalse(rows[2]["running"])

    def test_an_engine_missing_or_refusing_adds_none(self):
        rows = containers.container_sources(fake_run({"docker": (1, "permission denied")}))
        self.assertEqual(rows, [])
        rows = containers.container_sources(fake_run({"podman": (0, "not json")}))
        self.assertEqual(rows, [])

    def test_lines(self):
        p = containers.Parser("docker:db")
        rows = []
        for line in LINES.split("\n"):
            rows += p.push(line)
        rows += p.flush()
        self.assertEqual([r["message"] for r in rows], [
            "0 [Note] InnoDB: ready", "ERROR something broke", "GET / ........ ~ 0.1ms", "GET /x ....... ~ 0.1ms",
            "[Warning] Aborted connection"])
        self.assertEqual([r["level"] for r in rows], ["notice", "error", "info", "info", "warning"])
        self.assertEqual(rows[1]["trace"], "    at Foo.bar(Foo.java:1)")
        self.assertEqual(rows[0]["ts"], entry.to_epoch("2026-12-05T21:09:20.875431+00:00"))
        self.assertIsNone(rows[2]["trace"])

    def test_argv(self):
        self.assertEqual(containers.argv("podman:web", 50),
                         ["podman", "logs", "--timestamps", "--tail", "50", "--", "web"])
        self.assertEqual(containers.argv("docker:web", 5, since=0, follow=True),
                         ["docker", "logs", "--timestamps", "--tail", "5", "--since", "1970-01-01T00:00:00Z",
                          "--follow", "--", "web"])
        for bad in ("docker:", "docker:-rm", "lxc:web", "docker:a b"):
            with self.assertRaises(ValueError):
                containers.argv(bad)

    def test_kind(self):
        self.assertEqual(sources.kind_of("docker:web"), "docker")
        self.assertEqual(sources.kind_of("podman:web"), "podman")
        with self.assertRaises(ValueError):
            sources.kind_of("docker:")


if __name__ == "__main__":
    unittest.main()
