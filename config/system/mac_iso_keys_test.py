#!/usr/bin/env python3
"""§ and < on a MacBook's ISO keyboard (#6263): `platform mac-keys` tells the kind of the built-in keyboard by the device
tree's language code, and sync puts the udev rule in place for an ISO one only. With no code, or one nobody knows, nothing
is done. sync runs in a throwaway root, and its --check needs no sudo."""
import os
import shutil
import struct
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLATFORM = os.path.join(HERE, "../hypr/scripts/platform")
RULES = os.path.join(HERE, "mac-iso-keys.rules")
DST = "/etc/udev/rules.d/61-nightdrive-mac-iso-keys.rules"
STUB_LOG = 'echo "$(basename "$0") $*" >> "$LOG"'


class MacIsoKeysTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.chosen, self.root, bin_, home = (os.path.join(self.dir, d) for d in ("chosen", "root", "bin", "home"))
        for d in (self.chosen, self.root, bin_, home):
            os.makedirs(d)
        self.log = os.path.join(self.dir, "log")
        for name, body in {"sudo": 'exec "$@"', "udevadm": STUB_LOG, "systemctl": STUB_LOG, "nmcli": STUB_LOG,
                           "sysctl": "echo 1024"}.items():
            path = os.path.join(bin_, name)
            with open(path, "w") as f:
                f.write("#!/bin/bash\n" + body + "\n")
            os.chmod(path, 0o755)
        self.env = dict(os.environ, PATH=bin_ + ":" + os.environ["PATH"], HOME=home, LOG=self.log,
                        NIGHTDRIVE_DT_CHOSEN=self.chosen, NIGHTDRIVE_SYNC_ROOT=self.root,
                        NIGHTDRIVE_KEYD_CONF=os.path.join(self.dir, "no-keyd"))

    def code(self, n, name="aurora,kblang-code"):
        with open(os.path.join(self.chosen, name), "wb") as f:
            f.write(struct.pack(">I", n))

    def run_(self, *cmd):
        return subprocess.run(cmd, env=self.env, capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def kind(self):
        r = self.run_(PLATFORM, "mac-keys")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return r.stdout.strip()

    def listed(self):
        return DST in self.run_(os.path.join(HERE, "sync"), "--check").stdout.split()

    def test_kinds(self):
        # m1n1's keyboard_types.h has the codes 0 to 38; 0 is "unknown"
        ansi, jis = {5, 11, 15, 18, 33}, {3}
        for n in range(1, 39):
            self.code(n)
            self.assertEqual(self.kind(), "ansi" if n in ansi else "jis" if n in jis else "iso", n)
        for n in (0, 39, 0x200, 0xffffffff):
            self.code(n)
            self.assertEqual(self.kind(), "", n)

    def test_asahis_name_and_none(self):
        self.assertEqual(self.kind(), "")
        self.code(8, "asahi,kblang-code")
        self.assertEqual(self.kind(), "iso")

    def test_only_iso_gets_the_rule(self):
        self.assertFalse(self.listed())
        for n, wanted in ((5, False), (3, False), (0, False), (8, True)):
            self.code(n)
            self.assertEqual(self.listed(), wanted, n)

    def test_applied_at_once(self):
        self.code(8)
        r = self.run_(os.path.join(HERE, "sync"))
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(self.root + DST) as a, open(RULES) as b:
            self.assertEqual(a.read(), b.read())
        self.assertFalse(self.listed())
        with open(self.log) as f:
            log = f.read()
        self.assertIn("udevadm control --reload\n", log)
        self.assertIn("udevadm trigger --subsystem-match=input --sysname-match=event* --action=change\n", log)

    @unittest.skipUnless(shutil.which("udevadm"), "needs udevadm")
    def test_udev_takes_the_rule(self):
        r = subprocess.run(["udevadm", "verify", RULES], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
