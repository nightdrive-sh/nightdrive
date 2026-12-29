"""Keys and a wheel into the focused window, from a program without a keyboard: a small client of the compositor's own
Wayland protocols (virtual-keyboard, wlr-virtual-pointer), spoken over its socket here, as Python has no library of it on every
desktop. Not uinput: that needs a permission not every computer gives, and a device of ours in /dev/input would be read by
games too. Whether the screen is locked comes over the same connection (hyprland-lock-notify), so nothing is typed into the lock.

Everything is best effort: a compositor that is away, or without a protocol, makes the calls answer False."""
import json
import os
import re
import select
import socket
import struct
import subprocess
import time

SEAT, KEYBOARDS, POINTERS, LOCKS = "wl_seat", "zwp_virtual_keyboard_manager_v1", "zwlr_virtual_pointer_manager_v1", "hyprland_lock_notifier_v1"
# Linux's key codes (input-event-codes.h), as the keymap below has them
KEYS = {"enter": 28, "escape": 1, "up": 103, "down": 108, "left": 105, "right": 106}
KEYMAP = ('xkb_keymap { xkb_keycodes { include "evdev+aliases(qwerty)" }; xkb_types { include "complete" }; '
          'xkb_compat { include "complete" }; xkb_symbols { include "pc+%s+inet(evdev)" }; };')
LAYOUT = re.compile(r"[a-z0-9_-]+(\([A-Za-z0-9_-]+\))?")
IDLE = 10.0             # s unused until it is closed: the newest keyboard is the compositor's main one, and that is the user's
ANSWER = 1.0            # s the compositor may take to answer at the start
# wl_pointer's axis sources. A touchpad's: apps scroll by the pixel, and ours glide on after the end. A wheel's: neither
WHEEL, FINGER = 0, 1


def message(obj, opcode, *args):
    """A request: int an unsigned or a new object's id, float a fixed-point number, str a string"""
    body = b""
    for a in args:
        if isinstance(a, float):
            body += struct.pack("=i", round(a * 256))
        elif isinstance(a, str):
            raw = a.encode() + b"\0"
            body += struct.pack("=I", len(raw)) + raw + b"\0" * (-len(raw) % 4)
        else:
            body += struct.pack("=I", a)
    return struct.pack("=II", obj, (len(body) + 8) << 16 | opcode) + body


def path():
    name, base = os.environ.get("WAYLAND_DISPLAY"), os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(base, name) if name and base else None


def layout():
    """The user's own, for our keymap: the newest keyboard is the compositor's main one, whose layout the desktop shows"""
    try:
        got = subprocess.run(["hyprctl", "-j", "devices"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=2).stdout
        k = next(k for k in json.loads(got)["keyboards"] if k["main"])
        at = k.get("active_layout_index") or 0
        name, variant = ((k.get(what) or "").split(",") + [""] * (at + 1) for what in ("layout", "variant"))
        name = name[at].strip() + (f"({variant[at].strip()})" if variant[at].strip() else "")
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, StopIteration):
        return "us"
    return name if LAYOUT.fullmatch(name) else "us"


class Desk:
    """The connection, made at the first need of it (open) and again after the compositor went away"""

    def __init__(self, where=path, layout=layout):
        self.where, self.layout, self.sock, self.locked = where, layout, None, False
        self.used = 0.0
        self.reset()

    def reset(self):
        self.buf, self.next, self.globals, self.done = b"", 2, {}, set()
        self.keyboard = self.pointer = self.lock = None

    def wait(self, now):
        """Seconds until it has been unused for long, None while closed"""
        return max(0.0, self.used + IDLE - now) if self.sock else None

    def open(self):
        self.used = time.monotonic()
        if self.sock:
            return True
        p = self.where()
        if not p:
            return False
        self.reset()
        self.locked = False
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.sock.settimeout(ANSWER)
            self.sock.connect(p)
        except OSError:
            self.close()
            return False
        self.registry = self.new()
        if self.send(message(1, 1, self.registry)) and self.settled():
            self.bind()
            return self.settled()       # the lock's state has come by now, before the first key
        return False

    def new(self):
        self.next += 1
        return self.next - 1

    def bind(self):
        ids = {}
        for name, (number, _version) in self.globals.items():
            ids[name] = self.new()
            self.send(message(self.registry, 0, number, name, 1, ids[name]))
        if SEAT in ids and KEYBOARDS in ids:
            keyboard = self.new()
            self.send(message(ids[KEYBOARDS], 0, ids[SEAT], keyboard))
            raw = (KEYMAP % self.layout()).encode() + b"\0"
            fd = os.memfd_create("controllers-keymap", os.MFD_CLOEXEC)
            try:
                os.write(fd, raw)
                self.send(message(keyboard, 0, 1, len(raw)), fd)
            finally:
                os.close(fd)
            self.send(message(keyboard, 2, 0, 0, 0, 0))
            self.keyboard = keyboard
        if SEAT in ids and POINTERS in ids:
            self.pointer = self.new()
            self.send(message(ids[POINTERS], 0, ids[SEAT], self.pointer))
        if LOCKS in ids:
            self.lock = self.new()
            self.send(message(ids[LOCKS], 1, self.lock))

    def send(self, data, fd=None):
        if not self.sock:
            return False
        try:
            if fd is None:
                self.sock.sendall(data)
            else:
                socket.send_fds(self.sock, [data], [fd])
            return True
        except OSError:
            self.close()
            return False

    def settled(self):
        """Everything asked so far has been answered"""
        callback = self.new()
        self.send(message(1, 0, callback))
        end = time.monotonic() + ANSWER
        while self.sock and callback not in self.done:
            if time.monotonic() > end or not select.select([self.sock], [], [], ANSWER)[0]:
                self.close()
                break
            self.read()
        return bool(self.sock)

    def read(self):
        """What the compositor says; it is asked for nothing but the lock, so there is little of it"""
        try:
            got = self.sock.recv(65536, socket.MSG_DONTWAIT)
        except BlockingIOError:
            return
        except OSError:
            got = b""
        if not got:
            self.close()
            return
        self.buf += got
        while len(self.buf) >= 8:
            obj, head = struct.unpack_from("=II", self.buf)
            size, opcode = head >> 16, head & 0xFFFF
            if size < 8 or len(self.buf) < size:
                break
            body, self.buf = self.buf[8:size], self.buf[size:]
            self.event(obj, opcode, body)
            if not self.sock:
                break

    def event(self, obj, opcode, body):
        if obj == 1 and opcode == 0:            # a protocol error: the compositor closes it too
            self.close()
        elif obj == self.registry and opcode == 0:
            number, length = struct.unpack_from("=II", body)
            name = body[8:8 + length - 1].decode(errors="replace")
            if name in (SEAT, KEYBOARDS, POINTERS, LOCKS) and name not in self.globals:
                self.globals[name] = (number, struct.unpack_from("=I", body, len(body) - 4)[0])
        elif obj == self.lock:
            self.locked = opcode == 0
        elif opcode == 0:
            self.done.add(obj)

    def close(self):
        if self.sock:
            self.sock.close()
        self.sock = None

    @staticmethod
    def ms():
        return int(time.monotonic() * 1000) & 0xFFFFFFFF

    def key(self, name):
        """A key down and up. Not while the screen is locked: ⏎ there would try an empty password"""
        if not self.open() or self.locked or not self.keyboard:
            return False
        return self.send(b"".join(message(self.keyboard, 1, self.ms(), KEYS[name], down) for down in (1, 0)))

    def scroll(self, dx, dy):
        """Pixels, right and down; 0, 0 as it ends. Mostly sideways it is a wheel's: a touchpad's would be the swipe that goes
        back and forward in our apps (AppSwipeNav.qml) and in browsers, and a stick pushed aside in a list isn't one"""
        if not self.open() or self.locked or not self.pointer:
            return False
        source = message(self.pointer, 5, WHEEL if abs(dx) > abs(dy) else FINGER)
        out = b""
        # The source after each axis: Hyprland gives it to the axis that came last, and one before them went to the wrong one
        for axis, by in ((0, dy), (1, dx)):
            if by:
                out += message(self.pointer, 3, self.ms(), axis, float(by)) + source
            elif not dx and not dy:
                out += message(self.pointer, 6, self.ms(), axis) + source
        return self.send(out + message(self.pointer, 4))

    def stir(self):
        """Someone is here: the screen doesn't go dark on who uses the controller alone"""
        return bool(self.open() and self.pointer
                    and self.send(message(self.pointer, 0, self.ms(), 0.0, 0.0) + message(self.pointer, 4)))
