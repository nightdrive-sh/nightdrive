"""A small WebSocket client (RFC 6455) for Home Assistant's /api/websocket (state_signals.py, #3775).

The standard library has none, and Nightdrive doesn't pull in a package for one connection: text frames only (what
Home Assistant speaks), masked as a client must, fragments joined, pings answered. The address comes from
client.Client.pick(), so it keeps lib/network.py's rules: https anywhere, http on the tailnet pinned to the address
checked (its Host header), other http only on a home network.
"""
import base64
import json
import os
import socket
import ssl
import struct
import urllib.parse

MAX_MESSAGE = 64 << 20   # bytes: get_states of a big home is a few MB; past this the connection is broken off


class Closed(Exception):
    pass


def ws_url(base):
    """http(s)://host:port/… → (secure, host, port, path) of its /api/websocket"""
    u = urllib.parse.urlsplit(base)
    secure = u.scheme == "https"
    return secure, u.hostname, u.port or (443 if secure else 80), u.path.rstrip("/") + "/api/websocket"


class Conn:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    @classmethod
    def open(cls, base, host=None, timeout=10):
        """Connects to base's /api/websocket; host: the Host header of a pinned address (network.route)"""
        secure, h, port, path = ws_url(base)
        sock = socket.create_connection((h, port), timeout=timeout)
        try:
            if secure:
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=h)
            key = base64.b64encode(os.urandom(16)).decode()
            hosthdr = host or (h if port in (80, 443) else f"{h}:{port}")
            sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {hosthdr}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                          f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
            c = cls(sock)
            head = c._until(b"\r\n\r\n").decode("latin-1")
            if not head.startswith("HTTP/1.1 101"):
                raise Closed("no WebSocket there: " + head.split("\r\n", 1)[0])
            return c
        except BaseException:
            sock.close()
            raise

    def _until(self, mark):
        while mark not in self.buf:
            self._more()
            if len(self.buf) > 65536:
                raise Closed("the answer's head is too long")
        head, _, self.buf = self.buf.partition(mark)
        return head

    def _more(self):
        got = self.sock.recv(65536)
        if not got:
            raise Closed("closed by Home Assistant")
        self.buf += got

    def _take(self, n):
        while len(self.buf) < n:
            self._more()
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send_frame(self, opcode, payload):
        mask = os.urandom(4)
        n = len(payload)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", n)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def send(self, msg):
        self.send_frame(0x1, json.dumps(msg).encode())

    def recv(self):
        """The next message as JSON. socket.timeout when none came in the socket's timeout (a frame begun is waited for
        whole, so a timeout never leaves half of one in the buffer)."""
        parts = []
        while True:
            if not self.buf:
                self._more()   # the timeout may come here, between frames
            self.sock.settimeout(max(self.sock.gettimeout() or 0, 10))
            try:
                b0, b1 = self._take(2)
                n = b1 & 0x7F
                if n == 126:
                    n = struct.unpack(">H", self._take(2))[0]
                elif n == 127:
                    n = struct.unpack(">Q", self._take(8))[0]
                if n + sum(map(len, parts)) > MAX_MESSAGE:
                    raise Closed("a message too big")
                mask = self._take(4) if b1 & 0x80 else None
                data = self._take(n)
            finally:
                self.sock.settimeout(self.timeout)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            op = b0 & 0x0F
            if op == 0x8:
                raise Closed("closed by Home Assistant")
            if op == 0x9:
                self.send_frame(0xA, data)
                continue
            if op == 0xA:
                continue
            parts.append(data)
            if b0 & 0x80:
                return json.loads(b"".join(parts))

    @property
    def timeout(self):
        return getattr(self, "_timeout", None)

    def settimeout(self, t):
        self._timeout = t
        self.sock.settimeout(t)

    def close(self):
        try:
            self.send_frame(0x8, b"")
        except OSError:
            pass
        self.sock.close()
