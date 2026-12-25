"""The one push that must arrive (#5968): the computer's graphics have stopped, its screen is dark, and nothing else
tells of it. The rest are news a lost push may miss; this one is the state graphics.stuck (signals/sensors/graphics.py),
read as the watch connects and as it changes, and tried every RETRY seconds until it has gone to every phone: past the network
being away, a restart of Companion or of the bus, and Do not disturb being on. Over before that, it isn't sent.

A hang is known by its `since`; the last one told, and to which phones, is kept in the bus's folder (memory: a restart of the computer ends
the hang as well), so Companion starting again doesn't push it twice.
"""
import json
import os
import socket
import threading

import wire     # config/signals, on sys.path by pushwatch

TOPIC = "graphics.stuck"
RETRY = 60


def payload():
    """The doctor says the same (doctor/check_desktop.py)"""
    return {"title": f"{socket.gethostname().split('.')[0]}'s graphics have stopped",
            "body": "Restart it to get the desktop back. Programs still run, so save over ssh first.", "app": "desktop"}


class Stuck:
    def __init__(self, pusher, retry=RETRY):
        self.pusher, self.retry = pusher, retry
        self.lock = threading.Lock()
        self.since = ""             # the hang there is now
        self.told = ("", set())     # the last one told and the phones it reached, also when it couldn't be written down
        self.running = False

    @staticmethod
    def path():
        return os.path.join(wire.runtime_dir(), "graphics-pushed")

    def reached(self, since):
        """The phones (their subscriptions' device ids) this hang was told to."""
        if self.told[0] != since:
            try:
                with open(self.path()) as f:
                    kept = json.load(f)
                self.told = (since, set(kept["devices"]) if kept["since"] == since else set())
            except (OSError, ValueError, KeyError, TypeError):
                self.told = (since, set())
        return self.told[1]

    def was_told(self, since):
        there = set(self.pusher.store.read())
        return bool(there) and there <= self.reached(since)

    def tell(self, since):
        """One try, to the phones not reached yet"""
        got, took = self.reached(since), []
        try:
            self.pusher.push({**payload(), "skip": sorted(got)}, took)
        except Exception as e:      # noqa: BLE001  the next try may do better
            print("companion: push: graphics:", e, flush=True)
        if not took:
            return
        got.update(took)
        try:
            with open(self.path(), "w") as f:
                json.dump({"since": since, "devices": sorted(got)}, f)
        except OSError as e:
            print("companion: push: graphics:", e, flush=True)

    def handle(self, data):
        """The state's data, {} or on: false when nothing is stuck. Never waits: the tries have a thread of their own"""
        with self.lock:
            self.since = str(data.get("since") or "-") if data.get("on") else ""
            if not self.since or self.running or self.was_told(self.since):
                return
            self.running = True
        threading.Thread(target=self.run, name="graphics-push", daemon=True).start()

    def run(self):
        pause = threading.Event()
        while True:
            with self.lock:
                since = self.since
                if not since or self.was_told(since):
                    self.running = False
                    return
            self.tell(since)
            if not self.was_told(since):
                pause.wait(self.retry)
