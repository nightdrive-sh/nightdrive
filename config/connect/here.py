"""Which computers' screens have a window here now (#5059): one window per computer. A second `connect NAME` (a click on
Screen again, the Launcher's row, the command) brings the open one forward instead of opening another session, and
`connect close NAME` (Close in Tailscale's menu and the Launcher) ends it.

Each running `connect NAME` holds an flock on XDG_RUNTIME_DIR/nightdrive/connect/hosts/NAME.lock for as long as it runs:
the kernel lets only one have it, and drops it when the process ends however it ends, so there is never a stale claim
to clear (nor two sessions clearing one at once). NAME.json beside it says {pid, name, output, view, since} for the others
(view and since once its window is on its way; the top bar's mark reads it too, topbar/scripts/status screenshare). The lock
files stay (a few bytes each): removing one while another process waits on it would let two hold "the" lock.

Looking never takes the lock (a look taking it for a moment would turn a real connect away): the holder is read from
/proc/locks, and NAME.json counts only when its pid is that holder's, so one left by a killed session, or a pid reused
since, is never taken for the session.
"""
import fcntl
import json
import os
import subprocess
import time

_held = {}   # host → the open lock this process holds


def _dir(folder):
    d = os.path.join(folder, "hosts")
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def _paths(folder, host):
    base = os.path.join(_dir(folder), host.casefold())
    return base + ".lock", base + ".json"


def _read(path):
    try:
        with open(path) as f:
            rec = json.load(f)
        return rec if isinstance(rec, dict) else {}
    except (OSError, ValueError):
        return {}   # its holder hasn't written it yet: still starting


def holder(lock):
    """The pid holding lock's flock now (/proc/locks), or 0."""
    try:
        st = os.stat(lock)
        with open("/proc/locks") as f:
            lines = f.read().splitlines()
    except OSError:
        return 0
    want = f"{os.major(st.st_dev):02x}:{os.minor(st.st_dev):02x}:{st.st_ino}"
    for ln in lines:
        parts = ln.split()
        # "1: FLOCK  ADVISORY  WRITE PID MAJ:MIN:INODE 0 EOF" (a waiter's line has "->" after its number)
        if len(parts) >= 6 and parts[1] == "FLOCK" and parts[5] == want and parts[4].isdigit():
            return int(parts[4])
    return 0


def _record(lock, rec, pid):
    """The session that holds lock (pid): its NAME.json when it is that session's, else {pid} while it starts."""
    data = _read(rec)
    return data if data.get("pid") == pid else {"pid": pid}


def running(folder, host):
    """The session that has host: its {pid, output, view} ({pid} while it starts), or None when none runs."""
    if host.casefold() in _held:
        return None   # ours: the holder asking about itself
    lock, rec = _paths(folder, host)
    pid = holder(lock)
    return _record(lock, rec, pid) if pid else None


def viewing(folder):
    """[{name, output, since, open}], the computers whose screens are open here now, oldest first; output "": a screen of
    the window's own there; open false (since 0): still connecting."""
    rows = []
    for f in sorted(os.listdir(_dir(folder))):
        rec = running(folder, f[:-5]) if f.endswith(".json") else None
        if rec is not None:
            rows.append({"name": str(rec.get("name") or f[:-5]), "output": str(rec.get("output") or ""),
                         "since": int(rec.get("since") or 0), "open": bool(rec.get("view"))})
    return sorted(rows, key=lambda r: (not r["open"], r["since"]))


def refresh_bar():
    """The top bar's mark follows at once; without a bar (a server, a test) nothing."""
    try:
        subprocess.run(["qs", "ipc", "--any-display", "call", "bar", "refresh"], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
    except (OSError, subprocess.SubprocessError):
        pass


def claim(folder, host, output=""):
    """Takes host for this process until release() or its end: None when it has it, else the session that does."""
    lock, rec = _paths(folder, host)
    for _ in range(20):
        fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            pid = holder(lock)
            if pid:
                return _record(lock, rec, pid)
            time.sleep(0.05)   # its holder just ended: free in a moment
            continue
        _held[host.casefold()] = fd
        _write(rec, {"pid": os.getpid(), "name": host, "output": output})
        return None
    return {}


def _write(path, data):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)   # whole or not at all for a reader


def set_view(folder, host, view, output=""):
    """The viewer's pid, once its window is on its way: what focus() brings forward."""
    if host.casefold() in _held:
        _write(_paths(folder, host)[1], {"pid": os.getpid(), "name": host, "output": output, "view": view,
                                         "since": int(time.time())})


def release(folder, host):
    fd = _held.pop(host.casefold(), None)
    if fd is None:
        return
    try:
        os.remove(_paths(folder, host)[1])
    except OSError:
        pass
    os.close(fd)


def _parent(pid):
    try:
        with open(f"/proc/{int(pid)}/stat") as f:
            return int(f.read().rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError, TypeError):
        return 0


def focus(rec):
    """Brings the session's window forward (Hyprland, by the viewer's pid): True when there is one to bring. The viewer
    must still be the session's child: a pid reused by another program is never focused."""
    view = rec.get("view")
    if not isinstance(view, int) or view <= 0 or not rec.get("pid") or _parent(view) != rec["pid"]:
        return False   # still connecting: no window yet
    try:
        r = subprocess.run(["hyprctl", "dispatch", f'hl.dsp.focus({{ window = "pid:{view}" }})'],
                           capture_output=True, text=True, timeout=5)
        return r.returncode == 0 and "ok" in r.stdout
    except (OSError, subprocess.SubprocessError):
        return False
