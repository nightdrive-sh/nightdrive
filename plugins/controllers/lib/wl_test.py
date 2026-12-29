"""The keys and the wheel (wl.py) against a compositor of the tests' own: a socket that offers the protocols and keeps what is
asked. Never the user's: a key would be typed into their window."""
import os
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import wl  # noqa: E402

OFFERED = (wl.SEAT, "wl_output", wl.KEYBOARDS, wl.POINTERS, wl.LOCKS)


class Compositor:
    def __init__(self, folder, offered=OFFERED, locked=False):
        self.path, self.offered, self.locked = os.path.join(folder, "wayland-9"), offered, locked
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(self.path)
        self.server.listen()
        self.asked, self.keymaps, self.names, self.conn = [], [], {}, None
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                self.conn, _ = self.server.accept()
            except OSError:
                return
            self.names, buf = {1: "display"}, b""
            while True:
                try:
                    got, fds, _, _ = socket.recv_fds(self.conn, 65536, 4)
                except OSError:
                    break
                if not got:
                    break
                for fd in fds:
                    self.keymaps.append(os.pread(fd, 4096, 0))
                    os.close(fd)
                buf += got
                while len(buf) >= 8:
                    obj, head = struct.unpack_from("=II", buf)
                    self.on(obj, head & 0xFFFF, buf[8:head >> 16])
                    buf = buf[head >> 16:]

    def on(self, obj, opcode, body):
        name = self.names.get(obj)
        n = struct.unpack(f"={len(body) // 4}I", body)
        if name == "display" and opcode == 1:
            self.names[n[0]] = "registry"
            for i, iface in enumerate(self.offered):
                self.conn.sendall(wl.message(n[0], 0, i + 1, iface, 1))
        elif name == "display":
            self.conn.sendall(wl.message(n[0], 0, 0))
        elif name == "registry":
            self.names[n[-1]] = self.offered[n[0] - 1]
        elif name == wl.KEYBOARDS:
            self.names[n[1]] = "keyboard"
        elif name == wl.POINTERS:
            self.names[n[1]] = "pointer"
        elif name == wl.LOCKS:
            self.names[n[0]] = "lock"
            self.lock = n[0]
            if self.locked:
                self.conn.sendall(wl.message(self.lock, 0))
        else:
            self.asked.append((name, opcode, n))

    def took(self):
        time.sleep(0.05)
        out, self.asked = self.asked, []
        return out


class WlTest(unittest.TestCase):
    def desk(self, **how):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.server = Compositor(folder.name, **how)
        self.addCleanup(self.server.server.close)
        d = wl.Desk(where=lambda: self.server.path, layout=lambda: "fi(mac)")
        self.addCleanup(d.close)
        return d

    def test_a_key_in_the_users_layout(self):
        d = self.desk()
        self.assertTrue(d.key("down"))
        got = self.server.took()
        self.assertEqual([(w, o, n[1:]) for w, o, n in got if w == "keyboard" and o == 1], [("keyboard", 1, (108, 1)), ("keyboard", 1, (108, 0))])
        self.assertIn(b'"pc+fi(mac)+inet(evdev)"', self.server.keymaps[0])

    def test_a_scroll_and_its_end(self):
        d = self.desk()
        d.scroll(0, -1.5)
        d.scroll(0, 0)
        got = [(o, n) for w, o, n in self.server.took() if w == "pointer"]
        self.assertEqual([o for o, _ in got], [3, 5, 4, 6, 5, 6, 5, 4], "the source after each axis: Hyprland gives it to the last one")
        self.assertEqual([n for o, n in got if o == 5], [(1,)] * 3, "a touchpad's (wl_pointer's finger), so our apps glide on after it")
        self.assertEqual(got[0][1][1:], (0, 2 ** 32 - 384), "a fixed-point number, upwards")

    def test_sideways_is_a_wheels(self):
        """A touchpad's would go back and forward (AppSwipeNav.qml). What is a touchpad's is never more across than along, so
        the swipe's rule (Swipe.js: 1.5 times) can't be met by any run of them"""
        d = self.desk()
        for dx, dy, source in ((9, 0, 0), (-9, 0, 0), (9, 8, 0), (-9, -8, 0), (8, 9, 1), (-8, 9, 1), (9, 9, 1)):
            d.scroll(dx, dy)
            got = [(o, n) for w, o, n in self.server.took() if w == "pointer"]
            self.assertEqual({n for o, n in got if o == 5}, {(source,)}, (dx, dy))
            self.assertEqual([o for o, _ in got], [3, 5, 3, 5, 4] if dy else [3, 5, 4], (dx, dy))

    def test_nothing_into_the_lock(self):
        d = self.desk(locked=True)
        self.assertFalse(d.key("enter"))
        self.assertTrue(d.locked)
        self.server.conn.sendall(wl.message(self.server.lock, 1))
        time.sleep(0.05)
        d.read()
        self.assertTrue(d.key("enter"))

    def test_no_compositor_or_one_without_them(self):
        self.assertFalse(wl.Desk(where=lambda: None).key("enter"))
        self.assertFalse(wl.Desk(where=lambda: "/nonexistent/x").scroll(0, 1))
        d = self.desk(offered=(wl.SEAT,))
        self.assertTrue(d.open())
        self.assertFalse(d.key("enter") or d.scroll(0, 1) or d.stir())

    def test_one_that_went_is_opened_again(self):
        d = self.desk()
        d.key("up")
        self.server.conn.shutdown(socket.SHUT_RDWR)
        d.read()
        self.assertIsNone(d.sock)
        self.assertTrue(d.key("up"))

    def test_unused_it_is_closed_in_time(self):
        d = self.desk()
        self.assertIsNone(d.wait(0))
        d.open()
        self.assertGreater(d.wait(time.monotonic()), 5)
        self.assertEqual(d.wait(time.monotonic() + wl.IDLE + 1), 0)


if __name__ == "__main__":
    unittest.main()
