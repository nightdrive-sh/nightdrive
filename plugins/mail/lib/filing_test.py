#!/usr/bin/env python3
"""Copies of one message whose save was cut off (filing.py, #5049), against a throwaway notmuch database: compose.py
itself killed in the middle, and a filing that takes longer than anyone waits. The window's side is
app/cutoff_test.py. Run it with `.github/ci/check.py --test`."""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
import unittest
from email import message_from_bytes, policy
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import compose  # noqa: E402
import filing  # noqa: E402
from compose_send_test import Base as SendBase  # noqa: E402

SLOW = '#!/bin/bash\n[[ $1 == insert && -e %(dir)s/slow ]] && {{ touch %(dir)s/begun; sleep %(wait)s; }}\nexec %(real)s "$@"\n'


class CutOff(SendBase):
    def setUp(self):
        super().setUp()
        self.conf = self.dir / "config/nightmail"
        self.conf.mkdir(parents=True)
        shutil.copy(self.dir / "account.conf", self.conf / "account.conf")
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        p = mock.patch.dict(os.environ, {"PATH": f"{self.bin}:{os.environ['PATH']}", "XDG_CONFIG_HOME": str(self.dir / "config")})
        p.start()
        self.addCleanup(p.stop)

    def slow(self, seconds):
        tool = self.bin / "notmuch"
        real = shutil.which("notmuch")
        tool.write_text((SLOW % {"dir": self.dir, "wait": seconds, "real": real}).replace("{{", "{").replace("}}", "}"))
        tool.chmod(0o755)
        (self.dir / "slow").touch()

    def begin(self, **f):
        """compose.py draft as the window runs it, its filing begun; those after it are quick"""
        f = dict({"account": "acc", "to": "a@example.com", "subject": "Hi", "body": "Hello", "autosave": True}, **f)
        p = subprocess.Popen([sys.executable, str(HERE / "compose.py"), "draft"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, start_new_session=True)
        self.addCleanup(p.stdout.close)
        p.stdin.write(json.dumps(f).encode())
        p.stdin.close()
        end = time.monotonic() + 10
        while not (self.dir / "begun").exists():
            self.assertLess(time.monotonic(), end, "not begun")
            time.sleep(0.02)
        (self.dir / "slow").unlink()
        return p

    def bodies(self):
        """The drafts filed: what is in tmp/ is still being written, and a file may move (new/ to cur/) or go while
        it is read, as the filing goes on after the test's process was killed (#5642)"""
        got = []
        for p in self.in_folder("Drafts"):
            if p.parent.name == "tmp":
                continue
            try:
                got.append(message_from_bytes(p.read_bytes(), policy=policy.default).get_body(("plain",))
                           .get_content().strip())
            except FileNotFoundError:
                return None   # moved meanwhile: until() looks again
        return got

    def until(self, test):
        end = time.monotonic() + 10
        while not test():
            self.assertLess(time.monotonic(), end, self.bodies())
            time.sleep(0.05)

    def test_killed_it_still_ends(self):
        old = self.saved(body="Old")
        self.slow(1)
        p = self.begin(body="New", draft_id=old, new_id="c1@example.org")
        p.kill()
        p.wait()
        self.until(lambda: self.bodies() == ["New"])

    def test_its_answer_comes_through(self):
        self.slow(0)
        p = self.begin(new_id="c1@example.org")
        self.assertEqual(json.loads(p.stdout.read()), {"ok": True, "id": "c1@example.org"})
        self.assertEqual(p.wait(), 0)

    def test_the_next_save_waits_for_it(self):
        self.slow(1)
        p = self.begin(new_id="c1@example.org")
        p.kill()
        p.wait()
        r = compose.draft({"account": "acc", "to": "a@example.com", "body": "Next", "autosave": True,
                           "copies": [{"id": "c1@example.org", "auto": True}]})
        self.assertTrue(r.get("ok"), r)
        self.assertEqual(self.bodies(), ["Next"])

    def test_the_whole_save_killed(self):
        """Its own process too, with only notmuch insert left: what that files is the whole message, with an attachment
        past what a pipe holds, as the next save may take it from there."""
        big = self.dir / "big.bin"
        big.write_bytes(os.urandom(600000))
        data = big.read_bytes()
        old = self.saved(attachments=[str(big)])
        self.slow(1)
        p = self.begin(draft_id=old, new_id="c1@example.org", attachments=[str(big)])
        big.unlink()
        worker = subprocess.run(["pgrep", "-P", str(p.pid)], capture_output=True, text=True, check=True).stdout.split()
        for pid in [p.pid] + [int(w) for w in worker]:
            os.kill(pid, signal.SIGKILL)
        p.wait()
        r = compose.draft({"account": "acc", "to": "a@example.com", "body": "Next", "autosave": True, "draft_id": old,
                           "copies": [{"id": "c1@example.org", "auto": True}], "attachments": [str(big)]})
        self.assertNotIn("warning", r)
        drafts = self.in_folder("Drafts")
        self.assertEqual(len(drafts), 1)
        msg = message_from_bytes(drafts[0].read_bytes(), policy=policy.default)
        self.assertEqual([a.get_content() for a in msg.iter_attachments()], [data])

    def test_never_made(self):
        """A copy whose save was killed before it: nothing has left Drafts, and the save is a first one."""
        r = compose.draft({"account": "acc", "to": "a@example.com", "body": "Next", "autosave": True,
                           "copies": [{"id": "c1@example.org", "auto": True}]})
        self.assertTrue(r.get("ok"), r)
        self.assertEqual(self.bodies(), ["Next"])

    def test_longer_than_anyone_waits(self):
        """Nothing is kept from being saved or sent, but it isn't said to be done with."""
        self.slow(3)
        p = self.begin(new_id="c1@example.org")
        one = {"copies": [{"id": "c1@example.org", "auto": True}]}
        with mock.patch.object(filing, "WAIT", 0.2):
            r = compose.draft(dict({"account": "acc", "to": "a@example.com", "body": "Next"}, **one))
            self.assertTrue(r.get("ok") and r.get("unsure"), r)
            self.assertIn("may still come", r["warning"])
            r = self.send(draft_id=r["id"], **one)
        self.assertTrue(r.get("ok"), r)
        self.assertIn("may still come", r["warning"])
        p.wait()


del SendBase      # its module's, not run again here

if __name__ == "__main__":
    unittest.main()
