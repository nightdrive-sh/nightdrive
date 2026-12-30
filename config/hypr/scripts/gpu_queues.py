"""The queues of an M5 Mac's GPU (#6360): how many are taken, and whether a test may take more.

Its driver (drm_aurora) has POOL queues for the whole machine. A program has one per OpenGL context (in Qt: per window) or
Vulkan device from its first picture until that closes, also when idle: on an M4 the driver takes an idle one back, on an
M5 it doesn't. The next one is refused (ENOSPC) and its window stays empty until it is opened anew, with nothing in the
kernel's log. On 30.12.2026 four sandboxes took so many that Inbox opened empty, a menu had no texts and the launcher
didn't come up.

So SPARE of them are the user's: the tools that start programs for tests (gpu_turn.py, the sandbox's room.py) wait, or
start nothing, when it would leave fewer.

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
NEED = {"light": 1, "heavy": 2}     # Godot takes two
STARTING = 5    # a sandbox's desktop: KWin, Hyprland, Xwayland and two of Quickshell's
SANDBOX = STARTING + 2      # and the apps opened in it later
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


def boxed(pid):
    """Whether it runs in one of Podman's containers."""
    try:
        with open(f"/proc/{pid}/cgroup", encoding="utf-8") as f:
            return "/libpod-" in f.read()
    except OSError:
        return False


def taken(fake=None):
    """(all that are taken, those of them in containers), or None without a limit. fake: a test's own, "24 10"; "" none."""
    if fake is not None:
        return tuple(int(n) for n in fake.split()) if fake else None
    if not pool():
        return None
    have = users()
    return sum(have.values()), sum(n for pid, n in have.items() if boxed(pid))


def short(need, now, coming=0):
    """Why `need` more can't be taken now, or "". now: taken()'s; coming: what others that just start will take."""
    if now is None or POOL - now[0] - coming - need >= SPARE:
        return ""
    soon = f", {coming} more go to what is starting" if coming else ""
    return (f"{now[0]} of the GPU's {POOL} queues are taken ({now[1]} by sandboxes){soon}, this needs {need}, and {SPARE} stay "
            "free for the desktop and the user's windows")
