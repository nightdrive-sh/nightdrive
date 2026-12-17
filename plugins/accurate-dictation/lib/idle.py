"""idle.py: when Accurate Dictation's server (server.py) has been idle long enough to unload its models.

Idle counts when the last request ended, how many are going on, and whether a dictation is recording (a hold, from
`dictate start`): the server shuts down after IDLE_SECS of none of them. It starts held: what starts it is a dictation
that has just begun.

Holds, releases and transcriptions may carry when they happened (`dictate`'s key time, whisper-cli's start, which is
when the recording ended): during the first load there is no socket yet, so `dictate` sends them once there is, and a
second dictation's hold may then come after the first one's transcription (#4847). By their times, a hold made after a
recording ended is the next one's and stays, and one whose key was already let go is dropped."""

import contextlib
import sys
import threading
import time

# Unloaded this long after the last dictation: dictations close together (a sentence, a pause, the next) don't each
# load the models again, and the memory is free soon after
IDLE_SECS = 30
HOLD_SECS = 65     # a recording's longest: Voxtype's max_duration_secs (60) and a margin
# whisper-cli's time is when Voxtype starts it, a moment after the key went up (the WAV written): a hold made in that
# moment is already the next recording's, so a transcription ends only holds made before it
SPAWN_SECS = 1


class Idle:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.busy = 0
        self.last = clock()
        # The start's own hold is the dictation that started it, whose key went down before any time it sends
        self.held_at = self.released_at = float("-inf")
        self.held_until = self.last + HOLD_SECS

    def _at(self, at):
        now = self.clock()
        return now if at is None else min(at, now)

    def hold(self, at=None):
        with self.lock:
            at = self._at(at)
            if at <= self.released_at or at < self.held_at:
                return   # its key is up already, or a later key's hold came first
            self.held_at = at
            self.held_until = at + HOLD_SECS

    def release(self, at=None):
        with self.lock:
            at = self._at(at)
            self.released_at = max(self.released_at, at)
            if at >= self.held_at:   # else an earlier key's, come late: the hold is a newer one's
                self.held_until = min(self.held_until, at)

    @contextlib.contextmanager
    def request(self, ended=None):
        """A transcription: its recording has ended (at ended, else now), so the hold made before it is over too. A
        hold made after is the next recording's, and stays (#4810): ending it unloaded the server under a recording
        over 30 s."""
        with self.lock:
            self.busy += 1
            started = self._at(ended)
        try:
            yield
        finally:
            with self.lock:
                self.busy -= 1
                self.last = self.clock()
                if self.held_at < started - SPAWN_SECS:
                    self.held_until = min(self.held_until, self.last)

    def idle_for(self):
        with self.lock:
            now = self.clock()
            return 0 if self.busy or now < self.held_until else now - max(self.last, self.held_until)

    def from_wall(self, stamp, wall=time.time):
        """A sender's wall-clock time (seconds since the epoch, bash's $EPOCHREALTIME, whose point may be the
        locale's comma) on this clock; None when there is none or it can't be read."""
        try:
            t = float(str(stamp).strip().replace(",", "."))
        except ValueError:
            return None
        return self.clock() - (wall() - t)

    def watch(self, server, unloading=lambda: None):
        while self.idle_for() < IDLE_SECS:
            time.sleep(1)
        print(f"idle for {IDLE_SECS}s: unloading", file=sys.stderr, flush=True)
        unloading()
        server.shutdown()
