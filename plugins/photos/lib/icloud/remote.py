"""This side of apple.py: what is asked of iCloud goes to it a JSON line at a time, and its answers come back the same way"""
import json
import os
import subprocess
import time
from pathlib import Path

from . import Stop, install

KEEP = 60       # s between two times that a run's session is saved
PROGRAM = Path(__file__).resolve().parent / "apple.py"


def command():
    return [install.python(), "-I", str(PROGRAM)]


class Talk:
    def __init__(self, what, folder, lock):
        """lock: session.locked()'s file. apple.py has it open as well, so the lock is held until that has ended too"""
        try:
            self.process = subprocess.Popen([*command(), what, str(folder)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.DEVNULL, pass_fds=[lock.fileno()], text=True)
        except OSError as e:
            raise Stop("install", f"icloudpd can't be started: {os.strerror(e.errno)}") from None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.process.kill()         # it has nothing to finish: its session is on the disk after each answer
        self.process.wait()
        self.process.stdout.close()
        try:
            self.process.stdin.close()
        except OSError:
            pass

    def ask(self, what, told=None):
        """The answer: {"ok"} or {"ask"}; an error is raised as a Stop. told(bytes) as a file comes"""
        try:
            self.process.stdin.write(json.dumps(what) + "\n")
            self.process.stdin.flush()
            while line := self.process.stdout.readline():
                got = json.loads(line)
                if "got" in got:
                    if told:
                        told(got["got"])
                    continue
                if "error" in got:
                    raise Stop(got["error"]["kind"], got["error"]["text"])
                return got
        except (BrokenPipeError, ValueError):
            pass
        raise Stop("failed", "The part of Photos that talks to iCloud ended in the middle.")


class ICloud(Talk):
    """The libraries, read with the session there is"""

    def __init__(self, folder, lock):
        super().__init__("serve", folder, lock)

        self.keep, self.kept, self.good = (lambda: None), None, False       # session.reading()'s, for the session as it is now

    def __exit__(self, *_):
        super().__exit__()
        if self.good:
            self.keep()

    def _ok(self, op, told=None, **more):
        self.good = False       # an answer that isn't one may have left the session's files halfway, or emptied
        got = self.ask({"op": op, **more}, told)["ok"]
        self.good = True
        if self.kept is None or time.monotonic() - self.kept > KEEP:
            self.keep()
            self.kept = time.monotonic()
        return got

    def open(self):
        """[{zone, shared, ready}]"""
        return self._ok("open")["zones"]

    def count(self, zone):
        return self._ok("count", zone=zone)["count"]

    def page(self, zone, rank):
        return self._ok("page", zone=zone, rank=rank)["photos"]

    def get(self, zone, photo, part, to, told=None):
        self._ok("get", told, zone=zone, photo=photo, part=part, to=str(to))
