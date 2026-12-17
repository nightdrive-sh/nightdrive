#!/usr/bin/env python3
"""A project's icon and colour (#3882): `.github/ci/check.py --test plugins/tasks/lib/look_test.py`. They are files in
the list's folder (so the Hub syncs them), `tasks lists` gives them, "" goes back to the plain folder, a bad one is
refused, and `tasks restore` undoes a change."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Look(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        self.data = home / "tasks"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(self.data), XDG_STATE_HOME=str(home / "state"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1")
        self.ok("list-new", "Deck")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env=self.env, timeout=30)

    def ok(self, *argv):
        p = self.run_cli(argv[0], "--json", *argv[1:])
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def listed(self):
        return {l["name"]: l for l in self.ok("lists")}["Deck"]

    def test_set_shows_and_syncs_as_files(self):
        r = self.ok("list-look", "--icon", "disc-3", "--color", "amber", "Deck")
        self.assertEqual((r["icon"], r["color"]), ("disc-3", "#e8b974"))
        self.assertEqual((self.data / "deck/icon").read_text().strip(), "disc-3")
        self.assertEqual((self.data / "deck/color").read_text().strip(), "#e8b974")
        self.assertEqual((self.listed()["icon"], self.listed()["color"]), ("disc-3", "#e8b974"))

    def test_plain_list_and_reset(self):
        self.assertEqual((self.listed()["icon"], self.listed()["color"]), ("", ""))
        self.ok("list-look", "--icon", "disc-3", "--color", "#7198EB", "Deck")
        self.assertEqual(self.listed()["color"], "#7198eb")
        self.ok("list-look", "--icon", "", "--color", "", "Deck")
        self.assertFalse((self.data / "deck/icon").exists())
        self.assertEqual((self.listed()["icon"], self.listed()["color"]), ("", ""))

    def test_one_alone_keeps_the_other(self):
        self.ok("list-look", "--icon", "disc-3", "--color", "teal", "Deck")
        self.ok("list-look", "--color", "red", "Deck")
        self.assertEqual((self.listed()["icon"], self.listed()["color"]), ("disc-3", "#f7768e"))

    def test_refused(self):
        for args in (["--color", "pink"], ["--color", "#12345"], ["--icon", "../x"]):
            p = self.run_cli("list-look", *args, "Deck")
            self.assertEqual(p.returncode, 1, p.stdout)
        self.assertFalse((self.data / "deck/color").exists())

    def test_metasync_alpha_and_junk(self):
        (self.data / "deck/color").write_text("#AABBCCFF\n")
        (self.data / "deck/icon").write_text("not an icon!\n")
        self.assertEqual((self.listed()["icon"], self.listed()["color"]), ("", "#aabbcc"))

    def test_undo(self):
        self.ok("list-look", "--icon", "ship", "--color", "teal", "Deck")
        r = self.ok("list-look", "--icon", "disc-3", "Deck")
        self.ok("restore", r["undo"])
        self.assertEqual((self.listed()["icon"], self.listed()["color"]), ("ship", "#7ae2de"))
        first = self.ok("list-look", "--color", "red", "Deck")
        self.ok("restore", first["undo"])
        self.assertEqual(self.listed()["color"], "#7ae2de")

    def test_palette(self):
        p = self.ok("list-look", "--palette")
        self.assertIn({"name": "violet", "color": "#c071eb"}, p["colors"])
        self.assertIn("folder", p["icons"])


if __name__ == "__main__":
    unittest.main()
