"""The VNC client of nightdrive connect's window (#5074), for the one server it meets: wayvnc, over the Unix socket ssh
makes. No GTK here; farview.py shows the picture.

Its thread reads the other computer's messages, hands the tiles to decoder.py's threads and calls post(what, *args),
in whichever of these threads it happens:
  ready W H · size W H      the picture's size, at first and when it changes there
  frame FRAME               an update is whole in FRAME.canvas (the window sets FRAME.drawn once it has drawn it)
  cursor PIXELS X Y W H     its pointer's shape and hot spot, premultiplied BGRA bytes; W 0: hidden there
  text TEXT                 copied there
  closed WHY                the connection ended

Two updates are asked for at a time, so wayvnc packs the next picture while this one is on its way, and never more: a
slow link then shows the newest picture late by one, not by a queue of them. FENCE matters too: without it wayvnc
throws away the update it is packing when the quality changes, and what it showed never comes.
"""
import queue
import struct
import threading
import time
import zlib

import turbo
from inflow import Inflow
from decoder import Decoder, Frame
from sharpness import BIG, QUIET, Pace, Sharpness

TIGHT, RAW, DESKTOP_SIZE, CURSOR, QEMU_KEY, FENCE, CLIPBOARD = 7, 0, -223, -239, -258, -312, -1063131698
JPEG_LEVEL = -32                  # + a level 0…9
# BGRX in memory, as cairo has it; a lossless tile comes as red, green, blue all the same (Tight's way at depth 24)
PIXELS = struct.pack(">BBBBHHHBBBxxx", 32, 24, 0, 1, 255, 255, 255, 16, 8, 0)
AHEAD = 2                         # updates asked for at a time
JOB = 96                          # JPEG tiles given to a thread at a time
BUFFER = 8 << 20                  # bytes read ahead, or more than two pictures
TEXT_MOST = 32 << 20              # bytes of a clipboard's text
CURSOR_MOST = 512                 # px on a side
SHARP_WAIT = 1.0                  # s for the lossless tiles asked for
TEXT = 1                          # the extended clipboard's flags: text, and what is done with it
CAPS, REQUEST, PEEK, NOTIFY, PROVIDE = (1 << n for n in range(24, 29))
HEAD = struct.Struct(">HHHHi")


class Ended(Exception):
    """The connection's end, said for the user."""


class Client(threading.Thread):
    def __init__(self, sock, post, jpeg=None, packed=False):
        """packed: the socket is farpack.py's, not wayvnc's own."""
        super().__init__(daemon=True)
        self.sock, self.post = sock, post
        self.jpeg = turbo.has_jpeg() if jpeg is None else jpeg
        self.out = queue.SimpleQueue()    # a long text on a slow link mustn't hold the window or the picture
        self.canvas = None
        self.reading = self.frame = None  # the update being read, and the last one with a picture
        self.tiles, self.packs = [], {}    # of it, not yet given to the threads
        self.up = self.closing = self.said = self.qemu = False
        self.asking = threading.Lock()
        self.asked = 0             # updates asked for that aren't whole here yet
        self.packed, self.inflow, self.counted = packed, None, 0
        self.sharpness, self.pace = Sharpness(), Pace()
        self.sharp_until = 0.0     # while lossless tiles asked for are awaited (0: they aren't)
        self.pictured = 0.0        # when the last picture was whole here
        self.ext_clip = False      # the other side's clipboard takes any text, not only Latin-1
        self.clip_known = False    # whether it does has been said: before its first picture
        self.copied = ""           # our text it was told of, sent once it asks
        self.copying = threading.Lock()
        self.room = BUFFER
        self.memory = turbo.Memory(BUFFER)
        self.view = memoryview(self.memory.data)
        self.pos = self.end = 0
        self.decoder = Decoder(self._whole, self._broken)

    # What the window sends

    def _send(self, data):
        self.out.put(data)

    def _sender(self):
        try:
            while (data := self.out.get()) is not None:
                self.sock.sendall(data)
        except OSError:
            pass   # the reader finds the connection's end, and says it

    def pointer(self, x, y, buttons):
        self._send(struct.pack(">BBHH", 5, buttons, x, y))

    def key(self, keysym, qnum, down):
        if self.qemu:
            self._send(struct.pack(">BBHII", 255, 0, bool(down), keysym, qnum))
        else:
            self._send(struct.pack(">BBxxI", 4, bool(down), keysym))

    def copy(self, text):
        """A text copied here, for the clipboard there."""
        with self.copying:
            self.copied = text
            if self.clip_known:
                self._tell_copied()

    def _clip_knows(self):
        """It has said which texts it takes, or it would have by now: what was copied before goes."""
        with self.copying:
            if not self.clip_known:
                self.clip_known = True
                if self.copied:
                    self._tell_copied()

    def _tell_copied(self):
        if self.ext_clip:
            self._clip(NOTIFY | TEXT)   # it asks for the text then
        else:
            raw = self.copied.encode("latin-1", "replace")
            self._send(struct.pack(">BxxxI", 6, len(raw)) + raw)

    def close(self):
        self.closing = True
        try:
            self.sock.shutdown(2)
        except OSError:
            pass

    # What it asks for

    def _encodings(self, exact=False):
        exact = exact or self.pace.exact or not self.jpeg
        # Raw pixels where farpack.py packs them; else wayvnc's own lossless way
        kinds = [RAW if exact and self.pace.packed else TIGHT, CURSOR, DESKTOP_SIZE, QEMU_KEY, FENCE, CLIPBOARD]
        if not exact:
            kinds.append(JPEG_LEVEL + self.pace.level)
        self._send(struct.pack(f">BxH{len(kinds)}i", 2, len(kinds), *kinds))

    def _ask(self, whole=None):
        """The next update: what changes, or a box as it is now."""
        with self.asking:
            self.asked += 1
        x, y, w, h = whole or (0, 0, self.canvas.w, self.canvas.h)
        self._send(struct.pack(">BBHHHH", 3, 0 if whole else 1, x, y, w, h))

    def _ask_ahead(self):
        while self.asked < AHEAD and not self.said:
            self._ask()

    def _sharpen(self):
        """Asks for tiles that came as JPEG and are still now, lossless; back to JPEG once they are here."""
        now = time.monotonic()
        if self.sharp_until:
            if now < self.sharp_until:
                return
            self.sharp_until = 0.0
            self._encodings()
        box = self.sharpness.due(now)
        if box:
            self.sharp_until = now + SHARP_WAIT
            self._encodings(exact=True)
            self._ask(box)
        elif not self.sharpness.lossy and now - self.pictured >= QUIET and self.pace.settled():
            # Still, with nothing lossy whose sharp tiles would tell it: the last picture was an exact one that turned
            # it to JPEG, or the sharp ones came after SHARP_WAIT. The next would come blurred first (#6045)
            self._encodings()

    # Reading

    def need(self, n):
        """At least n bytes at self.pos of self.memory."""
        while self.end - self.pos < n:
            if self.pos + n > len(self.view):
                # Another buffer, as the threads may still read tiles from this one
                self._flush_jpeg(self.reading)
                new = turbo.Memory(max(self.room, n))
                view = memoryview(new.data)
                left = self.end - self.pos
                view[:left] = self.view[self.pos:self.end]
                self.memory, self.view, self.pos, self.end = new, view, 0, left
            try:
                got = self.inflow.recv_into(self.view[self.end:])
            except OSError as e:
                raise Ended(e.strerror or str(e) or "the connection was lost") from None
            if not got:
                raise Ended("the connection closed")
            self.end += got

    def take(self, n):
        self.need(n)
        data = bytes(self.view[self.pos:self.pos + n])
        self.pos += n
        return data

    def run(self):
        threading.Thread(target=self._sender, daemon=True).start()
        try:
            try:
                self.inflow = Inflow(self.sock, self.packed)
            except OSError as e:
                raise Ended(str(e)) from None
            self.pace = Pace(self.inflow.packed)
            self._hello()
            while True:
                self._next()
        except Ended as e:
            self._close(str(e))
        except Exception as e:   # noqa: BLE001 - an answer that isn't VNC's, or a fault here: said, not a frozen picture
            self._close(f"{type(e).__name__}: {e}")

    def _close(self, why):
        if not self.said:
            self.said = True
            self.out.put(None)
            self.decoder.stop()
            self.post("closed", why)

    def _broken(self, why):
        if not self.said:
            self.said = True
            self.close()
            self.post("closed", why)

    def _hello(self):
        if not self.take(12).startswith(b"RFB 003."):
            raise Ended("it isn't a VNC server")
        self._send(b"RFB 003.008\n")
        n = self.take(1)[0]
        if not n:
            raise Ended(self._reason())
        if 1 not in self.take(n):   # None: the socket is the user's alone, and ssh was the login
            raise Ended("it wants a way of logging in this viewer doesn't have")
        self._send(b"\x01")
        if struct.unpack(">I", self.take(4))[0]:
            raise Ended(self._reason())
        self._send(b"\x01")         # shared: someone else may look too
        w, h = struct.unpack(">HH", self.take(20)[:4])
        self.take(struct.unpack(">I", self.take(4))[0])   # its name
        self._sized(w, h)
        self._send(b"\x00\0\0\0" + PIXELS)
        self._encodings()
        self.up = True
        self.post("ready", w, h)
        self._ask((0, 0, w, h))
        self._ask_ahead()

    def _sized(self, w, h):
        self.canvas = turbo.Canvas(w, h)
        self.room = max(BUFFER, w * h * 9)   # two pictures of raw pixels, with the heads of their parts

    def _reason(self):
        return self.take(min(4096, struct.unpack(">I", self.take(4))[0])).decode(errors="replace")

    def _next(self):
        if self.pos == self.end:
            if self.frame is None or self.frame.whole.is_set():
                self.pos = self.end = 0   # no thread reads the buffer now: from its start again
            while True:
                waiting = self.sharpness.lossy or self.sharp_until or self.pace.packed and not self.pace.exact
                try:
                    if self.inflow.ready(0.1 if waiting else None):
                        break
                except (OSError, ValueError):
                    raise Ended("the connection was lost") from None
                self._sharpen()
        self._sharpen()
        kind = self.take(1)[0]
        if kind == 0:
            self._update()
        elif kind == 3:
            self._cut_text()
        elif kind == 248:
            flags, n = struct.unpack(">xxxIB", self.take(8))
            data = self.take(n)
            if flags & 1 << 31:
                self._send(struct.pack(">BxxxIB", 248, flags & 7, n) + data)
        elif kind == 1:
            self.take(struct.unpack(">xHH", self.take(5))[1] * 6)
        elif kind not in (2, 150):   # a bell, the end of continuous updates (never asked for)
            raise Ended(f"a message this viewer doesn't know ({kind})")

    def _update(self):
        n = struct.unpack(">xH", self.take(3))[0]
        if not self.clip_known:
            self._clip_knows()
        before = self.frame
        if before is not None and before.whole.is_set() and before.drawn.is_set():
            before = None
        frame = self.reading = Frame(self.canvas, before)
        began = time.monotonic()
        exact, raw = True, []         # all of it lossless; its raw areas
        for _ in range(n):
            self.need(12)
            x, y, w, h, enc = HEAD.unpack_from(self.view, self.pos)
            self.pos += 12
            if enc == TIGHT:
                exact = self._tight(frame, x, y, w, h) and exact
            elif enc == DESKTOP_SIZE:
                if (w, h) != (self.canvas.w, self.canvas.h):
                    if frame.rows:   # its tiles were checked against the old size, and may be on their way into it
                        raise Ended("a new size in the middle of a picture")
                    self._sized(w, h)
                    frame.canvas = self.canvas
                    self.sharpness.clear()
                    self.post("size", w, h)
            elif enc == CURSOR:
                self._cursor(x, y, w, h)
            elif enc == RAW:
                self._inside(x, y, w, h)
                self.need(w * h * 4)
                self.decoder.plain(frame, self.memory, self.pos, x, y, w, h)
                self.pos += w * h * 4
                frame.tiles += 1
                frame.changed(x, y, w, h)
                frame.area += w * h
                raw.append((x, y, w, h))
            elif enc == QEMU_KEY:
                self.qemu = True
            else:
                raise Ended(f"a picture this viewer doesn't know ({enc})")
        if not frame.rows:
            # A pointer's shape, or only what it can do. It never becomes self.frame: the picture before may still be
            # on its way to the threads, and the next one must wait for that
            self._came()
            return
        self.frame = frame
        frame.bytes, self.counted = self.inflow.total - self.counted, self.inflow.total
        self._flush(frame)
        self.decoder.read(frame)      # _whole asks for the next one
        now = self.pictured = time.monotonic()
        if raw:
            self.sharpness.came_exact(raw)
        if frame.bytes >= BIG:
            self.sharpness.moved(now)
        if not self.jpeg:
            return
        if self.sharp_until and exact:   # what was asked for again is here
            self.sharp_until = 0.0
            if not self.sharpness.lossy:
                self.pace.settled()
            self._encodings()
        elif not self.sharp_until and self.pace.arrived(frame.bytes, now - began, now, exact, frame.area):
            self._encodings()

    def _inside(self, x, y, w, h):
        if not (w and h) or x + w > self.canvas.w or y + h > self.canvas.h:
            raise Ended("a part of the picture outside it")

    def _tight(self, frame, x, y, w, h):
        """One tile. True when it is exact (lossless)."""
        self._inside(x, y, w, h)
        self.need(5)
        view, p = self.view, self.pos
        how = view[p]
        for s in range(4):
            if how >> s & 1:
                self.packs.setdefault(s, [False, []])
                self._flush_pack(frame, s)
                self.packs[s] = [True, []]
        kind = how >> 4
        if kind == 8:
            self.pos += 4
            self.decoder.filled(frame, bytes(view[p + 1:p + 4]), x, y, w, h)
        else:
            # wayvnc gives every tile its length, also one under 12 bytes, which Tight would send bare
            size, p = view[p + 1], p + 2
            if size & 128:
                size, p = size & 127 | (view[p] & 127) << 7, p + 1
                if view[p - 1] & 128:
                    size, p = size | view[p] << 14, p + 1
            self.pos = p
            self.need(size)           # it may move both
            if kind == 9:
                self.tiles.append((self.pos, size, x, y, w, h))
                self.pos += size
                if len(self.tiles) >= JOB:
                    self._flush_jpeg(frame)
            elif kind < 4:
                self.packs.setdefault(kind, [False, []])[1].append(
                    (bytes(self.view[self.pos:self.pos + size]), x, y, w, h))
                self.pos += size
            else:
                raise Ended(f"a tile this viewer doesn't know ({kind})")
        frame.tiles += 1
        frame.changed(x, y, w, h)
        self.sharpness.came((x, y, w, h), frame.started, kind != 9)
        return kind != 9

    def _flush_jpeg(self, frame):
        if self.tiles:
            self.decoder.jpeg(frame, self.memory, self.tiles)
            self.tiles = []

    def _flush_pack(self, frame, stream):
        reset, tiles = self.packs.pop(stream)
        if reset or tiles:
            self.decoder.packed(frame, stream, reset, tiles)

    def _flush(self, frame):
        self._flush_jpeg(frame)
        for s in list(self.packs):
            self._flush_pack(frame, s)

    def _came(self):
        with self.asking:
            self.asked -= 1
        self._ask_ahead()

    def _whole(self, frame):
        # Counted as come only now, not once it was read: the next ones wait there, not in a queue here, however slow
        # the unpacking or the drawing is
        self._came()
        if not self.said:
            self.post("frame", frame)

    def _cursor(self, x, y, w, h):
        if w > CURSOR_MOST or h > CURSOR_MOST:
            raise Ended("a pointer too large")
        row = (w + 7) // 8
        pixels = bytearray(self.take(w * h * 4))
        mask = self.take(row * h)
        for j in range(h):
            for i in range(w):
                at = (j * w + i) * 4
                if mask[j * row + (i >> 3)] >> (7 - (i & 7)) & 1:
                    pixels[at + 3] = 255
                else:
                    pixels[at:at + 4] = b"\0\0\0\0"
        self.post("cursor", bytes(pixels), x, y, w, h)

    # The clipboard: any text through its extended form, which wayvnc knows; else Latin-1, VNC's own

    def _clip(self, flags, data=b""):
        self._send(struct.pack(">BxxxiI", 6, -(4 + len(data)), flags) + data)

    def _cut_text(self):
        size = struct.unpack(">xxxi", self.take(7))[0]
        if abs(size) > TEXT_MOST:
            raise Ended("a text too long to copy")
        if size >= 0:
            self.post("text", self.take(size).decode("latin-1"))
            return
        data = self.take(-size)
        flags = struct.unpack(">I", data[:4])[0]
        if flags & CAPS:
            if not self.ext_clip:     # it says this again at every change of encodings
                self.ext_clip = True
                self._clip(CAPS | TEXT | REQUEST | PEEK | NOTIFY | PROVIDE, struct.pack(">I", 0))
                self._clip_knows()
        elif flags & PROVIDE and flags & TEXT:
            z = zlib.decompressobj()
            raw = z.decompress(data[4:], TEXT_MOST)
            n = struct.unpack(">I", raw[:4])[0]
            self.post("text", raw[4:4 + n].rstrip(b"\0").decode(errors="replace").replace("\r\n", "\n"))
        elif flags & NOTIFY and flags & TEXT:
            self._clip(REQUEST | TEXT)
        elif flags & REQUEST and self.copied:
            raw = self.copied.replace("\r\n", "\n").replace("\n", "\r\n").encode() + b"\0"
            self._clip(PROVIDE | TEXT, zlib.compress(struct.pack(">I", len(raw)) + raw))
