"""A sync while a task is being changed here (#4691): the change holds Tasks' lock from its read to its write, and the
sync takes it to write over the file or put it away (Rule.locked), so neither writes an old version over the other's.
Run with `.github/ci/check.py --test config/hub/lib/locked_sync_test.py`.

B's change is stopped between its read and its write, and B's sync run meanwhile.
"""
import hashlib
import json
import os
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))    # python3 -I leaves the script's folder out

import client  # noqa: E402
import devices  # noqa: E402
import testhub  # noqa: E402

TASKS_LIB = os.path.join(devices.LIB, "..", "..", "..", "plugins", "tasks", "lib")
STOPPED = """
import os, sys, time
sys.path.insert(0, sys.argv[1])
import cli, store
was = store.snapshot
def snapshot(*x, **k):
    out = was(*x, **k)
    open(os.environ["GATE"], "w").close()
    while not os.path.exists(os.environ["GATE"] + ".go"):
        time.sleep(0.01)
    return out
store.snapshot = snapshot
cli.main(sys.argv[2:])
"""


class SyncDuringAChange(unittest.TestCase):
    def setUp(self):
        self.hub = testhub.TestHub()
        self.addCleanup(self.hub.stop)
        self.a, self.b = devices.Device("a"), devices.Device("b")
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        self.task = self.a.add("home", "Buy milk")
        self.uid = self.task[len("home/"):-len(".ics")]
        for d in (self.a, self.b):
            d.run("join", self.hub.url)
        self.a.sync()
        self.b.sync()

    def during(self, *argv):
        """B's command, and a sync of B's begun after its read and before its write"""
        gate = os.path.join(self.b.home, "gate")
        p = subprocess.Popen([sys.executable, "-c", STOPPED, TASKS_LIB, *argv], env=dict(self.b.env, GATE=gate),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(p.kill)
        until = time.time() + 30
        while not os.path.exists(gate):
            self.assertIsNone(p.poll(), "it ended before its write")
            self.assertLess(time.time(), until)
            time.sleep(0.01)
        sync = subprocess.Popen([sys.executable, "-I", devices.CLI, "sync", "--json"], env=self.b.env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(sync.kill)
        try:
            sync.wait(2)        # what it did before the lock: wrote A's version, which the change then wrote over
        except subprocess.TimeoutExpired:
            pass
        open(gate + ".go", "w").close()
        _, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 0, err)
        out, err = sync.communicate(timeout=60)
        self.assertEqual(sync.returncode, 0, err)
        self.b.sync()
        self.a.sync()
        return json.loads(out)["collections"]["tasks"]

    def test_both_changes_reach_both(self):
        self.a.write(self.task, devices.vtodo(self.uid, "Buy milk", "LAST-MODIFIED:20261208T100000Z\r\n"
                                                                    "DESCRIPTION:Written on A\r\n"))
        self.a.sync()
        self.during("edit", "--priority", "high", self.uid)
        for d in (self.a, self.b):
            text = d.read(self.task)
            self.assertIn("DESCRIPTION:Written on A", text, d.name)
            self.assertIn("PRIORITY:1", text, d.name)
            self.assertEqual(len([p for p in d.files() if p.endswith(".ics")]), 1, "merged, not kept as two")

    def test_a_deletion_doesnt_win_over_the_change(self):
        self.a.remove(self.task)
        self.a.sync()
        self.during("edit", "--note", "Still needed", self.uid)
        for d in (self.a, self.b):
            self.assertIn("DESCRIPTION:Still needed", d.read(self.task) or "", d.name)
        self.assertEqual(self.b.trashed(), [])

    def test_a_task_fetched_while_one_is_added(self):
        # From Companion, without a number (#4072): not the one the add has taken and not yet written
        uid = "00000000-1111-2222-3333-444444444444"
        new = "home/%s.ics" % uid
        self.a.write(new, devices.vtodo(uid, "From the phone", number=False))
        self.hub_put(new)
        self.during("add", "--list", "home", "Added on B")
        numbers = [line for text in self.b.files().values() for line in text.splitlines()
                   if line.startswith("X-NIGHTDRIVE-NUMBER:")]
        self.assertEqual(len(numbers), 3)
        self.assertEqual(len(set(numbers)), 3, numbers)

    def hub_put(self, path):
        """Straight to the Hub, as Companion does: A's own sync would number it"""
        data = self.a.read(path).encode()
        self.a.remove(path)
        client.Client(self.hub.url).put("tasks", path, data, 0, hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    unittest.main()
