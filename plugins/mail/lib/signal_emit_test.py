#!/usr/bin/env python3
"""Mail's signals (#3756): `python3 plugins/mail/lib/signal_emit_test.py`. A throwaway notmuch database, and a datagram
socket of the test's own in place of the bus's emit.sock: what counts as new mail and what doesn't, what a signal
says, mail.sync.failed and mail.send.failed, and Access › Mail's blocked list for signals_recent (blocked.py signals)."""

import email.utils
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import blocked  # noqa: E402
import signal_emit  # noqa: E402


def mail(mid, subject, sender="Maija Meikäläinen <maija@b.c>", date=None, reply_to=None):
    extra = f"In-Reply-To: <{reply_to}>\n" if reply_to else ""
    date = email.utils.formatdate(date or time.time(), localtime=True)
    return f"From: {sender}\nTo: Me <me@x.y>\nSubject: {subject}\nMessage-ID: <{mid}>\n{extra}Date: {date}\n\nHi\n"


@unittest.skipUnless(shutil.which("notmuch"), "needs notmuch")
class NewMail(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="nightmail-sig-", dir="/tmp"))   # a socket path is short
        self.addCleanup(shutil.rmtree, self.dir)
        self.root = self.dir / "mail"
        for folder in ("INBOX", "Lists", "Spam"):
            for sub in ("cur", "new", "tmp"):
                (self.root / "acc" / folder / sub).mkdir(parents=True)
        (self.dir / "notmuch").write_text(f"[database]\npath={self.root}\n[new]\ntags=inbox;unread;\n"
                                          "[search]\nexclude_tags=deleted;spam;\n")
        # HOME too: the sender moves Mail's old watches into the rules (watch_migrate.py), both under HOME
        env = {"NOTMUCH_CONFIG": str(self.dir / "notmuch"), "XDG_RUNTIME_DIR": str(self.dir), "HOME": str(self.dir)}
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(signal_emit, "STATE", str(self.dir / "s.json")),
                  mock.patch.object(signal_emit, "accounts", lambda: {"acc": "Work"})):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("NOTMUCH_PROFILE", None)
        self.bus = None
        self.n = 0
        self.deliver(mail("old@b.c", "Before"))
        signal_emit.new()          # the first run: the baseline

    def listen(self):
        os.makedirs(self.dir / "nightdrive", exist_ok=True)
        self.bus = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.bus.bind(str(self.dir / "nightdrive" / "emit.sock"))
        self.bus.setblocking(False)
        self.addCleanup(self.bus.close)

    def received(self):
        out = []
        while True:
            try:
                out.append(json.loads(self.bus.recv(65536)))
            except BlockingIOError:
                return out

    def deliver(self, text, folder="INBOX", tags=()):
        self.n += 1
        path = self.root / "acc" / folder / "new" / f"{self.n}.msg"
        path.write_text(text)
        subprocess.run(["notmuch", "new", "--quiet", "--no-hooks"], check=True, env=os.environ)
        for t in tags:
            subprocess.run(["notmuch", "tag", t, "--", f"path:acc/{folder}/new/**"], check=True, env=os.environ)

    def test_the_first_run_sends_nothing(self):
        self.listen()
        self.assertEqual(signal_emit.new(), 0)
        self.assertEqual(self.received(), [])

    def test_new_mail(self):
        self.listen()
        self.deliver(mail("r1@b.c", "Re: Offer", reply_to="old@b.c"))
        self.assertEqual(signal_emit.new(), 1)
        [sig] = self.received()
        self.assertEqual((sig["t"], sig["kind"], sig["src"], sig["key"]), ("mail.new", "event", "mail", "r1@b.c"))
        d = sig["data"]
        self.assertEqual((d["from"], d["name"], d["subject"], d["folder"], d["account"], d["id"]),
                         ("maija@b.c", "Maija Meikäläinen", "Re: Offer", "INBOX", "Work", "r1@b.c"))
        self.assertEqual(d["to"], "Me <me@x.y>")
        thread = subprocess.run(["notmuch", "search", "--output=threads", "id:old@b.c"], capture_output=True,
                                text=True, env=os.environ).stdout.strip()
        self.assertEqual(d["thread"], thread)      # the thread it replies in
        # Once only, whatever happens to it later
        subprocess.run(["notmuch", "tag", "-unread", "+notified", "--", "id:r1@b.c"], check=True, env=os.environ)
        self.assertEqual(signal_emit.new(), 0)
        self.assertEqual(self.received(), [])

    def test_any_folder(self):
        self.listen()
        self.deliver(mail("l1@b.c", "Digest"), folder="Lists")
        signal_emit.new()
        self.assertEqual([s["data"]["folder"] for s in self.received()], ["Lists"])

    def test_not_new(self):
        self.listen()
        subprocess.run(["notmuch", "tag", "-unread", "--", "id:old@b.c"], check=True, env=os.environ)
        self.deliver(mail("s1@x.y", "Mine", sender="Me <me@x.y>"), tags=["+sent"])
        self.deliver(mail("d1@x.y", "Draft", sender="Me <me@x.y>"), tags=["+draft"])
        self.deliver(mail("a1@b.c", "Ancient", date=time.time() - 5 * 86400))
        self.deliver(mail("j1@b.c", "Win!"), folder="Spam")
        self.assertEqual(signal_emit.new(), 0)
        self.assertEqual(self.received(), [])

    def test_without_a_bus_it_still_counts_as_seen(self):
        self.deliver(mail("q1@b.c", "Quiet"))
        self.assertEqual(signal_emit.new(), 0)
        self.listen()
        subprocess.run(["notmuch", "tag", "-unread", "--", "id:q1@b.c"], check=True, env=os.environ)
        self.assertEqual(signal_emit.new(), 0)
        self.assertEqual(self.received(), [])

    def test_a_flood_is_capped(self):
        self.listen()
        for i in range(5):
            self.deliver(mail(f"f{i}@b.c", f"F{i}"))
        with mock.patch.object(signal_emit, "EACH_MAX", 2):
            self.assertEqual(signal_emit.new(), 2)
        self.assertEqual(len(self.received()), 2)
        self.assertEqual(signal_emit.new(), 0)       # the rest count as seen

    def test_sync_failed(self):
        self.listen()
        signal_emit.failed("all", "C: 0/2  B: 0/0\nIMAP error: authentication failed\n\n")
        [sig] = self.received()
        self.assertEqual((sig["t"], sig["key"], sig["data"]),
                         ("mail.sync.failed", "all", {"account": "all", "error": "IMAP error: authentication failed"}))

    def test_blocked_signals(self):
        self.deliver(mail("b1@bank.fi", "Statement", sender="Bank <info@bank.fi>"))
        rows = [{"t": "mail.new", "data": {"id": "b1@bank.fi", "from": "info@bank.fi"}},
                {"t": "mail.new", "data": {"id": "old@b.c", "from": "maija@b.c"}},
                {"t": "mail.sent", "data": {"id": "gone@x.y", "to": "Teller <teller@bank.fi>"}},
                {"t": "mail.sync.failed", "data": {"account": "all", "error": "x"}}]
        self.assertEqual(blocked.signals(rows, ["bank.fi"]), [True, False, True, False])
        self.assertEqual(blocked.signals(rows, []), [False] * 4)
        subprocess.run(["notmuch", "tag", "+health", "--", "id:old@b.c"], check=True, env=os.environ)
        self.assertEqual(blocked.signals(rows, ["tag:health"]), [False, True, False, False])
        # A domain is a whole one: bank.fin isn't bank.fi
        self.assertFalse(blocked.addressed({"from": "x@bank.fin"}, ["bank.fi"]))
        self.assertTrue(blocked.addressed({"from": "x@mail.bank.fi"}, ["@bank.fi"]))


class SendFailed(unittest.TestCase):
    """mail.send.failed (#3799): compose.send to a closed port says why on the bus, and raises on for the caller."""

    def test_send_failed(self):
        d = Path(tempfile.mkdtemp(prefix="nightmail-sf-", dir="/tmp"))   # a socket path is short
        self.addCleanup(shutil.rmtree, d)
        (d / ".config" / "nightmail").mkdir(parents=True)
        (d / ".config" / "nightmail" / "account.conf").write_text(
            "[account work]\naddress = me@x.y\nsmtp = 127.0.0.1:1\npassword-cmd = echo x\nsent = work/Sent\n"
            "drafts = work/Drafts\n")
        (d / "nightdrive").mkdir()
        bus = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        bus.bind(str(d / "nightdrive" / "emit.sock"))
        bus.setblocking(False)
        self.addCleanup(bus.close)
        import compose
        # CONFIG is read as compose is imported: patched, or the test would send from the real account (it did once)
        with mock.patch.dict(os.environ, {"HOME": str(d), "XDG_RUNTIME_DIR": str(d), "XDG_CONFIG_HOME": str(d / ".config")}), \
                mock.patch.object(compose, "CONFIG", str(d / ".config" / "nightmail" / "account.conf")):
            self.assertEqual(compose.account("work")["smtp"], "127.0.0.1:1")   # never a real server
            with self.assertRaises(OSError) as e:
                compose.send({"account": "work", "to": "Matti <matti@b.c>", "cc": "c@b.c", "body": "Hi"})
        sig = json.loads(bus.recv(65536))
        self.assertEqual((sig["t"], sig["src"]), ("mail.send.failed", "mail"))
        self.assertEqual(sig["data"], {"to": "Matti <matti@b.c>, c@b.c", "subject": "(no subject)", "account": "work",
                                       "error": compose.failure(e.exception)})
        self.assertTrue(sig["data"]["error"].startswith("Sending failed: "))
        # Access › Mail's blocked list hides it by its recipients, as it does mail.sent
        self.assertEqual(blocked.signals([sig], ["b.c"]), [True])


if __name__ == "__main__":
    unittest.main()
