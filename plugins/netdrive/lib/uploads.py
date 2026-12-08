"""Uploads the server refuses (no permission, no space there): rclone has no count of them. It tries again for good, 5 s
after the save and then twice as long each time (up to 5 min), and its own erroredFiles stays 0. So a file counts as
failed after TRIES tries (the rc's vfs/queue) made while the host answers. Tries made offline don't count: what they were
is written down while the host doesn't answer, and only those after it are looked at.
"""
import json
import os
import subprocess

import mountcmd

TRIES = 4               # with the 5 s write-back, a little over a minute


def answers(d):
    """Whether the drive's host can be reached, without asking it: the circuit breaker's flag for ssh, NetworkManager's
    word on the internet for another remote (which says nothing of its host; no word is no)"""
    if d.get("ssh"):
        return not os.path.exists(mountcmd.breaker_flag(d))
    try:
        r = subprocess.run(["busctl", "--system", "get-property", "org.freedesktop.NetworkManager",
                            "/org/freedesktop/NetworkManager", "org.freedesktop.NetworkManager", "Connectivity"],
                           capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.stdout.strip() == "u 4"          # NM_CONNECTIVITY_FULL


def refused(d, queue):
    """How many of vfs/queue's files the server won't take"""
    tries = {str(q.get("id")): int(q.get("tries", 0)) for q in queue if q.get("tries")}
    if not tries:
        return 0
    f = mountcmd.tries_file(d)
    try:
        with open(f) as fh:
            offline = json.load(fh)
    except (OSError, ValueError):
        offline = {}
    if answers(d):
        return sum(n - offline.get(i, 0) >= TRIES for i, n in tries.items())
    if tries != offline:
        tmp = f"{f}.{os.getpid()}"            # the bar, the menu and Files may all be asking
        try:
            with open(tmp, "w") as fh:
                json.dump(tries, fh)
            os.replace(tmp, f)
        except OSError:
            pass
    return 0
