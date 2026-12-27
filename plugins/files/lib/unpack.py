"""Unpacking an archive into a folder: zip, tar and its compressed kinds (.tar.gz .tgz, .tar.bz2 .tbz2, .tar.xz .txz).
Plain Python (zipfile, tarfile), as fsops.py is; cli.py's `extract` runs it, and Files' ⏎ on an archive.

- An archive may come from anywhere, so nothing in it reaches outside the folder it unpacks into: a member whose path
  is absolute, has a "..", or a drive letter is left out (named in the result's "skipped"). A symlink is made only when
  its target stays inside too, and links are made last, after every file and folder, under folders that are real ones:
  no file is ever written through a link. Once all are made, each is followed on disk (realpath) and goes unless it
  ends inside what lands (the one folder at the top, when it is one; a lone link may point beside itself): a target read as text may still lead out
  through another of the archive's links ("out -> p/up/../x" with "p/up -> ../.."), or reach the top's siblings in
  the folder it lands in. Hard links, devices and fifos are left out; set-uid bits are dropped.
- Nothing is overwritten: it all unpacks first into a hidden folder of its own beside where it goes, then is renamed
  into place under a free name (fsops.free_name: " (2)"). For a network drive that folder is in the cache on this
  disk, and is copied from there (fsops.staging). Stopped (SIGTERM) or failed, the hidden folder goes.
- One thing at the archive's top (a folder or a file) lands as itself; several land in a folder named after the archive,
  so they don't scatter among the folder's own files.
- A compressed tar is read to its end, where gzip keeps its checksum (xz and bzip2 check theirs as they go): a damaged
  one is refused ("is damaged") and leaves nothing. A zip's members are checked as each is read.
- An archive that would need more room than the disk has free is refused before anything is written.
"""
import lzma, os, posixpath, re, shutil, stat, tarfile, tempfile, time, zipfile, zlib
from pathlib import Path

import fsops
from fsops import CHUNK, Progress, Refused, Stopped

SUFFIXES = (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".tbz", ".txz", ".tar", ".zip")
DRIVE = re.compile(r"^[A-Za-z]:")
# What a damaged archive raises as it is read; gzip's BadGzipFile and bz2's "Invalid data stream" are OSErrors.
DAMAGED = (zipfile.BadZipFile, tarfile.TarError, EOFError, zlib.error, lzma.LZMAError, OSError)


class Damaged(Exception):
    """The archive's bytes couldn't be read back whole (a bad checksum, cut short): never a write's error."""


def kind(path):
    """"zip", "tar" or None, by the name's ending."""
    low = str(path).lower()
    if low.endswith(".zip"):
        return "zip"
    return "tar" if low.endswith(SUFFIXES) else None


def stem(name):
    """The archive's name without its ending: "photos.tar.gz" → "photos"."""
    low = name.lower()
    for s in SUFFIXES:
        if low.endswith(s) and len(name) > len(s):
            return name[:-len(s)]
    return name


def safe_parts(name, backslash=False):
    """A member's path as its parts under the folder, [] for the folder itself ("./"), None when it would leave it."""
    if backslash:                        # zips made on Windows may use \ between folders
        name = name.replace("\\", "/")
    if name.startswith("/") or DRIVE.match(name) or "\0" in name:
        return None
    parts = [p for p in name.split("/") if p not in ("", ".")]
    return None if ".." in parts else parts


def link_inside(parts, target):
    """Whether a link at parts pointing to target stays inside the folder (read as text: nothing on disk is asked)."""
    if not target or target.startswith("/") or DRIVE.match(target) or "\0" in target:
        return False
    joined = posixpath.normpath(posixpath.join(*parts[:-1], target) if len(parts) > 1 else target)
    return joined != ".." and not joined.startswith("../") and not joined.startswith("/")


class Member:
    """One entry of either kind of archive, as unpacking needs it."""

    def __init__(self, name, what, size=0, mode=0o644, mtime=None, target="", open_=None):
        self.name, self.what, self.size, self.mode = name, what, size, mode
        self.mtime, self.target, self.open = mtime, target, open_


def _zip_members(zf):
    for info in zf.infolist():
        unix = info.external_attr >> 16 if info.create_system == 3 else 0
        mtime = time.mktime(info.date_time + (0, 0, -1)) if info.date_time[0] >= 1980 else None
        mode = stat.S_IMODE(unix) or 0o644
        if stat.S_ISLNK(unix):
            target = zf.read(info).decode("utf-8", "replace")
            yield Member(info.filename, "link", target=target)
        elif info.is_dir():
            yield Member(info.filename, "dir")
        else:
            yield Member(info.filename, "file", info.file_size, mode, mtime, open_=lambda i=info: zf.open(i))


def _tar_members(tf):
    for m in tf:
        if m.issym():
            yield Member(m.name, "link", target=m.linkname)
        elif m.isdir():
            yield Member(m.name, "dir")
        elif m.isreg():
            yield Member(m.name, "file", m.size, m.mode, m.mtime, open_=lambda m=m: tf.extractfile(m))
        else:                            # hard links, devices, fifos: left out
            yield Member(m.name, "other")


def _real_dir(root, parts):
    """root/parts as a folder, made if it isn't there; None when something on the way is a link or a file."""
    d = root
    for p in parts:
        d = d / p
        if d.is_symlink():
            return None
        if not d.exists():
            os.mkdir(d)
        elif not d.is_dir():
            return None
    return d


def _read(f):
    """f.read(CHUNK), a damaged archive's error as Damaged, so a full disk while writing isn't taken for one."""
    try:
        return f.read(CHUNK)
    except DAMAGED as e:
        raise Damaged(e) from e


def drain(arc):
    """A tar's stream read on to its end: gzip's checksum is only checked there, after the last member's bytes, so
    without it a tar.gz changed in the middle unpacks without a word (#4719). A zip checks each member as it ends."""
    if not isinstance(arc, tarfile.TarFile) or arc.fileobj is None:
        return
    while True:
        if fsops._stop:
            raise Stopped()
        if not _read(arc.fileobj):
            return


def _write(m, dst, prog):
    with m.open() as fi, open(dst, "xb") as fo:
        while True:
            if fsops._stop:
                raise Stopped()
            buf = _read(fi)
            if not buf:
                break
            fo.write(buf)
            prog.add(len(buf), dst.name)
    os.chmod(dst, (m.mode & 0o777) | 0o600)
    if m.mtime is not None:
        os.utime(dst, (m.mtime, m.mtime))


def _unpack_into(members, root, prog, backslash):
    """Every safe member under root; the names left out, and {link's path: member's name} of the links made, for
    drop_links_out once the tree is whole."""
    skipped, links = [], []
    for m in members:
        parts = safe_parts(m.name, backslash)
        if parts is None or m.what == "other":
            skipped.append(m.name)
            continue
        if not parts:
            continue                     # "./": the folder itself
        if m.what == "link":
            links.append((parts, m))     # last, so no file goes through one
            continue
        parent = _real_dir(root, parts[:-1] if m.what == "file" else parts)
        if parent is None:
            skipped.append(m.name)
        elif m.what == "file":
            try:
                _write(m, parent / parts[-1], prog)
            except FileExistsError:      # the same name twice in the archive: the first one stays
                skipped.append(m.name)
    made = {}
    for parts, m in links:
        parent = _real_dir(root, parts[:-1])
        if parent is None or not link_inside(parts, m.target) or os.path.lexists(parent / parts[-1]):
            skipped.append(m.name)
            continue
        os.symlink(m.target, parent / parts[-1])
        made[str(parent / parts[-1])] = m.name
    return skipped, made


def landing(folder, top):
    """What a link may lead into: top when it is a real folder (it lands alone, so "top/x -> ../y" would be a file
    beside it in the folder unpacked into), folder itself otherwise."""
    return top if top is not None and top.is_dir() and not top.is_symlink() else folder


def _within(path, top):
    return path == top or path.startswith(top + "/")


def drop_links_out(made, tops):
    """The links made (as _unpack_into gives them) that lead out of the folder (of tops) they are under, followed on disk with
    every other link in place, removed; their names. Text alone can't tell: "e/out -> p/q/up/../x" reads as inside,
    but the kernel goes through the link p/q/up first. Again until none goes, as one removed changes where others lead."""
    tops = [os.path.realpath(t) for t in tops]
    made = {os.path.realpath(os.path.dirname(p)) + "/" + os.path.basename(p): n for p, n in made.items()}
    dropped = []
    while True:
        out = []
        for p, n in made.items():
            top = next((t for t in tops if p.startswith(t + "/")), None)
            real = os.path.realpath(p)
            # A loop leaves the rest of the path unresolved, ".." and all: not trusted either.
            if top is None or not _within(real, top) or ".." in real.split("/"):
                out.append(p)
        if not out:
            return dropped
        for p in out:
            os.unlink(p)
            dropped.append(made.pop(p))


def _open(path):
    """The archive's members and the archive to close after, or Refused in words."""
    try:
        if kind(path) == "zip":
            zf = zipfile.ZipFile(path)
            return zf, list(_zip_members(zf)), True
        tf = tarfile.open(path, "r:*")
        return tf, list(_tar_members(tf)), False
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, OSError) as e:
        raise Refused(f"{Path(path).name} couldn't be read as an archive ({e}).")


def extract(path, into=None, report=None):
    """Unpacks path into the folder into (the archive's own when None); {made: [path], skipped: [names]}."""
    path = Path(path)
    into = Path(into) if into else path.parent
    if not kind(path):
        raise Refused(f"{path.name} isn't an archive Files can unpack.")
    if not path.is_file():
        raise Refused(f"{path.name} isn't there any more.")
    if not into.is_dir():
        raise Refused(f"{into} isn't a folder.")
    arc, members, is_zip = _open(path)
    with arc:
        need = sum(m.size for m in members)
        at = fsops.staging(into)
        if need > min(shutil.disk_usage(into).free, shutil.disk_usage(at).free):
            raise Refused(f"{path.name} needs {need // 2**20} MB unpacked: there isn't room for it here.")
        tmp = Path(tempfile.mkdtemp(dir=at, prefix=f".{stem(path.name)}.unpacking-"))
        try:
            skipped, links = _unpack_into(members, tmp, Progress(need, report), is_zip)
            drain(arc)
            top = sorted(tmp.iterdir())
            skipped += drop_links_out(links, [landing(tmp, top[0] if len(top) == 1 else None)])
            top = sorted(tmp.iterdir())
            if not top:
                raise Refused(f"There was nothing in {path.name} to unpack." if not skipped
                              else f"Nothing in {path.name} was safe to unpack.")
            if len(top) == 1:
                dst = fsops.land(top[0], into, top[0].name, top[0].is_dir() and not top[0].is_symlink())
                tmp.rmdir()
            else:
                umask = os.umask(0); os.umask(umask)
                os.chmod(tmp, 0o777 & ~umask)                      # mkdtemp's is the owner's alone
                dst = fsops.land(tmp, into, stem(path.name), True)
        except Stopped:
            shutil.rmtree(tmp, ignore_errors=True)
            return {"made": [], "stopped": True}
        except (zipfile.BadZipFile, Damaged) as e:
            shutil.rmtree(tmp, ignore_errors=True)
            raise Refused(f"{path.name} is damaged ({e}).")
        except RuntimeError as e:        # zipfile: a password is needed
            shutil.rmtree(tmp, ignore_errors=True)
            raise Refused(f"{path.name} couldn't be unpacked ({e}).")
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    return {"made": [str(dst)], "skipped": skipped}
