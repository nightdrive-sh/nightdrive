#!/usr/bin/env python3
"""Messages that have left the writing window (#4711): sent, or saved in Drafts as it closed, by a process of their own,
so that a reload of Mail, Ctrl+Q, `nightmail restart` or a crash in the middle loses nothing (app/Outbox.qml).

    outgoing.py list      what is there, as a JSON list: [{id, what, f, heading, replyId, forwardId, done}]
    outgoing.py run ID    sends or saves ID and prints what came of it, as JSON. One already begun is only waited for

A message is ~/.local/state/nightdrive/mail-outbox/ID.json, written by the window before its window is gone: what
("send" or "save") and f (compose.py's fields). ID.begun says that it has been started, which happens once ever: after
a cut in the middle nobody knows whether the server took it, and starting again could send it twice, so the user
chooses. The one at work holds a lock on it. ID.done is the result, as compose.py answers, and for a message that
didn't go also kept: its copy in Drafts ("" when it couldn't be saved there: then ID.json is the only copy). ID.heard says that a window has the result, so no notification is needed. The window
removes the files once it has shown or dealt with the result; trying again is a new ID.

ID.json's was: the earlier IDs of the same message, which it replaces. open: a message that failed and isn't in Drafts is
in the writing window again (#5047), its file kept up with the writing: never started from here, only shown. ID.saving is locked while the window's save of it
in Drafts is under way, which goes on when Mail is killed."""

import contextlib
import ctypes
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import time

import compose

BOX = os.path.expanduser("~/.local/state/nightdrive/mail-outbox")
SIGNALS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../config/hypr/scripts/signals")
GRACE = 5               # seconds for a reloading or restarting Mail to take up waiting, before a notification instead
PR_SET_PDEATHSIG = 1
WAS_OPEN = "It was open for writing when Mail stopped: this is what was kept of it"


def path(job, kind="json"):
    if not re.fullmatch(r"[A-Za-z0-9-]+", job):
        raise ValueError(f"Not a message's id: {job!r}")
    return os.path.join(BOX, f"{job}.{kind}")


def read(job, kind="json"):
    try:
        with open(path(job, kind), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def write(job, kind, value):
    tmp = path(job, kind + "-new")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(value, fh)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path(job, kind))


def remove(job):
    """The message's files, those of its earlier IDs first: one left behind would offer it again."""
    for one in earlier(read(job)) + [job]:
        for kind in ("json", "begun", "done", "heard", "saving"):
            try:
                os.remove(path(one, kind))
            except FileNotFoundError:
                pass


@contextlib.contextmanager
def saving(job):
    """Held by a save of an open message (compose.draft), so that the next Mail waits for what comes of it (listing).
    Without a place for the lock (a full disk) the save is tried all the same."""
    try:
        fd = os.open(path(job, "saving"), os.O_CREAT | os.O_RDWR, 0o600)
    except OSError:
        yield
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        with contextlib.suppress(OSError):
            os.remove(path(job, "saving"))
        os.close(fd)


def saves_ended():
    """Waits for the saves a killed Mail left under way: one ending later would remove the file of a message opened and
    written on again meanwhile, or leave a draft of one sent again."""
    for name in os.listdir(BOX):
        job, ext = os.path.splitext(name)
        if ext != ".saving":
            continue
        with contextlib.suppress(FileNotFoundError):
            with open(path(job, "saving"), encoding="utf-8") as fh:
                fcntl.flock(fh, fcntl.LOCK_SH)
            os.remove(path(job, "saving"))      # its save was killed too


def earlier(data):
    return list(data.get("was") or []) if isinstance(data, dict) else []


def opened(data):
    """The result of a message that was in the writing window when Mail stopped, and has no other (its file couldn't be
    written before): an error as any, so that it is shown and not sent by itself."""
    return {"kept": "", "error": data.get("error") or WAS_OPEN}


def listing():
    """Also makes the folder, the user's alone as ~/Mail is, for the window to write in."""
    os.makedirs(BOX, exist_ok=True)
    os.chmod(BOX, 0o700)
    saves_ended()
    # Tried again or sent from the window, with Mail stopped before the earlier one's files went
    for name in os.listdir(BOX):
        job, ext = os.path.splitext(name)
        for old in earlier(read(job)) if ext == ".json" else []:
            remove(old)
    out = []
    for name in sorted(os.listdir(BOX)):
        job, ext = os.path.splitext(name)
        data = read(job) if ext == ".json" else None
        if not isinstance(data, dict) or not isinstance(data.get("f"), dict):
            continue
        done = read(job, "done")
        # Its copy has left Drafts (sent from there, thrown away): nothing is left to say about it
        if done and done.get("kept") and not compose.drafted(compose.files_of(done["kept"])) \
                and not compose.drafted(compose.reindexed(done["kept"])):
            remove(job)
            continue
        if data.get("open"):
            done = done or opened(data)
            if WAS_OPEN not in done["error"]:
                done["error"] += "\n" + WAS_OPEN
        elif done:
            write(job, "heard", True)
        out.append(dict(data, id=job, done=done))
    return out


def claim(job):
    """The lock on ID.begun as an open file, or None when it has been begun. Locked before it has its name, so nobody
    sees it without its lock and takes it for one cut off."""
    tmp = path(job, f"begun-{os.getpid()}")
    fd = os.open(tmp, os.O_CREAT | os.O_RDWR, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    try:
        os.link(tmp, path(job, "begun"))
        return fd
    except FileExistsError:
        os.close(fd)
        return None
    finally:
        os.remove(tmp)


def run(job):
    if not os.path.exists(path(job)):
        return {"gone": True}
    data = read(job) or {}
    if data.get("open"):
        return read(job, "done") or opened(data)
    fd = claim(job)
    if fd is not None:
        # A session of its own: Quickshell kills what it waits for (this process) when it reloads or quits
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "work", job, str(fd)], pass_fds=[fd],
                         start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        os.close(fd)
    try:
        with open(path(job, "begun"), encoding="utf-8") as begun:
            fcntl.flock(begun, fcntl.LOCK_SH)       # until the worker has ended
    except FileNotFoundError:
        return {"gone": True}
    result = read(job, "done") or cut_off(job)
    if not result.get("gone"):
        write(job, "heard", True)
    return result


def cut_off(job):
    """Begun, nobody at work and no result: the computer went down or the worker was killed."""
    data = read(job)
    if data is None:
        return {"gone": True}
    result = {"kept": "", "error": "Saving was cut off" if data.get("what") == "save" else
              "Sending was cut off, and the message may have gone: look in Sent before you try again"}
    write(job, "done", result)
    return result


def outcome(data):
    f = data["f"]
    f.pop("autosave", None)
    if data.get("what") == "save":
        result = compose.answered(lambda: compose.draft(f), "Saving")
        return result if not result.get("error") else dict(result, kept="")
    result = compose.answered(lambda: compose.send(f), "Sending")
    if result.get("error"):
        # Kept in Drafts until it goes: the new copy replaces the one saved before, and sending drops it
        saved = compose.answered(lambda: compose.draft(f), "Saving")
        result["kept"] = saved.get("id", "")
        note = saved.get("error") or saved.get("warning")
        if note:
            result["note"] = note
    return result


def work(job, fd):
    data = read(job)
    result = outcome(data)
    write(job, "done", result)
    os.close(fd)
    if result.get("error"):
        for _ in range(GRACE * 4):
            time.sleep(0.25)
            if os.path.exists(path(job, "heard")) or not os.path.exists(path(job)):
                return
        tell(data, result)


def tell(data, result):
    """Mail is closed: the notification it would have shown (Outbox.qml), without its buttons. Its files stay, so the
    next Mail shows it too."""
    f, save = data["f"], data.get("what") == "save"
    if not save:
        shown = {"to": ", ".join(filter(None, [f.get("to"), f.get("cc")])), "subject": f.get("subject") or "(no subject)",
                 "account": f.get("account") or "", "error": result["error"]}
        script = SIGNALS if os.access(SIGNALS, os.X_OK) else os.path.expanduser("~/.config/hypr/scripts/signals")
        try:    # muted, or replaced by a rule of the user's
            if subprocess.run([script, "shows", "mail.send.failed", "--json", json.dumps(shown)],
                              capture_output=True).returncode == 1:
                return
        except OSError:
            pass
    subprocess.run(["notify-send", "--app-name=Mail", "--icon=nightmail", "--hint=string:desktop-entry:nightmail",
                    "--urgency=critical", "--hint=string:x-nightdrive-glyph:mail",
                    ("Not saved: " if save else "Not sent: ") + (f.get("subject") or "(no subject)"),
                    result["error"] + ("\nIt is kept in Drafts." if result.get("kept") else "\nOpen Mail: it still has it.")])


def main(args):
    if args == ["list"]:
        return listing()
    if len(args) == 2 and args[0] == "run":
        # Without Mail there is nobody to wait for, even when it crashed and couldn't kill this
        ctypes.CDLL(None).prctl(PR_SET_PDEATHSIG, signal.SIGKILL)
        return run(args[1])
    sys.exit("usage: outgoing.py list | run ID")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "work":
        work(sys.argv[2], int(sys.argv[3]))
    else:
        print(json.dumps(main(sys.argv[1:])))
