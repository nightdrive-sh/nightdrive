#!/usr/bin/env python3
"""`list --view start`, the window's first rows (#6050): `.github/ci/check.py --test plugins/tasks/lib/start_view_test.py`.
The open tasks and the done ones inside them at any depth, each as `--view all` has it, and none of the other done ones."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class StartView(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        home = Path(self.tmp.name)
        self.data = home / "tasks"
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}, "HOME": str(home),
                    "NIGHTDRIVE_TASKS_DIR": str(self.data), "XDG_STATE_HOME": str(home / "state")}
        self.data.mkdir()
        for name in ("b", "a"):
            (self.data / name).mkdir()

    def put(self, title, folder="a", done=False, inside="", status="", more=""):
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "BEGIN:VTODO", "UID:" + title, "SUMMARY:" + title,
                 "STATUS:" + (status or ("COMPLETED" if done else "NEEDS-ACTION")), *([inside] if inside else []), *([more] if more else []),
                 "END:VTODO", "END:VCALENDAR", ""]
        with open(self.data / folder / f"{title}.ics", "w", newline="") as f:
            f.write("\r\n".join(lines))

    def list(self, view):
        r = subprocess.run([sys.executable, str(HERE / "cli.py"), "list", "--json", "--view", view], env=self.env, capture_output=True,
                           text=True, check=True, timeout=30)
        return json.loads(r.stdout)

    def test_the_open_ones_and_those_inside(self):
        self.put("open")
        self.put("open-b", "b", more="DESCRIPTION:it says\\nSTATUS:COMPLETED\r\n STATUS:COMPLETED")
        self.put("old", done=True)
        self.put("cancelled", status="CANCELLED")
        self.put("dated", status="NEEDS-ACTION", more="COMPLETED:20261201T100000Z")
        self.put("in", "b", done=True, inside="RELATED-TO;RELTYPE=PARENT:open")
        self.put("in-in", done=True, inside="RELATED-TO:\r\n in")          # folded
        self.put("in-old", done=True, inside="RELATED-TO:old")
        self.put("open-in-old", inside="RELATED-TO:old")
        (self.data / "a/broken.ics").write_text("nothing")
        start, every = self.list("start"), self.list("all")
        titles = {t["title"] for t in start["tasks"]}
        self.assertEqual(titles, {"open", "open-b", "in", "in-in", "open-in-old"})
        self.assertEqual(start["tasks"], [t for t in every["tasks"] if t["title"] in titles], "the same rows, in the same order")
        self.assertEqual(start["lists"], every["lists"])


if __name__ == "__main__":
    unittest.main()
