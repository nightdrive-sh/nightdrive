"""Whether another sandbox may start on this Mac (#5967): `room.py NAME`, by `sandbox up`, exit 2 saying why not.
`room.py --tests` says the same of CI's container (.github/ci/container.py).

Each is a Hyprland and a KWin on the GPU, and seven had been left up for hours when it hung (#5958). So at MOST are up at
once, and one more says which has been idle the longest, for whoever starts it to look at and remove: it may be
another session's, so none is removed here. A container already up under NAME is replaced, so it isn't counted.

CI's container has no GPU (#6359), so it has a limit of its own, TESTS_MOST, for the load, and neither counts in the
other's: idle sandboxes, up for as long as their sessions work, would keep the tests waiting. It ends by itself with its
tests, so container.py waits for a place.
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "hypr", "scripts"))
import gpu_turn  # noqa: E402

IMAGE = "nightdrive-sandbox"
MOST = 3
TESTS = "nightdrive.tests"      # the label of CI's containers
TESTS_MOST = 2  # as many as when they took the GPU's two light turns; each has one core and took 2.6 GB
IDLE = 600      # s since its last command


def podman(*args):
    return subprocess.run(["podman", *args], capture_output=True, text=True, timeout=30).stdout


def used(name, started):
    """When its last command was: `sandbox` touches its state folder's used; one from before that, its start."""
    cache = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    try:
        return max(started, os.stat(os.path.join(cache, "nightdrive", "sandbox" + name[len(IMAGE):], "used")).st_mtime)
    except OSError:
        return started


def tried(repo):
    """Try's terminal is open on it (plugins/tasks/lib/try-sandbox)."""
    for d in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{d}/cmdline", "rb") as f:
                argv = f.read().split(b"\0")
        except OSError:
            continue
        if any(a.endswith(b"/try-sandbox") and b == repo.encode() for a, b in zip(argv, argv[1:])):
            return True
    return False


def busy(name):
    """A command or a shell runs in it now, however long ago it began."""
    return podman("container", "inspect", "-f", "{{len .ExecIDs}}", name).strip() not in ("", "0")


def ago(t):
    m = max(0, round((time.time() - t) / 60))
    return f"{m} min" if m < 90 else f"{round(m / 60)} h"


def full_of_tests():
    """Why one more of CI's containers can't start, or ""."""
    up = podman("ps", "--filter", f"label={TESTS}=1", "--format", "{{.Names}}").split()
    return f"{len(up)} of CI's containers run already, {TESTS_MOST} at most: {', '.join(up)}" if len(up) >= TESTS_MOST else ""


def full(name):
    """Why NAME can't start, or ""."""
    boxes = []
    form = ('{{.Names}}\t{{.StartedAt}}\t{{index .Labels "nightdrive.repo"}}\t{{index .Labels "nightdrive.sandbox"}}'
            f'\t{{{{index .Labels "{TESTS}"}}}}')
    # A frozen one too (a soak's, between its cycles), which `ps` alone leaves out: it is back on the GPU in a moment
    up = ("-a", "--filter", "status=running", "--filter", "status=paused")
    for line in podman("ps", *up, "--filter", f"name=^{IMAGE}", "--format", form).splitlines():
        n, started, repo, box, tests = (line.split("\t") + [""] * 4)[:5]
        if n and n != name and tests != "1":
            boxes.append((used(n, float(started) if started.isdigit() else 0), n, repo, box))
    if len(boxes) < MOST:
        return ""
    said = f"{len(boxes)} sandboxes are up, and this Mac's GPU takes {MOST} at most (docs/sandbox.md › The GPU's turn)."
    for last, n, repo, box in sorted(boxes):
        if time.time() - last < IDLE or tried(repo) or busy(n):
            continue
        down = f"nightdrive sandbox --name {box} down" if box and box != "main" else f"{repo}/bin/nightdrive sandbox down"
        return f"{said}\nIdle the longest: {n}, last used {ago(last)} ago, of {repo}. If nobody needs it: {down}"
    return f"{said}\nNone is idle: wait until one goes (nightdrive sandbox list)"


if __name__ == "__main__":
    why = "" if not gpu_turn.applies() else full_of_tests() if sys.argv[1] == "--tests" else full(sys.argv[1])
    if why:
        print(f"nightdrive sandbox: {why}", file=sys.stderr)
        sys.exit(2)
