"""How sharp a picture nightdrive connect asks for (#5074): fast while it moves, exact once it is still.

wayvnc makes one choice for a whole update: JPEG at one of ten levels, or lossless, which takes a PC about twice as long
to pack and this computer to unpack. So what moves comes as JPEG, at the level the link carries in time (Pace), and the
tiles that then stay as they are for QUIET are asked for again lossless (Sharpness), a band at a time so that going on
scrolling never waits for a whole screen of them.
"""
TILE = 64          # wayvnc's tiles
QUIET = 0.25       # s a lossy tile stays as it is before it is asked for again
LATE = 2.0         # s, while much else on the screen moves (a video, a long scroll): each asking stops it for a moment
BAND = 10          # rows of tiles asked for at once
BEST, LEAST = 8, 3 # wayvnc's JPEG levels: quality 89 and 34 (11 per level, + 1; 9 is twice 8's size for no better text)
SLOW = 0.022       # s an update may take to arrive: more, and the level goes down
FAST = 0.010       # less, STEADY times in a row: up
STEADY = 12
BIG = 150_000      # bytes of an update whose arrival says something of the link


class Sharpness:
    def __init__(self):
        self.lossy = {}   # {(x, y, w, h): when it came}
        self.last = 0.0   # when much of the picture last changed

    def clear(self):
        self.lossy.clear()

    def came(self, box, now, exact):
        if exact:
            self.lossy.pop(box, None)
        else:
            self.lossy[box] = now

    def moved(self, now):
        self.last = now

    def due(self, now):
        """The box (x, y, w, h) to ask for again, or None: around the still lossy tiles of a band of rows, from the
        topmost."""
        quiet = QUIET if now - self.last >= QUIET else LATE
        still = [b for b, t in self.lossy.items() if now - t >= quiet]
        if not still:
            return None
        top = min(b[1] for b in still)
        band = [b for b in still if b[1] < top + BAND * TILE]
        left = min(b[0] for b in band)
        return (left, top, max(b[0] + b[2] for b in band) - left, max(b[1] + b[3] for b in band) - top)


class Pace:
    def __init__(self):
        self.level = BEST
        self.good = 0

    def arrived(self, size, seconds):
        """An update of size bytes took this long to arrive: True when the level changed."""
        if size < BIG:
            return False
        if seconds > SLOW:
            self.good = 0
            if self.level > LEAST:
                self.level -= 1
                return True
        elif seconds < FAST:
            self.good += 1
            if self.good >= STEADY and self.level < BEST:
                self.good = 0
                self.level += 1
                return True
        else:
            self.good = 0
        return False
