"""The one push that must arrive (#5968): the computer's graphics have stopped, its screen is dark, and nothing else
tells of it. The rest are news a lost push may miss; this one is the state graphics.stuck (signals/sensors/graphics.py),
read as the watch connects and as it changes, and tried every RETRY seconds until a relay takes it: past the network
being away, a restart of Companion or of the bus, and Do not disturb being on. Over before that, it isn't sent.

A hang is known by its `since`; the last one told is kept in the bus's folder (memory: a restart of the computer ends
the hang as well), so Companion starting again doesn't push it twice.
"""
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
    def __init__(self, push, retry=RETRY):
        self.push, self.retry = push, retry
        self.lock = threading.Lock()
        self.since = ""         # the hang there is now
        self.told = ""          # the last one told, also when it couldn't be written down
        self.running = False

    @staticmethod
    def path():
        return os.path.join(wire.runtime_dir(), "graphics-pushed")

    def was_told(self, since):
        if self.told == since:
            return True
        try:
            with open(self.path()) as f:
                return f.read() == since
        except (OSError, ValueError):
            return False

    def tell(self, since):
        """→ whether it went"""
        try:
            if not self.push(payload()):
                return False
        except Exception as e:      # noqa: BLE001  the next try may do better
            print("companion: push: graphics:", e, flush=True)
            return False
        self.told = since
        try:
            with open(self.path(), "w") as f:
                f.write(since)
        except OSError as e:
            print("companion: push: graphics:", e, flush=True)
        return True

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
            if not self.tell(since):
                pause.wait(self.retry)
