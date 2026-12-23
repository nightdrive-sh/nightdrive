#!/usr/bin/env python3
"""Which commands appkeys.App takes for ones that stay (#5715): a wrong match would hide a wait for a key's own work. And
which it knows for slow ones (#5750): on a busy machine a key's work took longer than the wait for one that stays."""
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import appkeys  # noqa: E402


class Stays(unittest.TestCase):
    def test_names(self):
        for cmd, name, want in (
                ("python3 /x/plugins/logs/lib/cli.py show file:~/one.log -n 500 -f --json", "cli.py show -f", True),
                ("python3 /x/plugins/logs/lib/cli.py show file:~/one.log -n 500 --json", "cli.py show -f", False),
                ("python3 /x/plugins/home/lib/cli.py watch", "cli.py watch", True),
                ("python3 /x/plugins/home/lib/cli.py devices", "cli.py watch", False),
                ("python3 /x/plugins/tasks/app/../lib/watch.py", "lib/watch.py", True),
                ("python3 /x/kit/reload_watch.py /x", "reload_watch.py", True)):
            with self.subTest(cmd=cmd, name=name):
                self.assertEqual(appkeys.stays(cmd.replace(" ", "\0").encode() + b"\0", (name,)), want)
        self.assertFalse(appkeys.stays(b"", appkeys.STAYS), "one that has ended")

    def looks(self, cmd):
        """What working() says of cmd over a second: whether it ever worked."""
        p = subprocess.Popen(cmd)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        time.sleep(0.5)                             # started
        before, worked = appkeys.working({str(p.pid)})[1], False
        for _ in range(20):
            time.sleep(0.05)
            now, used = appkeys.working({str(p.pid)})
            worked = worked or now or used != before
        return worked

    def test_slow_or_staying(self):
        busy = "import time; end = time.monotonic() + 20\nwhile time.monotonic() < end: pass"
        self.assertTrue(self.looks([sys.executable, "-I", "-c", busy]))
        # What it started works, itself only waiting for that: bin/calendar's python3
        self.assertTrue(self.looks(["timeout", "20", sys.executable, "-I", "-c", busy]))
        self.assertFalse(self.looks(["sleep", "20"]))
        self.assertEqual(appkeys.working({"0"}), (False, []), "one that has ended")


if __name__ == "__main__":
    unittest.main()
