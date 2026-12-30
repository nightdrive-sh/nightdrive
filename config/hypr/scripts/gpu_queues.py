"""The queues of an M5 Mac's GPU (#6360): how many are taken, and whether a test may take more.

Its driver (drm_aurora) has POOL queues for the whole machine. A program has one per OpenGL context (in Qt: per window) or
Vulkan device from its first picture until that closes, also when idle: on an M4 the driver takes an idle one back, on an
M5 it doesn't. The next one is refused (ENOSPC) and its window stays empty until it is opened anew, with nothing in the
kernel's log. On 30.12.2026 four sandboxes took so many that Inbox opened empty, a menu had no texts and the launcher
didn't come up.

So SPARE of them are the user's: the tools that start programs for tests (gpu_turn.py, the sandbox's room.py) wait, or
start nothing, when it would leave fewer. A sandbox counts as SANDBOX from its start, whatever it has open just then: the
apps opened in it later ask nobody.

The driver tells the count nowhere. A queue has a page its program reads the progress from, and so has each address space
(VM), of which a client that holds memory has one: a program's read-only GPU pages less its VMs are its queues. Measured
against the driver itself: 24 counted and 7 more fitted, so one may go unseen, which SPARE has room for.
"""
import glob
import os
import re

import gpu_who

POOL = 32       # MAX_QUEUE_POOL in the driver's chip.rs
SPARE = 6       # for the desktop's menus and launcher, and the windows the user opens
# What a turn may take: Godot has two, and a light one counts the light one beside it, which may not have its own yet
NEED = {"light": 2, "heavy": 2}
STEAM = 4       # its own windows, before any game
SANDBOX = 7     # its desktop's five (KWin, Hyprland, Xwayland, two of Quickshell's) and two for the apps opened in it
M5 = {b"apple,agx-t8142", b"apple,agx-t6050", b"apple,agx-g17s"}


def pool():
    """How many this machine's GPU has, or 0: no limit that is known, or one its driver handles."""
    for path in glob.glob("/sys/class/drm/renderD*/device/of_node/compatible"):
        try:
            with open(path, "rb") as f:
                if M5 & set(f.read().split(b"\0")):
                    return POOL
        except OSError:
            pass
    return 0


def memory(pid):
    """{client: whether it holds memory} of the GPU files pid has open."""
    out = {}
    try:
        fds = os.listdir(f"/proc/{pid}/fdinfo")
    except OSError:
        return out      # gone, or another user's
    for fd in fds:
        try:
            with open(f"/proc/{pid}/fdinfo/{fd}", encoding="utf-8") as f:
                text = f.read()
        except OSError:
            continue
        if client := re.search(r"^drm-client-id:\s*(\d+)", text, re.M):
            held = re.search(r"^drm-total-system:\s*(\d+)", text, re.M)
            out[client[1]] = bool(held and int(held[1]))
    return out


def pages(maps):
    """The read-only GPU pages in a /proc/PID/maps."""
    return sum("/dev/dri/" in line and " r--s " in line for line in maps.splitlines())


def users():
    """{pid: its queues} of the programs that have any."""
    clients = {int(d): found for d in os.listdir("/proc") if d.isdigit() and (found := memory(d))}
    owner = {}      # an open file is passed on to what a program starts: its VM is the first one's
    for pid in sorted(clients, key=gpu_who.began):
        for c in clients[pid]:
            owner.setdefault(c, pid)
    out = {}
    for pid, found in clients.items():
        try:
            with open(f"/proc/{pid}/maps", encoding="utf-8", errors="replace") as f:
                n = pages(f.read()) - sum(held for c, held in found.items() if owner[c] == pid)
        except OSError:
            continue
        if n > 0:
            out[pid] = n
    return out


def box(pid):
    """The Podman container it runs in, by the ID `podman ps` prints, or ""."""
    try:
        with open(f"/proc/{pid}/cgroup", encoding="utf-8") as f:
            found = re.search(r"/libpod-([0-9a-f]{12})", f.read())
    except OSError:
        return ""
    return found[1] if found else ""


def taken(fake=None):
    """(all that are taken, {container: those of them it has}), or None without a limit. fake: a test's own, "24 a=5 b=5";
    "" for none."""
    if fake is not None:
        total, *boxes = fake.split() or [""]
        return (int(total), {b: int(n) for b, n in (x.split("=") for x in boxes)}) if total else None
    if not pool():
        return None
    have, boxes = users(), {}
    for pid, n in have.items():
        if b := box(pid):
            boxes[b] = boxes.get(b, 0) + n
    return sum(have.values()), boxes


def short(need, now):
    """Why `need` more can't be taken now, or "". now: taken()'s."""
    if now is None:
        return ""
    total, boxes = now
    later = sum(max(0, SANDBOX - n) for n in boxes.values())
    if POOL - total - later - need >= SPARE:
        return ""
    kept = f", {later} more are kept for the sandboxes' own apps" if later else ""
    return (f"{total} of the GPU's {POOL} queues are taken ({sum(boxes.values())} by sandboxes){kept}, this needs {need}, and "
            f"{SPARE} stay free for the desktop and the user's windows")
