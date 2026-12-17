"""A drive's cache folder (mountcmd.cache_dir) as rclone keeps it: what in it isn't on the server yet, the caches of
older versions taken along, and the whole folder deleted.

rclone keeps each file twice, its bytes in vfs/REMOTE/PATH and a JSON about them in vfsMeta/REMOTE/PATH, where "Dirty"
is true from the first write until the upload is done. That is on disk, so it answers for a stopped drive too.
"""
import json
import os
import shutil
import sys
import time

import mountcmd

OLD = ":sftp{"          # before #4811 an ssh drive was ":sftp:" and flags, its cache named by a hash of the flags


def _meta(path):
    """The file's JSON; one that can't be read counts as not uploaded, as nothing says it was"""
    try:
        with open(path) as f:
            m = json.load(f)
        return m if isinstance(m, dict) else {"Dirty": True}
    except (OSError, ValueError):
        return {"Dirty": True}


def _dirty(base, remote):
    """(path in the remote's folder, its JSON) of each file there that isn't uploaded"""
    top = os.path.join(base, "vfsMeta", remote)
    for folder, _, files in os.walk(top):
        for name in files:
            meta = os.path.join(folder, name)
            rel = os.path.relpath(meta, top)
            if not os.path.lexists(os.path.join(base, "vfs", remote, rel)):
                continue                   # no bytes left to upload
            m = _meta(meta)
            if m.get("Dirty"):
                yield rel, m


def _remotes(base, tree="vfsMeta"):
    try:
        return sorted(os.listdir(os.path.join(base, tree)))
    except (FileNotFoundError, NotADirectoryError):
        return []


def pending(d):
    """The files saved in the drive that aren't on the server, in any of its caches"""
    base = mountcmd.cache_dir(d)
    return sorted({rel for remote in _remotes(base) for rel, _ in _dirty(base, remote)})


def some(files):
    """'2 files (a.txt, b.txt)', three named at most"""
    names = ", ".join(files[:3]) + (", …" if len(files) > 3 else "")
    return f"{len(files)} file{'' if len(files) == 1 else 's'} ({names})"


def delete(d):
    shutil.rmtree(mountcmd.cache_dir(d), ignore_errors=True)


def _used(base, remote):
    """When the cache last changed: the newest of its files and folders"""
    newest = 0
    for tree in ("vfs", "vfsMeta"):
        for folder, _, files in os.walk(os.path.join(base, tree, remote)):
            for p in (folder, *(os.path.join(folder, f) for f in files)):
                try:
                    newest = max(newest, os.lstat(p).st_mtime)
                except OSError:
                    pass
    return newest


def _whole(m):
    """All of the file's bytes are in the cache (an edit in the middle of a big file may have only its own)"""
    size, end = m.get("Size", -1), 0
    for r in sorted(m.get("Rs") or [], key=lambda r: r["Pos"]):
        if r["Pos"] > end:
            return False
        end = max(end, r["Pos"] + r["Size"])
    return 0 <= size <= end


def _rescue(base, old, rel, m):
    """A file left in an older cache, into the one in use under a name of its own. Never its old name: the server's file
    may have been changed since, through the cache that came after, and this would overwrite it."""
    data = os.path.join(base, "vfs", old, rel)
    stem, ext = os.path.splitext(rel)
    stem += time.strftime(" (saved %Y-%m-%d %H.%M", time.localtime(os.stat(data).st_mtime))
    n = 1
    while True:
        new = f"{stem}{f' {n}' if n > 1 else ''}){ext}"
        to, to_meta = (os.path.join(base, tree, mountcmd.REMOTE, new) for tree in ("vfs", "vfsMeta"))
        if not os.path.lexists(to) and not os.path.lexists(to_meta):
            break
        n += 1
    for p in (to, to_meta):
        os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
    # A link first and the old name last: cut short at any point, the bytes and their Dirty are still in the old cache
    os.link(data, to)
    with open(to_meta, "w") as f:
        json.dump({**m, "Fingerprint": "", "Dirty": True}, f)      # no such file on the server: no fingerprint of one
    os.chmod(to_meta, 0o600)
    os.unlink(os.path.join(base, "vfsMeta", old, rel))
    os.unlink(data)


def adopt(d):
    """Caches of the versions before REMOTE, once, before the mount: the last one used becomes the drive's cache, with
    all in it, so what waits there is uploaded as if nothing had changed. From older ones, orphaned by an earlier change
    of the ssh options, only what was never uploaded is taken, as copies (_rescue), and the rest is deleted."""
    if not d.get("ssh"):
        return
    base, new = mountcmd.cache_dir(d), mountcmd.REMOTE
    old = [r for r in sorted({*_remotes(base), *_remotes(base, "vfs")}) if r.startswith(OLD)]
    if not old:
        return
    has = lambda tree, remote: os.path.lexists(os.path.join(base, tree, remote))  # noqa: E731
    if not has("vfs", new):
        if has("vfsMeta", new):                # cut short between the two renames: the one to go on with has only its vfs
            last = next((r for r in old if not has("vfsMeta", r)), None)
        else:
            last = max(old, key=lambda r: _used(base, r))
            if has("vfsMeta", last):
                os.rename(os.path.join(base, "vfsMeta", last), os.path.join(base, "vfsMeta", new))
        if last and has("vfs", last):
            os.rename(os.path.join(base, "vfs", last), os.path.join(base, "vfs", new))
    for r in old:
        left = False
        for rel, m in list(_dirty(base, r)):
            try:
                if not _whole(m):
                    raise OSError("only a part of it is in the cache")
                _rescue(base, r, rel, m)
            except (OSError, KeyError, TypeError) as e:
                left = True
                print(f"netdrive: {rel} was never uploaded and stays in {base}/vfs/{r}: {e}", file=sys.stderr)
        if not left:
            for tree in ("vfsMeta", "vfs"):
                shutil.rmtree(os.path.join(base, tree, r), ignore_errors=True)
