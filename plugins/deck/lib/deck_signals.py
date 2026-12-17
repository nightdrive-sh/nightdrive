#!/usr/bin/python3 -I
"""Deck on the signal bus (docs/signals.md, ../signals.json, Dashboard #3771): deck.track, deck.state, deck.liked and
deck.queue.ended, while Deck's player runs.

Deck knows nothing of Nightdrive (its own repo, ~/Projects/deck), so this is Nightdrive's side: it follows the state
file Deck's Now Playing helper writes ($XDG_RUNTIME_DIR/deck/state.json, which `deck status --json` reads too) with
inotify, and tells what changed. The file is written whenever anything but the position changes, so nothing is
polled. bin/deck-window starts this with the player (`deck serve`); one runs at a time (a lock), and it ends with
the player, saying stopped. A Deck that is never started from Nightdrive (the terminal's `deck`) sends nothing.

  deck_signals.py [--dir DIR]      DIR: Deck's runtime folder (a test's own)
"""
import argparse
import ctypes
import ctypes.util
import fcntl
import json
import os
import select
import socket
import struct
import sys
import time
import uuid

SRC = "deck"
STATE_FILE = "state.json"
START_WAIT = 300     # seconds the player may take to write its state file (the first sign-in waits for a browser)
ALIVE_EVERY = 30     # seconds between checks that the player lives: a killed Deck leaves its file behind
MASK = 0x8 | 0x80 | 0x200 | 0x400   # IN_CLOSE_WRITE, IN_MOVED_TO (Deck writes and renames), IN_DELETE, IN_DELETE_SELF
EVENT = struct.Struct("iIII")

libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)


def send(topic, data, kind="event"):
    """One signal to the bus; False when it isn't running (or there is no XDG_RUNTIME_DIR, as in a bare test)"""
    base = os.environ.get("XDG_RUNTIME_DIR")
    if not base:
        return False
    msg = {"v": 1, "t": topic, "kind": kind, "id": uuid.uuid4().hex[:8], "ts": time.time(), "src": SRC, "data": data}
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), os.path.join(base, "nightdrive", "emit.sock"))
        return True
    except OSError:
        return False
    finally:
        s.close()


# --- what changed -----------------------------------------------------------------------------------------------------

def track_of(info):
    return {"artist": info.get("artist") or "", "album": info.get("album") or "", "title": info.get("title") or "",
            "uri": info.get("track_uri") or ""}


def same_track(a, b):
    return bool(a and b) and (a.get("track_uri") or (a.get("artist"), a.get("title"))) == \
        (b.get("track_uri") or (b.get("artist"), b.get("title")))


def state_of(info):
    return "stopped" if not info else "playing" if info.get("playing") else "paused"


def diff(before, after, first=False):
    """[(topic, data, kind)] from Deck's info before and after (None: nothing loaded). first: the bridge has just
    started, so the state is told as it is (the bus keeps a state's latest), but nothing that happened before."""
    out = []
    if after and not first and not same_track(before, after):
        out.append(("deck.track", track_of(after), "event"))
    elif before and after and before.get("liked") is False and after.get("liked") is True:
        out.append(("deck.liked", {k: v for k, v in track_of(after).items() if k != "album"}, "event"))
    if first or state_of(before) != state_of(after):
        out.append(("deck.state", {"state": state_of(after)}, "state"))
    if before and not after:
        # Deck lets go of what plays only when the album, the queue and the radio have run out (app/play.rs stopped)
        out.append(("deck.queue.ended", track_of(before), "event"))
    return out


# --- following the file -----------------------------------------------------------------------------------------------

def read(folder):
    """(info or None, the player's pid), or None when there is no state file a living player wrote"""
    try:
        with open(os.path.join(folder, STATE_FILE)) as f:
            state = json.load(f)
    except (OSError, ValueError):
        return None
    pid = state.get("pid")
    if not isinstance(pid, int) or not os.path.exists(f"/proc/{pid}"):
        return None
    return state.get("info"), pid


def wait_for(folder):
    end = time.time() + START_WAIT
    while time.time() < end:
        now = read(folder)
        if now:
            return now
        time.sleep(1)
    return None


def follow(folder, emit=send):
    now = wait_for(folder)
    if now is None:
        return
    info = now[0]
    for e in diff(None, info, first=True):
        emit(*e)
    fd = libc.inotify_init1(os.O_CLOEXEC)
    if fd < 0 or libc.inotify_add_watch(fd, os.fsencode(folder), MASK) < 0:
        raise OSError(ctypes.get_errno(), f"inotify on {folder}")
    try:
        while True:
            r, _, _ = select.select([fd], [], [], ALIVE_EVERY)
            if r:
                os.read(fd, 64 * 1024)   # which event doesn't matter: the file is read again whole
            now = read(folder)
            after = now[0] if now else None
            for e in diff(info, after):
                if not now and e[0] == "deck.queue.ended":
                    continue             # the player quit: stopped, but nothing ran out
                emit(*e)
            info = after
            if not now:
                return
    finally:
        os.close(fd)


def main():
    ap = argparse.ArgumentParser(description="Deck's state file to the signal bus")
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    ap.add_argument("--dir", default=os.path.join(runtime, "deck"))
    a = ap.parse_args()
    os.makedirs(os.path.join(runtime, "nightdrive"), mode=0o700, exist_ok=True)
    with open(os.path.join(runtime, "nightdrive", "deck-signals.lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 0             # one runs already
        follow(a.dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
