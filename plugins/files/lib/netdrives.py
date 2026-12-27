"""Network Drives (plugins/netdrive) in Files' sidebar, among the disks, mounted or not: a drive on an ssh server (a
Storage Box) with a server, an rclone remote (a cloud service) with a cloud (glyph).

Gio lists a mounted drive as a disk of its own, and its eject would only unmount it under its service. So places.py
asks here: a drive is known by its mount's device, netdrive:NAME (/proc/self/mounts; rclone's --devname), its row
takes Gio's place, a drive that is stopped stays as a row to mount, and mounting or unmounting one goes through the
netdrive command (start / stop: its service, so it also stays so at the next login).
Without the plugin (no command, no drives) there are none, and nothing here runs.
"""
import json
import os
import subprocess
import time

import trash                                     # and fsops with it, which finds rclonefs
import rclonefs

PREFIX = "netdrive:"
MOUNT_WAIT = 30   # s: a drive's service checks its host, then rclone mounts it


def command():
    """The plugin's command; Files may run without ~/.local/bin in its PATH"""
    path = os.path.expanduser("~/.local/bin/netdrive")
    return path if os.access(path, os.X_OK) else ""


def mounted(text=None):
    """{mountpoint: drive name} of the drives mounted now"""
    if text is None:
        try:
            with open("/proc/self/mounts") as f:
                text = f.read()
        except OSError:
            return {}
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0].startswith(PREFIX):
            out[parts[1].replace("\\040", " ")] = parts[0][len(PREFIX):]
    return out


def _drives():
    """The drives as `netdrive list --json` gives them; none without the plugin, None when it doesn't answer"""
    cmd = command()
    if not cmd:
        return []
    try:
        r = subprocess.run([cmd, "list", "--json"], capture_output=True, text=True, timeout=10)
        return json.loads(r.stdout).get("drives", [])
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def not_whole(into):
    """A copy into the folder into failed partway: a drive it is on isn't said to have it all (uploads' partly)"""
    into = os.path.realpath(into)
    for path, name in mounted().items():
        if into == path or into.startswith(path + "/"):
            rclonefs.not_whole(name)


def uploads():
    """[{name, path, left, failed, filling, partly}] of the mounted drives: how many files each has still to upload, from rclone's cache on
    this disk to the drive (its whole queue, whoever put them there), and how many it couldn't; filling: a copy still writes
    there, whichever window began it; partly: one there wasn't whole. left is None when the
    drive's rclone didn't say, and all of it None when Network Drives didn't: that isn't an empty queue"""
    drives = _drives()
    if drives is None:
        return None
    now = mounted()
    return [{"name": d["name"], "path": d["path"], "left": d.get("uploads", 0) if d.get("answers", True) else None,
             "failed": d.get("failed_uploads", 0), "filling": rclonefs.being_filled(d["path"]),
             "partly": rclonefs.partly(d["name"], d.get("uploads", 0) or not d.get("answers", True))}
            for d in drives if now.get(d.get("path", "")) == d.get("name")]


def rows():
    """[{name, path ("" unmounted), device (netdrive:NAME), glyph, unmount, uploads}] for the sidebar: every drive the plugin has,
    one that isn't mounted (stopped, or waiting for its host) as a row that mounts it"""
    now = mounted()
    out = []
    for d in _drives() or []:
        is_mounted = now.get(d.get("path", "")) == d.get("name")
        out.append({"name": d["name"], "path": d["path"] if is_mounted else "", "device": PREFIX + d["name"],
                    "glyph": glyph(d, is_mounted), "unmount": is_mounted, "uploads": d.get("uploads", 0) if is_mounted else 0})
    return out


def glyph(drive, is_mounted):
    """server for a drive on an ssh server (netdrive's source "ssh HOST"), cloud for an rclone remote; -off unmounted.
    The top bar's Network Drives menu shows the same (NetdriveMenu.iconOf)."""
    kind = "server" if str(drive.get("source", "")).startswith("ssh ") else "cloud"
    return kind if is_mounted else kind + "-off"


def mount(device):
    """Starts the drive's service and waits for its folder: {path}"""
    name = device[len(PREFIX):]
    r = subprocess.run([command(), "start", name], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise trash.Refused(r.stderr.strip().removeprefix("netdrive: ") or f"{name} couldn't be started.")
    end = time.monotonic() + MOUNT_WAIT
    while time.monotonic() < end:
        for path, n in mounted().items():
            if n == name:
                return {"path": path}
        time.sleep(0.3)
    raise trash.Refused(f"{name} isn't answering: it mounts once its server does (the top bar's menu shows it).")


def unmount(path):
    """Stops the drive's service: {unmounted, said}"""
    name = mounted().get(path)
    r = subprocess.run([command(), "stop", name], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise trash.Refused(r.stderr.strip().removeprefix("netdrive: ") or f"{name} couldn't be stopped.")
    return {"unmounted": path, "said": f"{name} disconnected"}
