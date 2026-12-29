"""What this computer has already, so that a photo isn't fetched beside itself: every file of the library, those in Photos' Trash and those
whose originals are only in Photos Cloud"""
import collections
import os
import time

import library
from cloud import conf as cloud
from cloud import local, state

from . import Stop, names

LARGE = 1 << 20
STALE = 60      # s that a look at the library is good for, when it says that a photo has been deleted
# Bytes that a part here may differ by from iCloud's and still be it: the tool that brought the earlier ones wrote the date into them, which
# laid out their EXIF anew (#6279). By 78 to 154 in a raw, whose picture nobody edits, and by 2 in an edit, where an edit made since has
# the same name and time and only its size tells: so few that two edits hardly ever come so near
RETOLD = {"raw": 4096, "edited": 16}
NEAR = 2        # s between two times of the same photo: the earlier ones here have theirs without the fraction


def _stem(name):
    return os.path.splitext(name)[0].casefold()


def _others(path):
    """Whether a folder is another user's and closed to this one, as a disk's lost+found: no photo of this library's can be in it"""
    try:
        return os.stat(path).st_uid != os.getuid() and not os.access(path, os.R_OK | os.X_OK)
    except OSError:
        return False


def disks(root, before):
    """What the ledger has as mounts once the user has chosen anew what comes. A disk that is away is forgotten only when it is out of use:
    its folder has been taken away, or has other things in it now"""
    def waits(d):
        path = os.path.join(root, d)
        try:
            return not os.listdir(path)
        except OSError:
            return os.path.lexists(path)
    away = [d for d in before or () if not local.mounted(root, d) and waits(d)]
    if "" in away:
        raise Stop("library", f"The disk the photos are on isn't there ({root}).")
    return sorted({*away, *(d for d in ("", *(before or ())) if local.mounted(root, d))})


def _named(path, stem):
    """Whether a file has the photo's name, or one made of it: IMG_1, IMG_1_edited, IMG_1_AA53F3B3"""
    got = _stem(os.path.basename(path))
    return got == stem or got.startswith(stem + "_")


class Here:
    def __init__(self, source, ledger):
        self.root, self.ledger, self.mounts = source.root, ledger, set()
        self.look()

    def look(self):
        """The library as it is now"""
        self.at, self.stale = time.monotonic(), False
        self.names = {}                                     # {folder: the names there, in small letters}
        known = {*(self.ledger["mounts"] or ()), *self.mounts}
        walk = library.DiskSource(self.root, every=True).walk()
        # A disk that is away leaves its folder, empty: photos put there would be under it once it is back
        self.mounts = {d for d in ("", *walk.dirs) if local.mounted(self.root, d)}
        # What may have photos that can't be seen
        self.unread = sorted({*(d for d in walk.unread if not d or not _others(os.path.join(self.root, d))), *(known - self.mounts)})
        if "" in self.unread:
            raise Stop("library", f"The disk the photos are on isn't there, or can't be read ({self.root}).")
        self.files = walk.files                             # {path: (size, mtime in ns)}
        self.sizes = collections.defaultdict(list)
        for p, (size, _) in walk.files.items():
            self.sizes[size].append(p)
        self.away = self._away()                            # {path: (size, mtime in ns or None)}
        self.away_sizes = collections.defaultdict(list)
        for p, (size, _) in self.away.items():
            self.away_sizes[size].append(p)
        self.named = collections.defaultdict(list)          # {a file's name in small letters: where there is one}
        for p in (*self.files, *self.away):
            self.named[os.path.basename(p).casefold()].append(p)

    def steady(self):
        """Whether the library's disks are there as when it was looked at; else it has been looked at again"""
        if not self.stale and all(local.mounted(self.root, d) for d in self.mounts):
            return True
        self.look()
        return False

    def _away(self):
        """The photos that are only in Photos Cloud. When its record can't be read this stops, or they would all come again"""
        got = cloud.get(self.root)
        if not got:
            return {}
        with state.beside(got["id"]) as st:
            return {place: (r.size, r.mtime) for p, r in st.rows().items() if not r.here and (place := st.place(p))}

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
        same = self._same_name(photo, part)
        if part in RETOLD and (part == "raw" or r["type"] == "public.jpeg"):
            for p in same:
                if abs(self._about(p)[0] - r["size"]) <= RETOLD[part]:
                    return p, "trash" if library.in_trash(p) else "dated" if p in self.files else "cloud"
        if part in ("original", "live"):
            # Changed here since: a date written into it, a turn. An edit has the same name and time as the one before it, so not those
            for p in same:
                if p in self.files and os.path.dirname(p) == names.folder(photo):
                    return p, "dated"
        return None

    def perhaps(self, photo, part, r):
        """The files here that may be an edit find() didn't know: a JPEG by the name and time of one that is something else in iCloud. Only
        its picture tells (same.py), so one that is only in Photos Cloud isn't among them, and the edit comes"""
        def jpeg(p):
            try:
                with open(os.path.join(self.root, p), "rb") as f:
                    return f.read(3) == b"\xff\xd8\xff"
            except OSError:
                return False
        return [p for p in self._same_name(photo, part) if p in self.files and jpeg(p)] if part == "edited" and r["type"] != "public.jpeg" else []

    def _same_name(self, photo, part):
        """Where there is a file of a part's very name, in small or large letters (iCloud's .nef is .NEF here), and of its time"""
        name = names.split(photo)[0] + names.tail(photo, part)
        return [p for p in self.named.get(name.casefold(), ()) if self._new(p, photo)]

    def _about(self, p):
        return self.files.get(p) or self.away[p]

    def original(self, photo, place):
        """Where a photo that was here is now, first looked for at place; None when it has been deleted, or is in the Trash"""
        def there(p):
            return p is not None and not library.in_trash(p) and (p in self.away or os.path.lexists(os.path.join(self.root, p)))
        for again in (False, True):
            if there(place):
                return place
            got = self.find(photo, "original", photo["parts"]["original"])
            if got and there(got[0]):
                return got[0]
            # Changed here and moved: its name and time tell. Not another photo's of that name, which the ledger knows where it is
            stem, at = names.split(photo)[0].casefold(), names.taken(photo)
            for p, (_, mtime) in self.files.items():
                if abs(mtime / 1e9 - at) < NEAR and _named(p, stem) and self._alike(p, photo, "original") and there(p) and not self.ledger.knows(p):
                    return p
            if again or time.monotonic() - self.at < STALE:
                return None
            self.look()         # moved since the run began, perhaps, which may be hours ago

    def _new(self, p, photo):
        """Whether a file has the photo's time, and isn't known to be another one from iCloud: two can have one name and one second"""
        mtime = self._about(p)[1]
        return mtime is not None and abs(mtime / 1e9 - names.taken(photo)) < NEAR and not self.ledger.knows(p)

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
        except FileNotFoundError:       # moved or deleted since the look, or its disk has gone
            self.stale = True
            return False
        except OSError as e:
            raise Stop("part", f"it may be here already: {p} can't be read ({e.strerror})") from None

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
        self.named[os.path.basename(path).casefold()].append(path)
        self._there(os.path.dirname(path)).add(os.path.basename(path).casefold())
