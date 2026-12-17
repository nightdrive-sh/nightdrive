#!/usr/bin/env python3
"""QuakeNet as Chat knows it (#5221): its networks.json entry, its channel list as Find a channel reads it (lines
recorded from irc.quakenet.org on 15.12.2026, served from loopback: no network, no soju), and its name card, which
says why no name is reserved there.

QuakeNet has no TLS (no port answered it) and its servers (snircd) answer no CAP, so no SASL either: the one network
on plain 6667. Q keeps accounts, not nicknames (quakenet.org/help/3: "you cannot register your nickname on
QuakeNet"), so reservation is "none", with a line of its own.
"""

import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["CHAT_NO_KEYRING"] = "1"     # the user's keyring is never reached (#4751)
import ircclient  # noqa: E402
import network  # noqa: E402
import reserve  # noqa: E402

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "networks.json")) as f:
    CONF = json.load(f)
QUAKENET = CONF["networks"]["quakenet"]

SERVER = "tngnet.nl.quakenet.org"
# Recorded lines (the nickname replaced by {nick}): the notices before the welcome, no CAP, the notice in the LIST
WELCOME = [
    "NOTICE AUTH :*** Looking up your hostname",
    "NOTICE AUTH :*** No ident response",
    ":{s} 001 {nick} :Welcome to the QuakeNet IRC Network, {nick}",
    ":{s} 005 {nick} WHOX CHANTYPES=#& PREFIX=(ov)@+ CASEMAPPING=rfc1459 NETWORK=QuakeNet :are supported by this server",
    ":{s} 376 {nick} :End of /MOTD command.",
]
LISTED = [
    ":{s} 321 {nick} Channel :Users  Name",
    ":{s} 322 {nick} #qnet.xmas 184 :",
    ":{s} NOTICE {nick} :on 1 ca 2(4) ft 20(20)",
    ":{s} 322 {nick} #pulina 102 :kummitukselta voi nyt kysyä esim. milloin liityit kanavalle ensimmäisen kerran",
    ":{s} 322 {nick} #suomi 9 :[:] Kun Suomi putos puusta. [:]",
    ":{s} 323 {nick} :End of /LIST",
]


def fake_quakenet():
    """A one-connection plain server on loopback: welcomes as QuakeNet does (no CAP asked or answered), then LIST."""
    srv = socket.create_server(("127.0.0.1", 0))
    heard = []

    def serve():
        conn, _ = srv.accept()
        f = conn.makefile("rb")
        nick = "*"
        for raw in f:
            words = raw.decode().split()
            heard.append(words[0])
            if words[0] == "NICK":
                nick = words[1]
            elif words[0] == "USER":
                conn.sendall("".join(line.format(s=SERVER, nick=nick) + "\r\n" for line in WELCOME).encode())
            elif words[0] == "LIST":
                conn.sendall("".join(line.format(s=SERVER, nick=nick) + "\r\n" for line in LISTED).encode())
            elif words[0] == "QUIT":
                break
        conn.close()
        srv.close()
    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1], heard


class EntryTest(unittest.TestCase):
    def test_plain_port_said_in_its_about(self):
        n = QUAKENET
        self.assertEqual((n["name"], n["host"], n["port"], n["tls"]), ("QuakeNet", "irc.quakenet.org", 6667, False))
        self.assertIn("Not encrypted", n["about"])     # the one network without TLS says so where it is picked
        self.assertEqual("shown", n["address"])

    def test_no_name_reserved_with_its_own_line(self):
        r = QUAKENET["reserve"]
        self.assertEqual("none", r["how"])
        self.assertIn("accounts, not names", r["why"])

    def test_no_first_start_suggestion(self):
        # #pulina is Finnish-only: found in the search (its list), never offered to everyone on the first start
        self.assertEqual([], [s for s in CONF["suggested"] if s["network"] == "quakenet"])

    def test_a_new_channel_says_how_q_keeps_it(self):
        said = network.new_channel(QUAKENET, "#oma")
        self.assertIn("/msg R REQUESTBOT #oma", said)
        self.assertIn("Q account", said)


class ListTest(unittest.TestCase):
    def test_list_without_tls_or_cap(self):
        port, heard = fake_quakenet()
        chans, notes = ircclient.list_direct("127.0.0.1", port, tls=False, timeout=10)
        self.assertEqual(["#qnet.xmas", "#pulina", "#suomi"], [c["name"] for c in chans])
        self.assertEqual(102, chans[1]["users"])
        self.assertIn("ensimmäisen", chans[1]["topic"])
        self.assertNotIn("CAP", heard)


class NameCardTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.told = []
        d = type("D", (), {})()
        d.home, d.state, d.lock, d.nick = self.home, {}, threading.RLock(), "aurora"
        d._save = lambda: None
        sess = type("S", (), {"nick": "aurora", "send": lambda _, line: self.fail(f"sent {line}")})()
        net = type("N", (), {"key": "quakenet", "d": d, "sess": sess, "info": QUAKENET,
                             "emit": lambda _, ev, **kw: self.told.append((ev, kw))})()
        self.names = reserve.Names(net)

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_first_join_tells_why_once_and_sends_nothing(self):
        self.names.first()
        ev, kw = self.told[-1]
        self.assertEqual(("reserve", "none", "none"), (ev, kw["state"], kw["how"]))
        self.assertEqual(QUAKENET["reserve"]["why"], kw["own_why"])
        self.assertEqual(QUAKENET["reserve"]["why"], kw["why"])
        self.names.first()
        self.assertEqual(1, len(self.told))         # said once

    def test_reserving_sends_nothing(self):
        # No REGISTER to anyone (the session's send fails the test): Q has no nickname to keep
        self.names.first()
        self.names.reserve("a@example.test")
        self.assertEqual("none", self.names.state["state"])

    def test_other_none_networks_keep_the_plain_line(self):
        self.names.conf = {"how": "none"}
        self.names.first()
        self.assertEqual("", self.told[-1][1]["own_why"])
        self.assertIn("can't be reserved", self.told[-1][1]["why"])


if __name__ == "__main__":
    unittest.main()
