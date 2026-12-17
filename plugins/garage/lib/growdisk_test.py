#!/usr/bin/env python3
"""A disk grown in Settings grows the guest's root at the next start (#5055): `garage-ctl set NAME disk GB` leaves
grow/ in the VM's folder, its credentials go to qemu (SMBIOS type 11) at each start, and a Shut down through the guest
agent (a fake one here, on qga.sock) clears them, as it does the first boot's. The guest's side, the unit running
GROW_ROOT, is checked by what the credentials say: a real guest is too slow for a unit test."""
import base64
import json
import os
import socket
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ctl_testcase import Ctl  # noqa: E402


def creds(folder):
    """{credential name: its text}, as qemu would hand them to the guest"""
    out = {}
    for n in sorted(os.listdir(folder)):
        with open(os.path.join(folder, n)) as f:
            head, _, value = f.read().partition("=")
        assert head == "io.systemd.credential.binary:" + n, head
        out[n] = base64.b64decode(value).decode()
    return out


class FakeAgent:
    """qemu-ga's side of qga.sock: answers guest-sync, and remembers the commands that came. A connection at a time,
    as many as come: bootwait.py looks too"""
    def __init__(self, path):
        self.got = []
        self.srv = socket.socket(socket.AF_UNIX)
        self.srv.bind(path)
        self.srv.listen(4)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.srv.accept()
            except OSError:
                return
            self.one(conn)

    def one(self, conn):
        with conn, conn.makefile("rw") as f:
            for line in f:
                msg = json.loads(line)
                self.got.append(msg["execute"])
                if msg["execute"] == "guest-sync":
                    f.write(json.dumps({"return": msg["arguments"]["id"]}) + "\n")
                    f.flush()

    def close(self):
        self.srv.close()


class GrowDisk(Ctl):
    def test_set_disk_leaves_the_grow_credentials(self):
        self.make("a")
        self.ok("set", "a", "disk", "3")
        c = creds(self.vm("a", "grow"))
        self.assertEqual(sorted(c), ["nightdrive-vm.grow-3", "systemd.extra-unit.nightdrive-vm-grow.service",
                                     "systemd.unit-dropin.multi-user.target~nightdrive-vm-grow"])
        script = c["nightdrive-vm.grow-3"]
        # firstboot.sh's GROW_ROOT, then the size's mark
        self.assertIn('echo ", +" | sfdisk --no-reread -q -N "$part" "$dev"', script)
        self.assertIn("resize2fs", script)
        self.assertIn("xfs_growfs", script)
        self.assertTrue(script.rstrip().endswith("touch /var/lib/nightdrive-vm/grow-3"))
        unit = c["systemd.extra-unit.nightdrive-vm-grow.service"]
        self.assertIn("ConditionPathExists=!/var/lib/nightdrive-vm/grow-3", unit)
        self.assertIn("ImportCredential=nightdrive-vm.grow-3", unit)
        self.assertIn("${CREDENTIALS_DIRECTORY}/nightdrive-vm.grow-3", unit)
        self.assertIn("Wants=nightdrive-vm-grow.service", c["systemd.unit-dropin.multi-user.target~nightdrive-vm-grow"])
        # qemu gets each of them
        cmd = self.ok("cmdline", "a")
        for n in c:
            self.assertIn(self.vm("a", "grow", n), cmd)

    def test_grown_again_only_the_last_size(self):
        self.make("a")
        self.ok("set", "a", "disk", "3")
        self.ok("set", "a", "disk", "5")
        names = os.listdir(self.vm("a", "grow"))
        self.assertIn("nightdrive-vm.grow-5", names)
        self.assertNotIn("nightdrive-vm.grow-3", names)

    def test_the_same_size_or_another_setting_leaves_none(self):
        self.make("a")
        self.ok("set", "a", "disk", "1")
        self.ok("set", "a", "mem", "1")
        self.assertFalse(os.path.exists(self.vm("a", "grow")))
        self.assertNotIn("grow", self.ok("cmdline", "a"))

    def test_shut_down_by_the_agent_clears_them(self):
        self.make("a")
        self.ok("set", "a", "disk", "3")
        self.ok("start", "a")
        self.addCleanup(self.run_ctl, "force-off", "a")
        agent = FakeAgent(self.vm("a", "qga.sock"))
        self.addCleanup(agent.close)
        self.assertEqual(self.ok("stop", "a").strip(), "")     # not "acpi": the agent took it
        self.assertIn("guest-shutdown", agent.got)
        self.assertFalse(os.path.exists(self.vm("a", "grow")))

    def test_no_agent_keeps_them(self):
        self.make("a")
        self.ok("set", "a", "disk", "3")
        self.ok("start", "a")
        self.addCleanup(self.run_ctl, "force-off", "a")
        # qga.sock is the fake qemu's to make: nothing there, so no agent, and the power button instead
        out = self.run_ctl("stop", "a")
        self.assertTrue(os.path.isdir(self.vm("a", "grow")), out.stderr)


if __name__ == "__main__":
    unittest.main()
