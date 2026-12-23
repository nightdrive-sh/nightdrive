"""ALSA's sequencer for the service (service.py), through libasound with ctypes: the desktop has the library already and
Python no MIDI of its own, so nothing is installed for it.

Why the sequencer and not the raw MIDI device: several programs may listen to one port at once, so Studio can always
open the keyboard, and the sequencer announces every client and port that comes or goes, so nothing is polled: a
keyboard plugged in, and Studio's engine as it opens (holder.py), are known at once.

Our own port isn't exported: Studio connects to every input there is, and must not find this one.
"""
import ctypes
import ctypes.util
import os
import struct

DUPLEX, NONBLOCK = 3, 1
CAP_READ, CAP_WRITE, CAP_SUBS_READ, CAP_NO_EXPORT = 1, 2, 1 << 5, 1 << 7
TYPE_APPLICATION = 1 << 20
SUBSCRIBERS, UNKNOWN, DIRECT = 254, 253, 253
# snd_seq_event types (alsa/seq_event.h)
NOTE_ON, NOTE_OFF, CONTROLLER, PITCH_BEND = 6, 7, 10, 13
CLIENT_EXIT, PORT_EXIT = 61, 64
ANNOUNCE = range(60, 68)
ANNOUNCE_PORT = (0, 1)      # the System client's port that tells of the others
# type, flags, tag, queue, time (8 bytes), source client and port, dest client and port, data (12 bytes)
EVENT = struct.Struct("=BBBB8xBBBB12s")


class Failed(OSError):
    pass


def decode(raw):
    """One event as ("midi", (client, port), bytes), ("gone", (client, port or None)), ("change",) or None"""
    kind, _, _, _, client, port, _, _, data = EVENT.unpack(raw)
    if kind in (NOTE_ON, NOTE_OFF):
        ch, note, vel = data[0], data[1], data[2]
        return "midi", (client, port), bytes([(0x90 if kind == NOTE_ON else 0x80) | ch & 15, note & 127, vel & 127])
    if kind == CONTROLLER:
        ch, number, value = struct.unpack("=B3xIi", data)
        return "midi", (client, port), bytes([0xB0 | ch & 15, number & 127, value & 127])
    if kind == PITCH_BEND:
        ch, _, value = struct.unpack("=B3xIi", data)
        v = max(0, min(16383, value + 8192))
        return "midi", (client, port), bytes([0xE0 | ch & 15, v & 127, v >> 7])
    if kind in (CLIENT_EXIT, PORT_EXIT):
        return "gone", (data[0], data[1] if kind == PORT_EXIT else None)
    return ("change",) if kind in ANNOUNCE else None


def encode(message, port, dest):
    """A note or a control change (three bytes) as an event from our port to dest, sent at once"""
    status, a, b = message
    if status & 0xF0 in (0x80, 0x90):
        kind = NOTE_ON if status & 0xF0 == 0x90 else NOTE_OFF
        data = bytes([status & 15, a, b, 0]) + bytes(8)
    elif status & 0xF0 == 0xB0:
        kind, data = CONTROLLER, struct.pack("=B3xIi", status & 15, a, b)
    else:
        raise ValueError(f"not a note or a control change: {message}")
    return EVENT.pack(kind, 0, 0, DIRECT, 0, port, dest[0], dest[1], data)


class Seq:
    def __init__(self, name):
        path = ctypes.util.find_library("asound") or "libasound.so.2"
        try:
            self.lib = lib = ctypes.CDLL(path)
        except OSError as e:
            raise Failed(f"no libasound: {e}") from None
        lib.snd_strerror.restype = ctypes.c_char_p
        for f in ("snd_seq_client_info_get_name", "snd_seq_port_info_get_name"):
            getattr(lib, f).restype = ctypes.c_char_p
        self.seq = ctypes.c_void_p()
        self._ok(lib.snd_seq_open(ctypes.byref(self.seq), b"default", DUPLEX, NONBLOCK))
        self._ok(lib.snd_seq_set_client_name(self.seq, name.encode()))
        self.id = self._ok(lib.snd_seq_client_id(self.seq))
        self.port = self._ok(lib.snd_seq_create_simple_port(self.seq, name.encode(), CAP_READ | CAP_WRITE | CAP_NO_EXPORT,
                                                            TYPE_APPLICATION))
        self.connect(ANNOUNCE_PORT)

    def _ok(self, code):
        if code < 0:
            raise Failed(-code, self.lib.snd_strerror(code).decode())
        return code

    def fileno(self):
        fd = (ctypes.c_char * 8)()      # struct pollfd: int fd, short events, short revents
        self._ok(self.lib.snd_seq_poll_descriptors(self.seq, fd, 1, 1))     # POLLIN
        return struct.unpack("=ihh", fd.raw)[0]

    def look(self):
        """What there is now: ({client: its name}, [((client, port), "client name:port name")] of the inputs)"""
        lib, clients, inputs = self.lib, {}, []
        c, p = ctypes.c_void_p(), ctypes.c_void_p()
        lib.snd_seq_client_info_malloc(ctypes.byref(c))
        lib.snd_seq_port_info_malloc(ctypes.byref(p))
        try:
            lib.snd_seq_client_info_set_client(c, -1)
            while lib.snd_seq_query_next_client(self.seq, c) >= 0:
                cid = lib.snd_seq_client_info_get_client(c)
                if cid == self.id:
                    continue
                clients[cid] = (lib.snd_seq_client_info_get_name(c) or b"").decode(errors="replace")
                lib.snd_seq_port_info_set_client(p, cid)
                lib.snd_seq_port_info_set_port(p, -1)
                while lib.snd_seq_query_next_port(self.seq, p) >= 0:
                    if lib.snd_seq_port_info_get_capability(p) & (CAP_READ | CAP_SUBS_READ) == CAP_READ | CAP_SUBS_READ:
                        name = (lib.snd_seq_port_info_get_name(p) or b"").decode(errors="replace")
                        inputs.append(((cid, lib.snd_seq_port_info_get_port(p)), f"{clients[cid]}:{name}"))
        finally:
            lib.snd_seq_client_info_free(c)
            lib.snd_seq_port_info_free(p)
        return clients, inputs

    def connect(self, addr, out=False):
        """addr's messages to us; out: ours to it too (its driver opens the device's output only for a connection)"""
        self._ok(self.lib.snd_seq_connect_from(self.seq, self.port, *addr))
        if out:
            self._ok(self.lib.snd_seq_connect_to(self.seq, self.port, *addr))

    def disconnect(self, addr):
        """Quiet when it isn't connected: an unplugged one's connections went with it"""
        self.lib.snd_seq_disconnect_from(self.seq, self.port, *addr)
        self.lib.snd_seq_disconnect_to(self.seq, self.port, *addr)

    def send(self, addr, message):
        """Whether it went"""
        return self.lib.snd_seq_event_output_direct(self.seq, encode(message, self.port, addr)) >= 0

    def read(self):
        """Every event waiting, decoded"""
        out, ev = [], ctypes.c_void_p()
        while True:
            got = self.lib.snd_seq_event_input(self.seq, ctypes.byref(ev))
            if got == -28:      # ENOSPC: events were lost, an announcement perhaps among them, so everything is looked at anew
                out.append(("change",))
                continue
            if got < 0:         # EAGAIN: no more
                if got not in (-11, -4):
                    raise Failed(-got, os.strerror(-got))
                return out
            if ev.value:
                e = decode(ctypes.string_at(ev.value, EVENT.size))
                if e:
                    out.append(e)

    def close(self):
        self.lib.snd_seq_close(self.seq)
