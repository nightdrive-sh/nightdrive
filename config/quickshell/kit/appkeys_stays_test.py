#!/usr/bin/env python3
"""Which commands appkeys.App takes for ones that stay (#5715): a wrong match would hide a wait for a key's own work."""
import sys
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


if __name__ == "__main__":
    unittest.main()
