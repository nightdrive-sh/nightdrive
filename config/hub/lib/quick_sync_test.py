"""Quick tasks over the Hub (#4509): one put off on a computer is a quick task on the other, never a list there nor
numbered, and cleared on either it is gone on both, with the rule that would clear it. Devices as in sync_test, with
`tasks` run in each one's home, against the Hub in memory and, when its checkout is there, the real one.

    .github/ci/check.py --test config/hub/lib/quick_sync_test.py
"""
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
import e2e_test  # noqa: E402
import testhub  # noqa: E402

TASKS = os.path.abspath(os.path.join(devices.LIB, "../../../plugins/tasks/lib/cli.py"))
CLEAR = '{"topic": "mail.sent", "match": {"thread": "t1"}}'


def tasks(dev, *args):
    r = subprocess.run([sys.executable, TASKS, *args, "--json"], env=dev.env, capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError("%s: tasks %s: %s%s" % (dev.name, " ".join(args), r.stdout, r.stderr))
    return json.loads(r.stdout)


def state(dev, name):
    """A file of the device's state as the desktop reads it, not through `tasks`, which would write it anew"""
    try:
        with open(os.path.join(dev.home, ".local/state/nightdrive", name)) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def cached(dev):
    """The titles the sessions bar and Today show (quick.CACHE)"""
    return [r["title"] for r in state(dev, "tasks/quick.json").get("rows", [])]


def rules(dev):
    return [r["id"] for r in state(dev, "rules.json").get("rules", [])]


class Scenarios:
    def setUp(self):
        self.url, self.stop_hub = self.start_hub()
        self.a, self.b = devices.Device("a"), devices.Device("b")
        self.a.add("home", "A task")
        for d in (self.a, self.b):
            d.run("join", self.url)
            d.sync()

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.stop_hub()

    def add(self, dev, title):
        return tasks(dev, "quick", "add", title, "--open", '["nightmail", "show", "t1"]', "--clear", CLEAR)["id"]

    def test_one_put_off_here_is_there_and_no_list(self):
        qid = self.add(self.a, "Answer Anna")
        self.a.sync()
        rep = self.b.sync()["collections"]["tasks"]
        self.assertEqual(rep["adjusted"], [])           # no task number for it
        self.assertEqual(cached(self.b), ["Answer Anna"])
        self.assertEqual(rules(self.b), ["quick-" + qid])
        row, = tasks(self.b, "quick", "list")["rows"]
        self.assertEqual((row["id"], row["open"]), (qid, ["nightmail", "show", "t1"]))
        self.assertNotIn("Quick tasks", json.dumps(tasks(self.b, "lists")))
        self.assertNotIn("Answer Anna", json.dumps(tasks(self.b, "list")))
        self.assertEqual(self.a.files(), self.b.files())

    def test_cleared_there_is_gone_here_with_its_rule(self):
        qid = self.add(self.a, "Answer Anna")
        self.a.sync()
        self.b.sync()
        self.assertEqual(rules(self.a), ["quick-" + qid])
        tasks(self.b, "quick", "done", qid)
        self.b.sync()
        self.a.sync()
        for d in (self.a, self.b):
            self.assertEqual((cached(d), rules(d)), ([], []), d.name)

    def test_its_add_undone_here_is_gone_there(self):
        r = tasks(self.a, "quick", "add", "Answer Anna", "--open", '["nightmail"]', "--clear", CLEAR)
        self.a.sync()
        self.b.sync()
        tasks(self.a, "restore", r["undo"])
        self.a.sync()
        self.b.sync()
        for d in (self.a, self.b):
            self.assertEqual((cached(d), rules(d)), ([], []), d.name)

    def test_both_had_quick_tasks_before_they_synced(self):
        self.add(self.a, "On a")
        self.add(self.b, "On b")
        for d in (self.a, self.b, self.a):
            rep = d.sync()["collections"]["tasks"]
            self.assertEqual((rep["kept_both"], rep["adjusted"]), ([], []))
        for d in (self.a, self.b):
            self.assertEqual(sorted(cached(d)), ["On a", "On b"], d.name)
        self.assertEqual(self.a.files(), self.b.files())


class MemoryHubTest(Scenarios, unittest.TestCase):
    def start_hub(self):
        self.hub = testhub.TestHub()
        return self.hub.url, self.hub.stop


@unittest.skipUnless(e2e_test.HAVE, "needs the Hub's checkout (%s or NIGHTDRIVE_HUB_SRC)" % e2e_test.SRC)
class RealHubTest(Scenarios, unittest.TestCase):
    def start_hub(self):
        return e2e_test.start()


if __name__ == "__main__":
    unittest.main()
