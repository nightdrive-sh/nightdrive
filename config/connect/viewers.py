"""Who is looking at this computer's screen through `nightdrive connect` from another (#5058), and stopping it.

far.py, sent here by the other computer, leaves ID.json beside its ID.pid in XDG_RUNTIME_DIR/nightdrive-connect while
it shares: {viewer, output, window, since}; window: on a screen made for its window (farscreen.py), not on output
itself. The top bar's mark (config/topbar/scripts/status screenshare) and its menu (quickshell/ScreenshareMenu.qml)
read them through `nightdrive connect viewers`; Stop sends far.py SIGTERM, which ends wayvnc, tells the other side and
removes its files.
"""
import json
import os
import re
import signal

ID_RE = re.compile(r"^[0-9a-f]{8,32}$")


def folder():
    d = os.environ.get("XDG_RUNTIME_DIR", "")
    return os.path.join(d, "nightdrive-connect") if d else ""


def _pid(sid):
    """far.py's pid for share sid, or 0 when it isn't running any more (or the file names some other program)."""
    try:
        with open(os.path.join(folder(), sid + ".pid")) as f:
            pid = int(f.read().strip())
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            cmd = f.read()
    except (OSError, ValueError):
        return 0
    # far.py runs as `python3 -Ic 'exec(base64…)' CODE serve ID …`: its id on its command line is the proof it's ours
    return pid if b"serve\0" + sid.encode() + b"\0" in cmd else 0


def viewers():
    """[{id, viewer, output, window, since}], the shares running now, oldest first."""
    d = folder()
    try:
        files = sorted(os.listdir(d)) if d else []
    except OSError:
        return []
    rows = []
    for f in files:
        sid = f[:-5]
        if not f.endswith(".json") or not ID_RE.match(sid) or not _pid(sid):
            continue
        try:
            with open(os.path.join(d, f)) as fh:
                j = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(j, dict):
            rows.append({"id": sid, "viewer": str(j.get("viewer") or "another computer"),
                         "output": str(j.get("output") or ""), "window": bool(j.get("window")),
                         "since": int(j.get("since") or 0)})
    return sorted(rows, key=lambda r: r["since"])


def stop(sid=None):
    """Ends share sid, or every one: the ids stopped."""
    done = []
    for r in viewers():
        if sid and r["id"] != sid:
            continue
        pid = _pid(r["id"])
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
                done.append(r["id"])
            except OSError:
                pass
    return done
