#!/usr/bin/env python3
"""Mail watches on a running bus (#3763): `python3 plugins/mail/lib/watch_bus_test.py`. A broker of its own
(config/signals/testbus.py) and a throwaway notmuch database: the sender's mail.new fires the watch's rule once though
two matching messages come, its time-out comes once as its expiry, and with no bus the sender runs the rule itself.
The rule's action is a stand-in that records what it was handed, so no Claude session is started."""

import email.utils
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import signal_emit  # noqa: E402
import watch  # noqa: E402
import watch_rules  # noqa: E402
from watch_rules import rules_store  # noqa: E402
from testbus import Bus  # noqa: E402  config/signals, through watch_rules

FAKE_SCHEDULE = r"""#!/usr/bin/env python3
import json, sys, time
args = sys.argv[2:]
at = int(args[0][1:]) if args[0].startswith("@") else int(time.time()) + 7200
print(json.dumps({"id": None, "to": "Tester", "at_unix": at}))
"""
# The rule's action: what `watch.py fire` would be handed, one line per run
FAKE_FIRE = r"""#!/usr/bin/env python3
import json, os, sys
rule = json.loads(os.environ.get("NIGHTDRIVE_RULE") or "{}")
sig = json.loads(os.environ.get("NIGHTDRIVE_SIGNAL") or "{}")
with open(sys.argv[1], "a") as f:
    f.write(json.dumps({"watch": rule.get("row", {}).get("id"), "mail": sig.get("data", {}).get("id"),
                        "args": sys.argv[2:]}) + "\n")
"""


def mail(mid, sender="Liisa <liisa@c.d>"):
    date = email.utils.formatdate(time.time(), localtime=True)
    return f"From: {sender}\nTo: Me <me@x.y>\nSubject: Hi\nMessage-ID: <{mid}>\nDate: {date}\n\nHi\n"


@unittest.skipUnless(shutil.which("notmuch"), "needs notmuch")
class OnTheBus(unittest.TestCase):
    def setUp(self):
        self.bus = Bus()
        self.bus.env["NIGHTDRIVE_RULES_LOCK"] = os.path.join(self.bus.root, "no-lock")   # never the desktop's
        self.root = Path(self.bus.root)
        self.dir = Path(tempfile.mkdtemp(prefix="nightmail-wbus-"))
        self.addCleanup(shutil.rmtree, self.dir)
        for sub in ("cur", "new", "tmp"):
            (self.dir / "mail" / "acc" / "INBOX" / sub).mkdir(parents=True)
        (self.dir / "notmuch").write_text(f"[database]\npath={self.dir / 'mail'}\n[new]\ntags=inbox;unread;\n")
        for name, text in (("nightdrive", FAKE_SCHEDULE), ("fire", FAKE_FIRE)):
            (self.dir / name).write_text(text)
            (self.dir / name).chmod(0o755)
        self.log = self.dir / "fired"
        self.log.touch()
        env = {**self.bus.env, "NOTMUCH_CONFIG": str(self.dir / "notmuch")}
        env.pop("CLAUDE_CODE_SESSION_ID", None)
        env.pop("NOTMUCH_PROFILE", None)
        for p in (mock.patch.dict(os.environ, env, clear=True), mock.patch.object(watch, "NIGHTDRIVE",
                                                                                  self.dir / "nightdrive"),
                  mock.patch.object(signal_emit, "STATE", str(self.dir / "mail-signals.json")),
                  mock.patch.object(signal_emit, "accounts", lambda: {})):
            p.start()
            self.addCleanup(p.stop)
        self.bus.start()
        self.addCleanup(self.bus.stop)
        self.n = 0
        self.deliver(mail("old@c.d"))
        signal_emit.new()

    def deliver(self, *texts):
        for text in texts:
            self.n += 1
            (self.dir / "mail" / "acc" / "INBOX" / "new" / f"{self.n}.msg").write_text(text)
        subprocess.run(["notmuch", "new", "--quiet"], check=True)

    def watch(self, timeout=None):
        """A watch whose actions are the stand-in, as rules.json then has it."""
        w = watch.add("from:liisa@c.d", "Go on", to="Tester", timeout=timeout)
        with rules_store.locked(rules_store.path()) as rules:
            for r in rules:
                for key in ("do", "on_expire"):
                    for a in r.get(key, []):
                        a["argv"] = [str(self.dir / "fire"), str(self.log)] + a["argv"][2:]
        self.assertEqual(self.bus.ask({"op": "reload"}), {"ok": True})
        return w

    def fired(self, want, wait=5.0):
        end = time.monotonic() + wait
        while time.monotonic() < end:
            lines = [json.loads(x) for x in self.log.read_text().splitlines()]
            if len(lines) >= want:
                return lines
            time.sleep(0.05)
        return [json.loads(x) for x in self.log.read_text().splitlines()]

    def test_two_matches_in_one_fetch_wake_once(self):
        w = self.watch(timeout="2h")
        self.deliver(mail("a1@c.d"), mail("a2@c.d"))
        self.assertEqual(signal_emit.new(), 2)
        lines = self.fired(1)
        time.sleep(1.0)            # a second firing would have come by now
        lines = self.fired(2, wait=0.1)
        self.assertEqual(len(lines), 1, lines)
        self.assertEqual(lines[0]["watch"], w["id"])
        self.assertIn(lines[0]["mail"], ("a1@c.d", "a2@c.d"))
        self.assertEqual(lines[0]["args"], ["fire", w["id"]])
        self.assertEqual([r for r in rules_store.read() if r.get("app") == "mail"], [])

    def test_the_time_out_comes_once(self):
        w = self.watch(timeout="2h")
        with rules_store.locked(rules_store.path()) as rules:
            rules[0]["expires"] = time.time() + 0.5
        lines = self.fired(1)
        time.sleep(1.5)
        lines = self.fired(2, wait=0.1)
        self.assertEqual([(x["watch"], x["args"]) for x in lines], [(w["id"], ["fire", w["id"], "--timeout"])])
        self.deliver(mail("late@c.d"))
        signal_emit.new()
        self.assertEqual(len(self.fired(2, wait=1.0)), 1, "the mail woke it after its time-out")

    def test_without_the_bus_the_sender_runs_it(self):
        w = self.watch()
        self.bus.proc.terminate()     # its socket stays, with no one to take a datagram; HOME (the root) stays too
        self.bus.proc.wait(5)
        self.deliver(mail("b1@c.d"))
        with mock.patch.dict(os.environ, {"NIGHTDRIVE_RULES_DIRECT": "1"}):
            self.assertEqual(signal_emit.new(), 0)
        lines = self.fired(1)
        self.assertEqual([(x["watch"], x["mail"]) for x in lines], [(w["id"], "b1@c.d")])
        self.assertEqual([r for r in rules_store.read() if r.get("app") == "mail"], [])


if __name__ == "__main__":
    unittest.main()
