#!/usr/bin/env python3
"""The shared keys in Garage's window (kit/appkeys_case.py, #5667), on four made-up machines with four snapshots each.
qemu is a stand-in: nothing is started, and no disk is written."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

SNAPSHOTS = [{"id": str(i), "name": "s176000000%d" % i, "date-sec": 1760000000 + i, "date-nsec": 0, "vm-state-size": 0}
             for i in range(4)]
INFO = json.dumps({"virtual-size": 20 << 30, "actual-size": 5 << 30, "format": "qcow2", "snapshots": SNAPSHOTS})
REFUSES = "#!/bin/sh\nexit 1\n"


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Garage(appkeys_case.Case):
    APP, FOLDER = "garage", "plugins/garage/app"
    # The window's own keys are the machines'; the page's list is the snapshots
    PLACES = {"machines": ["j"], "snapshots": ["Tab", "j"], "narrow machines": ["h"], "narrow page": []}
    STUBS = {"qemu-img": "#!/bin/sh\necho '%s'\n" % INFO, "qemu-system-aarch64": REFUSES, "qemu-system-x86_64": REFUSES}

    SKIP = {"o": "shows a running machine's display, and none runs here"}

    @staticmethod
    def machines(s):
        """The window with the page as its machine's row in the sidebar: they have the same keys, and a narrow window
        shows one of them. Its snapshots are apart."""
        there = "SnapshotList" not in s["focus"]
        rows = [n for n in s["nav"] if n["label"].startswith("machine")]      # not New machine at the foot
        return {**s, "nav": rows or [{"selected": "ssh machine%d" % i in s["texts"], "active": there} for i in range(4)]}

    def right(self, token, a, b):
        if appkeys_case.OWNER[token] in ("move", "ends", "stepView", "panes"):
            a, b = self.machines(a), self.machines(b)
        return super().right(token, a, b)

    def ready(self, s):
        return len(s["nav"]) >= 4 and len(s["rows"]) == 4

    @classmethod
    def fill(cls, home, env):
        for i in range(4):
            folder = home / ".local/share/nightdrive/garage" / ("machine%d" % i)
            folder.mkdir(parents=True)
            (folder / "vm.conf").write_text("MEM=2048\nCPUS=2\nISO=\nSSH_PORT=%d\nUSER=test\n" % (2300 + i))
            (folder / "disk.qcow2").write_text("made up")


if __name__ == "__main__":
    appkeys_case.main()
