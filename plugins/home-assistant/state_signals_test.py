#!/usr/bin/env python3
"""Home Assistant's states on the signal bus since #3775: `python3 plugins/home-assistant/state_signals_test.py`.
- Only the entities a rule names are watched: an `if` on entity or @key (eq, in) of a rule on home_assistant.state or a
  pattern that takes it, and a while's key. A rule that names none, or another topic's, watches nothing.
- The watcher subscribes a state trigger on exactly those, sends a while-entity's value at the start when the bus lacks
  it (an on-entity's never), a change as home_assistant.state keyed by its entity, and no attribute-only change; a
  changed rule resubscribes, unsubscribing the last.
- A signal of an entity that tells whether anyone is home (a person, a phone, a motion sensor) says presence: true,
  which keeps it from Claude without Access's presence choice (catalog.py's hide_unless).
- The WebSocket client joins fragments, takes a long frame and answers a ping.
Home Assistant is a stand-in on 127.0.0.1 and the bus a script that writes down what it was given: nothing leaves."""

import json
import os
import shutil
import socket
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import presence  # noqa: E402
import state_signals  # noqa: E402
import watched  # noqa: E402
import ws  # noqa: E402

T = "home_assistant.state"


def frame(payload, op=0x1, fin=True):
    n = len(payload)
    head = bytes([(0x80 if fin else 0) | op])
    head += bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n) if n < 65536 else \
        bytes([127]) + struct.pack(">Q", n)
    return head + payload


class House(threading.Thread):
    """Home Assistant's WebSocket as far as the watcher uses it; script(msg) → frames to send back"""

    def __init__(self, script):
        super().__init__(daemon=True)
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        self.script, self.got = script, []
        self.start()

    def read(self, c, n):
        out = b""
        while len(out) < n:
            b = c.recv(n - len(out))
            if not b:
                raise EOFError
            out += b
        return out

    def run(self):
        c, _ = self.srv.accept()
        self.srv.close()
        with c:
            self.serve(c)

    def serve(self, c):
        head = b""
        while b"\r\n\r\n" not in head:
            head += c.recv(1)
        c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n")
        c.sendall(frame(b'{"type": "auth_required"}'))
        try:
            while True:
                b0, b1 = self.read(c, 2)
                n = b1 & 0x7F
                n = struct.unpack(">H", self.read(c, 2))[0] if n == 126 else n
                mask = self.read(c, 4)
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(self.read(c, n)))
                if b0 & 0x0F == 0x8:
                    return
                msg = json.loads(data) if b0 & 0x0F == 0x1 else {"pong": data.decode()}
                self.got.append(msg)
                for f in self.script(msg):
                    c.sendall(f)
        except (EOFError, OSError):
            pass


def state(eid, s, name=None):
    return {"entity_id": eid, "state": s, "attributes": {"friendly_name": name or eid}}


def change(sub, eid, old, new):
    t = {"entity_id": eid, "from_state": state(eid, old), "to_state": state(eid, new)}
    return frame(json.dumps({"id": sub, "type": "event", "event": {"variables": {"trigger": t}}}).encode())


class Entities(unittest.TestCase):
    def test_named_only(self):
        rules = [
            {"on": T, "if": [{"field": "entity", "op": "eq", "value": "binary_sensor.Doorbell"}]},
            {"on": "home_assistant.*", "if": [{"field": "@key", "op": "in", "value": ["light.a", "nope", 3]}]},
            {"on": T, "if": [{"field": "state", "op": "eq", "value": "on"}]},             # names none
            {"on": T, "if": [{"field": "entity", "op": "glob", "value": "light.*"}]},     # a glob would flood
            {"on": "mail.new", "if": [{"field": "entity", "op": "eq", "value": "light.mail"}]},
            {"on": "unlock", "while": [{"topic": T, "key": "binary_sensor.door", "field": "state", "op": "eq",
                                        "value": "on"}, {"topic": "place.current", "field": "place", "op": "eq",
                                                         "value": "home"}]},
        ]
        self.assertEqual(watched.entities(rules), (["binary_sensor.doorbell", "light.a"], ["binary_sensor.door"]))

    def test_patterns(self):
        for on, takes in (("*", True), ("home_assistant.*", True), ("*.state", True), ("home_assistant", False),
                          ("home_assistant.state.x", False), ("mail.*", False)):
            self.assertEqual(watched.takes(on), takes, on)


    def test_presence(self):
        """What tells whether anyone is home is marked, for the catalogue's hide_unless"""
        for eid, attrs in (("person.matti", {}), ("device_tracker.phone", {}),
                           ("binary_sensor.hall", {"device_class": "motion"}), ("sensor.phone_geocoded_location", {})):
            self.assertTrue(presence.tells_presence(eid, attrs), eid)
        for eid, attrs in (("binary_sensor.doorbell", {}), ("sensor.dishwasher", {}), ("light.hall", {})):
            self.assertFalse(presence.tells_presence(eid, attrs), eid)


class Watcher(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.rules = os.path.join(self.dir, "rules.json")
        self.log = os.path.join(self.dir, "emitted")
        bus = os.path.join(self.dir, "signals")
        # The bus: `state` answers with what it has (nothing), `emit` writes its arguments down
        with open(bus, "w") as f:
            f.write(f'#!/bin/sh\n[ "$1" = state ] && {{ echo \'{{"signals": []}}\'; exit; }}\n'
                    f'printf "%s\\n" "$*" >> {self.log}\n')
        os.chmod(bus, 0o755)
        self.env = mock.patch.dict(os.environ, {"NIGHTDRIVE_SIGNALS": bus})
        self.env.start()
        self.addCleanup(self.env.stop)

    def write_rules(self, rules):
        with open(self.rules, "w") as f:
            json.dump({"rules": rules}, f)
        os.utime(self.rules, ns=(os.stat(self.rules).st_mtime_ns + 10**9,) * 2)   # a change load() sees

    def emitted(self):
        try:
            return [json.loads(line.split("--json ", 1)[1].rsplit(" --src", 1)[0])
                    for line in Path(self.log).read_text().splitlines()]
        except FileNotFoundError:
            return []

    def test_flow(self):
        def script(msg):
            if msg.get("type") == "auth":
                return [frame(b'{"type": "auth_ok"}')]
            if msg.get("type") == "subscribe_trigger":
                sub = msg["id"]
                return [frame(json.dumps({"id": sub, "type": "result", "success": True}).encode()),
                        change(sub, "binary_sensor.doorbell", "off", "on"),
                        change(sub, "binary_sensor.doorbell", "on", "on"),      # an attribute's change only
                        change(sub + 100, "light.other", "off", "on")]           # not this subscription's
            if msg.get("type") == "get_states":
                return [frame(json.dumps({"id": msg["id"], "type": "result", "success": True, "result": [
                    state("binary_sensor.door", "on", "Front door"), state("binary_sensor.doorbell", "off"),
                    state("light.other", "on")]}).encode())]
            return []

        house = House(script)
        fake = mock.Mock(tok="secret")
        fake.pick.return_value = (f"http://127.0.0.1:{house.port}", None)
        self.write_rules([
            {"on": T, "if": [{"field": "entity", "op": "eq", "value": "binary_sensor.doorbell"}]},
            {"on": "unlock", "while": [{"topic": T, "key": "binary_sensor.door", "field": "state", "op": "eq",
                                        "value": "on"}]}])
        w = state_signals.Watcher(self.rules)
        with mock.patch.object(state_signals.client, "Client", return_value=fake), \
                mock.patch.object(state_signals, "log"):
            on, during = w.load()
            w.connect()
            w.subscribe(on, during)
            for _ in range(5):
                w.pump()
            self.assertEqual(house.got[0], {"type": "auth", "access_token": "secret"})
            sub = next(m for m in house.got if m.get("type") == "subscribe_trigger")
            self.assertEqual(sub["trigger"], {"platform": "state", "to": None,
                                              "entity_id": ["binary_sensor.door", "binary_sensor.doorbell"]})
            got = sorted(self.emitted(), key=lambda d: d["entity"])
            self.assertEqual(got, [
                {"entity": "binary_sensor.door", "state": "on", "old": "", "name": "Front door", "presence": False},
                {"entity": "binary_sensor.doorbell", "state": "on", "old": "off", "name": "binary_sensor.doorbell",
                 "presence": False}])
            self.assertIn("--key binary_sensor.door ", Path(self.log).read_text())

            # The doorbell's rule goes: resubscribed on the door only, no values asked again
            self.write_rules([{"on": "unlock", "while": [{"topic": T, "key": "binary_sensor.door", "field": "state",
                                                          "op": "eq", "value": "on"}]}])
            n = len(house.got)
            w.subscribe(*w.load())
            w.pump()
            new = [m.get("type") for m in house.got[n:]]
            self.assertEqual(new[:2], ["unsubscribe_events", "subscribe_trigger"])
            self.assertNotIn("get_states", new)
            self.write_rules([])
            self.assertEqual(w.load(), ([], []))
            w.disconnect()

    def test_a_token_that_isnt_an_admins(self):
        """subscribe_trigger is an admin's: refused, it is said in the journal and once as a notification (#4809)"""
        def script(msg):
            if msg.get("type") == "auth":
                return [frame(b'{"type": "auth_ok"}')]
            if msg.get("type") == "subscribe_trigger":
                return [frame(json.dumps({"id": msg["id"], "type": "result", "success": False, "error": {
                    "code": "unauthorized", "message": "Unauthorized"}}).encode())]
            return []

        house = House(script)
        fake = mock.Mock(tok="user")
        fake.pick.return_value = (f"http://127.0.0.1:{house.port}", None)
        told = os.path.join(self.dir, "notified")
        notify = os.path.join(self.dir, "notify")
        with open(notify, "w") as f:
            f.write(f'#!/bin/sh\nprintf "%s\\n" "$*" >> {told}\n')
        os.chmod(notify, 0o755)
        self.write_rules([{"on": T, "if": [{"field": "entity", "op": "eq", "value": "binary_sensor.doorbell"}]}])
        w = state_signals.Watcher(self.rules)
        with mock.patch.object(state_signals.client, "Client", return_value=fake), \
                mock.patch.object(state_signals, "NOT_ADMIN_TOLD", os.path.join(self.dir, "told")), \
                mock.patch.dict(os.environ, {"NIGHTDRIVE_NOTIFY": notify}), \
                mock.patch.object(state_signals, "log") as log:
            w.connect()
            w.subscribe(*w.load())
            w.pump()
            w.subscribe(["light.a"], [])   # a rule changed: refused again, not told again
            w.pump()
            w.disconnect()
        self.assertEqual(len(Path(told).read_text().splitlines()), 1)
        self.assertIn("admin", Path(told).read_text())
        self.assertEqual(sum("admin" in str(c) for c in log.call_args_list), 2)


class Frames(unittest.TestCase):
    def test_fragments_long_and_ping(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        big = json.dumps({"x": "y" * 70000}).encode()
        b.sendall(frame(b'{"a": ', fin=False) + frame(b"1}", op=0x0) + frame(b"hi", op=0x9) + frame(big))
        c = ws.Conn(a)
        c.settimeout(2)
        self.assertEqual(c.recv(), {"a": 1})
        self.assertEqual(len(c.recv()["x"]), 70000)
        b0, b1 = b.recv(2)
        self.assertEqual((b0, b1 & 0x7F), (0x8A, 2))   # the pong, with the ping's payload
        mask = b.recv(4)
        self.assertEqual(bytes(x ^ mask[i] for i, x in enumerate(b.recv(2))), b"hi")

    def test_url(self):
        self.assertEqual(ws.ws_url("https://x.ui.nabu.casa"), (True, "x.ui.nabu.casa", 443, "/api/websocket"))
        self.assertEqual(ws.ws_url("http://ha:8123/"), (False, "ha", 8123, "/api/websocket"))


if __name__ == "__main__":
    unittest.main()
