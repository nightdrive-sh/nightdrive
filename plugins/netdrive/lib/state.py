"""Each drive's state: its service (systemd), whether its folder is mounted (/proc/self/mounts) and what rclone has
waiting to upload (its remote control socket).

Nothing here touches the drive's folder itself: a stat on a network folder is the very call that can wait on the
network, and the top bar asks every few seconds.
"""
import http.client
import json
import os
import re
import socket
import subprocess

import drives
import mountcmd
import uploads

UNIT = "nightdrive-netdrive@{}.service"
UNMOUNTED = "Disconnected by another program"
# rclone's own status line, its cache's numbers once a minute: "[18:53] vfs cache: objects 0 (was 0) in use 0 …"
RCLONE_STATUS = re.compile(r"\[\d\d:\d\d\] ")
LINKS = 40       # a folder that is a link to a link …: the kernel's own limit
RC_TIMEOUT = 1   # s: rclone answers its socket at once; one that doesn't is reported, not waited for


def unescape(field):
    """/proc/self/mounts writes a space as \\040 (and tab, newline, backslash likewise)"""
    out, i = "", 0
    while i < len(field):
        if field[i] == "\\" and field[i + 1:i + 4].isdigit():
            out += chr(int(field[i + 1:i + 4], 8))
            i += 4
        else:
            out += field[i]
            i += 1
    return out


def mounts(text=None):
    """[(device, mountpoint, options)] of the FUSE mounts there are now"""
    if text is None:
        with open("/proc/self/mounts") as f:
            text = f.read()
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[2].startswith("fuse"):
            out.append((unescape(parts[0]), unescape(parts[1]), parts[3].split(",")))
    return out


def mounted_at(d, table=None):
    """Where the drive is mounted, "" when it isn't: its folder, or where that leads when it is a link itself. Never by
    the device's name alone: a drive of the same name in another home (a test's) has the same one, and would be taken
    for this one and unmounted (#5054). In a home that isn't the user's own, a folder that leads out of it isn't its."""
    points = {p for _, p, _ in (mounts() if table is None else table)}
    path = drives.mountpoint(d)
    for _ in range(LINKS):
        if path in points:
            inside = path.startswith(os.path.realpath(os.path.expanduser("~")) + os.sep)
            return path if inside or drives.own_home() else ""
        try:                                   # nothing is mounted on it, so this asks no server
            target = os.readlink(path)
        except OSError:
            return ""
        parent, name = os.path.split(os.path.normpath(os.path.join(os.path.dirname(path), target)))
        path = os.path.join(os.path.realpath(parent), name)
    return ""


def units(names):
    """{name: {ActiveState, SubState, Result, StatusText, UnitFileState}} in one systemctl call; none in a home that isn't
    the user's own, whose drives have no services"""
    if not names or not drives.own_home():
        return {}
    props = "Id,ActiveState,SubState,Result,StatusText,UnitFileState"
    r = subprocess.run(["systemctl", "--user", "show", "-p", props, *[UNIT.format(n) for n in names]],
                       capture_output=True, text=True, timeout=10)
    out = {}
    for block in r.stdout.strip().split("\n\n"):
        kv = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        name = kv.get("Id", "").removeprefix("nightdrive-netdrive@").removesuffix(".service")
        if name:
            out[name] = kv
    return out


class _UnixHTTP(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def rc(d, method, params=None, timeout=RC_TIMEOUT):
    """rclone's remote control: the answer as a dict, None when it can't be reached"""
    try:
        c = _UnixHTTP(mountcmd.rc_socket(d), timeout)
        c.request("POST", "/" + method, body=json.dumps(params or {}), headers={"Content-Type": "application/json"})
        r = c.getresponse()
        data = json.loads(r.read() or b"{}")
        c.close()
        return data if r.status == 200 else None
    except (OSError, ValueError, http.client.HTTPException):
        return None


def retrying(unit):
    """Between two tries after one that failed (Restart=on-failure): systemd calls it activating, and it never gets to
    failed, as the tries don't end. A plain wait for the host is the try itself, not this."""
    return unit.get("SubState", "").startswith("auto-restart") and unit.get("Result", "success") != "success"


def own_words(status_text):
    """The service's status line when netdrive run wrote it, "" when it is rclone's numbers: they are no reason"""
    return "" if RCLONE_STATUS.match(status_text) else status_text


def unmounted_by_another(d, unit):
    """Whether the drive should be on, but its folder was unmounted under its service (Eject in Nautilus, fusermount3):
    netdrive release saw it end well with no one stopping it. It isn't mounted again by itself, as the Eject may have
    been meant."""
    return unit.get("UnitFileState") == "enabled" and os.path.exists(mountcmd.unmounted_file(d))


def describe(d, unit, table):
    """The drive's row: {name, source, key, path, read_only, enabled, state, detail, uploads, failed_uploads}, and
    answers when mounted: whether rclone told its uploads.
    state: mounted, connecting (waiting for the host, or rclone starting), failed, off, or stale (the folder still
    mounted while the service isn't running: `netdrive start NAME` mounts it again). detail: why it isn't mounted."""
    at = mounted_at(d, table)
    active = unit.get("ActiveState", "")
    row = {"name": d["name"], "source": f"ssh {d['ssh']}" if d.get("ssh") else d.get("remote", ""),
           "key": bool(d.get("key")), "path": at or drives.mountpoint(d),
           "read_only": bool(d.get("read_only")), "enabled": unit.get("UnitFileState") == "enabled",
           "detail": own_words(unit.get("StatusText", "")), "uploads": 0, "failed_uploads": 0}
    if active == "active" and at:
        row["state"] = "mounted"
        stats = rc(d, "vfs/stats")
        row["answers"] = stats is not None     # else uploads is 0 for not known (Files says "All uploaded" at 0)
        stats = stats or {}
        cache = stats.get("diskCache") or {}
        row["uploads"] = int(cache.get("uploadsQueued", 0)) + int(cache.get("uploadsInProgress", 0))
        row["failed_uploads"] = int(cache.get("erroredFiles", 0))
        if row["uploads"]:
            row["failed_uploads"] += uploads.refused(d, (rc(d, "vfs/queue") or {}).get("queue") or [])
    elif active == "failed" or retrying(unit):
        row["state"] = "failed"
        row["detail"] = row["detail"] or f"stopped: {unit.get('Result', 'failed')}"
    elif active in ("activating", "active", "reloading"):
        row["state"] = "connecting"
    elif at:
        row["state"] = "stale"
    else:
        row["state"] = "off"                   # what the service said last, before it was stopped, is no reason now
        row["detail"] = UNMOUNTED if unmounted_by_another(d, unit) else ""
    return row


def all_rows():
    ds = drives.load()
    us = units([d["name"] for d in ds])
    m = mounts()
    return [describe(d, us.get(d["name"], {}), m) for d in ds]


def summary(rows):
    """(icon, text, class) for the top bar, or None when all is well: it shows only what needs a look. A drive turned
    off on purpose (off and not enabled) is fine; one that should be on and isn't is not."""
    trouble = [r for r in rows if r["state"] in ("failed", "stale") or r["failed_uploads"]
               or (r["enabled"] and r["state"] in ("connecting", "off"))]
    if trouble:
        failed = any(r["state"] in ("failed", "stale") or r["failed_uploads"] for r in trouble)
        return "cloud-off", "", "critical" if failed else "warning"
    uploads = sum(r["uploads"] for r in rows)
    if uploads:
        return "cloud-upload", str(uploads), "pulse"
    return None


def line(rows):
    """One sentence for a person (and Claude)"""
    if not rows:
        return "No network drives: netdrive add NAME --ssh HOST adds one."
    parts = []
    for r in rows:
        s = {"mounted": "mounted", "connecting": "connecting", "failed": "failed", "off": "off",
             "stale": "stale mount"}[r["state"]]
        if r["state"] == "off" and r["detail"]:
            s += f" ({r['detail'][0].lower()}{r['detail'][1:]})"
        if r["uploads"]:
            s += f", {r['uploads']} to upload"
        if r["failed_uploads"]:
            s += f", {r['failed_uploads']} failed to upload"
        parts.append(f"{r['name']} {s}")
    return "; ".join(parts) + "."
