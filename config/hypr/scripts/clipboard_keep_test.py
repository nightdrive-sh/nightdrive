#!/usr/bin/env python3
"""clipboard-keep (#5680) against a small compositor made here: a copy comes back when the program it was made in ends,
and only then. The real thing, kitty in Hyprland, is ../clipboard_keep_sandbox_test.py's."""

import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from wl_clipboard import read_string, string  # noqa: E402

TEXT = "text/plain;charset=utf-8"
MARK = "x-nightdrive/kept"


class Compositor(threading.Thread):
    """One client's data-control, no more: what it takes, and what it is told of the clipboard."""
    def __init__(self, folder):
        super().__init__(daemon=True)
        self.listener = socket.socket(socket.AF_UNIX)
        self.listener.bind(str(folder / "wayland-9"))
        self.listener.listen()
        self.ready = threading.Event()        # the client has its device
        self.taken = threading.Event()        # the client took the clipboard
        self.asked = []                       # the types it read
        self.data, self.offered, self.next_offer = {}, {}, 0xff000000
        self.manager = self.device = self.source = 0

    def tell(self, obj, op, args=b"", fd=None):
        msg = struct.pack("=II", obj, (8 + len(args)) << 16 | op) + args
        if fd is None:
            self.conn.sendall(msg)
        else:
            socket.send_fds(self.conn, [msg], [fd])

    def run(self):
        self.conn, _ = self.listener.accept()
        buf, fds = b"", []
        while True:
            try:
                data, new, _, _ = socket.recv_fds(self.conn, 65536, 16)
            except OSError:
                return
            if not data:
                return
            buf, fds = buf + data, fds + new
            while len(buf) >= 8 and len(buf) >= struct.unpack_from("=I", buf, 4)[0] >> 16:
                obj, word = struct.unpack_from("=II", buf)
                body, buf = buf[8:word >> 16], buf[word >> 16:]
                self.request(obj, word & 0xFFFF, body, fds)

    def request(self, obj, op, body, fds):
        if obj == 1 and op == 1:                               # get_registry
            self.registry = struct.unpack("=I", body)[0]
            for name, iface in enumerate(("wl_seat", "ext_data_control_manager_v1"), 1):
                self.tell(self.registry, 0, struct.pack("=I", name) + string(iface) + struct.pack("=I", 1))
        elif obj == 1 and op == 0:                             # sync
            self.tell(struct.unpack("=I", body)[0], 0, struct.pack("=I", 0))
        elif obj == self.registry:                             # bind
            iface, at = read_string(body, 4)
            if "manager" in iface:
                self.manager = struct.unpack_from("=I", body, at + 4)[0]
        elif obj == self.manager and op == 0:                  # create_data_source
            self.offered[struct.unpack("=I", body)[0]] = []
        elif obj == self.manager and op == 1:                  # get_data_device
            self.device = struct.unpack_from("=I", body)[0]
            self.ready.set()
        elif obj in self.offered and op == 0:
            self.offered[obj].append(read_string(body, 0)[0])
        elif obj == self.device and op == 0:                   # set_selection
            self.source = struct.unpack("=I", body)[0]
            self.show(self.offered[self.source])
            self.taken.set()
        elif obj >= 0xff000000 and op == 0:                    # receive
            mime = read_string(body, 0)[0]
            self.asked.append(mime)
            with os.fdopen(fds.pop(0), "wb") as f:
                f.write(self.data.get(mime, b""))

    def show(self, types):
        self.next_offer += 1
        offer = struct.pack("=I", self.next_offer)
        self.tell(self.device, 0, offer)
        for t in types:
            self.tell(self.next_offer, 0, string(t))
        self.tell(self.device, 1, offer)

    # What a test does
    def copy(self, data):
        self.data, self.asked = data, []
        self.show(data)
        time.sleep(0.4)                                        # read by the keeper

    def empty(self):
        self.tell(self.device, 1, struct.pack("=I", 0))

    def paste(self, mime):
        r, w = os.pipe()
        self.tell(self.source, 0, string(mime), fd=w)
        os.close(w)
        with os.fdopen(r, "rb") as f:
            return f.read()


class Keep(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.window = False                                    # whether it still has one as the clipboard empties
        self.app = subprocess.Popen(["sleep", "60"])           # the program copied in: its window is the active one
        self.addCleanup(self.end_app)
        (folder / "hypr" / "sig").mkdir(parents=True)
        self.hypr = socket.socket(socket.AF_UNIX)
        self.addCleanup(self.hypr.close)
        self.hypr.bind(str(folder / "hypr/sig/.socket.sock"))
        self.hypr.listen()
        threading.Thread(target=self.answer, daemon=True).start()
        self.wl = Compositor(folder)
        self.wl.start()
        env = {**os.environ, "XDG_RUNTIME_DIR": str(folder), "WAYLAND_DISPLAY": "wayland-9",
               "HYPRLAND_INSTANCE_SIGNATURE": "sig"}
        self.keeper = subprocess.Popen([sys.executable, "-I", str(HERE / "clipboard-keep")], env=env)
        self.addCleanup(self.keeper.wait)
        self.addCleanup(self.keeper.kill)
        self.assertTrue(self.wl.ready.wait(10))

    def answer(self):
        while True:
            try:
                c, _ = self.hypr.accept()
            except OSError:
                return
            with c:
                asked, me = c.recv(100), {"pid": self.app.pid}
                c.sendall(json.dumps([me] * self.window if asked == b"j/clients" else me).encode())

    def end_app(self):
        self.app.kill()
        self.app.wait()

    def assertKept(self, mime, data):
        self.assertTrue(self.wl.taken.wait(3), "the copy didn't come back")
        self.assertEqual(self.wl.paste(mime), data)

    def assertNotKept(self):
        self.assertFalse(self.wl.taken.wait(1), "the clipboard was taken")
        self.assertIsNone(self.keeper.poll())

    def test_program_ends(self):
        big = b"x" * 300_000                                   # more than a pipe holds
        self.wl.copy({TEXT: "ä".encode(), "text/html": big, "application/glfw+clipboard-1": b"?"})
        self.assertFalse(self.wl.taken.is_set())               # the program's own copy is left alone
        self.wl.empty()
        self.end_app()
        self.assertKept(TEXT, "ä".encode())
        self.assertEqual(self.wl.paste("text/html"), big)
        self.assertEqual(self.wl.offered[self.wl.source], [TEXT, "text/html", MARK])
        self.assertNotIn("application/glfw+clipboard-1", self.wl.asked)

    def test_ended_before_the_word(self):
        self.wl.copy({TEXT: b"a"})
        self.end_app()
        time.sleep(0.3)
        self.wl.empty()
        self.assertKept(TEXT, b"a")

    def test_one_picture(self):
        self.wl.copy({"image/bmp": b"b", "image/png": b"p"})
        self.wl.empty()
        self.end_app()
        self.assertKept("image/png", b"p")
        self.assertEqual(self.wl.asked, ["image/png"])

    def test_emptied_on_purpose(self):
        self.wl.copy({TEXT: b"a"})
        self.wl.empty()                                        # the program lives on
        self.assertNotKept()

    def test_emptied_then_ended(self):
        """`wl-copy --clear; exit`, or a program that clears a password as it quits"""
        self.window = True
        self.wl.copy({TEXT: b"a"})
        self.wl.empty()
        time.sleep(0.3)
        self.end_app()
        self.assertNotKept()

    def test_slow_to_end(self):
        self.wl.copy({TEXT: b"a"})
        self.wl.empty()
        time.sleep(6)
        self.end_app()
        self.assertKept(TEXT, b"a")

    def test_cut_short(self):
        """A long type whose pipe ended with the program isn't given as if it were whole; the short one is"""
        self.wl.data, self.wl.asked = {TEXT: b"a", "image/png": b"p" * 100_000}, []
        self.wl.show(self.wl.data)
        while "image/png" not in self.wl.asked:
            time.sleep(0.005)
        time.sleep(0.05)
        self.end_app()
        self.wl.empty()
        self.assertKept(TEXT, b"a")
        self.assertEqual(self.wl.offered[self.wl.source], [TEXT, MARK])

    def test_kde_cut(self):
        kde = "application/x-kde-cutselection"
        self.wl.copy({"text/uri-list": b"file:///a", kde: b"1"})
        self.wl.empty()
        self.end_app()
        self.assertNotKept()

    def test_kde_copy(self):
        self.wl.copy({"text/uri-list": b"file:///a", "application/x-kde-cutselection": b"0"})
        self.wl.empty()
        self.end_app()
        self.assertKept("text/uri-list", b"file:///a")

    def test_newer_copy_wins(self):
        self.wl.copy({TEXT: b"old"})
        self.wl.empty()
        self.wl.copy({TEXT: b"new"})
        self.wl.empty()
        self.end_app()
        self.assertKept(TEXT, b"new")

    def test_ours_emptied_stays_empty(self):
        self.wl.copy({TEXT: b"a"})
        self.wl.empty()
        self.end_app()
        self.assertKept(TEXT, b"a")
        self.wl.taken.clear()
        self.wl.tell(self.wl.source, 1)                        # cancelled
        self.wl.empty()
        self.assertNotKept()

    def test_password_is_never_read(self):
        self.wl.copy({TEXT: b"secret", "x-kde-passwordManagerHint": b"secret"})
        self.wl.empty()
        self.end_app()
        self.assertNotKept()
        self.assertEqual(self.wl.asked, [])

    def test_cut_files(self):
        self.wl.copy({"x-special/gnome-copied-files": b"cut\nfile:///a", TEXT: b"/a"})
        self.wl.empty()
        self.end_app()
        self.assertNotKept()


if __name__ == "__main__":
    unittest.main()
