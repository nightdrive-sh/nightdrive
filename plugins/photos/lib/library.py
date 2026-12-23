"""Where the library is and what is in it: ~/Pictures walked for its photos and folders, the hidden folders from the
shared settings, and the cache's place. The file system is the truth (#3284): a folder in Photos is a directory here.

The index (index.py) and the thumbnails (thumbs.py) reach originals only through a source, DiskSource here: its name,
walk() and local(). What has its original only in the cloud (Photos Cloud, #5855) the source tells of too, by elsewhere()."""
import contextlib
import errno
import hashlib
import os
import re
import stat
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[3] / "config/hypr/scripts"      # ndsettings.py

# What the timeline takes. No SVG or ICO, which are drawings, and no videos yet (#3284)
PHOTOS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".avif", ".gif", ".tif", ".tiff", ".bmp"}
# Folders at the library's top with a place of their own in the sidebar, kept off the timeline
OWN = ("Screenshots", "Wallpapers")
# Photos' own Trash (trash.py): in no folder's photos, yet in the index, so its pictures show as any others
HIDDEN = ".photos-trash"
TRASH, TRASH_INFO = f"{HIDDEN}/files", f"{HIDDEN}/info"


class LibraryError(Exception):
    """Something the user can be told: no such folder, no such photo."""


def _user_dir():
    """XDG_PICTURES_DIR of ~/.config/user-dirs.dirs (~/Kuvat), read as text: xdg-user-dir would be a process a call"""
    conf = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "user-dirs.dirs"
    try:
        m = re.search(r'^XDG_PICTURES_DIR="(.+)"', conf.read_text(errors="surrogateescape"), re.M)
    except OSError:
        m = None
    if m:
        p = Path(m[1].replace("$HOME", str(Path.home()), 1))
        if p.is_absolute() and p != Path.home():     # home itself stands for a folder that isn't set
            return p
    return Path.home() / "Pictures"


def root():
    return Path(os.path.realpath(os.environ.get("PHOTOS_DIR") or _user_dir()))


def cache():
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "nightdrive/photos"


def place(top):
    """The cache's folder for the library at top, its index and thumbnails: each library has its own, so PHOTOS_DIR
    pointed elsewhere for a moment doesn't empty the usual one's, nor take its thumbnails for orphans"""
    return cache() / hashlib.md5(os.fsencode(str(top))).hexdigest()[:8]


def index_file(top):
    return place(top) / "index.db"


def settings():
    """The shared settings (docs/sync.md)"""
    if str(SCRIPTS) not in sys.path:
        sys.path.append(str(SCRIPTS))
    import ndsettings
    return ndsettings


def hidden():
    """The folders left out of the timeline (photos.json's hidden), as paths in the library"""
    got = settings().get("photos", "hidden", [])
    return [f.strip("/") for f in got if isinstance(f, str) and f.strip("/")] if isinstance(got, list) else []


def trash_ok(top):
    """OSError when Photos' Trash isn't folders of its own: a link in the place of one would have the clean-up delete, and
    Restore move, what is where it leads"""
    for d in (HIDDEN, TRASH, TRASH_INFO):
        try:
            mode = os.lstat(os.path.join(top, d)).st_mode
        except FileNotFoundError:
            continue
        if not stat.S_ISDIR(mode):
            raise OSError(errno.ENOTDIR, f"{d} is a link or a file, not Photos' own folder: remove it", d)


def is_photo(file):
    """Whether the timeline shows files of its kind"""
    return os.path.splitext(file)[1].lower() in PHOTOS


def in_trash(file):
    return under(file, HIDDEN)


def under(folder, parent):
    return folder == parent or folder.startswith(parent.rstrip("/") + "/")


def mtime(st):
    """A file's time in ns, within what the index can hold: a clock gone wrong writes years like 2500"""
    return max(-(1 << 63), min(st.st_mtime_ns, (1 << 63) - 1))


class Walk:
    """What a walk found: files {path in the library: (size, mtime in ns)}, dirs [path in the library], and unread,
    what couldn't be looked at (a folder, a file, a link to a disk that is unplugged): what the index has of those
    stays, as an error isn't a deletion."""

    def __init__(self):
        self.files, self.dirs, self.unread = {}, [], []


class DiskSource:
    name = "disk"

    def __init__(self, top=None, every=False):
        """every: walk() gives the videos and all other files too (Photos Cloud)"""
        self.root, self.every = str(top or root()), every

    def local(self, file):
        """The original as a file to read here; a source elsewhere answers None for one it would have to fetch"""
        p = os.path.join(self.root, file)
        return p if os.path.isfile(p) else None

    def elsewhere(self, since=None):
        """The photos whose originals are only in the cloud (cloud/away.told)"""
        from cloud import away
        return away.told(self.root, since)

    def walk(self, photos=True):
        """photos=False: the folders alone, without a stat for each photo"""
        out, links = Walk(), []
        self._dir("", out, links, photos)
        # A folder linked in from another disk is part of the library; one that leads back into it would show its
        # photos twice, or go round without end, and so would one into another linked folder: the widest goes first
        seen = [self.root]
        while links:
            real, rel = min((os.path.realpath(os.path.join(self.root, x)), x) for x in links)
            links.remove(rel)
            if under(self.root, real) or any(under(real, s) for s in seen):
                continue
            seen.append(real)
            out.dirs.append(rel)
            self._dir(rel, out, links, photos)
        with contextlib.suppress(OSError):          # a Trash that leads elsewhere has nothing of ours to show
            trash_ok(self.root)
            if photos and os.path.isdir(os.path.join(self.root, TRASH)):
                self._dir(TRASH, out, [], photos)
        return out

    def _dir(self, rel, out, links, photos):
        todo, links_in = [rel], {rel}
        while todo:
            rel = todo.pop()
            try:
                with os.scandir(os.path.join(self.root, rel)) as it:
                    entries = list(it)
            except FileNotFoundError:
                if not rel or rel in links_in:      # the library's own disk, or a linked one, isn't there now
                    out.unread.append(rel)
                continue
            except OSError:
                out.unread.append(rel)
                continue
            for e in entries:
                if e.name.startswith("."):          # Photos' own Trash among them, and another program's temporaries
                    continue
                file = f"{rel}/{e.name}" if rel else e.name
                try:
                    if e.is_dir(follow_symlinks=False):
                        out.dirs.append(file)
                        todo.append(file)
                    elif os.path.splitext(e.name)[1].lower() in PHOTOS or self.every and not e.is_symlink():
                        if photos and stat.S_ISREG((st := e.stat()).st_mode):
                            out.files[file] = (st.st_size, mtime(st))
                    elif e.is_symlink():
                        if e.is_dir():
                            links.append(file)
                        elif not os.path.exists(e.path):    # to a folder on an unplugged disk, for all one can tell
                            out.unread.append(file)
                except FileNotFoundError:
                    if e.is_symlink():              # to a photo on an unplugged disk; else gone meanwhile
                        out.unread.append(file)
                except OSError:
                    out.unread.append(file)
