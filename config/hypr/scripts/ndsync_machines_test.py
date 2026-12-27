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
import pty
import shutil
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
        hub = self.hub = base.testhub.TestHub()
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

    def test_a_join_from_a_hostname_another_machine_syncs_as(self):
        """Its own values move to its name, and the other machine's of that name stay (#5026)."""
        self.a.nsync("join", "--name", "a")
        self.a.nd("override", "--no-apply", "bar", "opacity=60")
        self.a.nsync()
        self.b.env["NIGHTDRIVE_HOST"] = "a"
        self.b.write("machines/a/bar.json", '{"opacity": 40}\n')
        self.b.write("machines/a/idle.json", '{"off": 60}\n')
        out = self.b.nsync("join", "--name", "b").stdout
        self.assertIn("The other machines' own values (not used here):\n  a: bar.json › opacity: (not set) → 60", out)
        self.assertNotIn("idle.json", out)
        self.assertEqual(json.loads(self.b.read("machines/a/bar.json")), {"opacity": 60})
        self.assertIsNone(self.b.read("machines/a/idle.json"))
        self.assertEqual(json.loads(self.b.read("machines/b/bar.json")), {"opacity": 40})
        self.assertEqual(json.loads(self.b.read("machines/b/idle.json")), {"off": 60})
        self.assertEqual(self.b.nd("get", "bar", "opacity"), "40\n")
        self.a.nsync()
        self.assertEqual(json.loads(self.a.read("machines/a/bar.json")), {"opacity": 60})
        self.assertIsNone(self.a.read("machines/a/idle.json"))
        self.assertEqual(self.a.nd("get", "bar", "opacity"), "60\n")

    def b_joined_from_hostname_a(self):
        """a with a value of its own, and b, whose hostname is a, joined as b and both in sync."""
        self.a.nsync("join", "--name", "a")
        self.a.nd("override", "--no-apply", "bar", "opacity=60")
        self.a.nsync()
        self.b.env["NIGHTDRIVE_HOST"] = "a"
        self.b.nsync("join", "--name", "b")
        self.a.nsync()      # at b's commit

    def a_keeps_its_value(self):
        self.a.nsync()
        for m in (self.a, self.b):
            self.assertEqual(json.loads(m.read("machines/a/bar.json")), {"opacity": 60})
        self.assertEqual(self.a.nd("get", "bar", "opacity"), "60\n")

    def break_as_bundle(self):
        with open(os.path.join(self.a.state, "bundles/a.bundle"), "w") as f:
            f.write("broken")
        self.a.run("sync")

    def test_a_join_again_from_a_hostname_another_machine_syncs_as(self):
        """Its sync state wiped: the other's values stay then too, and don't become its own (#5026)."""
        self.b_joined_from_hostname_a()
        shutil.rmtree(self.b.state)
        self.b.write("machines/a/idle.json", '{"off": 60}\n')       # made here while it wasn't joined
        out = self.b.nsync("join", "--name", "b").stdout
        self.assertNotIn("bar.json", out)
        self.assertIsNone(self.b.read("machines/b/bar.json"))
        self.assertIsNone(self.b.read("machines/a/idle.json"))
        self.assertEqual(json.loads(self.b.read("machines/b/idle.json")), {"off": 60})
        self.assertEqual(self.b.nd("get", "bar", "opacity"), "100\n")
        self.a_keeps_its_value()

    def test_a_join_cut_short_then_again(self):
        """Stopped after its files were written, before its name was (#5026)."""
        self.b_joined_from_hostname_a()
        os.unlink(os.path.join(self.b.state, "machine"))
        self.b.nsync("join", "--name", "b")
        self.assertIsNone(self.b.read("machines/b/bar.json"))
        self.a_keeps_its_value()

    def test_a_join_again_when_no_bundle_can_be_read(self):
        """As the first machine, but with another's values in its files (#5026)."""
        self.b_joined_from_hostname_a()
        shutil.rmtree(self.b.state)
        self.break_as_bundle()
        self.assertIn("a's bundle can't be read", self.b.nsync("join", "--name", "b").stdout)
        self.assertIsNone(self.b.read("machines/b/bar.json"))
        self.a_keeps_its_value()

    def test_a_join_again_under_a_new_name_takes_its_values_along(self):
        """Its old name's bundle on the Hub isn't taken for another machine's values: they are its own."""
        self.b.nsync("join", "--name", "bhost")
        self.b.nd("override", "--no-apply", "bar", "opacity=40")
        self.b.nsync()
        shutil.rmtree(self.b.state)
        self.b.nsync("join", "--name", "b")
        self.assertEqual(json.loads(self.b.read("machines/b/bar.json")), {"opacity": 40})

    def test_a_join_from_the_hostname_of_a_machine_whose_bundle_is_broken(self):
        """Left out of the merge, but its values come with another machine's bundle and stay (#5026)."""
        c = Machine("c")
        self.addCleanup(c.close)
        c.run("join", self.url)
        self.a.nsync("join", "--name", "a")
        self.a.nd("override", "--no-apply", "bar", "opacity=60")
        self.a.nsync()
        c.nsync("join", "--name", "c")
        self.break_as_bundle()
        self.b.env["NIGHTDRIVE_HOST"] = "a"
        out = self.b.nsync("join", "--name", "b").stdout
        self.assertIn("a's bundle can't be read", out)
        self.assertEqual(json.loads(self.b.read("machines/a/bar.json")), {"opacity": 60})

    def reinstall_a(self):
        """a as a fresh install: the same name and Hub, nothing of its own left."""
        c = Machine("c")
        self.addCleanup(c.close)
        c.env["NIGHTDRIVE_HOST"] = "a"
        c.run("join", self.url)
        return c

    def a_and_b(self):
        self.a.nsync("join", "--name", "a")
        self.a.nd("override", "--no-apply", "bar", "opacity=60")
        self.a.nsync()
        self.b.nsync("join", "--name", "b")

    def test_a_reinstalled_machine_gets_its_values_back(self):
        """Its name is its bundle's on the Hub: --reinstalled takes it back, its own values with it (#5027)."""
        self.a_and_b()
        self.a.nd("override", "--no-apply", "idle", "off=60")
        self.a.set("theme", color="red")
        self.a.nsync()                                  # nobody has fetched this yet
        c = self.reinstall_a()
        c.write("machines/a/bar.json", '{"hidden": []}\n')      # set since the install: kept with the old ones
        self.assertIn("--name a --reinstalled", c.nsync("join", code=1).stderr)
        c.nsync("join", "--reinstalled", "--dry-run")
        self.assertIsNone(c.read("machines/a/idle.json"))
        self.assertIn("Its settings from before are back", c.nsync("join", "--reinstalled").stdout)
        want = {"opacity": 60, "hidden": []}
        self.assertEqual(json.loads(c.read("machines/a/bar.json")), want)
        self.assertEqual(c.nd("get", "idle", "off"), "60\n")
        self.assertEqual(c.get("theme")["color"], "red")
        self.assertIn("machines/a/idle.json", c.applied())
        self.b.nsync()
        self.assertEqual(json.loads(self.b.read("machines/a/bar.json")), want)
        # Its history is its own from now on: a join again asks nothing
        shutil.rmtree(c.state)
        c.nsync("join")
        self.assertEqual(json.loads(c.read("machines/a/bar.json")), want)

    def test_the_only_machine_reinstalled(self):
        self.a.nsync("join", "--name", "a")
        self.a.nd("override", "--no-apply", "bar", "opacity=60")
        self.a.nsync()
        c = self.reinstall_a()
        self.assertNotIn("first machine", c.nsync("join", "--reinstalled").stdout)
        self.assertEqual(c.nd("get", "bar", "opacity"), "60\n")
        self.assertEqual(c.get("theme"), base.THEME)

    def test_a_reinstalled_machine_is_asked_in_a_terminal(self):
        self.a_and_b()
        c = self.reinstall_a()
        for answer, code in (("n", 1), ("y", 0)):
            main, term = pty.openpty()
            try:
                os.write(main, answer.encode() + b"\n")
                r = subprocess.run([sys.executable, "-I", base.TOOL, "join"], env=c.env, stdin=term,
                                   capture_output=True, text=True, timeout=60)
            finally:
                os.close(term)
                os.close(main)
            self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertEqual(json.loads(c.read("machines/a/bar.json")), {"opacity": 60})

    def test_a_reinstalled_machine_whose_bundle_is_gone_from_the_hub(self):
        """Its values come with the others' bundles, and stay (#5027), under another name too."""
        for name in ("a", "new"):
            with self.subTest(name):
                self.setUp()
                self.a_and_b()
                del self.hub.mem.files[("settings", "a.bundle")]
                c = self.reinstall_a()
                c.nsync("join", "--name", name)
                self.assertEqual(json.loads(c.read("machines/a/bar.json")), {"opacity": 60})
                self.assertEqual(c.nd("get", "bar", "opacity"), "60\n" if name == "a" else "100\n")
                self.b.nsync()
                self.assertEqual(json.loads(self.b.read("machines/a/bar.json")), {"opacity": 60})

    def test_a_join_again_doesnt_take_another_machines_name(self):
        """Its state wiped, with another machine's last commit merged in its own history (#5027)."""
        self.a_and_b()
        self.b.nsync()
        shutil.rmtree(self.b.state)
        self.assertIn("syncs its settings as a already", self.b.nsync("join", "--name", "a", code=1).stderr)
        self.b.nsync("join", "--name", "b")
        self.a_keeps_its_value()

    def test_an_old_bundle_that_cant_be_read_stays(self):
        """Stopped before this machine's own is sent over it (#5027)."""
        self.a_and_b()
        self.break_as_bundle()
        sent = self.hub.mem.files[("settings", "a.bundle")]["hash"]
        c = self.reinstall_a()
        self.assertIn("can't be read", c.nsync("join", "--reinstalled", code=1).stderr)
        self.assertIsNone(c.read("machines/a/bar.json"))
        self.assertEqual(self.hub.mem.files[("settings", "a.bundle")]["hash"], sent)

    def test_a_join_tried_under_another_name_first(self):
        """It fetched the machine's own bundle as another's; its own name is still its own (#5027)."""
        self.a_and_b()
        shutil.rmtree(self.b.state)
        self.b.nsync("join", "--dry-run")
        self.b.nsync("join", "--name", "b")

    def break_git(self, m, command):
        """m's git fails at command from now on, until the function returned is called."""
        d = os.path.join(m.home, "broken-git")
        os.makedirs(d)
        with open(os.path.join(d, "git"), "w") as f:
            f.write('#!/bin/bash\nfor a in "$@"; do [ "$a" = %s ] && { echo "%s broke" >&2; exit 128; }; done\n'
                    'exec %s "$@"\n' % (command, command, shutil.which("git")))
        os.chmod(f.name, 0o755)
        path = m.env["PATH"]
        m.env["PATH"] = d + ":" + path
        return lambda: m.env.update(PATH=path)

    def test_a_join_that_git_stopped_then_again(self):
        """Nothing of it is left: no file or name, nor a ref of what it fetched, and the next try goes through (#6169)."""
        self.a_and_b()
        c = self.reinstall_a()
        mend = self.break_git(c, "write-tree")
        for more in (("--dry-run",), ()):
            self.assertIn("write-tree broke", c.nsync("join", "--reinstalled", *more, code=1).stderr)
        mend()
        self.assertIsNone(c.read("machines/a/bar.json"))
        self.assertFalse(os.path.exists(os.path.join(c.state, "machine")))
        # refs/nightdrive/sent may stay: what the Hub has of this machine, as true for the next try
        self.assertEqual(ndsync_git.Repo(c.settings_dir).text("for-each-ref", "refs/remotes/", "refs/nightdrive/old"), "")
        c.nsync("join", "--reinstalled")
        self.assertEqual(json.loads(c.read("machines/a/bar.json")), {"opacity": 60})

    def test_a_join_that_git_stopped_under_another_name(self):
        """The machine's own bundle, fetched as another's, doesn't take its name from it (#6169)."""
        self.a_and_b()
        shutil.rmtree(self.b.state)
        mend = self.break_git(self.b, "write-tree")
        self.assertIn("write-tree broke", self.b.nsync("join", "--name", "other", code=1).stderr)
        mend()
        self.b.nsync("join", "--name", "b")

    def test_a_join_that_was_killed_under_another_name(self):
        """Nothing tidied after it: the name is asked about, and --reinstalled takes it (#6169)."""
        self.a_and_b()
        shutil.rmtree(self.b.state)
        r = ndsync_git.Repo(self.b.settings_dir)
        r.git("update-ref", "refs/remotes/b/main", r.head())
        self.assertIn("--name b --reinstalled", self.b.nsync("join", "--name", "b", code=1).stderr)
        self.b.nsync("join", "--name", "b", "--reinstalled")
        self.b.nsync()

    def test_a_join_that_git_stopped_after_its_files(self):
        """Merged, but without its name: the next try still knows another machine's values from its own (#6169)."""
        self.a_and_b()
        c = self.reinstall_a()      # its hostname is a's, its name isn't
        c.nsync("join", "--name", "c", "--dry-run")
        index = os.path.join(c.settings_dir, ".git/index.lock")
        open(index, "w").close()
        for _ in range(2):          # stopped at its own commit's index, then at the merge's
            self.assertIn("read-tree", c.nsync("join", "--name", "c", code=1).stderr)
        self.assertEqual(json.loads(c.read("machines/a/bar.json")), {"opacity": 60})
        os.unlink(index)
        c.nsync("join", "--name", "c")
        self.assertIsNone(c.read("machines/c/bar.json"))
        self.assertEqual(c.nd("get", "bar", "opacity"), "100\n")

    def test_a_sync_whose_tidying_fails_is_done(self):
        """Said in a warning; the sync's own result stands (#6169)."""
        self.a.nsync("join", "--name", "a")
        self.break_git(self.a, "maintenance")
        self.a.set("theme", color="red")
        self.assertIn("couldn't be tidied", self.a.nsync().stdout)
        with open(os.path.join(self.a.state, "status.json")) as f:
            st = json.load(f)
        self.assertEqual((st["state"], st["sent"]), ("ok", True))

    def test_a_restored_machine_takes_its_newer_values(self):
        """Back from a backup older than its last sync: the values sent since win over the restored ones (#5027)."""
        self.a_and_b()
        saved = self.a.home + "-settings"
        shutil.copytree(self.a.settings_dir, saved)
        self.addCleanup(shutil.rmtree, saved, True)
        self.a.nd("override", "--no-apply", "bar", "opacity=70")
        self.a.nsync()
        shutil.rmtree(self.a.settings_dir)
        shutil.copytree(saved, self.a.settings_dir)
        shutil.rmtree(self.a.state)
        self.assertIn("--reinstalled", self.a.nsync("join", "--name", "a", code=1).stderr)
        self.a.nsync("join", "--name", "a", "--reinstalled")
        self.assertEqual(json.loads(self.a.read("machines/a/bar.json")), {"opacity": 70})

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
