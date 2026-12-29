#!/usr/bin/env python3
"""The sleep hook's failed-sleep notice (#2033): `python3 config/system/nightdrive_sleep_test.py`. Runs the hook as
systemd-sleep would (pre, then post) against a made-up /sys/power/suspend_stats, in dry-run (no rfkill), with its /run
files, log and notifier in a throwaway folder: nothing of the machine's is read or changed."""

import os
import subprocess
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nightdrive-sleep")


class FailedSleep(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.stats, self.run_dir = os.path.join(d, "stats"), os.path.join(d, "run")
        os.mkdir(self.stats)
        os.mkdir(self.run_dir)
        self.calls = os.path.join(d, "calls")
        self.notifier = os.path.join(d, "notify")
        with open(self.notifier, "w") as f:
            f.write(f'#!/bin/sh\necho "$1|$2" >> {self.calls}\n')
        os.chmod(self.notifier, 0o755)
        self.env = dict(os.environ, NIGHTDRIVE_DRYRUN="1", NIGHTDRIVE_SLEEP_RUN=self.run_dir,
                        NIGHTDRIVE_SUSPEND_STATS=self.stats, NIGHTDRIVE_SLEEP_NOTIFY=self.notifier,
                        NIGHTDRIVE_SLEEP_LOG=os.path.join(d, "log"), NIGHTDRIVE_BATTERY=os.path.join(d, "nobattery"),
                        NIGHTDRIVE_RADIOS="0", NIGHTDRIVE_MEM_SLEEP=os.path.join(d, "mem_sleep"))
        # Asahi's, never this machine's own: in deep sleep (Aurora on an M5) the hook leaves the radios alone (#6220)
        with open(self.env["NIGHTDRIVE_MEM_SLEEP"], "w") as f:
            f.write("[s2idle]\n")
        self.stat(fail=0, dev="", errno=0)

    def tearDown(self):
        self.tmp.cleanup()

    def stat(self, **values):
        for name, value in values.items():
            with open(os.path.join(self.stats, {"dev": "last_failed_dev", "errno": "last_failed_errno"}.get(name, name)),
                      "w") as f:
                f.write(f"{value}\n")

    def hook(self, stage):
        r = subprocess.run(["sh", HOOK, stage, "suspend"], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def sleep(self, fails=False, dev="soc:display-subsystem", errno=-22):
        """One try: pre, the kernel counting a failure or not, post."""
        self.hook("pre")
        if fails:
            with open(os.path.join(self.stats, "fail")) as f:
                self.stat(fail=int(f.read()) + 1, dev=dev, errno=errno)
        self.hook("post")

    def notified(self):
        try:
            with open(self.calls) as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def state(self):
        path = os.path.join(self.run_dir, "nightdrive-sleep.failed")
        if not os.path.exists(path):
            return None
        with open(path) as f:
            return dict(line.split("=", 1) for line in f.read().splitlines())

    def test_a_sleep_that_works_tells_nothing(self):
        self.sleep()
        self.assertEqual(self.notified(), [])
        self.assertIsNone(self.state())

    def test_the_first_failure_of_a_run_notifies_once(self):
        for _ in range(3):
            self.sleep(fails=True)
        self.assertEqual(self.notified(), ["soc:display-subsystem|-22"])
        s = self.state()
        self.assertEqual((s["count"], s["dev"], s["errno"]), ("3", "soc:display-subsystem", "-22"))
        self.assertEqual(oct(os.stat(os.path.join(self.run_dir, "nightdrive-sleep.failed")).st_mode & 0o777), "0o644")

    def test_a_sleep_that_works_ends_the_run(self):
        self.sleep(fails=True)
        self.sleep()
        self.assertIsNone(self.state())
        self.sleep(fails=True, dev="f01ac0000.cio", errno=-16)
        self.assertEqual(self.notified(), ["soc:display-subsystem|-22", "f01ac0000.cio|-16"])

    def radios(self, compatible, mem_sleep):
        """Whether the hook cuts the radios off, as its log says it"""
        d = self.tmp.name
        for name, text in (("compatible", compatible), ("mem_sleep", mem_sleep)):
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
        self.env.pop("NIGHTDRIVE_RADIOS", None)
        self.env.update(NIGHTDRIVE_COMPATIBLE=os.path.join(d, "compatible"),
                        NIGHTDRIVE_MEM_SLEEP=os.path.join(d, "mem_sleep"))
        self.hook("pre")
        with open(self.env["NIGHTDRIVE_SLEEP_LOG"]) as f:
            return f.read().split()[-1]

    def test_the_radios_only_in_a_mac_s_s2idle(self):
        mac, pc = "apple,j716c\0apple,arm-platform\0", ""
        self.assertEqual(self.radios(mac, "[s2idle]\n"), "radios=1")             # Asahi
        self.assertEqual(self.radios(mac, "[s2idle] deep\n"), "radios=1")        # Aurora with deep sleep not chosen
        self.assertEqual(self.radios(mac, "s2idle [deep]\n"), "radios=0")        # Aurora on an M5
        self.assertEqual(self.radios(pc, "s2idle [deep]\n"), "radios=0")
        self.assertEqual(self.radios(pc, "[s2idle]\n"), "radios=0")

    def test_without_suspend_stats_it_stays_quiet(self):
        self.env["NIGHTDRIVE_SUSPEND_STATS"] = os.path.join(self.tmp.name, "missing")
        self.sleep()
        self.assertEqual(self.notified(), [])
        self.assertIsNone(self.state())
        self.assertFalse(os.path.exists(os.path.join(self.run_dir, "nightdrive-sleep.fails")))

    @unittest.skipIf(os.path.exists("/etc/nightdrive-sleep.conf"), "this machine's /etc/nightdrive-sleep.conf decides")
    def test_radios_go_off_on_asahi_only(self):
        # #4732: every machine had its Wi-Fi and Bluetooth cut, and a PC's Bluetooth keyboard couldn't wake it
        del self.env["NIGHTDRIVE_RADIOS"]
        compat = os.path.join(self.tmp.name, "compatible")
        self.env["NIGHTDRIVE_COMPATIBLE"] = compat
        for tree, want in ((b"apple,j314s\0apple,arm-platform\0", "radios=1"), (b"", "radios=0")):
            with open(compat, "wb") as f:
                f.write(tree)
            self.hook("pre")
            with open(self.env["NIGHTDRIVE_SLEEP_LOG"]) as f:
                self.assertTrue(f.read().splitlines()[-1].endswith(want))
        self.env["NIGHTDRIVE_COMPATIBLE"] = os.path.join(self.tmp.name, "none")   # a PC has no device tree
        self.hook("pre")
        with open(self.env["NIGHTDRIVE_SLEEP_LOG"]) as f:
            self.assertTrue(f.read().splitlines()[-1].endswith("radios=0"))

if __name__ == "__main__":
    unittest.main()
