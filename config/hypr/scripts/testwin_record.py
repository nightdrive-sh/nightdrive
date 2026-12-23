"""testwin's videos (#5763): a kept test window filmed on the test screen, for a demo on the websites or to see a
motion, never the user's desktop. It is the user's screen recorder's encoding (screen_record_file.py) without its
notification, red dot, sound and signals: nothing of the user's is recorded.

The recorder runs on after `testwin record` has returned; NAME.record beside the window's other files has its pid and
where the video goes. It writes into a hidden file beside FILE, which gets FILE's name once the video is whole.
"""
import os
import signal
import time

import screen_record_file as video
from testwin_slots import DIR

FPS = 30                # the test screen's own rate (hypr/test-display.lua)
LIMIT_S = 1800          # a forgotten recording ends by itself: a kept window may stay for days
STOP_S = 15             # for the end of the file
NONE = "it isn't being recorded"


class RecordFailed(Exception):
    pass


def state(name):
    return os.path.join(DIR, f"{name}.record")


def log_path(name):
    return os.path.join(DIR, f"{name}.record.log")


def running(pid, part):
    """The recorder is still that one: its command line has its file, which no other process has."""
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return os.fsencode(part) in f.read().split(b"\0")
    except OSError:
        return False


def current(name):
    """(pid, the file it writes, where that goes), or None."""
    try:
        with open(state(name)) as f:
            pid, part, path = f.read().splitlines()
        return int(pid), part, path
    except (OSError, ValueError):
        return None


def start(name, box, scale, path):
    """Films box (x, y, w, h in the layout) into path, and returns once it does."""
    path = os.path.abspath(path)
    if not path.endswith(".mp4"):
        raise RecordFailed(f"the video is an MP4: {path}.mp4?")
    if os.path.isdir(path):
        raise RecordFailed(f"{path} is a folder")
    if current(name):
        raise RecordFailed(f"{name} is being recorded already (nightdrive testwin record stop {name})")
    folder, base = os.path.split(path)
    os.makedirs(folder, exist_ok=True)
    part = os.path.join(folder, f".{name}-{base}")
    if os.path.exists(part):    # of one killed: wf-recorder would ask whether to write over it
        os.remove(part)
    x, y, w, h = box
    with open(log_path(name), "w+") as log:
        try:
            # timeout passes the SIGINT on, and sends it by itself at the limit
            p = video.start(["-g", f"{x},{y} {w}x{h}"], round(w * h * scale ** 2), part, log, fps=FPS,
                            before=("timeout", "--signal=INT", str(LIMIT_S)), start_new_session=True)
        except FileNotFoundError as e:
            raise RecordFailed(f"{e.filename} isn't installed (wf-recorder: nightdrive update installs it)") from None
        if not p:
            if os.path.exists(part):
                os.remove(part)
            raise RecordFailed(f"no recording: {video.why(log)}")
    with open(state(name), "w") as f:
        f.write(f"{p.pid}\n{part}\n{path}\n")


def send(how, pid, sig):
    try:
        how(pid, sig)
    except ProcessLookupError:
        pass        # it has just ended


def stop(name):
    """Ends the recording: (the video's path, its length in seconds)."""
    now = current(name)
    if not now:
        raise RecordFailed(NONE)
    pid, part, path = now
    try:
        os.remove(state(name))      # first: of two that stop it at once (record --seconds and close) one ends it
    except FileNotFoundError:
        raise RecordFailed(NONE) from None
    if running(pid, part):
        send(os.kill, pid, signal.SIGINT)
        end = time.monotonic() + STOP_S
        while running(pid, part):
            if time.monotonic() > end:
                send(os.killpg, pid, signal.SIGKILL)
                break
            time.sleep(0.03)
    seconds = video.seconds(part)
    if seconds is None:
        with open(log_path(name)) as log:
            why = video.why(log)
        if os.path.exists(part):
            os.remove(part)
        raise RecordFailed(f"the recording has no end, so there is no video: {why}")
    try:
        os.replace(part, path)
    except OSError as e:
        raise RecordFailed(f"the video stays at {part}: {e.strerror}") from None
    return path, seconds
