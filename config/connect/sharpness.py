"""How sharp a picture nightdrive connect asks for (#5074): fast while it moves, exact once it is still.

wayvnc makes one choice for a whole update: exact pixels, or JPEG at one of ten levels. Exact ones are asked for while
they come in time, JPEG when they don't (a video, a photo, a slow link), at the level the link carries (Pace). The
tiles that came as JPEG and then stay as they are for QUIET are asked for again exact (Sharpness), a band at a time so
that going on scrolling never waits for a whole screen of them.
"""
TILE = 64          # wayvnc's tiles
QUIET = 0.25       # s a lossy tile stays as it is before it is asked for again
LATE = 2.0         # s, while much else on the screen moves (a video, a long scroll): each asking stops it for a moment
BAND = 4           # rows of tiles asked for at once
BEST, LEAST = 8, 3 # wayvnc's JPEG levels: quality 89 and 34 (11 per level, + 1; 9 is twice 8's size for no better text)
SLOW = 0.022       # s an update may take to arrive: more, and the level goes down
FAST = 0.010       # less, STEADY times in a row: up
STEADY = 12
TRY, TRY_MOST = 5.0, 40.0   # s of JPEG before exact pictures are tried again while much still moves
BIG = 150_000      # bytes of an update whose arrival says something of the link
LIGHT = 30_000     # bytes of an exact one that comes soon over any link
HEAVY = 0.5        # bytes a changed pixel takes exact, of 4: more, and JPEG is smaller (text is 0.01-0.2, a photo 2-4)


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

    def came_exact(self, areas):
        """One update's raw areas [(x, y, w, h)], which never overlap: the tiles they cover are no longer lossy. A tile
        may lie in two or more, as wayvnc cuts what changed into bands wherever another change beside it starts."""
        for b in list(self.lossy):
            bx, by, bw, bh = b
            left = bw * bh
            for x, y, w, h in areas:
                wide, high = min(bx + bw, x + w) - max(bx, x), min(by + bh, y + h) - max(by, y)
                if wide > 0 and high > 0:
                    left -= wide * high
            if not left:
                del self.lossy[b]

    def moved(self, now):
        self.last = now

    def due(self, now):
        """The box (x, y, w, h) to ask for again, or None: around the still lossy tiles of a band of rows, from the
        topmost. They wait anew from now, so one that doesn't come exact isn't asked for at every turn."""
        quiet = QUIET if now - self.last >= QUIET else LATE
        still = [b for b, t in self.lossy.items() if now - t >= quiet]
        if not still:
            return None
        top = min(b[1] for b in still)
        band = [b for b in still if b[1] < top + BAND * TILE]
        for b in band:
            self.lossy[b] = now
        left = min(b[0] for b in band)
        return (left, top, max(b[0] + b[2] for b in band) - left, max(b[1] + b[3] for b in band) - top)


class Pace:
    """Which the next pictures are asked for as: exact or JPEG, and its level.

    Exact ones are raw pixels that farpack.py packs (packed), small while what moves was on the screen before: text, a
    window scrolled. A video or a photo isn't: two in a row slow to come, and it is JPEG, until what moved is still
    (settled) or, while it goes on, for a try now and then, less often each time, as one such picture may take long.
    Without farpack.py it is always JPEG, and exact only for what stands still."""

    def __init__(self, packed=False):
        self.packed = self.exact = packed
        self.level = BEST
        self.good = self.slow = 0
        self.wait = TRY
        self.since = 0.0

    def arrived(self, size, seconds, now, exact=False, area=0):
        """An update of size bytes, exact or not, took this long to arrive (area: an exact one's pixels): True when
        what to ask for changed. The ones asked for before a change still come as the other kind, and say nothing."""
        if self.exact != exact:
            return False
        if self.exact:
            self.slow = self.slow + 1 if size >= max(LIGHT, area * HEAVY) and seconds > SLOW else 0
            if self.slow >= 2:
                self.exact, self.since, self.good = False, now, 0
                return True
            return False
        if self.packed and now - self.since >= self.wait:
            self.wait = min(TRY_MOST, self.wait * 2)
            self.exact, self.slow = True, 1     # one slow one is enough to go back
            return True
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

    def settled(self):
        """Nothing lossy is left, and it is still: True when what to ask for changed."""
        if self.exact or not self.packed:
            return False
        self.exact, self.slow, self.wait = True, 0, TRY
        return True
