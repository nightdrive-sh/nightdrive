"""localsend.received on Nightdrive's signal bus (docs/signals.md, Dashboard #3772): files came over LocalSend, so a rule
can act on them ("when the photos arrive from my phone, open the folder"). The catalogue entry is in ../signals.json.

Sent once per send, when all its files are in (receiver.py's end). The Received notification stays LocalSend's own (it
takes the place of the progress one, and its buttons answer the receiver), but it is the signal's default rule all the
same (#3777, the template's "shown_by"): shows() asks `signals shows` first, so `nightdrive rules mute
default:localsend.received`, or a rule of the user's with --instead, keeps it away. A text isn't sent: it can be anything (a password copied on the phone), and it only shows in its notification.
Through `signals emit`, which never waits: with no bus (or no Nightdrive) nothing happens. NIGHTDRIVE_SIGNALS names
another command (the tests' own).
"""
import json
import os
import subprocess

SRC = "localsend"


def command():
    return os.environ.get("NIGHTDRIVE_SIGNALS") or os.path.expanduser("~/.config/hypr/scripts/signals")


def data(sender, done, dest):
    """done: [{path, size}] of the files received. name and path are the file's when one came, else the folder's."""
    one = len(done) == 1
    return {"name": os.path.basename(done[0]["path"]) if one else f"{len(done)} files",
            "from": sender, "size": sum(f["size"] for f in done), "count": len(done),
            "path": done[0]["path"] if one else dest}


def told(sender, done, dest):
    if not done:
        return False
    try:
        subprocess.run([command(), "emit", "localsend.received", "--json",
                        json.dumps(data(sender, done, dest), ensure_ascii=False), "--src", SRC, "-q"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass
    return True


def shows(sender, done, dest):
    """Whether the Received notification shows: not when its default rule is muted or a rule replaces it. Only a clear
    no (exit 1) keeps it away: without Nightdrive's signals it shows, as before."""
    try:
        return subprocess.run([command(), "shows", "localsend.received", "--json",
                               json.dumps(data(sender, done, dest), ensure_ascii=False)],
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=5).returncode != 1
    except (OSError, subprocess.SubprocessError):
        return True
