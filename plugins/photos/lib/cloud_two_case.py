"""Two computers and one cloud, for cloud_browse_test: the desk, which writes it, and a laptop with a home of its own, whose every word
to rclone is written down. After each of the laptop's commands the cloud is what it was, to the time of each file."""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud_case import LIB, REAL  # noqa: E402
from cloud_room_case import Room  # noqa: E402

ASKS = {"lsjson", "cat", "hashsum", "listremotes", "backend", "copy"}       # copy: what brings small pictures here


class Two(Room):
    def setUp(self):
        super().setUp()
        self.lap = self.home / "laptop"
        (self.lap / "Pictures").mkdir(parents=True)
        (self.lap / "bin").mkdir()
        self.log = self.lap / "asked"
        (self.lap / "bin/rclone").write_text(f'#!/bin/bash\necho "$*" >> {self.log}\nexec {REAL} "$@"\n')
        (self.lap / "bin/rclone").chmod(0o755)

    def on(self, who, *args):
        """photos ARGS on a computer of that name"""
        code = (f"import sys, os, types; sys.path.insert(0, {str(LIB)!r}); import photos; from cloud import conf\n"
                f"conf.machine = lambda: {who!r}\nos.uname = lambda: types.SimpleNamespace(nodename={who!r})\n"
                f"sys.exit(photos.main({list(map(str, args))!r}))")
        env = {**os.environ}
        if who == "laptop":
            env.update(HOME=str(self.lap), PATH=f"{self.lap}/bin:{os.environ['PATH']}")
        return subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=100, env=env)

    def desk(self, *args, ok=True):
        r = self.on("desk", *args, "--json")
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return json.loads(r.stdout) if r.stdout else None

    def laptop(self, *args, ok=True):
        before = self.box_now()
        r = self.on("laptop", *args, "--json")
        self.assertEqual(self.box_now(), before, f"{args} changed the cloud")
        self.assertOnlyAsked()
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        lines = r.stdout.splitlines()
        return json.loads(lines[-1]) if lines else r.stderr

    def box_now(self):
        return {str(p.relative_to(self.box)): (p.is_file() and p.read_bytes(), p.stat().st_mtime_ns) for p in self.box.rglob("*")} \
            if self.box.exists() else {}

    def assertOnlyAsked(self):
        for line in self.log.read_text().splitlines() if self.log.exists() else []:
            words = [w for w in line.split() if not w.startswith("--")]
            self.assertIn(words[0], ASKS, line)
            if words[0] == "copy":
                self.assertTrue(words[-1].startswith(str(self.lap)) and words[-2] == f"{self.box}/.nightdrive-cloud/thumbs", line)

    def send(self):
        got = self.desk("cloud", "upload")
        self.assertIsNone(got["error"])
        return got

    def written(self, n=3):
        """n photos of the desk's in the cloud"""
        for i in range(n):
            self.shot(i)
        self.desk("cloud", "setup", self.box)
        self.send()

    def looked(self, n=3):
        """And the laptop looks at it"""
        self.written(n)
        self.laptop("cloud", "setup", self.box)
        self.laptop("cloud", "refresh")

    @staticmethod
    def shown(got):
        """What a timeline shows, wherever the originals are"""
        return [{k: p[k] for k in ("file", "taken", "width", "height", "key", "thumb")} for m in got["months"] for p in m["photos"]]

    def assertSameTimeline(self):
        mine = self.laptop("timeline")
        self.assertEqual(self.shown(mine), self.shown(self.desk("timeline")))
        self.assertFalse([p["file"] for m in mine["months"] for p in m["photos"] if p["here"] or not p["thumb"]])

    def cached(self):
        return sorted(p.name for p in self.lap.glob(".cache/nightdrive/photos/*/originals/*/*"))
