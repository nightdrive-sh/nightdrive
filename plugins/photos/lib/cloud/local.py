"""The library's files on this machine, as the cloud is to have them: every one, videos and raw files with the photos, though the
timeline doesn't show those yet, as the cloud is the library's full copy. Photos' own Trash too: a photo in it is in the
cloud until it goes for good here."""
import collections
import hashlib
import os
import stat as modes

import index
import library

Digest = collections.namedtuple("Digest", ("stat", "sums"))


class Changing(OSError):
    """The file was written to while it was read"""

    def __init__(self):
        super().__init__("it is being changed right now")


def stat(st):
    return st.st_size, library.mtime(st), st.st_ctime_ns


class Local:
    def __init__(self, source, st):
        """files: {path: (size, mtime, ctime)}; unread: what couldn't be looked at, of which nothing can be said"""
        self.root = source.root
        # A move Photos is making now would look like a photo gone
        with index.lock("change", 10):
            walk = library.DiskSource(source.root, every=True).walk()
        self.unread = list(walk.unread)
        self.files = {}
        for f in walk.files:
            try:
                self.files[f] = stat(os.stat(os.path.join(self.root, f)))
            except OSError:         # gone meanwhile, or not to be read: the next run sees which
                self.unread.append(f)
        # A disk mounted in the library, on it, or at the end of a link in it leaves its folder when it is away, empty or with
        # what a program wrote there since: what isn't there then is on the disk
        self.unmounted = [f for f in st.mounts([d for d in ("", *walk.dirs) if self._mount(d)]) if not self._mount(f)]
        self.away = "" in self.unread or "" in self.unmounted
        self.unread += self.unmounted
        # Taken for the library's, what was written there would be photos deleted once the disk is back over it
        self.files = {f: s for f, s in self.files.items() if not any(library.under(f, d) for d in self.unmounted)}

    def _mount(self, folder):
        return mounted(self.root, folder)

    def counted(self):
        """{path: bytes} of what the limit is about: not what is on another disk linked in, a link, the Trash's, which are on
        their way out, or Wallpapers', which the desktop shows"""
        disk, out = os.stat(self.root).st_dev, {}
        for p in self.files:
            if library.in_trash(p) or library.under(p, library.OWN[1]):
                continue
            try:
                st = os.lstat(os.path.join(self.root, p))
            except OSError:
                continue
            if modes.S_ISREG(st.st_mode) and st.st_dev == disk:
                out[p] = st.st_size
        return out

    def kept(self, path):
        """Whether a file that isn't in files may be there all the same"""
        return any(not d or library.under(path, d) for d in self.unread)

    def gone(self, path):
        """Whether it isn't there, asked again now"""
        try:
            os.lstat(os.path.join(self.root, path))
        except (FileNotFoundError, NotADirectoryError):
            return not self.kept(path)
        except OSError:
            pass
        return False


def mounted(root, folder):
    return os.path.ismount(os.path.realpath(os.path.join(root, folder)))


def off_disk(root, path, st):
    """Whether a photo's place is on a disk that is away now: what is put there would be under the disk once it is back"""
    return any((not d or library.under(path, d)) and not mounted(root, d) for d in st.mounts())


def overlaps(source, place):
    """Whether a folder on this machine is in the library or the library in it, by the folders linked in too: a cloud there would
    be sent into itself"""
    tops = {source.root, *(os.path.realpath(p) for d in library.DiskSource(source.root).walk(photos=False).dirs
                           if os.path.islink(p := os.path.join(source.root, d)))}
    place = os.path.realpath(place)
    return any(library.under(place, t) or library.under(t, place) for t in tops)


def unfit(path):
    """Why a file can't go by its name; "" when it can. rclone takes the names a line each, in UTF-8"""
    if "\n" in path or "\r" in path:
        return "its name has a line break in it: rename it"
    if any(c < " " or c == "\x7f" for c in path):       # rclone lists it, and then can't read it back
        return "its name has a character in it that can't be seen: rename it"
    if "\u201b" in path:
        return "its name has a \u201b in it, which rclone keeps for its own use: rename it"
    try:
        path.encode()
    except UnicodeEncodeError:
        return "its name isn't UTF-8: rename it"
    return ""


def digest(root, path):
    """The file's checksums and what it was when they were counted; Changing when it didn't stay the same meanwhile"""
    sums = [hashlib.sha256(), hashlib.sha1(usedforsecurity=False), hashlib.md5(usedforsecurity=False)]
    with open(os.path.join(root, path), "rb") as f:
        before = stat(os.fstat(f.fileno()))
        while block := f.read(1 << 20):
            for s in sums:
                s.update(block)
        if stat(os.fstat(f.fileno())) != before or stat(os.stat(os.path.join(root, path))) != before:
            raise Changing
    return Digest(before, {s.name: s.hexdigest() for s in sums})
