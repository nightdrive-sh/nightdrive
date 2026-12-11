#!/usr/bin/env python3
"""`nightdrive sync` with a machine's own values and the folders (#3360), end to end on two throwaway machines and a
Hub in memory (ndsync_test.py's): one machine's own value travels with the rest but is used and applied only there, a
theme of yours and Claude's instructions reach the other machine, a join keeps this machine's own values (moved from
its hostname to the name it joins as), and a repository from before (its .gitignore leaving folders out) carries them
after its next sync.

    .github/ci/check.py --test config/hypr/scripts/ndsync_machines_test.py
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ndsync_test as base  # noqa: E402
import ndsync_git  # noqa: E402

SETTINGS_TOOL = os.path.join(HERE, "ndsettings.py")


class Machine(base.Machine):
    def nd(self, *args):
        r = subprocess.run([sys.executable, "-I", SETTINGS_TOOL, *args], env=self.env, capture_output=True, text=True,
                           timeout=30)
        if r.returncode:
            raise AssertionError("%s: settings %s: %s" % (self.name, " ".join(args), r.stderr))
        return r.stdout

    def write(self, rel, text):
        p = os.path.join(self.settings_dir, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def read(self, rel):
        try:
            with open(os.path.join(self.settings_dir, rel)) as f:
                return f.read()
        except FileNotFoundError:
            return None

    @property
    def settings_dir(self):
        return os.path.join(self.home, ".config/nightdrive/settings")


class MachinesTest(unittest.TestCase):
    def setUp(self):
        hub = base.testhub.TestHub()
        self.url = hub.url
        self.addCleanup(hub.stop)
        self.a, self.b = Machine("a"), Machine("b")
        self.b.env["NIGHTDRIVE_HOST"] = "bhost"
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        self.a.put("theme", base.THEME)
        self.a.put("bar", base.BAR)
        for m in (self.a, self.b):
            m.run("join", self.url)

    def test_own_value_stays_on_its_machine(self):
        self.a.nsync("join", "--name", "a")
        self.b.nsync("join", "--name", "b")
        self.a.applied(), self.b.applied()
        self.a.nd("override", "--no-apply", "bar", "opacity=60")
        self.a.nsync()
        self.assertEqual(self.a.applied(), [])          # a change made here was applied when it was made
        out = self.b.nsync().stdout
        self.assertIn("The other machines' own values (not used here):\n  a: bar.json › opacity: (not set) → 60", out)
        self.assertNotIn("Changed here", out)
        self.assertEqual(json.loads(self.b.read("machines/a/bar.json")), {"opacity": 60})   # carried …
        self.assertEqual(self.b.applied(), [])                          # … but not applied
        self.assertEqual(self.b.nd("get", "bar", "opacity"), "100\n")
        self.assertEqual(self.a.nd("get", "bar", "opacity"), "60\n")
        # A change of the shared value on b reaches a, where its own value still wins
        self.b.set("bar", opacity=90)
        self.b.nsync()
        self.a.nsync("--dry-run")      # fetches it
        self.assertIn("bar.json › opacity: 100 → 90 (this machine keeps its own value)", self.a.nsync("status").stdout)
        out = self.a.nsync().stdout
        self.assertIn("but this machine keeps its own value:\n  bar.json › opacity: 100 → 90", out)
        self.assertNotIn("Changed here", out)
        self.assertEqual(self.a.get("bar")["opacity"], 90)
        self.assertEqual(self.a.nd("get", "bar", "opacity"), "60\n")

    def test_themes_and_instructions_travel(self):
        self.a.nsync("join", "--name", "a")
        self.b.nsync("join", "--name", "b")
        self.a.write("themes/yö.json", '{"name": "Yö"}\n')
        self.a.write("themes/notes.txt", "not a theme\n")
        self.a.write("claude/write.txt", "Be brief\n")
        self.a.nsync()
        self.assertIn("claude/write.txt: new", self.b.nsync().stdout)
        self.assertEqual(self.b.read("themes/yö.json"), '{"name": "Yö"}\n')
        self.assertEqual(self.b.read("claude/write.txt"), "Be brief\n")
        self.assertIsNone(self.b.read("themes/notes.txt"))              # only the settings' own files

    def test_join_keeps_this_machines_own_values(self):
        self.a.nsync("join", "--name", "a")
        self.b.put("bar", dict(base.BAR, opacity=40))
        self.b.write("machines/bhost/plugins.json", '{"keyd": "off"}\n')    # before joining: under its hostname
        self.b.nsync("join", "--name", "b")
        self.assertEqual(self.b.get("bar"), base.BAR)                        # the Hub's
        self.assertEqual(json.loads(self.b.read("machines/b/plugins.json")), {"keyd": "off"})
        self.assertIsNone(self.b.read("machines/bhost/plugins.json"))
        self.assertIn("machines/b/plugins.json", self.b.applied())     # moved by the join's write, and applied
        self.a.nsync()
        self.assertEqual(json.loads(self.a.read("machines/b/plugins.json")), {"keyd": "off"})
        self.assertNotIn("machines/b/plugins.json", self.a.applied())

    def test_a_failed_join_moves_nothing(self):
        self.a.nsync("join", "--name", "a")
        self.b.write("machines/bhost/idle.json", '{"off": 60}\n')
        self.assertIn("syncs its settings as a already", self.b.nsync("join", "--name", "a", code=1).stderr)
        self.assertEqual(json.loads(self.b.read("machines/bhost/idle.json")), {"off": 60})
        self.assertIsNone(self.b.read("machines/a/idle.json"))
        self.assertEqual(self.b.nd("get", "idle"), '{\n  "off": 60\n}\n')

    def test_a_join_as_the_first_machine_moves_its_own_values_too(self):
        self.a.write("machines/a-host/idle.json", '{"off": 60}\n')
        self.a.env["NIGHTDRIVE_HOST"] = "a-host"
        out = self.a.nsync("join", "--name", "a", "--dry-run").stdout
        self.assertIsNotNone(self.a.read("machines/a-host/idle.json"))      # a dry run moves nothing
        self.a.nsync("join", "--name", "a")
        self.assertIsNone(self.a.read("machines/a-host/idle.json"))
        self.assertEqual(json.loads(self.a.read("machines/a/idle.json")), {"off": 60})
        self.assertEqual(self.a.nd("get", "idle", "off"), "60\n")
        self.assertNotIn("deleted", out)

    def test_a_repository_from_before_carries_the_folders(self):
        self.a.nsync("join", "--name", "a")
        self.b.nsync("join", "--name", "b")
        self.a.write(".gitignore", ndsync_git.OLD_IGNORES[0])
        subprocess.run(["git", "-C", self.a.settings_dir, "commit", "-qam", "old"], env=dict(
            self.a.env, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@x", GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@x"),
            check=True)
        self.a.write("themes/mine.json", '{"name": "Mine"}\n')
        self.a.nsync()
        self.assertEqual(self.a.read(".gitignore"), ndsync_git.IGNORE)
        self.b.nsync()
        self.assertEqual(self.b.read("themes/mine.json"), '{"name": "Mine"}\n')


if __name__ == "__main__":
    unittest.main()
