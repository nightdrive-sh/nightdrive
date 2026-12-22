"""`nightdrive hub` (cli.py) around the sync: joining, leaving, a computer not joined, and the status's words.

    python3 config/hub/lib/cli_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
import testhub  # noqa: E402

BAR_STATUS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "topbar", "scripts", "status")


class CliTest(unittest.TestCase):
    def setUp(self):
        self.hub = testhub.TestHub()
        self.d = devices.Device("cli")

    def tearDown(self):
        self.d.close()
        self.hub.stop()

    def test_not_joined(self):
        self.assertEqual(self.d.run("sync", "--quiet").returncode, 0)     # the timer of a computer that left
        r = self.d.run("sync", ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("join", r.stderr)
        st = self.d.status()
        self.assertEqual((st["joined"], st["pending"]["tasks"]), (False, {"changed": 0, "deleted": 0}))
        self.assertIn("Not joined", self.d.run("status").stdout)

    def test_join_says_what_it_did_and_leaves_the_timer_alone(self):
        self.d.add("home", "Task")
        out = self.d.run("join", self.hub.url + "/").stdout
        self.assertIn("Joined the Hub at %s" % self.hub.url, out)
        self.assertIn("Tasks: 2 sent", out)
        self.assertIn("left alone", out)        # NIGHTDRIVE_HUB_NO_TIMER: a test never starts the real timer
        with open(os.path.join(self.d.env["XDG_CONFIG_HOME"], "nightdrive", "hub.json")) as f:
            self.assertEqual(json.load(f), {"url": self.hub.url, "server": self.hub.mem.server_id})
        self.assertIn("Tasks: up to date", self.d.run("sync").stdout)
        self.assertIn("Last sync: 20", self.d.run("status").stdout)

    def test_the_hubs_copy_off_its_machine(self):
        def stamp(hours):
            return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - hours * 3600))

        def look(offsite):
            self.hub.mem.offsite = offsite
            self.d.run("sync")
            bar = subprocess.run(["bash", BAR_STATUS, "hub"], env=self.d.env, capture_output=True, text=True, check=True)
            return self.d.status()["offsite"], json.loads(bar.stdout)["icon"] != "", self.d.run("status").stdout
        self.d.run("join", self.hub.url)
        said, bar, text = look(None)
        self.assertEqual((said, bar), (None, False))
        self.assertNotIn("off its machine", text)
        said, bar, text = look({"last_ok": stamp(5), "last_try": stamp(5), "failed": False})
        self.assertEqual((said["failed"], said["late"], bar), (False, False, False))
        self.assertIn("off its machine: 20", text)
        # One failed night is said, and only the third puts the mark in the bar
        said, bar, text = look({"last_ok": stamp(29), "last_try": stamp(5), "failed": True})
        self.assertEqual((said["failed"], said["late"], bar), (True, False, False))
        self.assertIn("the last try failed", text)
        said, bar, _ = look({"last_ok": stamp(80), "last_try": stamp(80), "failed": False})
        self.assertEqual((said["late"], bar), (True, True))
        said, bar, _ = look({"since": stamp(9), "last_ok": None, "last_try": stamp(1), "failed": True})
        self.assertEqual((said["late"], bar), (False, False))
        said, bar, _ = look({"since": stamp(80), "last_ok": None, "last_try": None, "failed": False})
        self.assertEqual((said["late"], bar), (True, True))
        # A Hub left is no concern of the bar's
        self.d.run("leave")
        self.assertEqual(json.loads(subprocess.run(["bash", BAR_STATUS, "hub"], env=self.d.env, capture_output=True,
                                                   text=True, check=True).stdout)["icon"], "")
        self.d.run("join", self.hub.url)
        # Not what the protocol says: no trouble for the sync
        self.assertEqual(look({"last_ok": 5, "failed": False})[0], {"last_ok": None, "failed": False, "late": False})
        self.assertIsNone(look("x")[0])

    def test_join_a_hub_out_of_reach_or_not_a_hub(self):
        url = self.hub.url
        self.hub.stop()
        r = self.d.run("join", url, ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Can't join", r.stderr)
        self.assertIn("http(s)://", self.d.run("join", "hub.example", ok=False).stderr)
        self.hub = testhub.TestHub()        # tearDown stops it

    def test_leave_keeps_the_files(self):
        t = self.d.add("home", "Task")
        self.d.run("join", self.hub.url)
        self.assertIn("Every file stays", self.d.run("leave").stdout)
        self.assertIsNotNone(self.d.read(t))
        self.assertFalse(self.d.status()["joined"])

    def test_status_counts_what_waits(self):
        t = self.d.add("home", "Task")
        self.d.run("join", self.hub.url)
        self.d.write(t, devices.vtodo("x", "Edited"))
        self.d.add("home", "New")
        self.assertIn("2 changes to send", self.d.run("status").stdout)


class HubChangedTest(unittest.TestCase):
    """Another Hub at the joined address (set up again, or another machine under a reused name) gets nothing until the
    person joins it again and says yes (#4348)."""

    def setUp(self):
        self.hub = testhub.TestHub()
        self.d = devices.Device("changed")
        self.t = self.d.add("home", "Task")
        self.d.run("join", self.hub.url)
        self.old = self.hub.mem.server_id
        self.hub.replace()

    def tearDown(self):
        self.d.close()
        self.hub.stop()

    def bar(self):
        out = subprocess.run(["bash", BAR_STATUS, "hub"], env=self.d.env, capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    def test_the_sync_stops_and_says_so(self):
        self.d.add("home", "Another")
        r = self.d.run("sync", ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Another Hub answers at %s" % self.hub.url, r.stderr)
        self.assertEqual(self.hub.live(), {})               # nothing went to it
        st = self.d.status()
        self.assertEqual((st["state"], st["server"]), ("hub_changed", self.old))
        self.assertIn("then hub_changed", self.d.run("status").stdout)
        self.assertEqual(self.d.run("sync", "--quiet", ok=False).returncode, 1)
        if shutil.which("jq"):
            self.assertEqual((self.bar()["icon"], self.bar()["class"]), ("shield-alert", "critical"))

    def test_joining_again_asks_and_no_keeps_it_stopped(self):
        self.d.run("sync", ok=False)
        for answer in ("n\n", ""):
            r = self.d.run("join", self.hub.url, input=answer, ok=False)
            self.assertEqual(r.returncode, 1)
            self.assertIn("its id changed (%s, now %s)" % (self.old, self.hub.mem.server_id), r.stdout)
            self.assertIn("the sync stays stopped", r.stdout)
            self.assertEqual(self.hub.live(), {})
        self.assertEqual(self.d.status()["state"], "hub_changed")

    def test_yes_syncs_with_the_new_hub_from_then_on(self):
        r = self.d.run("join", self.hub.url, input="y\n")
        self.assertIn("Tasks: 2 sent", r.stdout)
        st = self.d.status()
        self.assertEqual((st["state"], st["server"]), ("ok", self.hub.mem.server_id))
        self.assertIn(self.t[len("home/"):], "".join(self.hub.live()))
        self.assertIn("up to date", self.d.run("sync").stdout)
        if shutil.which("jq"):
            self.assertEqual(self.bar()["icon"], "")

    def test_yes_flag_asks_nothing(self):
        self.assertIn("Joined", self.d.run("join", self.hub.url, "--yes").stdout)
        self.assertEqual(self.d.status()["state"], "ok")


class TimerTest(unittest.TestCase):
    """systemctl disable removes the timer's link in ~/.config/systemd/user (link.sh's), so a plain `enable` by name
    found no unit after `timer off` (#3396). "on" enables it by the repo's file, which links it again."""

    def test_on_enables_the_repos_file_and_off_disables_by_name(self):
        from unittest import mock
        import cli
        calls = []
        ok = mock.Mock(returncode=0, stderr="")
        with mock.patch.dict(os.environ, {"NIGHTDRIVE_HUB_NO_TIMER": ""}), \
                mock.patch.object(cli.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or ok):
            self.assertEqual(cli.timer(True), "on")
            self.assertEqual(cli.timer(False), "off")
        on, off = calls
        self.assertEqual(on[:4], ["systemctl", "--user", "enable", "--now"])
        for path in on[4:]:
            self.assertTrue(os.path.isabs(path) and os.path.isfile(path), path)
        self.assertEqual([os.path.basename(p) for p in on[4:]], [cli.TIMER, cli.LIVE])
        self.assertEqual(off, ["systemctl", "--user", "disable", "--now", cli.TIMER, cli.LIVE])


if __name__ == "__main__":
    unittest.main()
