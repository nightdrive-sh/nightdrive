"""files.transfer.done on Nightdrive's signal bus (docs/signals.md, Dashboard #3772): a copy or move in Files that took
a while is over, so a rule can say so ("when the copy to the NAS is done, tell me") while the window is out of sight.
The catalogue entry is in ../signals.json.

Only a long one counts (LONG_S): a paste of a few files is over before anyone looks away, and the bus needn't hear of
every one. Sent through `signals emit`, which never waits; with no bus (or no Nightdrive) nothing happens.
NIGHTDRIVE_SIGNALS names another command (the tests' own).
"""
import json
import os
import subprocess
import time

LONG_S = 5.0     # seconds a copy or move must take to be told
SRC = "files"


def command():
    return os.environ.get("NIGHTDRIVE_SIGNALS") or os.path.expanduser("~/.config/hypr/scripts/signals")


def data(op, into, result, failed=False):
    """What the signal says: ok only when all was done (not stopped, not failed); count is what was done."""
    done = result.get("made") if op == "copy" else result.get("moved")
    return {"op": op, "to": os.path.abspath(into), "count": len(done or []),
            "ok": not failed and not result.get("stopped") and not result.get("error")}


def told(op, into, started, result, failed=False, now=time.monotonic):
    """Sends it when the transfer took LONG_S or more; True when it did."""
    if now() - started < LONG_S:
        return False
    try:
        subprocess.run([command(), "emit", "files.transfer.done",
                        "--json", json.dumps(data(op, into, result, failed), ensure_ascii=False), "--src", SRC, "-q"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass
    return True
