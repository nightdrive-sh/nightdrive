"""The Home Assistant lights that a pad or a knob has, live: a pad shows its light's own colour, a knob starts from its
light's brightness. The Home app's watcher does it (`nighthome watch ID…`, plugins/home/lib/watch.py: one connection on
exactly these, with the Home Assistant plugin's address and token; the Home app needn't be installed), and runs only
while the controller is ours and some control has such an entity."""
import json
import os
import subprocess
import time

COMMAND = os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../home/bin/nighthome")
CONFIG = os.path.expanduser("~/.config/nightdrive/home-assistant")
AGAIN = 10                # s before a watcher that ended by itself is started again: one that can't run would go round and round
WARM = (255, 180, 90)     # a light that is on and tells no colour


class Lights:
    def __init__(self, command=COMMAND, config=CONFIG):
        self.command, self.config = command, config
        self.ids, self.proc, self.buf, self.states = (), None, b"", {}
        self.ended = None         # when it ended by itself

    def follow(self, ids):
        """Exactly these from now on; none: nothing runs"""
        ids = tuple(sorted(set(ids))) if os.path.exists(self.config) else ()
        if ids == self.ids and (self.proc or not ids or self.wait(time.monotonic())):
            return
        self.close()
        self.ids = ids
        if ids:
            try:
                self.proc = subprocess.Popen([self.command, "watch", *ids], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
                os.set_blocking(self.proc.stdout.fileno(), False)
            except OSError:
                self.ended = time.monotonic()

    def wait(self, now):
        """Seconds until it is started again, None while it runs or nothing is followed"""
        return None if self.proc or not self.ids or self.ended is None else max(0.0, self.ended + AGAIN - now)

    def fileno(self):
        return self.proc.stdout.fileno()

    def read(self):
        """Takes in what came. False when the watcher ended (it is started again at the next follow)"""
        try:
            got = os.read(self.fileno(), 65536)
        except BlockingIOError:
            return True
        if not got:
            ids = self.ids
            self.close()
            self.ids, self.ended = ids, time.monotonic()
            return False
        *lines, self.buf = (self.buf + got).split(b"\n")
        for line in lines:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if m.get("type") == "status" and not m.get("online"):
                self.states = {}      # not known until it is reached again: the pads go dim
            elif m.get("type") == "gone":
                self.states.pop(m.get("id"), None)
            elif m.get("id") in self.ids:
                self.states[m["id"]] = m
        return True

    def level(self, entity):
        """A light's brightness in percent, None when it isn't known"""
        s = self.states.get(entity)
        return round(s["bright"] * 100) if s and "bright" in s else None

    def colour(self, entity):
        """Its colour while it is on, None while it is off or not known"""
        s = self.states.get(entity)
        if not s or not (s.get("on") or s.get("state") == "on"):
            return None
        return tuple(s.get("rgb") or WARM)

    def close(self):
        if self.proc:
            self.proc.terminate()
            self.proc.stdout.close()
            self.proc.wait()
        self.proc, self.buf, self.states, self.ids, self.ended = None, b"", {}, (), None
