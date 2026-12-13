"""Threads that put a picture together (#5074), for rfb.py: a 3000x1800 one whole in JPEG tiles takes about 10 ms on
three, where one took 30; raw pixels 2.

A Frame is one update from the other computer. Its tiles go to the threads in jobs as they arrive, not once it is all
here, and each job waits for the frame before it: to be whole, since a tile may come in both, and drawn, since drawing
reads the same memory and would tear. A window that isn't drawn (another workspace, the lock screen) doesn't hold the
picture for longer than UNDRAWN, which then also slows the other computer down to that.

wayvnc packs its lossless tiles in four zlib streams that go on from tile to tile: one stream's tiles always go to the
same thread, in order.
"""
import os
import queue
import threading
import time
import zlib

UNDRAWN = 0.1      # s a frame waits for the one before to be drawn
THREADS = max(2, min(4, (os.cpu_count() or 2) - 1))


class Frame:
    def __init__(self, canvas, before=None):
        self.canvas = canvas
        self.before = before
        self.rows = {}                    # {(y, h): [x1, x2]}: what changed, a span per row of tiles
        self.whole = threading.Event()    # every tile is in the picture
        self.drawn = threading.Event()    # and the window has drawn it (farview.py)
        self.lock = threading.Lock()
        self.jobs = 1                     # one for rfb.py, which adds the others, until it has read the whole update
        self.bytes = self.tiles = self.area = 0
        self.started = time.monotonic()
        self.took = 0.0                   # s from its first byte until it was whole

    def changed(self, x, y, w, h):
        span = self.rows.get((y, h))
        if span is None:
            self.rows[(y, h)] = [x, x + w]
        else:
            if x < span[0]:
                span[0] = x
            if x + w > span[1]:
                span[1] = x + w

    def boxes(self):
        return [(x1, y, x2 - x1, h) for (y, h), (x1, x2) in self.rows.items()]

    def wait_turn(self):
        b = self.before
        if b is not None:
            b.whole.wait()
            b.drawn.wait(UNDRAWN)
            self.before = None   # frames never hold on to all those before them


class Decoder:
    def __init__(self, on_whole, on_error):
        """on_whole(frame) and on_error(text) are called in a thread of these."""
        self.on_whole, self.on_error = on_whole, on_error
        self.queues = [queue.SimpleQueue() for _ in range(THREADS)]
        self.streams = [zlib.decompressobj() for _ in range(4)]
        self.turn = 0
        for q in self.queues:
            threading.Thread(target=self._work, args=(q,), daemon=True).start()

    def stop(self):
        for q in self.queues:
            q.put(None)

    def jpeg(self, frame, memory, tiles):
        self.turn = (self.turn + 1) % THREADS
        self._put(self.turn, frame, self._jpeg, memory, tiles)

    def packed(self, frame, stream, reset, tiles):
        """tiles: [(bytes, x, y, w, h)] of one zlib stream, which starts anew first when reset."""
        self._put(stream % THREADS, frame, self._packed, stream, reset, tiles)

    def plain(self, frame, memory, at, x, y, w, h):
        """Raw pixels, w * h * 4 bytes from at in memory."""
        self._put(0, frame, lambda f, *a: f.canvas.raw(*a), memory, at, x, y, w, h)

    def filled(self, frame, pixel, x, y, w, h):
        self._put(0, frame, lambda f, *a: f.canvas.rgb(*a), pixel * (w * h), x, y, w, h)

    def read(self, frame):
        """The whole update has been read: no more jobs for it."""
        self._done(frame)

    def _put(self, i, frame, job, *args):
        with frame.lock:
            frame.jobs += 1
        self.queues[i].put((frame, job, args))

    def _done(self, frame):
        with frame.lock:
            frame.jobs -= 1
            if frame.jobs:
                return
        frame.took = time.monotonic() - frame.started
        frame.whole.set()
        self.on_whole(frame)

    def _work(self, q):
        while True:
            item = q.get()
            if item is None:
                return
            frame, job, args = item
            try:
                frame.wait_turn()
                job(frame, *args)
            except Exception as e:   # noqa: BLE001 - whatever is broken, the window says so rather than stop silently
                self.on_error(f"the picture couldn't be read: {e}")
            self._done(frame)

    @staticmethod
    def _jpeg(frame, memory, tiles):
        frame.canvas.jpeg(memory, tiles)

    def _packed(self, frame, stream, reset, tiles):
        if reset:
            self.streams[stream] = zlib.decompressobj()
        z = self.streams[stream]
        for data, x, y, w, h in tiles:
            size = w * h * 3
            pixels = z.decompress(data, size + 1)   # never more than it should be, whatever the stream holds
            if len(pixels) != size or z.unconsumed_tail:
                raise ValueError("a tile of another size than it said")
            frame.canvas.rgb(pixels, x, y, w, h)
