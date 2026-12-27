#!/usr/bin/env python3
"""Companion's push to the phone (push.py, pushwatch.py, webpush.py; #4361).

On a bus of the tests' own (testbus.py, never the user's) and a fake relay on loopback (no network): a Tasks question
while the computer is idle reaches the relay encrypted, with a VAPID JWT for the relay's origin, and decrypts with the
subscriber's keys to the contract's JSON (protocol.md › Push); a Mail notification, a busy computer and Do not disturb
send nothing; a relay's 410 drops the subscription. Then the subscriptions' checks and each signal's plaintext.

    .github/ci/check.py --test config/companion/lib/push_test.py
"""
import base64
import http.server
import json
import os
import socket
import stat
import struct
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "../../signals"))
sys.dont_write_bytecode = True
import phones  # noqa: E402
import push  # noqa: E402
import pushwatch  # noqa: E402
import webpush  # noqa: E402

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    HAVE = True
except ImportError:
    HAVE = False

RELAY = "https://notify.nightdrive.sh"
WAIT = 5        # seconds a test waits for what it expects; on time, it comes in milliseconds


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class Phone:
    """A subscriber's keys, as the app's PushCrypto keeps them"""

    def __init__(self, device="0D5A3C1E-7A0B-4F6C-9E52-2B1D8C3F4A10"):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.pub = self.key.public_key().public_bytes(serialization.Encoding.X962,
                                                      serialization.PublicFormat.UncompressedPoint)
        self.auth = os.urandom(16)
        self.device = device

    def subscription(self, endpoint=RELAY + "/v1/push/addr1"):
        return {"endpoint": endpoint, "p256dh": b64u(self.pub), "auth": b64u(self.auth), "device": self.device,
                "name": "iPhone"}

    def decrypt(self, body):
        """RFC 8291 from the receiving side, with cryptography's own HKDF (not webpush.hkdf)"""
        salt, (rs, idlen) = body[:16], struct.unpack("!IB", body[16:21])
        as_pub, ct = body[21:21 + idlen], body[21 + idlen:]
        assert rs == 4096 and idlen == 65, (rs, idlen)
        ecdh = self.key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))

        def kdf(salt, ikm, info, n):
            return HKDF(hashes.SHA256(), n, salt, info).derive(ikm)
        ikm = kdf(self.auth, ecdh, b"WebPush: info\x00" + self.pub + as_pub, 32)
        cek = kdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
        nonce = kdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
        plain = AESGCM(cek).decrypt(nonce, ct, None)
        assert plain.endswith(b"\x02")
        return plain[:-1]


class Relay:
    """The fake relay: an HTTP server on loopback that keeps what it is sent and answers code"""

    def __init__(self):
        self.got, self.code = [], 201
        relay = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                relay.got.append((self.path, dict(self.headers), self.rfile.read(n)))
                self.send_response(relay.code)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass
        self.httpd = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"

    def post(self, req, timeout):
        """webpush.post's stand-in: the relay's https address to this server, the request as it was otherwise"""
        assert req.full_url.startswith(RELAY + "/"), req.full_url
        local = urllib.request.Request(self.base + req.full_url[len(RELAY):], req.data, method="POST",
                                       headers=dict(req.header_items()))
        return urllib.request.urlopen(local, timeout=timeout)

    def wait(self, n):
        end = time.time() + WAIT
        while len(self.got) < n and time.time() < end:
            time.sleep(0.01)
        return self.got

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@unittest.skipUnless(HAVE, "needs python3-cryptography")
class OnTheBus(unittest.TestCase):
    """The whole way: a signal on the tests' bus → pushwatch → push → webpush → the fake relay"""

    def setUp(self):
        import testbus
        self.home = tempfile.mkdtemp()
        self.bus = testbus.Bus().start()
        # wire.stream_path() reads it; HOME: the key and the subscriptions resolve under it at each use
        self.env = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self.bus.root, "HOME": self.home})
        self.env.start()
        self.relay = Relay()
        self.post = mock.patch.object(webpush, "post", self.relay.post)
        self.post.start()
        self.store = push.Store(os.path.join(self.home, "push.json"))
        self.phone = Phone()
        # as the app does it: the key first (made now), then the subscription
        self.assertEqual(push.api(self.store, "GET", None)[0], 200)
        self.assertEqual(push.api(self.store, "POST", self.phone.subscription()), (200, {"ok": True}))
        self.away = []        # what away() answers, one per push asked; empty: away
        self.pusher = push.Pusher(self.store, away=lambda: self.away.pop(0) if self.away else True)
        # its own bus's socket, not wire's: an earlier test's watch, still trying its bus, mustn't find this one
        self.watch = pushwatch.Watch(self.pusher, connect=self.connect)
        threading.Thread(target=self.watch.run, daemon=True).start()
        # the watch is in place once a signal reaches it: dnd off, sent until one does
        end = time.time() + WAIT
        while not self.watch.seen and time.time() < end:
            self.emit("dnd", {"on": False}, kind="state")
            time.sleep(0.02)
        self.assertTrue(self.watch.seen, "the watch never connected to the tests' bus")

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(os.path.join(self.bus.dir, "signals.sock"))
        return s

    def tearDown(self):
        self.post.stop()
        self.relay.stop()
        self.bus.stop()
        self.env.stop()

    def emit(self, topic, data, kind="event"):
        self.bus.datagram({"v": 1, "t": topic, "kind": kind, "id": os.urandom(4).hex(), "ts": time.time(),
                           "src": "test", "data": data})

    def asking(self, n=4361):
        self.emit("task.asking", {"number": n, "name": f"#{n} Companion push 3", "sid": "5f1c-run", "reason":
                                  "question", "tool": "AskUserQuestion", "what": "Which relay?"})

    def ready(self, n=4360):
        self.emit("task.ready", {"id": "t1", "number": n, "title": "The app's side", "list": "Nightdrive",
                                 "due": "", "by": "claude"})

    def plain(self, i):
        return json.loads(self.phone.decrypt(self.relay.got[i][2]))

    def test_tasks_question_while_idle_reaches_the_relay_encrypted(self):
        time.sleep(0.1)
        self.assertEqual(self.relay.got, [], "the dnd probe sent something")
        self.asking()
        got = self.relay.wait(1)
        self.assertEqual(len(got), 1)
        path, headers, body = got[0]
        self.assertEqual(path, "/v1/push/addr1")
        self.assertEqual(headers["Content-Encoding"], "aes128gcm")
        self.assertEqual(headers["Ttl"], str(phones.TTL))
        self.assertNotIn(b"Which relay", body)
        self.assertEqual(self.plain(0), {"title": "#4361 Companion push 3", "body": "Which relay?", "app": "tasks",
                                         "task": 4361, "open": "run-5f1c-run"})
        # VAPID: signed by the key GET /api/push gives, for the relay's origin
        vapid = push.api(self.store, "GET", None)[1]["vapid"]
        auth = headers["Authorization"]
        self.assertTrue(auth.startswith("vapid t="))
        jwt, k = auth[len("vapid t="):].split(", k=")
        self.assertEqual(k, vapid)
        head, claims, sig = jwt.split(".")
        self.assertEqual(json.loads(unb64u(claims))["aud"], RELAY)
        raw = unb64u(sig)
        pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64u(vapid))
        pub.verify(encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
                   f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))     # raises when it isn't
        # the key stays private, and so do the subscriptions
        for p in (webpush.key_path(), self.store.path):
            self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600, p)

    def test_mail_sends_nothing(self):
        self.emit("mail.inbox", {"name": "Matti", "subject": "Lunch?", "id": "m1"})
        self.emit("notification.received", {"app": "Mail", "summary": "Matti", "body": "Lunch?"})
        self.ready()        # after them on the same bus: once it is there, they had their turn
        got = self.relay.wait(1)
        time.sleep(0.1)
        self.assertEqual(len(got), 1)
        self.assertEqual(self.plain(0)["app"], "tasks")
        self.assertEqual(self.plain(0)["task"], 4360)

    def test_someone_at_the_computer_sends_nothing(self):
        self.away = [False, True]       # the question with someone there, then the marker without
        self.asking()
        self.ready()
        got = self.relay.wait(1)
        time.sleep(0.1)
        self.assertEqual(len(got), 1)
        self.assertEqual(self.plain(0)["title"], "#4360 is ready")

    def test_a_reminder_goes_with_someone_at_the_computer(self):
        # #4497: Tasks and Claude wait for you to be away, a reminder doesn't
        self.pusher.away = lambda: False
        self.asking()
        self.emit("session.done", {"name": "dotfiles", "window": "w1", "last": "Done"})
        self.emit("remind.came", {"id": "r1", "text": "Bins out"})
        got = self.relay.wait(1)
        time.sleep(0.1)
        self.assertEqual(len(got), 1)
        self.assertEqual(self.plain(0), {"title": "Reminder", "body": "Bins out", "app": "remind", "remind": "r1"})

    def test_a_stopped_desktop_goes_with_someone_at_the_computer(self):
        # #5968: its idle hint is as stuck as the rest of it
        self.pusher.away = lambda: False
        hang = {"on": True, "since": "2026-12-25T00:46:42+02:00", "line": "asahi 406400000.gpu: Job timed out"}
        self.watch.stuck.retry = 0.05
        self.relay.code = 503                         # not taken: tried again until it is, then no more
        self.emit("graphics.stuck", hang, kind="state")
        self.assertGreater(len(self.relay.wait(3)), 2)
        self.relay.code = 201
        n, end = 0, time.time() + WAIT
        while not self.watch.stuck.told[1] and time.time() < end:
            time.sleep(0.01)
        n = len(self.relay.got)
        self.emit("graphics.stuck", hang, kind="state")
        again = pushwatch.Watch(self.pusher, connect=self.connect)       # Companion started again: it reads the state
        threading.Thread(target=again.run, daemon=True).start()
        time.sleep(0.4)
        self.assertEqual(again.stuck.since, hang["since"])
        self.assertEqual(len(self.relay.got), n)
        said = self.plain(0)
        self.assertRegex(said.pop("title"), r"^[^.]+'s graphics have stopped$")
        self.assertEqual(said, {"body": "Restart it to get the desktop back. Programs still run, so save over ssh first.",
                                "app": "desktop"})

    def test_a_stopped_desktop_waits_for_companion_and_do_not_disturb(self):
        self.emit("dnd", {"on": True}, kind="state")
        self.emit("graphics.stuck", {"on": True, "since": "a"}, kind="state")
        time.sleep(0.2)
        self.assertEqual(self.relay.got, [])
        self.watch.stuck.handle({})                   # this one's watch out of the way
        late = pushwatch.Watch(self.pusher, connect=self.connect)        # one that came after the signal
        late.stuck.retry = 0.05
        threading.Thread(target=late.run, daemon=True).start()
        time.sleep(0.3)
        self.assertEqual(self.relay.got, [])
        self.emit("dnd", {"on": False}, kind="state")
        self.assertEqual(len(self.relay.wait(1)), 1)

    def test_a_stopped_desktop_reaches_the_phone_that_missed_it(self):
        codes = {"a": [201], "b": [0, 0, 201]}          # b's relay is away twice
        asked = []

        def send(sub, *a, **kw):
            asked.append(sub["name"])
            return codes[sub["name"]].pop(0)
        store = push.Store(os.path.join(self.home, "two.json"))
        store.change(lambda subs: subs.update({d: {"name": d, "endpoint": d} for d in codes}))
        stuck = pushwatch.stuckpush.Stuck(push.Pusher(store, send=send, key=lambda: "key"), retry=0.02)
        stuck.handle({"on": True, "since": "two"})
        end = time.time() + WAIT
        while stuck.running and time.time() < end:
            time.sleep(0.01)
        self.assertEqual(sorted(asked), ["a", "b", "b", "b"])

    def test_hears_soon_after_the_bus_restarts(self):
        self.bus.down()
        self.bus.start()
        seen, end = self.watch.seen, time.time() + 4        # it waited 5 s, and what came meanwhile was never pushed
        while self.watch.seen == seen and time.time() < end:
            self.emit("dnd", {"on": False}, kind="state")
            time.sleep(0.02)
        self.assertGreater(self.watch.seen, seen, "not back in 4 s")
        self.asking()
        self.assertEqual(len(self.relay.wait(1)), 1)

    def test_a_reminder_reaches_every_device(self):
        other = Phone()
        sub = {**other.subscription(), "device": "other-ipad", "name": "iPad"}
        sub["endpoint"] = sub["endpoint"].replace("addr1", "addr2")
        self.assertEqual(push.api(self.store, "POST", sub), (200, {"ok": True}))
        self.pusher.away = lambda: False
        self.emit("remind.came", {"id": "r1", "text": "Bins out"})
        got = self.relay.wait(2)
        self.assertEqual(sorted(g[0] for g in got), ["/v1/push/addr1", "/v1/push/addr2"])
        self.assertEqual(json.loads(other.decrypt(next(g for g in got if g[0].endswith("addr2"))[2]))["body"],
                         "Bins out")

    def test_do_not_disturb_holds_a_reminder_too(self):
        self.pusher.away = lambda: False
        self.emit("dnd", {"on": True}, kind="state")
        self.emit("remind.came", {"id": "r1", "text": "Bins out"})
        self.emit("dnd", {"on": False}, kind="state")
        self.emit("remind.came", {"id": "r2", "text": "Call back"})
        got = self.relay.wait(1)
        time.sleep(0.1)
        self.assertEqual(len(got), 1)
        self.assertEqual(self.plain(0)["body"], "Call back")

    def test_do_not_disturb_sends_nothing(self):
        self.emit("dnd", {"on": True}, kind="state")
        self.asking()
        self.emit("dnd", {"on": False}, kind="state")
        self.ready()
        got = self.relay.wait(1)
        time.sleep(0.1)
        self.assertEqual(len(got), 1)
        self.assertEqual(self.plain(0)["task"], 4360)

    def test_a_print_that_ends_while_away_comes_once(self):
        # #4578: the print's end, as Home Assistant's automation told it; with someone there it waits on the desktop
        self.away = [False, True, True, True]
        done = {"id": "pipe-hook", "name": "Pipe hook", "copies": 1, "material": "pla", "seconds": 7440,
                "took": "2 h 4 min", "grams": 12, "picture": "/x.jpg"}
        self.emit("forge.print.done", done)                               # someone at the computer: nothing
        self.emit("forge.print.done", done)
        self.emit("forge.print.failed", {**done, "reason": "lost", "message": "the printer's server doesn't answer"})
        self.emit("forge.print.failed", {**done, "copies": 2, "reason": "printer", "message": "Thermal runaway"})
        self.emit("forge.print.done", {**done, "told_by": "printer"})     # the printer's computer told it (#4981)
        got = self.relay.wait(2)
        time.sleep(0.1)
        self.assertEqual(len(got), 2)
        self.assertEqual(self.plain(0), {"title": "Pipe hook is ready", "body": "Printed in 2 h 4 min", "app": "forge"})
        self.assertEqual(self.plain(1), {"title": "Pipe hook × 2 failed", "body": "The print ended: Thermal runaway",
                                         "app": "forge"})

    def test_a_gone_address_drops_its_subscription(self):
        self.relay.code = 410
        self.asking()
        self.relay.wait(1)
        end = time.time() + WAIT
        while self.store.read() and time.time() < end:
            time.sleep(0.01)
        self.assertEqual(self.store.read(), {})

    def test_a_print_s_end_pushed_from_outside(self):
        # Forge's awake service on the printer's computer, for a print whose starter sleeps (#4981): the server's rules,
        # Do not disturb asked of the bus as it pushes
        on = [True]
        out = pushwatch.Outside(push.Pusher(self.store, away=lambda: self.away.pop(0) if self.away else True,
                                            dnd=lambda: pushwatch.dnd_now(self.connect)), lambda: on[0])
        done = {"name": "Clip", "copies": 2, "took": "2 h 0 min"}
        self.assertEqual(out.why_not("forge.print.done", done), "")
        self.assertEqual(out.push("forge.print.done", done), 1)
        self.assertEqual(self.plain(0), {"title": "Clip × 2 is ready", "body": "Printed in 2 h 0 min", "app": "forge"})
        self.away = [False]
        self.assertEqual(out.why_not("forge.print.done", done), "someone is at the computer")
        on[0] = False                       # `companion off` keeps the subscriptions
        self.assertEqual(out.why_not("forge.print.done", done), "Companion is off")
        on[0] = True
        self.emit("dnd", {"on": True}, kind="state")
        end = time.time() + WAIT
        while not pushwatch.dnd_now(self.connect) and time.time() < end:
            time.sleep(0.02)
        self.assertEqual(out.why_not("forge.print.failed", {**done, "reason": "printer"}), "do not disturb")
        self.assertEqual(out.why_not("forge.print.failed", {**done, "reason": "lost"}), "not one the phone gets")
        self.emit("dnd", {"on": False}, kind="state")
        nobody = pushwatch.Outside(push.Pusher(push.Store(os.path.join(self.home, "none.json")), away=lambda: True),
                                   lambda: True)
        self.assertEqual(nobody.why_not("forge.print.done", done), "no phone subscribed")
        self.assertFalse(pushwatch.dnd_now(lambda: (_ for _ in ()).throw(OSError("no bus"))))

    def test_only_the_devices_another_computer_didn_t_reach(self):
        # the printer's computer pushed a print's end to these as this one slept (#4981): this one's goes to the rest
        other = {**Phone().subscription(), "device": "iPad-2"}
        self.assertEqual(push.api(self.store, "POST", other), (200, {"ok": True}))
        reached = []
        out = pushwatch.Outside(push.Pusher(self.store, away=lambda: True), lambda: True)
        self.assertEqual(out.push("forge.print.done", {"name": "Clip", "took": "1 h"}, reached), 2)
        self.assertEqual(sorted(reached), sorted(self.store.read()))
        self.relay.wait(2)
        done = {"name": "Clip", "took": "1 h", "told_by": "printer", "told_to": [d for d in reached if d != "iPad-2"]}
        self.emit("forge.print.done", done)
        got = self.relay.wait(3)
        time.sleep(0.1)
        self.assertEqual(len(got), 3)
        self.emit("forge.print.done", {**done, "told_to": reached})          # both reached: nothing more
        self.emit("forge.print.failed", {**done, "reason": "stopped", "told_to": None})     # none known: none
        time.sleep(0.3)
        self.assertEqual(len(self.relay.got), 3)

    def test_the_device_that_shows_the_answer_gets_none(self):
        # Ask Claude open on the iPhone (#6092): the iPad's push goes, and the iPhone's once the drawer is closed
        ipad = {**Phone().subscription(RELAY + "/v1/push/ipad"), "device": "iPad-2"}
        self.assertEqual(push.api(self.store, "POST", self.phone.subscription(), "iphone")[0], 200)
        self.assertEqual(push.api(self.store, "POST", ipad, "ipad")[0], 200)
        asked, front = [], {"iphone": ["ask:c1", "task:7"]}

        def shown(nodes, keys):
            asked.append((sorted(nodes), keys))
            return {n for n in nodes if set(front.get(n, ())) & set(keys)}
        self.pusher.shown = shown
        self.emit("askclaude.answered", {"id": "c1", "status": "done"})
        self.relay.wait(1)
        self.emit("task.ready", {"number": 7, "title": "Bins"})
        self.relay.wait(2)
        time.sleep(0.1)
        self.assertEqual([g[0] for g in self.relay.got], ["/v1/push/ipad"] * 2)
        self.assertEqual(asked[0], (["ipad", "iphone"], ["ask:c1"]))
        self.emit("askclaude.answered", {"id": "c2", "status": "done"})      # another conversation's
        self.relay.wait(4)
        front.clear()
        self.emit("askclaude.answered", {"id": "c1", "status": "done"})
        self.assertEqual(len(self.relay.wait(6)), 6)
        self.emit("remind.came", {"id": "r1", "text": "Tea"})                # never asked of
        self.assertEqual(len(self.relay.wait(8)), 8)
        self.assertEqual(len(asked), 4)

    def test_a_card_answered_while_the_pages_were_asked(self):
        self.assertEqual(push.api(self.store, "POST", self.phone.subscription(), "iphone")[0], 200)
        waits = [True]
        self.pusher.shown = lambda nodes, keys: waits.clear() or set()
        p = {"title": "Claude asks", "body": "Send an email: Allow or Deny", "app": "claude", "open": "card"}
        self.assertEqual(self.pusher.push(p, front=["card:c1"], still=lambda: bool(waits)), 0)
        self.assertEqual(self.relay.got, [])
        self.assertEqual(self.pusher.push(p, front=["card:c1"], still=lambda: True), 1)

    def test_nobody_is_asked_when_nothing_goes(self):
        self.pusher.shown = lambda *a: self.fail("asked")
        self.away = [False]
        self.assertEqual(self.watch.handle({"t": "askclaude.answered", "data": {"id": "c1", "status": "done"}}), 0)


@unittest.skipUnless(HAVE, "needs python3-cryptography")
class Subscriptions(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.store = push.Store(os.path.join(self.dir, "push.json"))
        self.phone = Phone()

    def post(self, **change):
        return push.api(self.store, "POST", {**self.phone.subscription(), **change})

    def test_one_per_device(self):
        self.assertEqual(self.post()[0], 200)
        self.assertEqual(self.post(endpoint=RELAY + "/v1/push/addr2")[0], 200)
        subs = self.store.read()
        self.assertEqual(list(subs), [self.phone.device])
        self.assertEqual(subs[self.phone.device]["endpoint"], RELAY + "/v1/push/addr2")
        self.assertEqual(subs[self.phone.device]["name"], "iPhone")
        self.assertEqual(push.api(self.store, "DELETE", {"device": self.phone.device}), (200, {"ok": True}))
        self.assertEqual(self.store.read(), {})
        self.assertEqual(push.api(self.store, "DELETE", {"device": self.phone.device})[0], 200)   # none: fine

    def test_its_node_stays_here(self):
        with mock.patch.dict(os.environ, {"HOME": self.dir}):
            store = push.Store()
            with mock.patch.object(push, "chat_share"), mock.patch.object(push, "remind_share"):
                push.api(store, "POST", self.phone.subscription(), "iphone")
            self.assertEqual(store.read()[self.phone.device]["node"], "iphone")
            webpush.vapid_key(create=True)
            shared = phones.companion_push()["subs"][self.phone.device]
        self.assertNotIn("node", shared)
        self.assertEqual(shared["name"], "iPhone")

    def test_refused(self):
        for change in ({"endpoint": "http://notify.nightdrive.sh/v1/push/a"},        # not https
                       {"endpoint": "https://evil.example/v1/push/a"},              # not the relay
                       {"endpoint": "https://notify.nightdrive.sh:8443/a"},         # not its port
                       {"endpoint": "https://x@notify.nightdrive.sh/a"},
                       {"p256dh": b64u(b"\x04" + b"1" * 10)},                       # not a point's length
                       {"p256dh": b64u(b"\x02" + b"1" * 64)},                       # not uncompressed
                       {"auth": b64u(b"1" * 8)},
                       {"auth": "!!!"},
                       {"device": "../x"}, {"device": ""}, {"device": None}):
            code, answer = self.post(**change)
            self.assertEqual(code, 400, change)
        self.assertEqual(push.api(self.store, "POST", "nope")[0], 400)
        self.assertEqual(self.store.read(), {})

    def test_no_push_in_the_demo(self):
        self.assertEqual(push.api(None, "GET", None)[0], 404)


class Plaintext(unittest.TestCase):
    """Each signal's plaintext (protocol.md › Push), and nothing for the rest"""

    def p(self, t, **data):
        return pushwatch.payload({"t": t, "data": data})

    def test_tasks(self):
        self.assertEqual(self.p("task.asking", number=12, name="#12 Bins", sid="abc", reason="permission",
                                tool="Bash", what=""),
                         {"title": "#12 Bins", "body": "Asks to use Bash: Allow or Deny", "app": "tasks", "task": 12,
                          "open": "run-abc"})
        pm = self.p("task.asking", number=0, name="", sid="pm1", reason="question", tool="AskUserQuestion",
                    what="Which?")
        self.assertEqual(json.loads(push.content(pm)), {"title": "Tasks", "body": "Which?", "app": "tasks",
                                                        "open": "run-pm1"})     # a PM's: no task number
        self.assertEqual(self.p("task.ready", number=7, title="Bins out")["title"], "#7 is ready")

    def test_claude(self):
        w = self.p("session.waiting", id="s", name="Relay port", window="0xabc", reason="permission", what="Edit")
        self.assertEqual(w, {"title": "Relay port", "body": "Asks to use Edit: Allow or Deny", "app": "claude",
                             "open": "0xabc"})
        self.assertIsNone(self.p("session.waiting", id="s", name="#1 run", window="", reason="question"))
        self.assertEqual(self.p("session.done", name="x", window="0x1", last="✅ Valmis: #1")["body"],
                         "✅ Valmis: #1")
        self.assertEqual(self.p("askclaude.answered", status="done", name="Bins")["body"], "The answer is ready")
        self.assertEqual(self.p("askclaude.answered", status="done")["open"], "ask")    # its tap opens Ask Claude's view
        self.assertIsNone(self.p("askclaude.answered", status="cancelled"))

    def test_what_shows_it(self):
        def shows(t, **data):
            return pushwatch.shows({"t": t, "data": data})
        self.assertEqual(shows("task.asking", number=12, sid="abc"), ["task:12", "session:run-abc"])
        self.assertEqual(shows("task.asking", number=0, sid="pm1"), ["session:run-pm1"])
        self.assertEqual(shows("task.ready", number=7), ["task:7"])
        self.assertEqual(shows("session.done", window="0x1"), ["session:0x1"])
        self.assertEqual(shows("askclaude.answered", id="c1"), ["ask:c1"])
        self.assertEqual(shows("askclaude.answered"), [])
        self.assertEqual(shows("remind.came", id="r1"), [])
        self.assertEqual(shows("forge.print.done", id="r1"), [])

    def test_remind(self):
        # its id goes along, for the notification's Done and Later (#4498)
        self.assertEqual(self.p("remind.came", id="r1", text="Bins out"),
                         {"title": "Reminder", "body": "Bins out", "app": "remind", "remind": "r1"})

    def test_forge(self):
        self.assertEqual(self.p("forge.print.done", name="Pipe hook", copies=1, took="2 h 4 min"),
                         {"title": "Pipe hook is ready", "body": "Printed in 2 h 4 min", "app": "forge"})
        self.assertEqual(self.p("forge.print.failed", name="Pipe hook", copies=3, reason="stopped", message="stopped"),
                         {"title": "Pipe hook × 3 stopped", "body": "The print was stopped", "app": "forge"})
        self.assertEqual(self.p("forge.print.failed", name="", reason="printer", message="")["title"], "The print failed")
        self.assertIsNone(self.p("forge.print.failed", name="Pipe hook", reason="lost"))   # may still be printing
        self.assertIsNone(self.p("forge.print.started", name="Pipe hook"))
        # the printer's computer told it for one that slept (#4981): its own then doesn't go again
        self.assertIsNone(self.p("forge.print.done", name="Pipe hook", took="2 h", told_by="printer"))
        self.assertIsNone(self.p("forge.print.failed", name="Pipe hook", reason="stopped", told_by="printer"))

    def test_a_reminder_the_phone_has_already(self):
        # #5733: the Hub told it while this computer slept, or it went as it began to wait for the unlock
        self.assertIsNone(self.p("remind.came", id="r1", text="Bins out", told_by="lock"))
        self.assertEqual(["phone"], self.p("remind.came", id="r1", text="Bins out", told_by="hub",
                                           told_to=["phone"])["skip"])

    def test_remind_id_only_when_it_is_one(self):
        def plain(**p):
            return json.loads(push.content({"title": "Reminder", "body": "x", **p}))
        self.assertEqual(plain(app="remind", remind="r-1_a")["remind"], "r-1_a")
        self.assertNotIn("remind", plain(app="remind", remind=""))
        self.assertNotIn("remind", plain(app="remind", remind="a b/../c"))
        self.assertNotIn("remind", plain(app="tasks", remind="r1"))     # only a reminder has buttons

    def test_others_are_none(self):
        for t in ("mail.inbox", "notification.received", "calendar.reminder", "task.due", "task.added"):
            self.assertIsNone(self.p(t, app="Mail", title="x", number=3), t)

    def test_cut_to_size(self):
        big = json.loads(push.content({"title": "t" * 999, "body": "b" * 9999, "app": "remind"}))
        self.assertEqual((len(big["title"]), len(big["body"])), (phones.TITLE, phones.BODY))

    def test_only_nightdrive_s_own_go(self):
        p = push.Pusher(push.Store("/nonexistent/x.json"), away=lambda: True)
        self.assertEqual(p.why_not({"app": "mail", "title": "x"}), "not Nightdrive's own")
        self.assertEqual(p.why_not({"app": "tasks"}), "")
        p.away = lambda: False
        self.assertEqual(p.why_not({"app": "tasks"}), "someone is at the computer")
        self.assertEqual(p.why_not({"app": "claude"}), "someone is at the computer")
        self.assertEqual(p.why_not({"app": "remind"}), "", "a reminder goes with someone there too (#4497)")
        p.dnd = lambda: True
        self.assertEqual(p.why_not({"app": "remind"}), "do not disturb")


class Away(unittest.TestCase):
    def test_locked_or_a_minute_idle(self):
        with mock.patch.object(push.presence, "_locked", lambda: True):
            self.assertTrue(push.away())
        with mock.patch.object(push.presence, "_locked", lambda: False):
            for idle, want in ((None, False), (0, False), (59, False), (60, True)):
                with mock.patch.object(push.presence, "_idle", lambda: idle):
                    self.assertEqual(push.away(), want, idle)


if __name__ == "__main__":
    unittest.main()
