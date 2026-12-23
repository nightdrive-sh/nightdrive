"""How far the run at work is, for the window's Cloud row, which may not be the one that started it: a small file beside the
record, written anew as it goes on and gone when it ends.

  ~/.local/state/nightdrive/photos/now-CLOUD.json    {"what": "upload", "pid": 4242, "done": 200, "of": 1440, "bytes": …, "all": …}

what: upload, verify, free or rebuild; done and of are files, bytes and all their sizes, each only once it is known. A run that was
killed leaves its file, so read() asks whether its process is still there."""
import contextlib
import json
import os
import time

from . import conf

EVERY = 1       # s between two writes


def file(cloud):
    return conf.states() / f"now-{cloud}.json"


def read(cloud):
    """What is under way; None when nothing is"""
    try:
        got = json.loads(file(cloud).read_text())
        os.kill(int(got["pid"]), 0)
        return got
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None


class Now:
    """now("200 of 1440 sent", done=200, of=1440): the words go to show (a terminal), the numbers to the file"""

    def __init__(self, cloud, what, show=None):
        self.path, self.show, self.at = file(cloud), show, 0
        self.got = {"what": what, "pid": os.getpid()}

    def __enter__(self):
        self._write()
        return self

    def __exit__(self, *_):
        with contextlib.suppress(OSError):
            self.path.unlink()

    def __call__(self, text=None, **numbers):
        if text and self.show:
            self.show(text)
        self.got.update(numbers)
        if time.monotonic() - self.at >= EVERY:
            self._write()

    def _write(self):
        """It is only told, so a disk with no room for it doesn't stop the run; nor is it worth an fsync"""
        self.at, part = time.monotonic(), self.path.with_name(f".{self.path.name}-{os.getpid()}")
        with contextlib.suppress(OSError):
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            part.write_text(json.dumps(self.got))
            os.replace(part, self.path)
