"""localsend.received on Nightdrive's signal bus (docs/signals.md, Dashboard #3772): files came over LocalSend, so a rule
can act on them ("when the photos arrive from my phone, open the folder"). The catalogue entry is in ../signals.json.

Sent once per send, when all its files are in (receiver.py's end), beside the Received notification, which stays as
it was. A text isn't sent: it can be anything (a password copied on the phone), and it only shows in its notification.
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
