"""The user's disks out of a test window's reach, and their home read only (#6177).

A test window's throwaway home (testwin_home.py) says where its program should look, not where it can: Files read the
user's network drives from /proc/self/mounts, and Disk Usage looks for trashes in /run/media and /mnt by name. So the
program starts through this file, which gives it mounts of its own (a user and a mount namespace) and becomes it:

  empty       every disk: /run/media, /media, /mnt, network drives, whatever else is mounted, and the user's runtime
              folder but for Wayland's socket
  read only   the user's home, so a full path in copied data (a kept draft of /home/me/notes.txt) can't be written to;
              the disk the checkout is on, and one mounted among the system's files (/var/mnt)
  as it is    the system, /tmp with the throwaway home, and the checkout whose code runs

The list of processes stays the machine's, as testwin and Hyprland know a window by its process, but the program can send
a signal only to those it started. The system's bus stays too, as a page of Settings shows the network: a disk can still
be asked of udisks (Unmount in Files' sidebar), so don't press it.
The unit tests need none of that and have a stricter one, .github/ci/guard.py.

    python3 -I testwin_guard.py REPO CMD [ARG…]      # by testwin, with the program's environment
"""
import ctypes
import os
import pwd
import signal
import struct
import sys

MS_RDONLY, MS_REMOUNT, MS_BIND, MS_REC, MS_PRIVATE = 1, 32, 4096, 16384, 1 << 18
MS_NOSUID, MS_NODEV, MS_NOEXEC = 2, 4, 8
KEPT = {"nosuid": MS_NOSUID, "nodev": MS_NODEV, "noexec": MS_NOEXEC}     # a mount's own, which a user can't take off
PR_SET_PDEATHSIG = 1
LANDLOCK_CREATE, LANDLOCK_RESTRICT, SCOPE_SIGNAL = 444, 446, 2     # linux/landlock.h, from Linux 6.12
# Mounts by their place: the system's are left as they are, others among its files are only read, and the rest are disks
SYSTEM = ("/proc", "/sys", "/dev", "/run", "/tmp", "/var/tmp")
FILES = ("/usr", "/etc", "/opt", "/var", "/boot")
PLACES = ("/run/media", "/media", "/mnt")
LIBC = ctypes.CDLL(None, use_errno=True)


def within(path, folder):
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def mounts():
    """Every mount's place and its KEPT flags, outermost first. From the list: a look at a dead network drive hangs."""
    out = []
    with open("/proc/self/mountinfo", errors="surrogateescape") as f:
        for line in f:
            place, options = line.split()[4:6]
            for code, char in (("\\040", " "), ("\\011", "\t"), ("\\012", "\n"), ("\\134", "\\")):
                place = place.replace(code, char)
            out.append((place, sum(flag for name, flag in KEPT.items() if name in options.split(","))))
    return out


def disks(places, needed):
    """(to cover, to be read only) of the mounts: a disk is covered, but one that a needed path is on, or among the
    system's files, can only be read."""
    cover, read = [], []
    for p in dict.fromkeys(places):
        if p == "/" or p in SYSTEM or (any(within(p, s) for s in SYSTEM if s not in ("/tmp", "/var/tmp"))
                                       and not any(within(p, d) for d in PLACES)):
            continue
        if any(within(n, p) for n in needed) or (any(within(p, f) for f in FILES) and not within(p, "/var/tmp")):
            read.append(p)
        elif not any(within(p, c) for c in cover):
            cover.append(p)
    return cover, read


def mount(source, target, flags, kind=None, data=None):
    raw = [os.fsencode(x) if x is not None else None for x in (source, target, kind)]
    if LIBC.mount(raw[0], raw[1], raw[2], ctypes.c_ulong(flags), data.encode() if data else None):
        e = ctypes.get_errno()
        raise OSError(e, os.strerror(e), target)


def empty(path):
    try:
        mount("none", path, MS_NOSUID | MS_NODEV, "tmpfs", "mode=0700")
    except NotADirectoryError:      # a single file mounted
        mount("/dev/null", path, MS_BIND)


def confine(repo, home, runtime, socket):
    """This process in mounts of its own, as the first lines of this file say."""
    uid, gid = os.getuid(), os.getgid()
    os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNS)
    for name, text in ("setgroups", "deny"), ("uid_map", f"{uid} {uid} 1"), ("gid_map", f"{gid} {gid} 1"):
        with open(f"/proc/self/{name}", "w") as f:
            f.write(text)
    # Nothing goes back to the desk's mounts, nor comes from there
    mount(None, "/", MS_REC | MS_PRIVATE)
    # Opened before the covers: they are reached through these after
    code = os.open(repo, os.O_PATH)
    wayland = os.open(socket, os.O_PATH) if socket and within(socket, runtime) and os.path.exists(socket) else None
    if os.path.isdir(home):
        mount(home, home, MS_BIND | MS_REC)     # a mount of its own, to be read only
    now = dict(mounts())        # the last at a place is the one in sight
    cover, read = disks(now, (home, repo))
    for path in read:
        # Bound over itself first: the checkout is taken from the one beneath, which stays as it was
        if path != home:
            mount(path, path, MS_BIND | MS_REC)
        mount(None, path, MS_REMOUNT | MS_BIND | MS_RDONLY | now[path])
    if any(within(repo, path) for path in read):        # with what is mounted in it, covered next when a disk
        mount(f"/proc/self/fd/{code}", repo, MS_BIND | MS_REC)
    for path in dict.fromkeys([*cover, *(p for p in PLACES if os.path.isdir(p) and not within(repo, p))]):
        empty(path)
    if os.path.isdir(runtime):
        empty(runtime)
        if wayland is not None:
            os.close(os.open(socket, os.O_CREAT | os.O_WRONLY, 0o600))
            mount(f"/proc/self/fd/{wayland}", socket, MS_BIND)
    os.close(code)
    if wayland is not None:
        os.close(wayland)
    # What it starts can be sent a signal, nothing else of the user's. A kernel too old for that goes without
    rules = LIBC.syscall(LANDLOCK_CREATE, struct.pack("QQQ", 0, 0, SCOPE_SIGNAL), ctypes.c_size_t(24), 0)
    if rules >= 0:
        LIBC.syscall(LANDLOCK_RESTRICT, rules, 0)
        os.close(rules)


def command(repo, cmd):
    """cmd started through this file."""
    return [sys.executable, "-I", os.path.realpath(__file__), repo, *cmd]


def main(repo, *cmd):
    cwd = os.getcwd()
    user = pwd.getpwuid(os.getuid())
    try:
        confine(os.path.realpath(repo), os.path.realpath(user.pw_dir), f"/run/user/{user.pw_uid}", os.environ.get("WAYLAND_DISPLAY"))
    except OSError as e:
        sys.exit(f"testwin: your disks can't be kept from the program: {e}")
    try:
        os.chdir(cwd)       # the folder as it is now, not as it was under the covers
    except OSError:
        os.chdir("/")
    # Set by testwin_proc.py, and forgotten by the kernel at the new user namespace
    LIBC.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)
    try:
        os.execvp(cmd[0], cmd)
    except OSError as e:
        print(f"testwin: {cmd[0]}: {e.strerror}", file=sys.stderr)
        return 127


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
