#!/usr/bin/env python3
"""The Hub's notifier (#5164): the phones' subscriptions read from the Hub's data folder (each phone once, the
newest; an address gone is left), the push's plaintext, and against testnet.py's soju: a mention and a private line
reach the push route once, not when read on a device meanwhile, not from a muted channel, never one's own.

The soju part skips itself where soju or Ergo isn't built (CI): plugins/chat/backend/build-poc.sh builds them.
"""

import os
import shutil
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backend"))
os.environ["CHAT_NOTIFY_DELAY"] = "1.5"
import hubconf  # noqa: E402
import ircclient  # noqa: E402
import notifier  # noqa: E402
import testnet  # noqa: E402

WHY = testnet.available()


def sub(n, at="2026-12-14T10:00:00"):
    return {"endpoint": f"https://notify.nightdrive.sh/p/{n}", "p256dh": "k", "auth": "a", "name": "iPhone", "at": at}


class FakeRelay:
    def __init__(self, code=201):
        self.sent, self.code = [], code

    def __call__(self, s, data, key, ttl):
        self.sent.append((s["endpoint"], data))
        return self.code


class PushesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="notifier-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.files = os.path.join(self.tmp, "chat", "files")

    def put(self, host, subs, key="PEM-" + "x"):
        hubconf.write(os.path.join("push", host + ".json"), {"key": key + host, "subs": subs}, self.files)

    def test_each_phone_once_through_its_newest_subscription(self):
        self.put("desk", {"phone": sub("desk-phone", "2026-12-01"), "pad": sub("desk-pad")})
        self.put("laptop", {"phone": sub("laptop-phone", "2026-12-10")})
        got = notifier.Pushes(self.tmp).devices()
        self.assertEqual({"phone", "pad"}, set(got))
        self.assertEqual(("https://notify.nightdrive.sh/p/laptop-phone", "PEM-xlaptop"),
                         (got["phone"][0]["endpoint"], got["phone"][1]))

    def test_a_gone_address_isnt_used_again(self):
        self.put("desk", {"phone": sub("desk-phone")})
        relay = FakeRelay(410)
        p = notifier.Pushes(self.tmp, relay)
        p._key = lambda pem: pem
        self.assertEqual(0, p.push({"title": "t"}))
        self.assertEqual(0, p.push({"title": "t"}))
        self.assertEqual(1, len(relay.sent))

    def test_no_push_folder_is_no_phone(self):
        self.assertEqual({}, notifier.Pushes(self.tmp).devices())

    def test_content(self):
        c = notifier.content("mention", "TestA", "#lobby", "bob", "me: hi\nthere", "testa/#lobby")
        self.assertEqual({"title": "#lobby · TestA", "body": "bob: me: hi there", "app": "chat",
                          "open": "chat:testa/#lobby"}, c)
        c = notifier.content("message", "TestA", "me", "bob", "x" * 500, "testa/bob")
        self.assertEqual("bob", c["title"])
        self.assertLessEqual(len(c["body"]), 300)


@unittest.skipUnless(not WHY, WHY)
class NotifierTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.net = testnet.TestNet().start()
        cls.tmp = tempfile.mkdtemp(prefix="notifier-test-")

    @classmethod
    def tearDownClass(cls):
        cls.net.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_mentions_and_private_lines_once_unless_read_or_muted(self):
        net, nick = self.net, "me" + str(os.getpid())
        b = ircclient.Bouncer(net.addr, net.user, net.password)
        netid = b.add_network(**{**net.network("TestA"), "nickname": nick})
        end = time.monotonic() + 15
        while next(n.get("state") for n in b.networks() if n["id"] == netid) != "connected":
            self.assertLess(time.monotonic(), end)
            time.sleep(0.2)
        b.close()
        mine = ircclient.Session(net.addr, net.user, net.password, netid, nick=nick)     # another device of mine
        mine.join("#room")
        mine.join("#quiet")

        data = os.path.join(self.tmp, "data")
        files = os.path.join(data, "chat", "files")
        hubconf.write("push/desk.json", {"key": "PEM", "subs": {"phone": sub("phone")}}, files)
        hubconf.write("settings.json", {"muted": ["testa/#quiet"]}, files)
        relay = FakeRelay()
        n = notifier.Notifier(net.addr, net.user, net.password, data, os.path.join(self.tmp, "base"), relay)
        n.pushes._key = lambda pem: pem
        stop = threading.Event()
        threading.Thread(target=n.run, kwargs={"every": 1, "stop": stop}, daemon=True).start()
        try:
            end = time.monotonic() + 15
            while not any(w.is_alive() and getattr(w, "s", None) for w in n.watches.values()):
                self.assertLess(time.monotonic(), end, "the notifier never connected")
                time.sleep(0.1)
            time.sleep(0.5)
            bob = testnet.direct(net.ports["TestA"], "bob" + str(os.getpid()))
            for ch in ("#room", "#quiet"):
                bob.sendall(f"JOIN {ch}\r\n".encode())
            time.sleep(0.5)
            lines = [f"PRIVMSG #room :{nick}: first", "PRIVMSG #room :nobody named", f"PRIVMSG {nick} :private",
                     f"PRIVMSG #quiet :{nick} muted here", f"PRIVMSG #room :{nick}: read meanwhile"]
            for ln in lines[:4]:
                bob.sendall(ln.encode() + b"\r\n")
            time.sleep(3)
            bodies = sorted(__import__("json").loads(d)["body"] for _, d in relay.sent)
            self.assertEqual(sorted(["private", f"bob{os.getpid()}: {nick}: first"]), bodies)
            # Read on my other device before its delay is up: nothing goes
            bob.sendall(lines[4].encode() + b"\r\n")
            time.sleep(0.5)
            mine.mark_read("#room", mine.history("#room", 1)[-1]["time"])
            time.sleep(2.5)
            self.assertEqual(2, len(relay.sent))
            # Once: a notifier started again doesn't send them again
            n2 = notifier.Notifier(net.addr, net.user, net.password, data, os.path.join(self.tmp, "base"), relay)
            self.assertTrue(all(n2.done(m) for m in n._done) and len(n._done) == 2)
            bob.close()
        finally:
            stop.set()
            mine.close()


if __name__ == "__main__":
    unittest.main()
