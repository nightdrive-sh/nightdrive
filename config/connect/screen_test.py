#!/usr/bin/env python3
"""nightdrive connect's Screen (#5058): `.github/ci/check.py --test config/connect/screen_test.py`. With connect_test.py's
stand-ins (ssh, hyprctl, wayvnc, vncviewer, tailscale; the far end shares this end's throwaway runtime folder), plus
notify-send and the far side's nightdrive, which only log. Checked: which computers are Nightdrive's desktops, from
files only (sync's bundles, a connect that reached one) and never over ssh; the far side's list of who looks, its stop
and its signal; and --detach, which returns once the window is open and tells an error by a notification."""

import json
import os
import shutil
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import connect_test  # noqa: E402

STATUS = os.path.join(HERE, "..", "topbar", "scripts", "status")

LOGGER = r"""#!/bin/sh
echo "$*" >> "$T/{name}.log"
{tail}
"""


class Screen(connect_test.Connect):
    def setUp(self):
        super().setUp()
        self.tool("notify-send", LOGGER.format(name="notify", tail="echo 7"))
        home_bin = os.path.join(self.t, ".local", "bin")
        os.makedirs(home_bin)
        with open(os.path.join(home_bin, "nightdrive"), "w") as f:
            f.write(LOGGER.format(name="nightdrive", tail=""))
        os.chmod(os.path.join(home_bin, "nightdrive"), 0o755)
        self.tailnet({"lap": {"DNSName": "lap.tail.ts.net.", "HostName": "laptop-sync", "OS": "linux", "Online": True},
                      "srv": {"DNSName": "server.tail.ts.net.", "OS": "linux", "Online": True},
                      "pc": {"DNSName": "pc.tail.ts.net.", "OS": "linux", "Online": True},
                      "mac": {"DNSName": "mac.tail.ts.net.", "OS": "macOS", "Online": True}})

    def tailnet(self, peers):
        with open(os.path.join(self.t, "tailscale.json"), "w") as f:
            json.dump({"Self": {"UserID": 1, "DNSName": "desk.tail.ts.net."},
                       "Peer": {k: dict(v, UserID=1) for k, v in peers.items()}}, f)

    def state(self, *parts):
        return os.path.join(self.t, ".local", "state", "nightdrive", *parts)

    def rows(self):
        return json.loads(self.connect("--json").stdout)["machines"]

    def mark(self):
        """The top bar's screen-share mark here: its icon and class, or None when hidden."""
        env = dict(self.env, PATH=self.bin + ":" + os.path.dirname(shutil.which("jq")) + ":/usr/bin:/bin")
        j = json.loads(subprocess.run(["bash", STATUS, "screenshare"], env=env, capture_output=True, text=True).stdout)
        return (j["icon"], j["class"]) if j["icon"] else None

    def wait_for(self, path, secs=20):
        end = time.monotonic() + secs
        while not os.path.exists(path) and time.monotonic() < end:
            time.sleep(0.1)
        self.assertTrue(os.path.exists(path), path)

    def test_desktops_come_from_sync_and_are_listed_first_without_ssh(self):
        os.makedirs(self.state("sync", "bundles"))
        for n in ("laptop-sync", "desk", "mac"):   # this machine's own bundle is among them
            open(self.state("sync", "bundles", n + ".bundle"), "w").close()
        with open(self.state("sync", "machine"), "w") as f:
            f.write("desk\n")
        rows = self.rows()
        by = {r["name"]: r for r in rows}
        self.assertTrue(by["lap"]["desktop"])        # its sync name is its host name, not its MagicDNS name
        self.assertFalse(by["server"]["desktop"])    # a server: on and Linux, but no desktop known
        self.assertFalse(by["mac"]["desktop"])       # a Mac has no Hyprland to share, whatever sync says
        self.assertTrue(by["server"]["connect"])
        self.assertEqual([r["name"] for r in rows][:2], ["lap", "pc"])   # a desktop that is on comes first
        self.assertEqual(self.read("ssh.log"), "")
        self.assertIn("lap\t\ton, Nightdrive", self.connect().stdout)

    def test_the_commands_own_words_are_never_a_computer_offered(self):
        os.makedirs(self.state("sync", "bundles"))
        open(self.state("sync", "bundles", "stop.bundle"), "w").close()
        self.tailnet({"s": {"DNSName": "stop.tail.ts.net.", "OS": "linux", "Online": True}})
        self.assertFalse(self.rows()[0]["desktop"])
        r = self.connect("stop", "--detach", "--json")   # what Screen would run: not a stop of every share here
        self.assertEqual(r.returncode, 1)
        self.assertIn("takes no --output, --scale, --wake or --detach", r.stderr)

    def test_a_desktop_connect_reached_is_remembered(self):
        self.assertFalse({r["name"]: r for r in self.rows()}["pc"]["desktop"])
        self.assertEqual(self.connect("pc").returncode, 0)
        rows = self.rows()
        self.assertEqual((rows[0]["name"], rows[0]["desktop"]), ("pc", True))
        with open(self.state("connect", "desktops.json")) as f:
            self.assertIn("pc", json.load(f)["machines"])
        open(os.path.join(self.t, "nodesktop"), "w").close()
        self.connect("server")   # answers with nobody on a desktop: not remembered
        self.assertFalse({r["name"]: r for r in self.rows()}["server"]["desktop"])

    def test_the_far_side_says_who_looks_and_stops_it(self):
        import subprocess
        p = subprocess.Popen([sys.executable, "-I", connect_test.CLI, "pc"], env=dict(self.env, VIEW_SECS="60"),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.wait_for(os.path.join(self.t, "viewer.up"))
        time.sleep(0.5)   # the signal comes just after READY
        seen = json.loads(self.connect("viewers", "--json").stdout)["viewers"]
        self.assertEqual([(v["viewer"], v["output"]) for v in seen], [("desk", "HDMI-A-1")])
        self.assertIn("--key desk/HDMI-A-1 screen.viewed share=desk/HDMI-A-1 viewer=desk output=HDMI-A-1 viewing:=true",
                      self.read("nightdrive.log"))
        hosts = os.path.join(self.run_dir, "nightdrive", "connect", "hosts")   # this end's: stood aside, only the share is left
        os.rename(hosts, hosts + ".aside")
        self.assertEqual(self.mark(), ("screen-share", "warning"))
        os.rename(hosts + ".aside", hosts)
        self.assertEqual(self.connect("stop", "ffff0000ffff0000").returncode, 1)   # no such look
        r = self.connect("stop", seen[0]["id"], "--json")
        self.assertEqual(json.loads(r.stdout)["stopped"], [seen[0]["id"]])
        out, err = p.communicate(timeout=20)
        self.assertIn("pc ended it:", out, err)
        self.assertIn("stopped sharing its screen", out)
        self.assertIn("viewing:=false", self.read("nightdrive.log"))
        self.assertEqual(json.loads(self.connect("viewers", "--json").stdout)["viewers"], [])
        self.assertIsNone(self.mark())
        self.assert_clean()

    def test_the_bar_and_viewing_tell_whose_screen_is_open_here(self):
        """#5826: here the far side is this computer too, so its share is stood aside to see this side alone."""
        self.tool("qs", LOGGER.format(name="qs", tail=""))
        self.assertEqual(json.loads(self.connect("viewing", "--json").stdout), {"viewing": []})
        self.assertEqual(self.connect("PC", "--detach", env={"VIEW_SECS": "60"}).returncode, 0)
        row = json.loads(self.connect("viewing", "--json").stdout)["viewing"][0]
        self.assertEqual((row["name"], row["output"], row["open"]), ("PC", "HDMI-A-1", True))   # as it was given
        self.assertLess(abs(time.time() - row["since"]), 60)
        self.assertIn("PC\tHDMI-A-1\tsince ", self.connect("viewing").stdout)
        self.assertEqual(self.mark(), ("screen-both", "warning"))
        far = os.path.join(self.run_dir, "nightdrive-connect")
        os.rename(far, far + ".aside")
        self.assertEqual(self.mark(), ("screen-view", ""))
        vnc = os.path.join(self.run_dir, "nightdrive", "companion-vnc")   # Companion's waits for the app: nobody looks
        os.makedirs(vnc)
        with open(os.path.join(vnc, "state.json"), "w") as f:
            f.write('{"watched": false}')
        self.assertEqual(self.mark(), ("screen-both", ""))
        shutil.rmtree(vnc)
        os.rename(far + ".aside", far)
        sessions = self.read("ssh.log").count("serve")
        self.assertEqual(json.loads(self.connect("show", "PC", "--json").stdout), {"shown": "PC"})
        before = self.read("qs.log").count("bar refresh")
        self.assertEqual(self.connect("close", "PC").returncode, 0)
        self.assertEqual(json.loads(self.connect("viewing", "--json").stdout), {"viewing": []})
        self.assertIsNone(self.mark())
        r = self.connect("show", "PC")   # its window is gone: an error, never a new session
        self.assertEqual((r.returncode, "has no window here" in r.stderr), (1, True))
        self.assertEqual(self.read("ssh.log").count("serve"), sessions)
        end = time.monotonic() + 5   # after the lock is free, so the bar reads the end
        while self.read("qs.log").count("bar refresh") <= before and time.monotonic() < end:
            time.sleep(0.1)
        self.assertGreater(self.read("qs.log").count("bar refresh"), before)

    def test_a_killed_sessions_file_is_no_screen_open_here(self):
        hosts = os.path.join(self.run_dir, "nightdrive", "connect", "hosts")
        os.makedirs(hosts)
        open(os.path.join(hosts, "pc.lock"), "w").close()
        with open(os.path.join(hosts, "pc.json"), "w") as f:   # its pid is another program's by now: this test's
            json.dump({"pid": os.getpid(), "name": "pc", "output": "", "view": 1, "since": 1}, f)
        self.assertEqual(json.loads(self.connect("viewing", "--json").stdout), {"viewing": []})
        self.assertIsNone(self.mark())

    def test_a_pid_file_naming_another_program_is_never_stopped(self):
        far = os.path.join(self.run_dir, "nightdrive-connect")
        os.makedirs(far)
        with open(os.path.join(far, "0123abcd0123abcd.pid"), "w") as f:
            f.write(str(os.getpid()))   # this test: alive, but not far.py
        with open(os.path.join(far, "0123abcd0123abcd.json"), "w") as f:
            json.dump({"viewer": "x", "output": "DP-1", "since": 1}, f)
        self.assertEqual(json.loads(self.connect("viewers", "--json").stdout)["viewers"], [])
        self.assertIn("Nobody was looking", self.connect("stop").stdout)
        self.assertIsNone(self.mark(), "a pid reused by another program isn't a share")

    def test_detach_returns_once_open_and_tells_an_error(self):
        r = self.connect("pc", "--detach", "--json", env={"VIEW_SECS": "60"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(r.stdout)["opened"])
        notes = self.read("notify.log").splitlines()
        self.assertIn("Connecting to pc…", notes[0])
        self.assertIn("-r 7", notes[-1])   # the same notification, taken away
        # Stopped there once the window is open: the session, on its own now, still tells why it closed
        self.assertEqual(self.connect("stop").returncode, 0)
        self.wait_for_gone(os.path.join(self.run_dir, "nightdrive-connect"))
        end = time.monotonic() + 10
        while "screen closed" not in self.read("notify.log") and time.monotonic() < end:
            time.sleep(0.1)
        last = self.read("notify.log").splitlines()[-1]
        self.assertIn("critical", last)
        self.assertIn("stopped sharing its screen", last)
        r = self.connect("denied", "--detach", "--json")
        self.assertEqual(r.returncode, 1)
        self.assertIn("run `ssh denied` once by hand", json.loads(r.stdout)["error"])
        last = self.read("notify.log").splitlines()[-1]
        self.assertIn("critical", last)
        self.assertIn("Couldn't open denied's screen", last)
        self.assertEqual([f for f in os.listdir(os.path.join(self.run_dir, "nightdrive", "connect"))
                          if f.startswith("open-")], [])

    def wait_for_gone(self, folder, secs=20):
        end = time.monotonic() + secs
        while os.listdir(folder) and time.monotonic() < end:
            time.sleep(0.1)
        self.assertEqual(os.listdir(folder), [])


def load_tests(loader, tests, pattern):
    # Only this file's tests: Screen inherits connect_test's, which run from there
    names = [n for n in Screen.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(Screen(n) for n in names)


if __name__ == "__main__":
    unittest.main()
