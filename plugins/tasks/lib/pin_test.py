#!/usr/bin/env python3
"""A project pinned to the sidebar (#3908): `.github/ci/check.py --test plugins/tasks/lib/pin_test.py`. The place is a
file in the list's folder (so the Hub syncs it), `tasks lists` gives it, the pinned keep an order of their own that
moves and closes up, and `tasks restore` undoes a change."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Pin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        self.data = home / "tasks"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(self.data), XDG_STATE_HOME=str(home / "state"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1")
        for name in ("Alpha", "Beta", "Gamma"):
            self.ok("list-new", name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env=self.env, timeout=30)

    def ok(self, *argv):
        p = self.run_cli(argv[0], "--json", *argv[1:])
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def places(self):
        return {l["name"]: l["pinned"] for l in self.ok("lists")}

    def test_pin_is_a_file_and_listed(self):
        self.assertEqual(self.places(), {"Alpha": 0, "Beta": 0, "Gamma": 0})
        self.ok("list-pin", "Gamma")
        r = self.ok("list-pin", "Alpha")
        self.assertEqual(r["order"], ["gamma", "alpha"])
        self.assertEqual((self.data / "gamma/pinned").read_text().strip(), "1")
        self.assertEqual(self.places(), {"Alpha": 2, "Beta": 0, "Gamma": 1})

    def test_move_and_unpin_close_up(self):
        for name in ("Alpha", "Beta", "Gamma"):
            self.ok("list-pin", name)
        self.assertEqual(self.ok("list-pin", "--to", "up", "Gamma")["order"], ["alpha", "gamma", "beta"])
        self.assertEqual(self.ok("list-pin", "--to", "top", "Beta")["order"], ["beta", "alpha", "gamma"])
        self.assertEqual(self.ok("list-pin", "--after", "Gamma", "Beta")["order"], ["alpha", "gamma", "beta"])
        self.assertEqual(self.ok("list-pin", "--before", "Alpha", "Gamma")["order"], ["gamma", "alpha", "beta"])
        self.ok("list-pin", "--off", "Gamma")
        self.assertFalse((self.data / "gamma/pinned").exists())
        self.assertEqual(self.places(), {"Alpha": 1, "Beta": 2, "Gamma": 0})

    def test_up_at_the_top_stays(self):
        self.ok("list-pin", "Alpha")
        self.assertEqual(self.ok("list-pin", "--to", "up", "Alpha")["order"], ["alpha"])

    def test_before_one_not_pinned_is_refused(self):
        self.ok("list-pin", "Alpha")
        self.assertEqual(self.run_cli("list-pin", "--before", "Beta", "Alpha").returncode, 1)

    def test_tie_from_two_computers(self):
        # Pinned on two computers before they synced: both 1, the name decides, and a move numbers them again
        (self.data / "gamma/pinned").write_text("1\n")
        (self.data / "beta/pinned").write_text("1\n")
        (self.data / "alpha/pinned").write_text("junk\n")
        self.assertEqual(self.places(), {"Alpha": 0, "Beta": 1, "Gamma": 1})
        self.assertEqual(self.ok("list-pin", "--to", "down", "Beta")["order"], ["gamma", "beta"])
        self.assertEqual(self.places(), {"Alpha": 0, "Beta": 2, "Gamma": 1})

    def test_undo(self):
        self.ok("list-pin", "Alpha")
        r = self.ok("list-pin", "Beta")
        self.ok("restore", r["undo"])
        self.assertEqual(self.places(), {"Alpha": 1, "Beta": 0, "Gamma": 0})
        r = self.ok("list-pin", "--off", "Alpha")
        self.ok("restore", r["undo"])
        self.assertEqual(self.places()["Alpha"], 1)

    def test_list_look_pinned(self):
        # Claude's tasks_list_look: --pinned yes|no beside the icon and colour, one undo for both
        r = self.ok("list-look", "--icon", "ship", "--pinned", "yes", "Beta")
        self.assertEqual((r["icon"], r["pinned"]), ("ship", 1))
        self.ok("restore", r["undo"])
        self.assertEqual((self.places()["Beta"], (self.data / "beta/icon").exists()), (0, False))
        self.ok("list-look", "--pinned", "yes", "Beta")
        self.assertEqual(self.ok("list-look", "--pinned", "no", "Beta")["pinned"], 0)
        self.assertEqual(self.run_cli("list-look", "--pinned", "maybe", "Beta").returncode, 1)

    def test_new_list_pinned_when_some_are(self):
        # None pinned: nothing folds, so a new one isn't pinned either (a first pin would fold the rest)
        self.ok("list-new", "Delta")
        self.assertEqual(self.places()["Delta"], 0)
        # Some pinned: a new one goes last among them, not under More (#4135), and its undo takes it all away
        self.ok("list-pin", "Beta")
        self.ok("list-pin", "Alpha")
        r = self.ok("list-new", "Omat")
        self.assertEqual(self.places(), {"Alpha": 2, "Beta": 1, "Delta": 0, "Gamma": 0, "Omat": 3})
        self.ok("restore", r["undo"])
        self.assertEqual(self.places(), {"Alpha": 2, "Beta": 1, "Delta": 0, "Gamma": 0})
        self.assertFalse((self.data / "omat").exists())


if __name__ == "__main__":
    unittest.main()
