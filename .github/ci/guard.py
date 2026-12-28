"""Where a test runs: a file system of its own with nothing of the user's in it (#6177).

A throwaway HOME says where a program should look, not where it can. Files' tests emptied the trash of a network drive of
the user's, whose path they had from /proc/self/mounts (#6176); a full path, /run/media or a socket in /run/user leads
out as well. So tests.py runs each test file in bubblewrap (bwrap), whose root is made from nothing:

  read only   the system (SYSTEM) and the checkout under test, with its git folder
  its own     /tmp, /var/tmp and /dev/shm, with the throwaway home in /tmp; the user's own home is an empty folder there
  not there   every other mount: /home, /run/media, /media, /mnt, network drives, /run with its sockets (the session's
              and the system's bus, so no udisks, systemd or rclone of the user's), the devices of disks, sound,
              input and the GPU (the windows draw offscreen without it). /proc/self/mounts lists none of them either
  processes   only the test's own: nothing of the user's can be seen or stopped, and none of the test's outlives it

Nothing is chosen by its name, so what a test comes up with tomorrow isn't there either. The network is the machine's:
tests serve on 127.0.0.1, and one that needs more goes in tests.py's SKIP.

It fails closed: with no working bwrap no test runs (Refused), and check() tries the guard at the start of every run.
CI's container lets root make mounts for it (ci.yml's options); the tests themselves run without that right (DROPPED).
guard_try.py is the whole of it on a made-up disk, and guard_test.py what a test sees.
"""
import functools
import os
import pwd
import shutil
import subprocess
import sys
import tempfile

# Only bwrap makes this: a user can't write in /run. What runs inside runs tests as they are, as they are guarded already
MARK = "/run/nightdrive-test-guard"
SHARED = MARK + "/processes"      # there when the processes are the machine's
SYSTEM = ("/usr", "/etc", "/opt", "/var", "/sys", "/bin", "/sbin", "/lib", "/lib64")
# The names' servers: /etc/resolv.conf leads there
NAMES = "/run/systemd/resolve"
# A checkout of the Hub that a run is given by hand, read by the tests that need it
GIVEN = ("NIGHTDRIVE_HUB_SRC",)
# These mount a made-up drive of their own through FUSE, so they may mount, in here where nobody else sees it
FUSE = ("plugins/files/app/folder_slow_test.py", "plugins/files/lib/drivecopy_test.py",
        "plugins/netdrive/lib/offline_test.py", "plugins/netdrive/lib/upload_test.py")
# Root's rights a test doesn't get, where the tests run as root (CI's container): mounting, which bwrap itself needs,
# and the two that let root read and write whatever a file's permissions say. So a test of a file that can't be read, or a
# folder that can't be written, holds there as on a desktop, and needs no skip (#5998)
DROPPED = "-sys_admin,-dac_override,-dac_read_search"


class Refused(Exception):
    """No guard to be had here, so no test may run."""


def inside():
    return os.path.isdir(MARK)


def git_folder(root):
    """The checkout's git folder when it is elsewhere, as a worktree's is, or None."""
    r = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=root, capture_output=True, text=True)
    path = r.stdout.strip()
    return path if r.returncode == 0 and not path.startswith(os.path.join(root, "")) else None


def as_a_user():
    """The start of a test's command where the tests run as root: without DROPPED."""
    if os.geteuid() != 0 or not shutil.which("setpriv"):
        return []
    return ["setpriv", "--bounding-set", DROPPED, "--inh-caps", DROPPED, "--"]


def bwrap(root, home, fuse=False, processes=True):
    """bwrap's command line up to the program. processes: a process list of its own."""
    args = ["bwrap", "--die-with-parent", "--unshare-ipc", "--unshare-uts"]
    args += ["--unshare-pid", "--proc", "/proc"] if processes else ["--bind", "/proc", "/proc", "--dir", SHARED]
    for path in SYSTEM:
        if os.path.islink(path):       # /bin → usr/bin
            args += ["--symlink", os.readlink(path), path]
        elif os.path.isdir(path):
            args += ["--ro-bind", path, path]
    args += ["--dev", "/dev"]
    if fuse:
        args += ["--dev-bind-try", "/dev/fuse", "/dev/fuse"]
    args += ["--ro-bind-try", NAMES, NAMES, "--dir", MARK, "--dir", "/run/media", "--dir", "/media", "--dir", "/mnt",
             "--perms", "1777", "--tmpfs", "/tmp", "--perms", "1777", "--tmpfs", "/var/tmp",
             "--perms", "0700", "--tmpfs", os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir),
             "--perms", "0700", "--dir", home]
    given = [os.path.abspath(os.environ[n]) for n in GIVEN if os.environ.get(n)]
    # Last, as they may lie in what was covered above
    for path in dict.fromkeys(p for p in (git_folder(root), root, *given) if p):
        args += ["--ro-bind", path, path]
    if fuse and os.geteuid() != 0:
        args += ["--cap-add", "CAP_SYS_ADMIN"]
    args += ["--remount-ro", "/", "--chdir", root, "--"]
    # bwrap's mounts belong to a user namespace above the one it leaves the program in, which may mount only in a mount
    # namespace of its own. There it can't undo bwrap's
    return [*args, "unshare", "--mount", "--"] if fuse and os.geteuid() != 0 else args


@functools.cache
def working(root):
    """The options bwrap works with here: a container that hides parts of /proc allows no new one, and the container's own
    process list stays."""
    if not shutil.which("bwrap"):
        raise Refused("bwrap is not installed (sudo dnf install bubblewrap)")
    for options in ({}, {"processes": False}):
        r = subprocess.run([*bwrap(root, "/tmp/home", **options), "true"], capture_output=True, text=True)
        if r.returncode == 0:
            return options
    raise Refused(f"bwrap doesn't work here: {r.stderr.strip()}")


def command(root, home, f=None):
    """The start of a command that runs a test (f, its path from root) in the guard. Refused when there is none that
    holds."""
    root = os.path.realpath(root)
    if inside():
        return as_a_user()
    check(root)
    return [*bwrap(root, home, f in FUSE, **working(root)), *as_a_user()]


PROBE = """
import os, sys
for path in sys.argv[2:]:
    try:
        os.unlink(path)
    except OSError:
        pass
own = ("/tmp", "/var/tmp", "/dev", "/proc", sys.argv[1])
for line in open("/proc/self/mounts"):
    path, options = line.split()[1:4:2]
    path = path.encode().decode("unicode_escape")
    if "rw" in options.split(",") and not any(path == o or path.startswith(o + "/") for o in own):
        print(path)
"""


@functools.cache
def check(root):
    """Refused unless the guard holds: from in there a file can't be deleted, in /tmp, in the user's home or in the
    checkout, and nothing is mounted writable but the test's own."""
    if inside():
        return
    options = working(root)
    files = []
    home = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
    try:
        for folder in (None, home, root):
            try:
                fd, path = tempfile.mkstemp(prefix=".nd-guard-", dir=folder)
            except OSError:       # a folder this user can't write to: no test can either
                continue
            os.close(fd)
            files.append(path)
        r = subprocess.run([*bwrap(root, "/tmp/home", **options), *as_a_user(), sys.executable, "-I", "-c", PROBE, home, *files], capture_output=True, text=True)
        gone = [path for path in files if not os.path.exists(path)]
    finally:
        for path in files:
            if os.path.exists(path):
                os.unlink(path)
    if r.returncode or r.stdout or gone:
        raise Refused(f"the guard doesn't hold: {', '.join([*gone, *r.stdout.splitlines()]) or r.stderr.strip()}")
