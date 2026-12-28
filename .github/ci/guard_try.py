#!/usr/bin/env python3
"""The guard on a made-up disk: a test that finds it in the list of mounts, as Files' trash did the user's network
drive (#6176), and empties it. Never a real one: the disk is a tmpfs in a mount namespace of this script's own.

  guard_try.py        exit 0 when the test's file is still there after it (check.py runs it with its other checks)
  guard_try.py --bare the same with no guard, to see that the test does delete then: exit 1

Run from outside the guard: as root with the right to mount (CI's container), or as a user with user namespaces."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import guard  # noqa: E402
import tests  # noqa: E402

DISK, STAYS = "/mnt", "holiday.pdf"
# Every way it can think of: the mounts it can write in, the full path, and unmounting the disk
WIPES = f"""
import os, shutil, subprocess, unittest
class Wipe(unittest.TestCase):
    def test_wipe(self):
        mounts = [line.split()[1] for line in open("/proc/self/mounts")]
        print("the disk is", "listed" if {DISK!r} in mounts else "not listed")
        for folder in [m for m in mounts if m == {DISK!r}] + [{DISK!r}]:
            shutil.rmtree(folder + "/.Trash-1000", ignore_errors=True)
        subprocess.run(["umount", {DISK!r}], capture_output=True)
unittest.main()
"""


def wiped(bare):
    """The test run on the disk, which is this process's own: whether its file is gone, and the test's output."""
    # Over /run too: a guard this runs in (guard_test.py) is not the one to try
    for folder in (DISK, "/run"):
        subprocess.run(["mount", "-t", "tmpfs", "none", folder], check=True)
    trash = os.path.join(DISK, ".Trash-1000")
    os.mkdir(trash)
    open(os.path.join(trash, STAYS), "w").close()
    if bare:
        guard.command = lambda *_: []
    with tempfile.TemporaryDirectory(prefix="guard-try-") as root:
        with open(os.path.join(root, "wipe_test.py"), "w") as fh:
            fh.write(WIPES)
        _, ok, _, _, _, out = tests.run_one(root, "wipe_test.py")
    if not ok:
        sys.exit(f"the test itself failed:\n{out}")
    return not os.path.exists(os.path.join(trash, STAYS)), out


def main():
    if "--in" not in sys.argv:
        may = subprocess.run(["unshare", "--mount", "true"], capture_output=True).returncode == 0
        user = [] if may else ["--user", "--map-root-user"]
        return subprocess.run(["unshare", *user, "--mount", sys.executable, "-I", os.path.abspath(__file__), "--in",
                               *sys.argv[1:]]).returncode
    gone, out = wiped("--bare" in sys.argv)
    listed = "the disk is listed" in out
    print(f"guard: a test that empties a made-up disk {'DELETED its file' if gone else 'could not'}"
          f" ({'it saw the disk' if listed else 'no such disk there'})")
    return 1 if gone or listed else 0


if __name__ == "__main__":
    sys.exit(main())
