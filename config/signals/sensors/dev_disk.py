"""disk.low for the devices sensor (devices.py, Dashboard #3773): the system's disk and the home folder's, when it is
a disk of its own, checked every CHECK_S in the sensor's own loop. No process or timer of its own: a statvfs() is
nothing, and a disk fills over hours, so ten minutes late is soon enough.

Low is under LOW_SHARE of the disk free *and* under LOW_BYTES: a big disk with 9% free has room for a long while yet,
and a small one with 10 GB free is near its end. Told once per disk; told again only after it had room again (above
RECOVER times its limit), so a disk that hovers at the line doesn't tell every ten minutes.
"""
import os

CHECK_S = 600              # how often, in the sensor's loop
LOW_SHARE = 0.10           # low: under this share of the disk free…
LOW_BYTES = 10 * 10 ** 9   # …and under this many bytes
RECOVER = 1.5              # told again once free has gone back above this times the limit


def mounts(home=None):
    """The mount points to watch: / and the home folder's own, when it is apart (its st_dev differs)."""
    home = home or os.path.expanduser("~")
    out = ["/"]
    try:
        if os.stat(home).st_dev != os.stat("/").st_dev:
            out.append(mount_of(home))
    except OSError:
        pass
    return out


def mount_of(path):
    path = os.path.realpath(path)
    while not os.path.ismount(path):
        path = os.path.dirname(path)
    return path


def limit(size):
    return min(size * LOW_SHARE, LOW_BYTES)


def text(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


def usage(mount):
    """(free, size) in bytes as an ordinary user sees them (f_bavail: not root's reserve), or None."""
    try:
        st = os.statvfs(mount)
    except OSError:
        return None
    return st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize


class Disks:
    """check() sends disk.low for each watched disk that has just gone low. send(topic, data) is the sensor's."""

    def __init__(self, send, mounts_fn=mounts, usage_fn=usage):
        self.send, self.mounts, self.usage = send, mounts_fn, usage_fn
        self.low = set()

    def check(self):
        for m in self.mounts():
            u = self.usage(m)
            if not u or not u[1]:
                continue
            free, size = u
            if m in self.low:
                if free > limit(size) * RECOVER:
                    self.low.discard(m)
            elif free < limit(size):
                self.low.add(m)
                self.send("disk.low", {"mount": m, "free": free, "free_text": text(free), "size": size})
