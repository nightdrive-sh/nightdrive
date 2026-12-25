#!/usr/bin/env python3
"""Garage's place over a crash, a restart and the user's close (GarageKeep.qml, #5906; kit/placeapp.py runs it): a VM and
a snapshot of it, on made-up machines. garage-ctl is a stand-in, which notes what else it is asked: nothing of a VM."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402

CTL = '#!/bin/sh\nif [ "$1" = list ]; then cat "$HOME/vms.json"; else echo "$*" >> "$HOME/asked"; fi\n'


class Garage(placeapp.Case):
    name = "garage"
    fields = """
            function read(): string { const s = page.snapshotList, at = s.snaps[s.current] || {}
                return JSON.stringify({ ready: ctl.loaded && garageKeep.live, vm: win.vm ? win.vm.name : "", snapshot: at.name || "", keys: s.view.focus, y: Math.round(s.view.contentY - s.view.originY) }) }
            function go(): void { win.pick("machine2"); Qt.callLater(() => { page.snapshotList.focusList(); page.snapshotList.current = 15 }) }
            function shut(): void { win.closed() }"""

    def vms(self, n=4):
        (self.root / "home/vms.json").write_text(json.dumps([
            {"name": f"machine{i}", "state": "stopped", "running": False, "mem": 2048, "cpus": 2, "disk": 20, "iso": "",
             "snapshots": [{"tag": f"s{i}-{j}", "name": f"Snapshot {j}", "date": "2026-12-01T10:00:00", "size": 1} for j in range(20)]}
            for i in range(n)]))

    def make(self):
        top = self.plugin("garage")
        (top / "bin").unlink()
        (top / "bin").mkdir()
        (top / "bin/garage-ctl").write_text(CTL)
        (top / "bin/garage-ctl").chmod(0o755)
        self.probe()
        self.vms()

    def there(self, now):
        return (now.get("vm"), now.get("snapshot"), now.get("keys")) == ("machine2", "Snapshot 15", True) and now["y"] > 0

    def rest(self, now):
        return (now["vm"], now["snapshot"], now["keys"], now["y"]) == ("machine2", "Snapshot 0", False, 0)

    def tearDown(self):
        asked = self.root / "home/asked"
        self.assertLessEqual(set(asked.read_text().splitlines()), {"images"})

    def test_a_machine_gone(self):
        self.went()
        self.restart()
        self.vms(2)
        self.start()
        now = self.still()
        self.assertEqual((now["vm"], now["snapshot"]), ("machine0", "Snapshot 0"))


if __name__ == "__main__":
    unittest.main()
