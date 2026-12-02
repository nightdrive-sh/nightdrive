"""Task numbers over the Hub (#4072, numbering.after_pull): a task Companion wrote without a number gets one on the
first computer that fetches it and the same one everywhere; a number given on two computers at once keeps the one
that reached the Hub first; two tasks given one number on two computers end with two. Devices as in sync_test, against
the Hub in memory and, when its checkout is there, the real one (e2e_test.start).

    .github/ci/check.py --test config/hub/lib/number_sync_test.py
"""
import os
import shutil
import sys
import tempfile
import unittest
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e2e_test  # noqa: E402  (first: it finds the Hub's checkout in the real home)

HOME = tempfile.mkdtemp(prefix="hub-number-")
# Before Tasks' store is imported (by tasks_rule): it reads where its folder is once. The in-process device lives here.
os.environ.update(HOME=HOME, XDG_DATA_HOME=os.path.join(HOME, "data"), XDG_STATE_HOME=os.path.join(HOME, "state"),
                  XDG_CONFIG_HOME=os.path.join(HOME, "config"), NIGHTDRIVE_HUB_NO_TIMER="1")
os.environ.pop("NIGHTDRIVE_TASKS_DIR", None)

import cli  # noqa: E402
import devices  # noqa: E402
import merge_sync_test  # noqa: E402  (its Racing client)
import sync  # noqa: E402
import tasks_rule  # noqa: E402
import testhub  # noqa: E402

NUMBER = "X-NIGHTDRIVE-NUMBER"
Task = tasks_rule.ics.Task


def companion(url, path, text):
    """A task written on the Hub as Companion (or curl) does: a plain PUT of a new file, no number in it"""
    req = urllib.request.Request("%s/v1/c/tasks/files/%s?base=0" % (url, path), data=text.encode(), method="PUT",
                                 headers={"Content-Type": "application/octet-stream"})
    with urllib.request.urlopen(req, timeout=10) as r:
        r.read()


def number(text):
    return int(Task(text).get(NUMBER)) if text and Task(text).get(NUMBER) else None


def numbers(dev):
    return {k: number(v) for k, v in dev.files().items() if k.endswith(".ics")}


class Scenarios:
    def setUp(self):
        self.url, self.stop_hub = self.start_hub()
        self.a, self.b = devices.Device("a"), devices.Device("b")
        self.x = self.a.add("home", "Old task")
        for d in (self.a, self.b):
            d.run("join", self.url)
            d.sync()

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.stop_hub()

    def test_companions_task_gets_the_next_free_number_and_the_same_everywhere(self):
        top = number(self.a.read(self.x))
        companion(self.url, "home/phone.ics", devices.vtodo("phone", "From the phone", number=False))
        rep = self.a.sync()["collections"]["tasks"]
        self.assertEqual(rep["adjusted"], ["home/phone.ics"])
        self.assertEqual(number(self.a.read("home/phone.ics")), top + 1)
        self.assertEqual(rep["sent"], 1)                       # back to the Hub in the same sync
        self.assertIn("1 given a task number", cli.summary(rep))
        rep = self.b.sync()["collections"]["tasks"]
        self.assertEqual(rep["adjusted"], [])                  # came with its number: nothing for b to give
        self.assertEqual(self.b.read("home/phone.ics"), self.a.read("home/phone.ics"))

    def test_one_number_on_two_computers_the_newer_task_moves(self):
        n = number(self.a.read(self.x)) + 1
        mine = "CREATED:20261201T100000Z\r\nX-NIGHTDRIVE-NUMBER:%d\r\n" % n
        theirs = "CREATED:20261202T100000Z\r\nX-NIGHTDRIVE-NUMBER:%d\r\n" % n
        self.a.write("home/p.ics", devices.vtodo("p", "Made on a", mine))
        self.b.write("home/q.ics", devices.vtodo("q", "Made on b, later", theirs))
        self.a.sync()
        self.assertEqual(self.b.sync()["collections"]["tasks"]["adjusted"], ["home/q.ics"])
        self.a.sync()
        self.assertEqual(self.a.files(), self.b.files())
        self.assertEqual((number(self.a.read("home/p.ics")), number(self.a.read("home/q.ics"))), (n, n + 1))
        self.assertIn("Renumbered: #%d" % n, Task(self.a.read("home/q.ics")).get("DESCRIPTION"))


class MemoryHubTest(Scenarios, unittest.TestCase):
    def start_hub(self):
        self.hub = testhub.TestHub()
        return self.hub.url, self.hub.stop


@unittest.skipUnless(e2e_test.HAVE, "needs the Hub's checkout (%s or NIGHTDRIVE_HUB_SRC)" % e2e_test.SRC)
class RealHubTest(Scenarios, unittest.TestCase):
    def start_hub(self):
        return e2e_test.start()


class AtOnceTest(unittest.TestCase):
    """Both computers number Companion's task in the same moment. This process is device b (HOME above); a's sync
    runs between b's fetch and b's send, so a's number reaches the Hub first."""

    def setUp(self):
        self.hub = testhub.TestHub()
        self.a = devices.Device("a")
        self.x = self.a.add("home", "Old task")
        self.a.run("join", self.hub.url)
        self.a.sync()
        self.rule = tasks_rule.TasksRule()
        self.sync_b()

    def tearDown(self):
        self.a.close()
        self.hub.stop()
        shutil.rmtree(HOME, ignore_errors=True)

    def sync_b(self, before_put=None):
        hub = merge_sync_test.Racing(self.hub.url, before_put)
        try:
            server = hub.info()["server"]
            hub.server = server
            return sync.Sync(hub, self.rule).run(server)
        finally:
            hub.close()

    def b_files(self):
        root = self.rule.root()
        out = {}
        for d, _, names in os.walk(root):
            for n in names:
                if not n.startswith("."):
                    with open(os.path.join(d, n), newline="") as f:
                        out[os.path.relpath(os.path.join(d, n), root)] = f.read()
        return out

    def test_the_number_that_reached_the_hub_first_stays(self):
        n = number(self.a.read(self.x)) + 1
        # b made a task of its own meanwhile (`tasks add`, not synced yet): b's next free number is one above a's
        y = os.path.join(self.rule.root(), "home", "y.ics")
        with open(y, "w", newline="") as f:
            f.write(devices.vtodo("y", "Made on b", "CREATED:20261202T120000Z\r\nX-NIGHTDRIVE-NUMBER:%d\r\n" % n))
        companion(self.hub.url, "home/phone.ics",
                  devices.vtodo("phone", "From the phone", "CREATED:20261202T110000Z\r\n", number=False))
        rep = self.sync_b(before_put=self.a.sync)
        self.assertEqual(rep.adjusted, ["home/phone.ics"])       # b gave it n + 1 …
        self.assertEqual(rep.merged, ["home/phone.ics"])         # … but a's n was on the Hub first
        self.assertEqual(number(self.hub.live()["home/phone.ics"].decode()), n)
        # b's own task has n too now: the next sync that fetches it moves the newer, b's, as with any two
        self.a.sync()
        self.sync_b()
        self.a.sync()
        files = self.b_files()
        self.assertEqual(files, self.a.files())
        got = {k: number(v) for k, v in files.items() if k.endswith(".ics")}
        self.assertEqual(len(set(got.values())), len(got))       # every number once
        self.assertEqual((got["home/phone.ics"], got["home/y.ics"]), (n, n + 1))
        self.assertIn("Renumbered: #%d" % n, Task(files["home/y.ics"]).get("DESCRIPTION"))
        self.assertNotIn("DESCRIPTION", files["home/phone.ics"])  # its number changed nowhere it was seen


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(HOME, ignore_errors=True)
