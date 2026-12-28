"""The user's disks out of a test window's reach, and their home read only (#6177).

A test window's throwaway home (testwin_home.py) says where its program should look, not where it can: Files read the
user's network drives from /proc/self/mounts, and Disk Usage looks for trashes in /run/media and /mnt by name. So the
program starts through this file, which gives it mounts of its own (a user and a mount namespace) and becomes it:

  empty       every disk but the system's: /run/media, /media, /mnt, network drives, whatever else is mounted, and the
              user's runtime folder but for Wayland's socket
  read only   the user's home, so a full path in copied data (a kept draft of /home/me/notes.txt) can't be written to
  as it is    the system, /tmp with the throwaway home, and the checkout whose code runs

The processes and the system's bus stay the machine's: testwin and Hyprland know a window by its process, and a page of
Settings shows the network. So a disk can still be asked of udisks (Unmount in Files' sidebar): don't press it.
The unit tests need none of that and have a stricter one, .github/ci/guard.py.

    python3 -I testwin_guard.py REPO CMD [ARG…]      # by testwin, with the program's environment
"""
import ctypes
import os
import pwd
import signal
import sys

MS_RDONLY, MS_REMOUNT, MS_BIND, MS_REC = 1, 32, 4096, 16384
KEPT = os.ST_NOSUID | os.ST_NODEV | os.ST_NOEXEC      # a mount's own, which a user can't take off; the same bits as MS_*
PR_SET_PDEATHSIG = 1
# Mounts of the system, by their place; any other is a disk
SYSTEM = ("/usr", "/etc", "/opt", "/var", "/boot", "/proc", "/sys", "/dev", "/tmp", "/run")
PLACES = ("/run/media", "/media", "/mnt")
CONTAINER = "/run/.containerenv"        # Podman's: the sandbox has none of the user's disks, and may allow no mounts
LIBC = ctypes.CDLL(None, use_errno=True)


def within(path, folder):
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def mounts():
    """Every mount's place, outermost first."""
    with open("/proc/self/mountinfo", errors="surrogateescape") as f:
        places = [line.split()[4] for line in f]
    for code, char in (("\\040", " "), ("\\011", "\t"), ("\\012", "\n"), ("\\134", "\\")):
        places = [p.replace(code, char) for p in places]
    return places


def disks(places, needed):
    """Those of the mounts that are the user's disks: not the system's, nor one that a needed path is on."""
    out = []
    for p in places:
        system = any(within(p, s) for s in SYSTEM) and not any(within(p, d) for d in PLACES)
        if not system and not any(within(n, p) for n in needed) and not any(within(p, o) for o in out):
            out.append(p)
    return out


def mount(source, target, flags, kind=None, data=None):
    raw = [os.fsencode(x) if x is not None else None for x in (source, target, kind)]
    if LIBC.mount(raw[0], raw[1], raw[2], ctypes.c_ulong(flags), data.encode() if data else None):
        e = ctypes.get_errno()
        raise OSError(e, os.strerror(e), target)


def empty(path):
    mount("none", path, KEPT & ~os.ST_NOEXEC, "tmpfs", "mode=0700")


def confine(repo, home, runtime, socket):
    """This process in mounts of its own, as the first lines of this file say."""
    uid, gid = os.getuid(), os.getgid()
    os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNS)
    for name, text in ("setgroups", "deny"), ("uid_map", f"{uid} {uid} 1"), ("gid_map", f"{gid} {gid} 1"):
        with open(f"/proc/self/{name}", "w") as f:
            f.write(text)
    # Nothing goes back to the desk's mounts, nor comes from there
    mount(None, "/", MS_REC | (1 << 18))        # MS_PRIVATE
    # Opened before the covers: they are reached through these after
    code = os.open(repo, os.O_PATH)
    wayland = os.open(socket, os.O_PATH) if socket and within(socket, runtime) and os.path.exists(socket) else None
    if os.path.isdir(home):
        mount(home, home, MS_BIND | MS_REC)
        flags = os.statvfs(home).f_flag & KEPT
        mount(None, home, MS_REMOUNT | MS_BIND | MS_RDONLY | flags)
    for path in dict.fromkeys([*disks(mounts(), (home, repo, "/tmp")), *(p for p in PLACES if os.path.isdir(p))]):
        empty(path)
    if within(repo, home):
        mount(f"/proc/self/fd/{code}", repo, MS_BIND)
    if os.path.isdir(runtime):
        empty(runtime)
        if wayland is not None:
            os.close(os.open(socket, os.O_CREAT | os.O_WRONLY, 0o600))
            mount(f"/proc/self/fd/{wayland}", socket, MS_BIND)
    os.close(code)
    if wayland is not None:
        os.close(wayland)


def command(repo, cmd):
    """cmd started through this file."""
    return [sys.executable, "-I", os.path.realpath(__file__), repo, *cmd]


def main(repo, *cmd):
    cwd = os.getcwd()
    user = pwd.getpwuid(os.getuid())
    try:
        confine(os.path.realpath(repo), os.path.realpath(user.pw_dir), f"/run/user/{user.pw_uid}", os.environ.get("WAYLAND_DISPLAY"))
    except OSError as e:
        if not os.path.exists(CONTAINER):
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
