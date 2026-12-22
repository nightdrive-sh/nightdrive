"""Which test window a process belongs to, and the process that keeps a test window's program together (#5747).

A window is a test one when its process has NIGHTDRIVE_TESTWIN in its environment. But a program may lose that:
Chromium (Brave, Electron too) writes its process title over its environment, so /proc/PID/environ has no variable
left, and its window opened on the user's desktop as any other. So a process belongs to the test window its nearest
ancestor names too. hypr/test-process.lua looks the same way inside Hyprland.

For that the ancestors must stay: testwin starts a program under this file (keep()), which has the variable, waits for
the program and is the parent of whatever the program leaves behind (a child subreaper), however it daemonizes. It ends
with the program, and nothing of the program's stays after it.

    python3 testwin_proc.py CMD [ARG…]      # by testwin, with the program's environment
"""
import ctypes
import os
import signal
import subprocess
import sys
import time

VARIABLE = "NIGHTDRIVE_TESTWIN"
DEPTH = 64                    # ancestors looked at, at most
PR_SET_CHILD_SUBREAPER = 36   # linux/prctl.h
# Together under testwin's CLOSE_GRACE (3 s), after which it kills this process and nothing would end the rest
KILL_AFTER = 1.5              # s from SIGTERM for the program to end by itself
REST_GRACE = 0.5              # s from the program's end for what it left behind, before SIGKILL


def variable(pid, proc="/proc"):
    """NIGHTDRIVE_TESTWIN in pid's own environment, or None."""
    try:
        with open(f"{proc}/{pid}/environ", "rb") as f:
            env = f.read().split(b"\0")
    except OSError:
        return None
    start = VARIABLE.encode() + b"="
    return next((v[len(start):].decode(errors="replace") for v in env if v.startswith(start)), None) or None


def stat(pid, proc="/proc"):
    """(state, parent's pid), or None once it has gone. The name before them may hold spaces and parentheses."""
    try:
        with open(f"{proc}/{pid}/stat", "rb") as f:
            fields = f.read().rpartition(b")")[2].split()
        return fields[0].decode(), int(fields[1])
    except (OSError, IndexError, ValueError):
        return None


def test_name(pid, proc="/proc"):
    """The test window pid belongs to, by its own environment or its nearest ancestor's that has the variable, or None."""
    for _ in range(DEPTH):
        if not pid or pid <= 1:
            return None
        name = variable(pid, proc)
        if name:
            return name
        pid = (stat(pid, proc) or ("", 0))[1]
    return None


def descendants(root, proc="/proc"):
    """Every living process under root (not root itself), parents first."""
    children = {}
    for d in os.listdir(proc):
        st = stat(d, proc) if d.isdigit() else None
        if st and st[0] not in "ZX":
            children.setdefault(st[1], []).append(int(d))
    out = [root]
    for pid in out:
        out += [c for c in children.get(pid, ()) if c not in out]
    return out[1:]


def send(sig, pids):
    for pid in pids:
        try:
            os.kill(pid, sig)
        except (ProcessLookupError, PermissionError):
            pass


def end_rest():
    """What the program left behind: asked to end, then killed. Until none is left, as one may start another."""
    kill_at = time.monotonic() + REST_GRACE
    asked = set()
    while rest := descendants(os.getpid()):
        if time.monotonic() > kill_at:
            send(signal.SIGKILL, rest)
        else:
            send(signal.SIGTERM, set(rest) - asked)
            asked |= set(rest)
        time.sleep(0.02)
        try:
            while os.waitpid(-1, os.WNOHANG)[0]:
                pass
        except ChildProcessError:
            pass


def keep(cmd):
    """Run cmd and wait for it: its exit code, 128 + the signal that ended it, 127 when it can't be run. testwin
    signals the whole group, so on SIGTERM the program has its own already, and is killed if it stays."""
    if ctypes.CDLL(None, use_errno=True).prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0:
        print(f"testwin: prctl: {os.strerror(ctypes.get_errno())}", file=sys.stderr)
        return 127
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, lambda *_: signal.setitimer(signal.ITIMER_REAL, KILL_AFTER))
    try:
        program = subprocess.Popen(cmd)
    except OSError as e:
        print(f"testwin: {cmd[0]}: {e.strerror}", file=sys.stderr)
        return 127
    signal.signal(signal.SIGALRM, lambda *_: send(signal.SIGKILL, [program.pid]))
    while True:
        pid, status = os.waitpid(-1, 0)     # the orphans' too, or they would stay as zombies
        if pid == program.pid:
            break
    end_rest()
    code = os.waitstatus_to_exitcode(status)
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(keep(sys.argv[1:]))
