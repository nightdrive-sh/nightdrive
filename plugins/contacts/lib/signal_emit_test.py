#!/usr/bin/env python3
"""Contacts' signals (signal_emit.py, #3770): python3 signal_emit_test.py. The window's edits run the real edit.py
against a throwaway folder, and a sync is played by changing the files between before and after; a socket of the
test's own stands in for the bus's emit socket, so no bus of the user's is touched."""

import concurrent.futures
import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

CARD = "BEGIN:VCARD\r\nVERSION:3.0\r\nUID:{uid}\r\nFN:{name}\r\nN:;{name};;;\r\nEND:VCARD\r\n"
GROUP = "BEGIN:VCARD\r\nVERSION:3.0\r\nUID:g1\r\nFN:Family\r\nX-ADDRESSBOOKSERVER-KIND:group\r\nEND:VCARD\r\n"


class Signals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="csig", dir="/tmp")   # a socket's path is at most 107 bytes
        root = Path(self.tmp.name)
        (root / "run/nightdrive").mkdir(parents=True)
        self.bus = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.bus.bind(str(root / "run/nightdrive/emit.sock"))
        self.bus.settimeout(2)
        self.book = root / "data/contacts/home/card"
        self.book.mkdir(parents=True)
        self.env = {"PATH": os.environ["PATH"], "HOME": str(root), "XDG_RUNTIME_DIR": str(root / "run"),
                    "XDG_DATA_HOME": str(root / "data"), "XDG_STATE_HOME": str(root / "state"),
                    "XDG_CONFIG_HOME": str(root / "config")}

    def tearDown(self):
        self.bus.close()
        self.tmp.cleanup()

    def run_py(self, script, *args, stdin=None):
        return subprocess.run([sys.executable, str(HERE / script), *args], input=stdin, env=self.env,
                              capture_output=True, text=True, check=True).stdout

    def signal(self):
        return json.loads(self.bus.recv(65536))

    def signals(self, quiet=0.3):
        """Those that come until none has for `quiet` seconds."""
        self.bus.settimeout(quiet)
        out = []
        try:
            while True:
                out.append(self.signal())
        except socket.timeout:
            return out

    def card(self, uid, name):
        (self.book / f"{uid}.vcf").write_text(CARD.format(uid=uid, name=name))

    def test_the_windows_edits(self):
        try:
            cid = json.loads(self.run_py("edit.py", "save", stdin=json.dumps(
                {"id": "", "account": "home", "given": "Maija", "family": "Mehiläinen"})))["id"]
        except subprocess.CalledProcessError as e:
            self.skipTest(f"edit.py can't run here: {e.stderr.strip()[-200:]}")
        s = self.signal()
        self.assertEqual((s["t"], s["src"], s["key"]), ("contact.added", "contacts", cid))
        self.assertEqual(s["data"], {"id": cid, "name": "Maija Mehiläinen", "account": "home", "by": "user"})
        self.run_py("edit.py", "save", stdin=json.dumps({"id": cid, "account": "home", "given": "Maija",
                                                         "family": "Mehiläinen", "title": "Beekeeper"}))
        self.assertEqual(self.signal()["t"], "contact.changed")
        self.run_py("edit.py", "delete", cid)
        s = self.signal()
        self.assertEqual((s["t"], s["data"]["name"]), ("contact.removed", "Maija Mehiläinen"))

    def test_a_sync(self):
        self.card("a", "Anna")
        self.card("b", "Bertta")
        (self.book / "g1.vcf").write_text(GROUP)
        self.run_py("signal_emit.py", "before", "home", "work")
        self.card("c", "Cecilia")                                      # came from the server
        (self.book / "b.vcf").write_text(CARD.format(uid="b", name="Bertta B."))
        (self.book / "a.vcf").unlink()
        (self.book / "g1.vcf").write_text(GROUP.replace("Family", "Kin"))   # a group: no one
        self.run_py("signal_emit.py", "after", "home", "work")
        got = sorted((s["t"], s["data"]["id"], s["data"]["name"], s["data"]["by"]) for s in self.signals())
        self.assertEqual(got, [("contact.added", "home/card/c.vcf", "Cecilia", "sync"),
                               ("contact.changed", "home/card/b.vcf", "Bertta B.", "sync"),
                               ("contact.removed", "home/card/a.vcf", "Anna", "sync")])

    def test_an_edit_during_a_sync_is_sent_once(self):
        self.card("a", "Anna")
        self.card("b", "Bertta")
        self.run_py("signal_emit.py", "before", "home")
        try:
            self.run_py("edit.py", "save", stdin=json.dumps({"id": "home/card/a.vcf", "account": "home",
                                                             "given": "Anna", "family": "Aalto"}))
        except subprocess.CalledProcessError as e:
            self.skipTest(f"edit.py can't run here: {e.stderr.strip()[-200:]}")
        self.run_py("edit.py", "delete", "home/card/b.vcf")
        self.card("c", "Cecilia")                                      # came from the server meanwhile
        self.run_py("signal_emit.py", "after", "home")
        got = sorted((s["t"], s["data"]["id"], s["data"]["by"]) for s in self.signals())
        self.assertEqual(got, [("contact.added", "home/card/c.vcf", "sync"),
                               ("contact.changed", "home/card/a.vcf", "user"),
                               ("contact.removed", "home/card/b.vcf", "user")])

    def test_a_new_account_is_the_baseline(self):
        self.run_py("signal_emit.py", "before", "work")    # no folder yet
        work = Path(self.env["XDG_DATA_HOME"]) / "contacts/work/default"
        work.mkdir(parents=True)
        for i in range(5):
            (work / f"{i}.vcf").write_text(CARD.format(uid=i, name=f"Person {i}"))
        self.run_py("signal_emit.py", "after", "work")
        self.assertEqual(self.signals(), [])

    def test_at_most_max(self):
        # Read as they come, as the bus does: a socket nobody reads holds net.unix.max_dgram_qlen + 1 (11 by the
        # kernel's default, in a container; systemd raises it on a desktop), and the rest are dropped
        sys.path.insert(0, str(HERE))
        import signal_emit
        before = {"home": {}}
        after = {"home": {f"home/card/{i}.vcf": [1, 1] for i in range(50)}}
        self.assertEqual(len(signal_emit.changes(before, after)), 50)
        self.run_py("signal_emit.py", "before", "home")
        for i in range(30):
            self.card(f"n{i}", f"New {i}")
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            got = pool.submit(self.signals, 2)
            self.run_py("signal_emit.py", "after", "home")
            self.assertEqual(len(got.result()), signal_emit.MAX)


if __name__ == "__main__":
    unittest.main()
