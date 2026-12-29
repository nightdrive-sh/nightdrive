"""What this computer has already, so that a photo isn't fetched beside itself: every file of the library, those in Photos' Trash and those
whose originals are only in Photos Cloud"""
import collections
import os

import library
from cloud import conf as cloud
from cloud import local, state

from . import Stop, names

LARGE = 1 << 20
NEAR = 2        # s between two times of the same photo: the earlier ones here have theirs without the fraction


def _stem(name):
    return os.path.splitext(name)[0].casefold()


def _named(path, stem):
    """Whether a file has the photo's name, or one made of it: IMG_1, IMG_1_edited, IMG_1_AA53F3B3"""
    got = _stem(os.path.basename(path))
    return got == stem or got.startswith(stem + "_")


class Here:
    def __init__(self, source, ledger):
        self.root, self.ledger = source.root, ledger
        # A disk that is away leaves its folder: photos put there would be under it once it is back
        if ledger["mount"] and not local.mounted(self.root, ""):
            raise Stop("library", f"The disk the photos are on isn't there ({self.root}).")
        walk = library.DiskSource(self.root, every=True).walk()
        if "" in walk.unread:
            raise Stop("library", f"The library can't be read ({self.root}).")
        self.files = walk.files                             # {path: (size, mtime in ns)}
        self.sizes = collections.defaultdict(list)
        for p, (size, _) in walk.files.items():
            self.sizes[size].append(p)
        self.away = self._away()                            # {path: size}
        self.away_sizes = collections.defaultdict(list)
        for p, size in self.away.items():
            self.away_sizes[size].append(p)
        self.names = {}                                     # {folder: the names there, in small letters}

    def _away(self):
        """The photos that are only in Photos Cloud. When its record can't be read this stops, or they would all come again"""
        got = cloud.get(self.root)
        if not got:
            return {}
        with state.beside(got["id"]) as st:
            return {place: r.size for p, r in st.rows().items() if not r.here and (place := st.place(p))}

    def find(self, photo, part, r):
        """(where a part of the photo is already, how that is known: ledger.py's), or None"""
        stem = names.split(photo)[0].casefold()
        for p in self.sizes.get(r["size"], ()):
            # A large file's bytes are read only when its name, size and time together don't tell: a library has hundreds of GB of them
            by_name = (r["size"] >= LARGE or not names.countable(r["sum"])) and self._new(p, photo) and _named(p, stem) and self._alike(p, photo, part)
            if by_name or self._is(p, r):
                return p, "trash" if library.in_trash(p) else "here"
        for p in self.away_sizes.get(r["size"], ()):        # its bytes aren't here to be read
            if _named(p, stem):
                return p, "cloud"
        if part in ("original", "live"):
            # Changed here since: a date written into it, a turn. An edit has the same name and time as the one before it, so not those
            p = f"{names.folder(photo)}/{names.split(photo)[0]}{names.tail(photo, part)}"
            if p in self.files and self._new(p, photo):
                return p, "dated"
        return None

    def _new(self, p, photo):
        """Whether a file has the photo's time, and isn't known to be another one from iCloud: two can have one name and one second"""
        return abs(self.files[p][1] / 1e9 - names.taken(photo)) < NEAR and not self.ledger.knows(p)

    @staticmethod
    def _alike(p, photo, part):
        """Whether a file's name is of the same part: a video isn't its still, nor an edit what it was made of"""
        stem, end = os.path.splitext(p.casefold())
        return end == os.path.splitext("x" + names.tail(photo, part))[1].casefold() and part.startswith("edited") == (names.EDITED in os.path.basename(stem))

    def _is(self, p, r):
        if not names.countable(r["sum"]):
            return False
        try:
            return names.checksum(os.path.join(self.root, p)) == r["sum"]
        except OSError:
            return False

    def _there(self, folder):
        if folder not in self.names:
            try:
                got = {n.casefold() for n in os.listdir(os.path.join(self.root, folder))}
            except FileNotFoundError:
                got = set()
            self.names[folder] = got | {os.path.basename(p).casefold() for p in self.away if os.path.dirname(p) == folder}
        return self.names[folder]

    def look_again(self, folder):
        self.names.pop(folder, None)

    def free(self, folder, stem, whole, ends):
        """Whether a photo may have this name there. whole: a new one, whose name no other photo there may begin with"""
        there = self._there(folder)
        if whole:
            taken = {_stem(n) for n in there}
            return stem.casefold() not in taken and not any(n.startswith(stem.casefold() + names.EDITED) for n in taken)
        return not any((stem + e).casefold() in there for e in ends)

    def came(self, path, size, mtime):
        """A photo has been put there"""
        self.files[path] = size, mtime
        self.sizes[size].append(path)
        self._there(os.path.dirname(path)).add(os.path.basename(path).casefold())
