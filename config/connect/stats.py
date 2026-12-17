"""How fast nightdrive connect's window is (`--stats`, #5074): a line a second while the picture changes.

fps: pictures drawn; parts: the tiles or areas one came in; unpacked: from a picture's first byte until it is whole, its arrival included; drawn: GTK's part; answered: from a key, a click or a wheel's step sent to the next picture drawn, the delay a hand feels (the
other computer's own work in it).
"""
import time

EVERY = 1.0


class Stats:
    def __init__(self, say=None):
        self.say = say or (lambda text: print("STATS " + text, flush=True))
        self.waiting = None      # when the oldest key or click without a picture after it went
        self.reset(time.monotonic())

    def reset(self, now):
        self.since, self.frames, self.size, self.tiles = now, 0, 0, 0
        self.unpacked, self.draws, self.answers = [], [], []

    def sent(self):
        if self.waiting is None:
            self.waiting = time.monotonic()

    def frame(self, f):
        now = time.monotonic()
        self.frames += 1
        self.size += f.bytes
        self.tiles += f.tiles
        self.unpacked.append(f.took)
        if self.waiting is not None and f.started > self.waiting:
            self.answers.append(now - self.waiting)
            self.waiting = None
        if now - self.since >= EVERY:
            self.tell(now)

    def drew(self, seconds):
        self.draws.append(seconds)

    def tell(self, now):
        def ms(values):
            return f"{sorted(values)[len(values) // 2] * 1000:.0f} ms" if values else "–"
        t = now - self.since
        self.say(f"{self.frames / t:.0f} fps, {self.size * 8 / t / 1e6:.0f} Mb/s, {self.tiles / self.frames:.0f} parts, "
                 f"unpacked {ms(self.unpacked)}, drawn {ms(self.draws)}, answered {ms(self.answers)}")
        self.reset(now)
