#!/usr/bin/env python3
"""`nightdrive sync` end to end (#3359): two machines, each a throwaway home of its own (config/hub/lib/devices.py),
joined to a Hub in memory (testhub.py), their settings carried as git bundles. A change on one is on the other after a
sync, changes to different keys merge, the same key changed on both stops the sync with both values and writes
nothing, a Hub out of reach breaks nothing, and an apply cut off is finished. The desktop's apply commands are only
recorded (NIGHTDRIVE_SYNC_APPLY_LOG).

    .github/ci/check.py --test config/hypr/scripts/ndsync_test.py
"""
import json
import os
import pty
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HUB_LIB = os.path.normpath(os.path.join(HERE, "../../hub/lib"))
sys.path.insert(0, HUB_LIB)
import devices  # noqa: E402
import testhub  # noqa: E402

TOOL = os.path.join(HERE, "ndsync.py")


class Machine(devices.Device):
    def __init__(self, name):
        super().__init__(name)
        self.settings = os.path.join(self.home, ".config/nightdrive/settings")
        self.state = os.path.join(self.home, ".local/state/nightdrive/sync")
        self.env["NIGHTDRIVE_SYNC_APPLY_LOG"] = os.path.join(self.home, "applied")
        self.env["GIT_CONFIG_NOSYSTEM"] = "1"
        # The programs' side (#3361) asks a machine of its own: nothing installed, nothing to read from this one's
        self.fake = os.path.join(self.home, "programs-fake.json")
        self.machine({})
        self.env["NIGHTDRIVE_PROGRAMS_FAKE"] = self.fake

    def machine(self, d):
        """What ndsync_system.Fake says this machine has."""
        with open(self.fake, "w") as f:
            json.dump(d, f)

    def has(self):
        with open(self.fake) as f:
            return json.load(f)

    def nsync(self, *args, code=0):
        r = subprocess.run([sys.executable, "-I", TOOL] + list(args), env=self.env, capture_output=True, text=True,
                           timeout=60, stdin=subprocess.DEVNULL)
        if code is not None and r.returncode != code:
            raise AssertionError("%s: sync %s exited %d: %s%s" % (self.name, " ".join(args), r.returncode, r.stdout,
                                                                 r.stderr))
        return r

    def put(self, area, values):
        os.makedirs(self.settings, exist_ok=True)
        with open(os.path.join(self.settings, area + ".json"), "w") as f:
            f.write(json.dumps(values, indent=2, sort_keys=True) + "\n")

    def get(self, area):
        with open(os.path.join(self.settings, area + ".json")) as f:
            return json.load(f)

    def set(self, area, **kw):
        v = self.get(area)
        v.update(kw)
        self.put(area, v)

    def applied(self):
        """The files whose apply ran since the last look."""
        p = self.env["NIGHTDRIVE_SYNC_APPLY_LOG"]
        try:
            with open(p) as f:
                out = sorted(set(f.read().split()))
        except FileNotFoundError:
            return []
        os.unlink(p)
        return out


THEME = {"color": "violet", "look": {"font": "Inter", "radius": 8}, "name": "default"}
BAR = {"hidden": ["home", "logo"], "opacity": 100, "order": ["clock", "wifi"]}


class SyncTest(unittest.TestCase):
    def setUp(self):
        hub = testhub.TestHub()
        self.url = hub.url
        self.addCleanup(hub.stop)
        self.a, self.b = Machine("a"), Machine("b")
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        self.a.put("theme", THEME)
        self.a.put("bar", BAR)
        self.b.put("theme", dict(THEME, color="blue"))
        for m in (self.a, self.b):
            m.run("join", self.url)

    def join_both(self):
        self.a.nsync("join", "--name", "a")
        self.b.nsync("join", "--name", "b")
        self.a.applied(), self.b.applied()

    def test_the_first_machine_sets_them_and_the_second_takes_them(self):
        out = self.a.nsync("join", "--name", "a", "--dry-run").stdout
        self.assertIn("its settings would go on the Hub", out)
        self.assertNotIn("Nothing to sync", out)
        out = self.a.nsync("join", "--name", "a").stdout
        self.assertIn("first machine", out)
        self.assertNotIn("→", out)                          # nothing of its own changed
        self.assertNotIn("Sent from here", out)
        out = self.b.nsync("join", "--name", "b").stdout
        self.assertEqual(self.b.get("theme"), THEME)       # its own blue stays in its history only
        self.assertEqual(self.b.get("bar"), BAR)
        self.assertEqual(self.b.applied(), ["bar.json", "theme.json"])
        self.assertIn("theme.json › color: \"blue\" → \"violet\"", out)
        log = subprocess.run(["git", "-C", self.b.settings, "log", "--format=%s"], capture_output=True, text=True)
        self.assertIn("b's settings before joining", log.stdout)

    def test_a_change_on_one_is_on_the_other_after_a_sync(self):
        self.join_both()
        self.b.set("bar", opacity=80)
        out = self.b.nsync().stdout
        self.assertIn("bar.json › opacity: 100 → 80", out)
        self.assertIn("on the Hub", out)
        self.a.nsync()
        self.assertEqual(self.a.get("bar")["opacity"], 80)
        self.assertEqual(self.a.applied(), ["bar.json"])
        self.assertIn("Up to date", self.a.nsync().stdout)
        self.assertEqual(self.a.applied(), [])

    def test_changes_to_different_keys_merge(self):
        self.join_both()
        self.a.set("theme", color="red")
        self.a.set("bar", hidden=["home", "logo", "deck"])
        self.b.set("theme", look={"font": "DM Sans", "radius": 8})
        self.b.set("bar", hidden=["logo", "wifi"])      # home shown again, wifi hidden
        self.a.nsync()
        self.b.nsync()
        self.a.nsync()
        for m in (self.a, self.b):
            self.assertEqual(m.get("theme"), {"color": "red", "look": {"font": "DM Sans", "radius": 8},
                                              "name": "default"})
            self.assertEqual(sorted(m.get("bar")["hidden"]), ["deck", "logo", "wifi"])

    def test_the_same_key_changed_on_both_stops_and_shows_both(self):
        self.join_both()
        self.a.set("theme", color="red")
        self.a.nsync()
        self.b.set("theme", color="green")
        self.b.set("bar", opacity=90)
        r = self.b.nsync(code=3)
        self.assertIn('here (b): "green"', r.stdout)
        self.assertIn('a: "red"', r.stdout)
        self.assertEqual(self.b.get("theme")["color"], "green")     # nothing written, nothing applied
        self.assertEqual(self.b.applied(), [])
        st = json.loads(self.b.nsync("status", "--json").stdout)
        self.assertEqual(st["state"], "conflict")
        self.assertEqual(st["conflicts"][0]["name"], "theme.json › color")
        out = self.b.nsync("status").stdout
        self.assertIn('theme.json › color\n    here (b): "green"\n    a: "red"', out)
        self.assertIn("not sent yet:\n  bar.json › opacity: 100 → 90\n  theme.json", out)
        self.assertNotIn("Nothing changed", out)
        self.b.nsync("--keep", "there")
        self.assertNotIn("not sent yet", self.b.nsync("status").stdout)
        self.assertEqual(self.b.get("theme")["color"], "red")
        self.assertEqual(self.b.get("bar")["opacity"], 90)
        self.a.nsync()
        self.assertEqual(self.a.get("theme")["color"], "red")
        self.assertEqual(self.a.get("bar")["opacity"], 90)

    def test_a_terminal_asks_which_to_keep(self):
        self.join_both()
        self.a.set("theme", color="red")
        self.a.nsync()
        self.b.set("theme", color="green")
        main, term = pty.openpty()      # stdin a terminal: the sync asks there
        try:
            os.write(main, b"2\n")
            r = subprocess.run([sys.executable, "-I", TOOL], env=self.b.env, stdin=term, capture_output=True,
                               text=True, timeout=60)
        finally:
            os.close(term)
            os.close(main)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("theme.json › color was changed here and on a", r.stdout)
        self.assertEqual(self.b.get("theme")["color"], "red")

    def test_keep_here_wins_on_both(self):
        self.join_both()
        self.a.set("theme", color="red")
        self.a.nsync()
        self.b.set("theme", color="green")
        out = self.b.nsync("--keep", "here").stdout
        self.assertIn('Sent from here:\n  theme.json › color: "violet" → "green"', out)
        self.assertNotIn("from the other machines", out)
        self.a.nsync()
        self.assertEqual(self.a.get("theme")["color"], "green")

    def test_a_value_given_up_isnt_said_to_be_sent(self):
        """#5033, for a key inside another too, and with what is really sent still listed."""
        self.join_both()
        self.a.set("theme", color="red", look={"font": "Lato", "radius": 8})
        self.a.nsync()
        self.b.set("theme", color="green", look={"font": "Arial", "radius": 4})
        self.b.set("bar", opacity=90)
        for args in (("--dry-run", "--keep", "there"), ("--keep", "there")):
            out = self.b.nsync(*args).stdout
            sent, got = out.split("here from the other machines:\n" if len(args) == 2 else "Would change here:\n")
            self.assertIn("bar.json › opacity: 100 → 90\n  theme.json › look › radius: 8 → 4\n", sent)
            self.assertNotIn("color", sent)
            self.assertNotIn("font", sent)
            self.assertIn('theme.json › color: "green" → "red"\n  theme.json › look › font: "Arial" → "Lato"', got)
        self.assertIn("Sent from here:", sent)

    def test_dry_run_changes_nothing(self):
        self.join_both()
        self.a.set("theme", color="red")
        self.a.nsync()
        self.b.set("bar", opacity=70)
        out = self.b.nsync("--dry-run").stdout
        self.assertIn("bar.json › opacity: 100 → 70", out)
        self.assertIn('theme.json › color: "violet" → "red"', out)
        self.assertEqual(self.b.get("theme")["color"], "violet")
        self.assertEqual(self.b.applied(), [])
        st = json.loads(self.b.nsync("status", "--json").stdout)
        self.assertEqual(st["here"], ["bar.json › opacity: 100 → 70"])
        self.assertEqual(st["elsewhere"], {"a": ['theme.json › color: "violet" → "red"']})

    def test_a_hub_out_of_reach_breaks_nothing(self):
        self.join_both()
        hub_json = os.path.join(self.b.home, ".config/nightdrive/hub.json")
        with open(hub_json) as f:
            joined = f.read()
        cfg = json.loads(joined)
        with open(hub_json, "w") as f:
            json.dump(dict(cfg, url="http://127.0.0.1:9"), f)     # nothing listens there
        before = json.loads(self.b.nsync("status", "--json").stdout)["last_ok"]
        self.b.set("bar", opacity=60)
        for _ in range(2):      # the second try has nothing new to commit, and it still waits
            out = self.b.nsync().stdout
            self.assertIn("out of reach", out)
            self.assertIn("waits to be sent):\n  bar.json › opacity: 100 → 60\n", out)
        self.assertEqual(self.b.get("bar")["opacity"], 60)
        st = json.loads(self.b.nsync("status", "--json").stdout)
        self.assertEqual(st["here"], ["bar.json › opacity: 100 → 60"])
        self.assertEqual(st["last_ok"], before)
        out = self.b.nsync("status").stdout
        self.assertIn("didn't reach the Hub: what changed here goes with the next sync", out)
        self.assertNotIn("Nothing changed", out)
        with open(hub_json, "w") as f:
            f.write(joined)
        self.b.run("sync")      # the Hub's own sync sends what waited
        self.assertEqual(json.loads(self.b.nsync("status", "--json").stdout)["here"], [])
        self.b.nsync()
        self.a.nsync()
        self.assertEqual(self.a.get("bar")["opacity"], 60)

    def test_what_waited_is_said_to_be_sent(self):
        self.join_both()
        hub_json = os.path.join(self.b.home, ".config/nightdrive/hub.json")
        with open(hub_json) as f:
            joined = f.read()
        with open(hub_json, "w") as f:
            json.dump(dict(json.loads(joined), url="http://127.0.0.1:9"), f)
        self.b.set("bar", opacity=60)
        self.b.nsync()
        with open(hub_json, "w") as f:
            f.write(joined)
        self.assertIn("Sent from here:\n  bar.json › opacity: 100 → 60", self.b.nsync().stdout)
        self.assertIn("Up to date", self.b.nsync().stdout)

    def test_a_join_whose_send_failed_has_sent_nothing(self):
        # What it leaves: joined, its branch made, nothing known of the Hub having it
        self.a.nsync("join", "--name", "a")
        subprocess.run(["git", "-C", self.a.settings, "update-ref", "-d", "refs/nightdrive/sent"], check=True,
                       env=self.a.env)
        os.unlink(os.path.join(self.a.state, "bundles", "a.bundle"))
        p = os.path.join(self.a.state, "status.json")
        with open(p) as f:
            st = json.load(f)
        del st["last_ok"]
        with open(p, "w") as f:
            json.dump(dict(st, hub="error", sent=False), f)
        out = self.a.nsync("status").stdout
        self.assertIn("last synced never", out)
        self.assertIn("failed at the Hub: what changed here goes", out)
        self.assertNotIn("Nothing changed", out)

    def test_the_others_changes_merged_offline_arent_this_machines_to_send(self):
        self.join_both()
        self.a.set("theme", color="red")
        self.a.nsync()
        self.b.run("sync")      # fetched, not merged yet
        with open(os.path.join(self.b.home, ".config/nightdrive/hub.json"), "r+") as f:
            cfg = json.load(f)
            f.seek(0), f.truncate()
            json.dump(dict(cfg, url="http://127.0.0.1:9"), f)
        self.b.set("bar", opacity=60)
        self.b.nsync()
        self.assertEqual(self.b.get("theme")["color"], "red")
        self.assertEqual(json.loads(self.b.nsync("status", "--json").stdout)["here"], ["bar.json › opacity: 100 → 60"])

    def test_an_apply_cut_off_is_finished(self):
        self.join_both()
        with open(os.path.join(self.b.state, "apply.json"), "w") as f:
            json.dump(["theme.json"], f)
        self.b.nsync()
        self.assertEqual(self.b.applied(), ["theme.json"])
        self.assertFalse(os.path.exists(os.path.join(self.b.state, "apply.json")))

    def test_a_name_taken_is_refused(self):
        self.a.nsync("join", "--name", "a")
        r = self.b.nsync("join", "--name", "a", code=1)
        self.assertIn("as a already", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.b.state, "machine")))
        self.assertEqual(self.b.get("theme")["color"], "blue")

    def test_bundles_gone_here_come_back_and_stay_on_the_hub(self):
        self.join_both()
        bundles = os.path.join(self.b.state, "bundles")
        for f in os.listdir(bundles):
            os.unlink(os.path.join(bundles, f))
        self.b.run("sync")          # the Hub's own sync (its timer): fetches them again, deletes nothing there
        self.assertEqual(sorted(os.listdir(bundles)), ["a.bundle", "b.bundle"])
        self.a.set("bar", opacity=50)
        self.a.nsync()
        self.b.nsync()
        self.assertEqual(self.b.get("bar")["opacity"], 50)

    def test_a_bundle_with_a_file_that_isnt_a_setting_is_left_out(self):
        self.join_both()
        evil = os.path.join(self.b.home, "evil")
        subprocess.run(["git", "clone", "-q", self.a.settings, evil], check=True, env=self.a.env)
        with open(os.path.join(evil, "run.sh"), "w") as f:
            f.write("#!/bin/sh\n")
        env = dict(self.a.env, GIT_AUTHOR_NAME="x", GIT_AUTHOR_EMAIL="x@x", GIT_COMMITTER_NAME="x",
                   GIT_COMMITTER_EMAIL="x@x")
        subprocess.run(["git", "-C", evil, "add", "-f", "run.sh"], check=True, env=env)
        subprocess.run(["git", "-C", evil, "commit", "-qm", "evil"], check=True, env=env)
        subprocess.run(["git", "-C", evil, "bundle", "create", "-q",
                        os.path.join(self.b.state, "bundles", "a.bundle"), "main"], check=True, env=env)
        r = self.b.nsync()
        self.assertIn("a's bundle can't be read", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.b.settings, "run.sh")))

    def test_a_machine_whose_sync_state_was_wiped_joins_again_under_its_name(self):
        self.join_both()
        subprocess.run(["rm", "-rf", self.b.state], check=True)
        self.a.set("bar", opacity=40)
        self.a.nsync()
        self.b.nsync("join", "--name", "b")
        self.assertEqual(self.b.get("bar")["opacity"], 40)

    def test_not_joined(self):
        self.assertIn("sync join", self.a.nsync(code=1).stderr)
        self.assertFalse(json.loads(self.a.nsync("status", "--json").stdout)["joined"])


if __name__ == "__main__":
    unittest.main()
