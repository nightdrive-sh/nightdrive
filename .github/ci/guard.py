"""Where a test runs: a file system of its own with nothing of the user's in it (#6177).

A throwaway HOME says where a program should look, not where it can. Files' tests emptied the trash of a network drive of
the user's, whose path they had from /proc/self/mounts (#6176); a full path, /run/media or a socket in /run/user leads
out as well. So tests.py runs each test file in bubblewrap (bwrap), whose root is made from nothing:

  read only   the system (SYSTEM) and the checkout under test, with its git folder (but for BUILD)
  its own     /tmp, /var/tmp and /dev/shm, with the throwaway home in /tmp; the user's own home is an empty folder there
  not there   every other mount: /home, /run/media, /media, /mnt, network drives, /run with its sockets (the session's
              and the system's bus, so no udisks, systemd or rclone of the user's), the devices of disks, sound,
              input and the GPU (the windows draw offscreen without it). /proc/self/mounts lists none of them either
  processes   only the test's own: nothing of the user's can be seen or stopped, and none of the test's outlives it

Nothing is chosen by its name, so what a test comes up with tomorrow isn't there either. The network is the machine's:
tests serve on 127.0.0.1, and one that needs more goes in tests.py's SKIP.

It fails closed: with no working bwrap no test runs (Refused), and check() tries the guard at the start of every run.
A container that hides parts of /proc (Podman's, without --security-opt unmask=ALL) allows no process list, so none runs there.
CI's container lets root make mounts for it (ci.yml's options); the tests themselves have none of root's rights (as_a_user).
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
SYSTEM = ("/usr", "/etc", "/opt", "/var", "/sys", "/bin", "/sbin", "/lib", "/lib64")
# The names' servers: /etc/resolv.conf leads there
NAMES = "/run/systemd/resolve"
# A checkout of the Hub that a run is given by hand, read by the tests that need it
GIVEN = ("NIGHTDRIVE_HUB_SRC",)
# The Hub's Python, which Fedora doesn't have: one the user put in their home (uv) is there to run, for hub_profile_test.py
OLD_PYTHON = "python3.9"
# The one folder of the checkout a test may write in: Studio's engine takes a minute to build anew for each of its tests.
# Not target/ itself, where the engine that Studio runs is
BUILD = "plugins/studio/engine/target/tests"
# These mount a made-up drive of their own through FUSE, so they may mount, in here where nobody else sees it
FUSE = ("plugins/files/app/folder_slow_test.py", "plugins/files/lib/drivecopy_test.py",
        "plugins/netdrive/lib/offline_test.py", "plugins/netdrive/lib/upload_test.py")
# Where the tests run as root (CI's container), the two rights that let it read and write whatever a file's permissions
# say. Without them a test of a file that can't be read, or a folder that can't be written, holds there as on a desktop,
# and needs no skip (#5998)
DROPPED = "-dac_override,-dac_read_search"


class Refused(Exception):
    """No guard to be had here, so no test may run."""


def inside():
    return os.path.isdir(MARK)


def git_folder(root):
    """The checkout's git folder when it is elsewhere, as a worktree's is, or None."""
    r = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=root, capture_output=True, text=True)
    path = r.stdout.strip()
    return path if r.returncode == 0 and not path.startswith(os.path.join(root, "")) else None


def as_a_user(fuse=False):
    """The start of a test's command where the tests run as root: a root in name only, in a user namespace of its own,
    whose rights reach what is made in there and nothing else. So it can't undo bwrap's mounts, as a user can't.

    The namespace is made here, by the root that may, rather than left to the programs under test: on Ubuntu (GitHub's
    machines) AppArmor takes every right away in one made without CAP_SYS_ADMIN. glycin, which reads the pictures for
    GdkPixbuf, starts bwrap for each, and that failed with "loopback: Failed RTM_NEWADDR: Operation not permitted" (#6182)."""
    if os.geteuid() != 0:
        return []
    for program in "unshare", "setpriv":
        if not shutil.which(program):
            raise Refused(f"{program} is not installed (sudo dnf install util-linux)")
    return ["unshare", "--user", "--map-root-user", *(["--mount"] if fuse else []), "--",
            "setpriv", "--bounding-set", DROPPED, "--inh-caps", DROPPED, "--"]


def bwrap(root, home, fuse=False):
    """bwrap's command line up to the program."""
    args = ["bwrap", "--die-with-parent", "--unshare-ipc", "--unshare-uts", "--unshare-pid", "--proc", "/proc"]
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
    found = shutil.which(OLD_PYTHON)
    if found and not found.startswith("/usr/"):
        real = os.path.realpath(found)
        prefix = os.path.dirname(os.path.dirname(real))
        if os.path.basename(os.path.dirname(real)) == "bin" and "python" in os.path.basename(prefix):     # its own folder, no more
            args += ["--ro-bind", prefix, prefix, "--symlink", real, found]
    build = os.path.join(root, BUILD)
    if shutil.which("cargo") and os.path.isfile(os.path.join(root, "plugins/studio/engine/Cargo.toml")):
        os.makedirs(build, exist_ok=True)
        args += ["--bind", build, build, "--setenv", "CARGO_TARGET_DIR", build]
    if fuse and os.geteuid() != 0:
        args += ["--cap-add", "CAP_SYS_ADMIN"]
    args += ["--remount-ro", "/", "--chdir", root, "--"]
    # bwrap's mounts belong to a user namespace above the one it leaves the program in, which may mount only in a mount
    # namespace of its own. There it can't undo bwrap's
    return [*args, "unshare", "--mount", "--"] if fuse and os.geteuid() != 0 else args


def command(root, home, f=None):
    """The start of a command that runs a test (f, its path from root) in the guard. Refused when there is none that
    holds."""
    root = os.path.realpath(root)
    if inside():
        return as_a_user(f in FUSE)
    check(root)
    return [*bwrap(root, home, f in FUSE), *as_a_user(f in FUSE)]


def keep_compiled(root):
    """The checkout's modules compiled into their __pycache__, as a user's are after their first run: Python can't write
    them in the guard, so each program a test starts compiled its own anew, which cost `signals emit` 3 ms of its 10
    (6 on GitHub's machines, #6182). Only what changed is compiled; what can't be is left for python_syntax to say."""
    files = subprocess.run(["git", "ls-files", "*.py"], cwd=root, capture_output=True, text=True).stdout
    if files:
        subprocess.run([sys.executable, "-I", "-m", "compileall", "-qq", "-i", "-"], cwd=root, input=files, text=True, capture_output=True)


PROBE = """
import os, sys
for path in sys.argv[3:]:
    try:
        os.unlink(path)
    except OSError:
        pass
own = ("/tmp", "/var/tmp", "/dev", "/proc", sys.argv[1], sys.argv[2])
for line in open("/proc/self/mounts"):
    path, options = line.split()[1:4:2]
    path = path.encode().decode("unicode_escape")
    if "rw" in options.split(",") and not any(path == o or path.startswith(o + "/") for o in own):
        print(path)
"""


@functools.cache
def check(root):
    """Refused unless the guard holds: from in there a file can't be deleted, in /tmp, in the user's home or in the
    checkout, and nothing is mounted writable but the test's own. Then the checkout is ready for the tests (keep_compiled)."""
    if inside():
        return
    if not shutil.which("bwrap"):
        raise Refused("bwrap is not installed (sudo dnf install bubblewrap)")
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
        r = subprocess.run([*bwrap(root, "/tmp/home"), *as_a_user(), sys.executable, "-I", "-c", PROBE, home, os.path.join(root, BUILD), *files], capture_output=True, text=True)
        gone = [path for path in files if not os.path.exists(path)]
    finally:
        for path in files:
            if os.path.exists(path):
                os.unlink(path)
    if r.returncode or r.stdout or gone:
        raise Refused(f"the guard doesn't hold: {', '.join([*gone, *r.stdout.splitlines()]) or r.stderr.strip()}")
    keep_compiled(root)
