"""idle.py: when Accurate Dictation's server (server.py) has been idle long enough to unload its models.

Idle counts when the last request ended, how many are going on, and whether a dictation is recording (a hold, from
`dictate start`): the server shuts down after IDLE_SECS of none of them. It starts held: what starts it is a dictation
that has just begun."""

import contextlib
import sys
import threading
import time

# Unloaded this long after the last dictation: dictations close together (a sentence, a pause, the next) don't each
# load the models again, and the memory is free soon after
IDLE_SECS = 30
HOLD_SECS = 65     # a recording's longest: Voxtype's max_duration_secs (60) and a margin


class Idle:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.busy = 0
        self.last = self.held_at = clock()
        self.held_until = self.last + HOLD_SECS

    def hold(self):
        with self.lock:
            self.held_at = self.clock()
            self.held_until = self.held_at + HOLD_SECS

    def release(self):
        with self.lock:
            self.held_until = min(self.held_until, self.clock())

    @contextlib.contextmanager
    def request(self):
        """A transcription: its recording has ended, so the hold made before it is over too. A hold made while it
        runs is the next recording's, and stays (#4810): ending it unloaded the server under a recording over 30 s."""
        with self.lock:
            self.busy += 1
            started = self.clock()
        try:
            yield
        finally:
            with self.lock:
                self.busy -= 1
                self.last = self.clock()
                if self.held_at <= started:
                    self.held_until = min(self.held_until, self.last)

    def idle_for(self):
        with self.lock:
            now = self.clock()
            return 0 if self.busy or now < self.held_until else now - max(self.last, self.held_until)

    def watch(self, server, unloading=lambda: None):
        while self.idle_for() < IDLE_SECS:
            time.sleep(1)
        print(f"idle for {IDLE_SECS}s: unloading", file=sys.stderr, flush=True)
        unloading()
        server.shutdown()
