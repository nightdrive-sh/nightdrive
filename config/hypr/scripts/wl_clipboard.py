"""The clipboard over the Wayland wire protocol, with Python's standard library only: what Files' ⌘C (plugins/files/lib/
clipboard.py, #3304) and clipboard-keep (#5680) share. A client of data-control, the protocol wl-copy and clipboard
managers use: ext-data-control-v1, else wlr-data-control-v1. The two have the same requests and events, in order."""

import os
import socket
import struct

MANAGERS = ["ext_data_control_manager_v1", "zwlr_data_control_manager_v1"]


# ---- The Wayland wire: a message is the object's id, then (size << 16 | opcode), then its arguments; a string is
# its length with the NUL, the bytes and padding to 4; a file descriptor travels beside, as SCM_RIGHTS

def string(s):
    b = s.encode() + b"\0"
    return struct.pack("=I", len(b)) + b + b"\0" * (-len(b) % 4)


def read_string(body, at):
    (n,) = struct.unpack_from("=I", body, at)
    s = body[at + 4:at + 4 + n - 1].decode(errors="replace")
    return s, at + 4 + n + (-n % 4)


class Wayland:
    def __init__(self):
        name = os.environ.get("WAYLAND_DISPLAY") or "wayland-0"
        if not name.startswith("/"):
            name = os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), name)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(name)
        self.buf = b""
        self.fds = []
        self.next_id = 2               # 1 is wl_display

    def new_id(self):
        i = self.next_id
        self.next_id += 1
        return i

    def send(self, obj, opcode, args=b"", fd=None):
        msg = struct.pack("=II", obj, (8 + len(args)) << 16 | opcode) + args
        if fd is not None:
            msg = msg[socket.send_fds(self.sock, [msg], [fd]):]
        self.sock.sendall(msg)

    def buffered(self):
        """Yields (object, opcode, body) for each whole message read so far; a fd sent with one waits in self.fds."""
        while len(self.buf) >= 8:
            obj, word = struct.unpack_from("=II", self.buf)
            size = word >> 16
            if len(self.buf) < size:
                break
            body, self.buf = self.buf[8:size], self.buf[size:]
            yield obj, word & 0xFFFF, body

    def receive(self):
        """Reads what the compositor has sent, waiting for it when there is nothing yet."""
        data, anc, _, _ = self.sock.recvmsg(65536, socket.CMSG_SPACE(16 * 4))
        for level, kind, raw in anc:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                self.fds += list(struct.unpack("=%di" % (len(raw) // 4), raw[:len(raw) - len(raw) % 4]))
        if not data:
            raise ConnectionError("the compositor closed the connection")
        self.buf += data

    def events(self):
        """The messages as they come, without end."""
        while True:
            yield from self.buffered()
            self.receive()

    def roundtrip(self, on_event=None):
        """Waits until the compositor has handled all sent so far; a protocol error is raised."""
        cb = self.new_id()
        self.send(1, 0, struct.pack("=I", cb))                 # wl_display.sync
        for obj, op, body in self.events():
            if obj == 1 and op == 0:                           # wl_display.error
                _, code = struct.unpack_from("=II", body)
                raise RuntimeError("Wayland error %d: %s" % (code, read_string(body, 8)[0]))
            if obj == cb and op == 0:                          # wl_callback.done
                return
            if on_event:
                on_event(obj, op, body)


def data_control(wl):
    """(manager, device) of the first seat, or None when the compositor has no data-control."""
    registry = wl.new_id()
    wl.send(1, 1, struct.pack("=I", registry))                 # wl_display.get_registry
    globals_ = {}

    def on_global(obj, op, body):
        if obj == registry and op == 0:                        # wl_registry.global
            (name,) = struct.unpack_from("=I", body)
            globals_.setdefault(read_string(body, 4)[0], name)
    wl.roundtrip(on_global)
    manager_iface = next((m for m in MANAGERS if m in globals_), None)
    if not manager_iface or "wl_seat" not in globals_:
        return None

    def bind(iface):
        i = wl.new_id()
        wl.send(registry, 0, struct.pack("=I", globals_[iface]) + string(iface) + struct.pack("=II", 1, i))
        return i
    manager, seat, device = bind(manager_iface), bind("wl_seat"), wl.new_id()
    wl.send(manager, 1, struct.pack("=II", device, seat))      # get_data_device
    return manager, device


def take(wl, manager, device, mimes):
    """Takes the clipboard, offering these types. Returns the source, which gets send and cancelled events."""
    source = wl.new_id()
    wl.send(manager, 0, struct.pack("=I", source))             # create_data_source
    for mime in mimes:
        wl.send(source, 0, string(mime))                       # source.offer
    wl.send(device, 0, struct.pack("=I", source))              # device.set_selection
    return source
