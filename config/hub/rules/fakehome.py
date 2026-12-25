"""A made-up Home Assistant for the tests of the Hub's rules (#5735): the plugin's stand-in (fake_ha.py) on 127.0.0.1 with
its WebSocket's sign-in and subscribe_entities, as Home Assistant answers them to a user who isn't an admin.

    ha = FakeHome({"light.hall": {"state": "off", "attributes": {...}}})
    ha.set("light.hall", "on")     a change, told to who subscribed
    ha.calls                       the services called; turn_on, turn_off, lock and close_cover change the state too
    ha.asked                       every entity id anyone subscribed to
    ha.drop()                      the connections broken off, new ones refused until back()
"""
import base64
import hashlib
import json
import os
import socket
import struct
import sys
import time

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../plugins/home-assistant"))
import fake_ha  # noqa: E402

AFTER = {"turn_on": "on", "turn_off": "off", "lock": "locked", "unlock": "unlocked", "close_cover": "closed"}


def frame(msg):
    raw = json.dumps(msg).encode()
    n = len(raw)
    return bytes([0x81]) + (bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n)) + raw


class FakeHome(fake_ha.FakeHA):
    clock = staticmethod(time.time)
    def __init__(self, entities):
        self.subs, self.socks, self.asked, self.away = {}, [], set(), False
        super().__init__(entities)
        self.RequestHandlerClass = Handler

    def compressed(self, eid):
        s = self.states[eid]
        return {"s": s["state"], "a": s.get("attributes", {}), "c": "1", "lc": s.get("since", self.clock() - 3600)}

    def set(self, eid, state, since=None):
        with self.lock:
            self.states[eid] = dict(self.states[eid], state=state, since=since or self.clock())
            for (sock, sub), ids in list(self.subs.items()):
                if eid in ids:
                    self.tell(sock, sub, {"c": {eid: {"+": {"s": state, "lc": self.states[eid]["since"], "c": "2"}}}})

    def tell(self, sock, sub, event):
        try:
            sock.sendall(frame({"id": sub, "type": "event", "event": event}))
        except OSError:
            self.subs.pop((sock, sub), None)

    def drop(self):
        self.away = True
        for s in self.socks:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self.socks, self.subs = [], {}

    def back(self):
        self.away = False


class Handler(fake_ha.Handler):
    def do_GET(self):
        if self.server.away:
            self.close_connection = True
            return self.connection.close()
        if self.path == "/api/websocket":
            return self.websocket()
        super().do_GET()

    def do_POST(self):
        if self.server.away:
            self.close_connection = True
            return self.connection.close()
        super().do_POST()

    def config(self, method, kind, key, body):
        self.answer(401, {"message": "Unauthorized"})       # an admin's alone

    def service(self, name, data, respond):
        ha, eid = self.server, data.get("entity_id")
        after = AFTER.get(name.partition(".")[2])
        if after and eid in ha.states and not eid.startswith("scene."):
            ha.states[eid] = dict(ha.states[eid], state=after)
        super().service(name, data, respond)

    def read(self, n):
        out = self.rfile.read(n)
        if len(out) < n:
            raise EOFError
        return out

    def message(self):
        while True:
            b0, b1 = self.read(2)
            n = b1 & 0x7F
            n = struct.unpack(">H", self.read(2))[0] if n == 126 else n
            mask = self.read(4)
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(self.read(n)))
            if b0 & 0x0F == 0x8:
                raise EOFError
            if b0 & 0x0F == 0x1:
                return json.loads(data)

    def websocket(self):
        ha, sock = self.server, self.connection
        accept = base64.b64encode(hashlib.sha1((self.headers["Sec-WebSocket-Key"] +
                                                "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        sock.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      "Sec-WebSocket-Accept: %s\r\n\r\n" % accept).encode())
        self.close_connection = True
        ha.socks.append(sock)
        try:
            sock.sendall(frame({"type": "auth_required"}))
            if self.message().get("access_token") != ha.token:
                return sock.sendall(frame({"type": "auth_invalid"}))
            sock.sendall(frame({"type": "auth_ok"}))
            while True:
                m = self.message()
                with ha.lock:
                    self.asked(m)
        except (EOFError, OSError):
            pass

    def asked(self, m):
        ha, sock, i = self.server, self.connection, m["id"]
        if m["type"] == "ping":
            return sock.sendall(frame({"id": i, "type": "pong"}))
        if m["type"] == "unsubscribe_events":
            ha.subs.pop((sock, m["subscription"]), None)
            return sock.sendall(frame({"id": i, "type": "result", "success": True}))
        if m["type"] != "subscribe_entities":       # subscribe_trigger and the like: an admin's
            return sock.sendall(frame({"id": i, "type": "result", "success": False,
                                       "error": {"code": "unauthorized", "message": "Unauthorized"}}))
        ha.asked |= set(m["entity_ids"])
        ha.subs[(sock, i)] = m["entity_ids"]
        sock.sendall(frame({"id": i, "type": "result", "success": True}))
        ha.tell(sock, i, {"a": {e: ha.compressed(e) for e in m["entity_ids"] if e in ha.states}})
