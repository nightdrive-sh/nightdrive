"""Snippets between two devices through a Hub (snippets_rule.py, #4575): each device a throwaway home whose snippets
the real `snippets` command writes, the Hub in memory (testhub.py). Snippets added, changed and removed on either side
meet; the snippets each computer had before joining are all kept, and a trigger given two texts keeps both; the file
stays mode 600 wherever the sync writes it; the desktop's other settings beside it never go to the Hub.

    .github/ci/check.py --test config/hub/lib/snippets_sync_test.py
"""
import json
import os
import stat
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import devices  # noqa: E402
import testhub  # noqa: E402

SNIPPETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../hypr/scripts/snippets")


class Snippets:
    """A device's snippets, through the command the launcher runs."""

    def __init__(self, device):
        self.device = device
        device.env["NIGHTDRIVE_HOST"] = device.name      # the name a conflict's copy gets (apps.host)
        self.folder = os.path.join(device.home, ".config/nightdrive")
        self.file = os.path.join(self.folder, "snippets.json")

    def cmd(self, *args):
        r = subprocess.run([sys.executable, "-I", SNIPPETS] + list(args), env=self.device.env, capture_output=True,
                           text=True, timeout=30)
        if r.returncode:
            raise AssertionError("snippets %s failed: %s" % (" ".join(args), r.stderr))
        return r.stdout

    def set(self, trigger, text):
        self.cmd("set", trigger, text)

    def remove(self, trigger):
        self.cmd("remove", trigger)

    def all(self):
        return {s["trigger"]: s["text"] for s in json.loads(self.cmd("list"))}

    def mode(self, path=None):
        return stat.S_IMODE(os.stat(path or self.file).st_mode)


class SnippetsSyncTest(unittest.TestCase):
    def setUp(self):
        hub = testhub.TestHub()
        self.url, self.stop_hub = hub.url, hub.stop
        self.a, self.b = devices.Device("a"), devices.Device("b")
        self.sa, self.sb = Snippets(self.a), Snippets(self.b)

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.stop_hub()

    def join(self):
        self.a.run("join", self.url)
        self.b.run("join", self.url)
        self.a.sync()

    def on_hub(self):
        hub = hubclient.Client(self.url)
        live = {}
        try:
            for changes, _ in hub.changes("snippets", 0):
                for c in changes:
                    live[c["path"]] = not c["deleted"]
        finally:
            hub.close()
        return sorted(p for p, alive in live.items() if alive)

    def test_the_file_travels_alone_and_stays_private(self):
        self.sa.set("@@", "me@example.com")
        # The desktop's own settings beside it and in folders under it, and a link there: none of the Hub's business
        with open(os.path.join(self.sa.folder, "home-assistant"), "w") as f:
            f.write("token\n")
        os.makedirs(os.path.join(self.sa.folder, "settings"))
        with open(os.path.join(self.sa.folder, "settings/snippets.json"), "w") as f:
            f.write("[]\n")
        os.symlink("/tmp", os.path.join(self.sa.folder, "elsewhere"))
        closed = os.path.join(self.sa.folder, "vnc-display")
        os.makedirs(closed)
        os.chmod(closed, 0)
        self.addCleanup(os.chmod, closed, 0o700)
        self.join()
        self.assertEqual(self.sb.all(), {"@@": "me@example.com"})
        self.assertEqual(self.on_hub(), ["snippets.json"])
        self.assertEqual(self.sb.mode(), 0o600)
        base = os.path.join(self.b.home, ".local/state/nightdrive/hub/base/snippets/snippets.json")
        self.assertEqual(self.sb.mode(base), 0o600)
        # A folder under it that can't be read isn't the collection's trouble: it isn't looked into
        rep = self.a.sync()["collections"]["snippets"]
        self.assertEqual(rep["skipped"], {})

    def test_snippets_from_before_joining_are_all_kept(self):
        self.sa.set("@@", "a@example.com")
        self.sa.set("sig", "Same text")
        self.sb.set("addr", "Street 1")
        self.sb.set("sig", "Same text")
        self.sb.set("@@", "b@example.com")
        self.join()
        self.b.sync()
        want = {"@@": "a@example.com", "@@ (b)": "b@example.com", "addr": "Street 1", "sig": "Same text"}
        self.assertEqual(self.sa.all(), want)
        self.assertEqual(self.sb.all(), want)
        self.assertEqual(self.sb.mode(), 0o600)

    def test_adds_changes_and_removals_on_both_sides_meet(self):
        for t in ("one", "two", "three", "four"):
            self.sa.set(t, t.upper())
        self.join()
        self.b.sync()
        self.sa.set("five", "FIVE")         # added here
        self.sa.set("one", "One, changed")  # changed here
        self.sa.remove("two")               # removed here
        self.sb.set("six", "SIX")           # added there
        self.sb.remove("three")             # removed there
        self.sb.remove("one")               # removed there, changed here: the change stays
        self.a.sync()
        self.b.sync()
        self.a.sync()
        want = {"one": "One, changed", "four": "FOUR", "five": "FIVE", "six": "SIX"}
        self.assertEqual(self.sa.all(), want)
        self.assertEqual(self.sb.all(), want)

    def test_one_trigger_changed_on_both_keeps_both_texts(self):
        self.sa.set("@@", "old")
        self.join()
        self.b.sync()
        self.sa.set("@@", "from a")
        self.sb.set("@@", "from b")
        self.a.sync()
        self.b.sync()
        self.a.sync()
        want = {"@@": "from a", "@@ (b)": "from b"}
        self.assertEqual(self.sa.all(), want)
        self.assertEqual(self.sb.all(), want)
        self.b.sync()
        self.assertEqual(self.sb.all(), want)     # settled: no copy of a copy

    def test_the_last_snippet_removed_is_removed_everywhere(self):
        self.sa.set("@@", "me@example.com")
        self.join()
        self.b.sync()
        self.sb.remove("@@")
        self.b.sync()
        self.a.sync()
        self.assertEqual(self.sa.all(), {})


if __name__ == "__main__":
    unittest.main()
