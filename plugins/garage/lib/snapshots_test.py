"""Copying a snapshot, which takes the disk to it and back (lib/snapshots.sh): cut short at any step, the next command has
the disk as it was before (#4801). Which state the disk is in shows by its size: 1 GB in s1, 2 GB now."""
import fcntl
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I leaves the script's folder out
from ctl_testcase import Ctl  # noqa: E402

STEPS = ["snapshot -c garage-now-", "snapshot -a s1", "snapshot -c s2", "snapshot -a garage-now-",
         "snapshot -d garage-now-"]


class Snapshots(Ctl):
    def setUp(self):
        super().setUp()
        self.make("a")
        self.ok("snapshot", "a", "s1", "First")
        self.ok("set", "a", "disk", "2")

    def test_copy(self):
        self.ok("duplicate", "a", "s1", "s2", "Second")
        self.assertEqual({s["tag"]: s["name"] for s in self.list()["a"]["snapshots"]}, {"s1": "First", "s2": "Second"})
        self.assertEqual(self.disk("a"), 2)
        self.ok("restore", "a", "s2")
        self.assertEqual(self.disk("a"), 1)
        self.assertIn("already", self.fails("duplicate", "a", "s1", "s2"))
        self.assertFalse(os.path.exists(self.vm("a", "copying")))

    def test_cut_short_at_each_step(self):
        for step in STEPS:
            with self.subTest(step):
                self.fails("duplicate", "a", "s1", "s2", "Second", KILL_AT=step)
                self.assertFalse([t for t in self.tags("a") if t.startswith("garage-now-")], "never shown")
                self.ok("set", "a", "mem", "1")      # whatever comes next
                self.assertEqual(self.disk("a"), 2, "the disk is as it was")
                self.assertFalse(os.path.exists(self.vm("a", "copying")))
                info = subprocess.run(["qemu-img", "info", self.vm("a", "disk.qcow2")], capture_output=True, text=True)
                self.assertNotIn("garage-now", info.stdout)
                if "s2" in self.tags("a"):
                    self.assertIn("Second", [s["name"] for s in self.list()["a"]["snapshots"]])
                    self.ok("unsnap", "a", "s2")
                else:
                    with open(self.vm("a", "names.json")) as f:
                        self.assertNotIn("s2", f.read())

    def test_start_takes_it_back_first(self):
        self.fails("duplicate", "a", "s1", "s2", KILL_AT="snapshot -a s1")
        self.assertEqual(self.disk("a"), 1)
        self.ok("start", "a")
        self.addCleanup(self.kill_vm, "a")
        self.assertEqual(self.disk("a"), 2)

    def test_the_window_closing(self):
        p = self.popen([self.ctl, "duplicate", "a", "s1", "s2"], env={**self.env, "SLOW_AT": "snapshot -c s2"},
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.until(lambda: os.path.exists(self.vm("a", "copying")))
        p.kill()
        p.stdout.close()
        p.stderr.close()
        self.until(lambda: not os.path.exists(self.vm("a", "copying")))
        self.assertEqual(sorted(self.tags("a")), ["s1", "s2"])
        self.assertEqual(self.disk("a"), 2)

    def test_start_waits_for_a_copy(self):
        p = self.popen([self.ctl, "duplicate", "a", "s1", "s2"], env={**self.env, "SLOW_AT": "snapshot -c s2"},
                       stderr=subprocess.DEVNULL)
        self.until(lambda: os.path.exists(self.vm("a", "copying")))
        self.ok("start", "a")
        self.addCleanup(self.kill_vm, "a")
        self.assertEqual(p.wait(timeout=10), 0)
        self.assertEqual(self.disk("a"), 2)

    def test_each_takes_the_lock(self):
        # As another command would hold it; none of these may get past it
        lib = os.path.join(self.plugin, "lib/lock.sh")
        with open(lib) as f:
            text = f.read()
        with open(lib, "w") as f:
            f.write(text.replace("LOCK_WAIT=30", "LOCK_WAIT=0.1"))
        with open(self.vm(".locks", "a"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            for args in (["start", "a"], ["snapshot", "a", "s3"], ["restore", "a", "s1"], ["unsnap", "a", "s1"],
                         ["duplicate", "a", "s1", "s2"], ["rename", "a", "s1", "x"], ["set", "a", "mem", "1"],
                         ["eject", "a"], ["rename-vm", "a", "b"], ["delete", "a"]):
                self.assertIn("a is busy", self.fails(*args), args)
            self.assertIn("a", self.list(), "the list doesn't wait")
        self.ok("snapshot", "a", "s3")

    def test_broken_names(self):
        with open(self.vm("a", "names.json"), "w") as f:
            f.write('{"s1": "Fir')
        self.ok("snapshot", "a", "s3", "Third")
        self.assertEqual({s["tag"]: s["name"] for s in self.list()["a"]["snapshots"]}, {"s1": "s1", "s3": "Third"})
        self.assertEqual(len([f for f in os.listdir(self.vm("a")) if f.startswith("names.json.broken-")]), 1)


if __name__ == "__main__":
    unittest.main()
