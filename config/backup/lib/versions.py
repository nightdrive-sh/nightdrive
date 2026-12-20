"""`nightdrive backup versions` and `fetch` (#5042): one file's or folder's earlier versions in this computer's
snapshots, and one of them brought back. Files' Previous versions is a window over these (plugins/files/lib/versions.py).

    nightdrive backup versions PATH [--json]            the backups that hold it, newest first
    nightdrive backup versions PATH --at SNAPSHOT       what the folder had in that one
    nightdrive backup fetch SNAPSHOT PATH [--into FOLDER] [--json]

A version is shown when it differs from the one after it, at the newest backup that still had it so. A file's: its size
and time tell, and where only its times differ, what it holds. A folder's: anything under it.

--json is a JSON object a line, as they are found, since the repository may be far away: {"looked", "of"} and
{"version": {snapshot, time, kind, size, items, modified, current}}, last {"done", "versions", "snapshots", "unread", "left_out"}.
The first also has "linked": with a / at its end the path means the folder a link leads to, and it is one. unread: snapshots that couldn't be read. current: the file is the same now. left_out: why the backups don't hold the path (leftout.py), or null.

fetch never writes over anything: where the name is taken, the version goes beside with its backup's date in its name.
It is restored under a hidden name in the folder first, so one cut short leaves nothing that looks whole.
"""
import concurrent.futures
import ctypes
import datetime
import errno
import json
import os
import shutil
import signal
import socket
import stat
import sys
import tempfile

import kept
import leftout
import restic
import trees

# restic runs at a time over a folder's snapshots: each is an ssh connection of its own (a Storage Box takes 10)
AT_ONCE = 4
NAME_MAX = 255      # bytes in a file's name
KINDS = {"file": "file", "dir": "dir", "symlink": "link"}


class Stopped(BaseException):
    """SIGTERM or Ctrl+C: what runs is stopped and cleaned up on the way out."""


def watch_stop():
    def stop(*_):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)      # once: the cleaning up isn't cut short by a second
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        raise Stopped()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)


def say(obj):
    print(json.dumps(obj), flush=True)      # ASCII: a name that isn't UTF-8 stays whole (surrogateescape)


def full(path):
    """The path written out, its links as they are; a / at its end stays (names)."""
    end = "/" if path.endswith("/") else ""
    path = os.path.abspath(os.path.expanduser(path))
    return path if path == "/" else path + end


def names(roots, path):
    """The paths a backup may have it at, to be tried in turn: as it is written, and where it really is, since a backup
    holds a link as a link and nothing under it. Both, as a folder that is a link now may have been a folder then. The
    real one is told from the backed up folder (roots) it is in, which may itself be reached through a link
    (/home -> /var/home): restic has the path as it was given. A / at path's end: the folder a link leads to."""
    written = path.rstrip("/") or "/"
    up, name = os.path.split(written)
    where = os.path.realpath(written) if path.endswith("/") else os.path.join(os.path.realpath(up), name)
    for root in sorted(roots, key=len, reverse=True):
        if leftout.inside(where, os.path.realpath(root)):
            where = os.path.normpath(os.path.join(root, os.path.relpath(where, os.path.realpath(root))))
            break
    return list(dict.fromkeys([written, where]))


def roots_of(cfg, snaps):
    return set(cfg["path"]).union(*(s.get("paths") or [] for s in snaps))


def folder_at(reader, snapshot, paths):
    """(entries, path) of the first of paths that is a folder in the snapshot, or None."""
    for p in paths:
        entries = reader.entries(snapshot, p)
        if entries is not None:
            return entries, p
    return None


def node_at(reader, snapshot, paths):
    """(node, path) of the first of paths that the snapshot has, or None."""
    for p in paths:
        up, name = os.path.split(p)
        node = (reader.entries(snapshot, up) or {}).get(name)
        if node:
            return node, p
    return None


def moment(stamp):
    """restic's time (nanoseconds, an offset) as a datetime of this computer's time zone."""
    return datetime.datetime.fromisoformat(stamp).astimezone()


def local(stamp):
    return moment(stamp).strftime("%Y-%m-%dT%H:%M:%S")


def micros(stamp):
    epoch = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
    return (moment(stamp) - epoch) // datetime.timedelta(microseconds=1)


def reach(cfg):
    try:
        restic.reachable(cfg)
    except restic.Offline as e:
        raise RuntimeError("The backup can't be reached now: %s" % e) from None


def own(cfg):
    """This computer's snapshots, newest first. A reinstalled one has none of its own yet: its host
    name's then, as restic.latest_own takes."""
    snaps = restic.snapshots(cfg, "--no-lock")
    return kept.own(snaps) or sorted((s for s in snaps if s.get("hostname") == socket.gethostname()),
                                     key=lambda s: s["time"], reverse=True)


def holding(snaps, paths):
    """Those that may hold one of paths."""
    return [s for s in snaps if any(leftout.inside(path, p) or leftout.inside(p, path)
                                    for p in s.get("paths") or [] for path in paths)]


def or_error(fn, *args):
    """fn's answer, or the RuntimeError it raised: one snapshot that can't be read doesn't hide the others."""
    try:
        return fn(*args)
    except RuntimeError as e:
        return e


def find(reader, pool, snaps, paths):
    """{snapshot id: (node, its path) or the error}, the first of paths that a snapshot has."""
    out = {}
    for path in paths:
        for sid, one in find_one(reader, pool, snaps, path).items():
            if not isinstance(out.get(sid), tuple):
                out[sid] = one if isinstance(one, RuntimeError) else (one, path)
    return out


def find_one(reader, pool, snaps, path):
    """{snapshot id: node or the error}. All at once; when that fails, each on its own, so the rest are still found."""
    ids = [s["id"] for s in snaps]
    try:
        return reader.find(ids, path)
    except RuntimeError:
        out = {}
        for sid, one in zip(ids, pool.map(lambda sid: or_error(reader.find, [sid], path), ids)):
            out.update({sid: one} if isinstance(one, RuntimeError) else one)
        return out


def holds(node):
    """What an entry is, apart from its times, owner and inode: the same means the same content."""
    return (node["type"], node.get("size", 0), tuple(node.get("content") or ()), node.get("linktarget"))


def is_folder(reader, snaps, path, paths):
    """Whether path is a folder: as it is now, else as the newest snapshot that has it knew it. None: none has it."""
    if path.endswith("/"):
        return True
    if os.path.lexists(path):
        return os.path.isdir(path) and not os.path.islink(path)
    for s in snaps:
        got = or_error(node_at, reader, s["id"], paths)
        if isinstance(got, tuple):
            return got[0]["type"] == "dir"
    return None


def file_versions(reader, pool, snaps, path, paths):
    found = find(reader, pool, snaps, paths)
    for sid in [sid for sid, node in found.items() if isinstance(node, RuntimeError)]:
        yield {"unread": found.pop(sid)}
    have = [(s, found[s["id"]][0]) for s in snaps if s["id"] in found and found[s["id"]][0]["type"] in ("file", "symlink")]

    def times(node):
        return node["mtime"], node.get("ctime"), node.get("inode")

    def shape(node):
        return node["type"], node.get("size", 0), node.get("linktarget")
    # Only the times differ: the same file touched or restored, or one whose program keeps its size and time (a
    # VeraCrypt volume). Their folder's tree says what each holds
    unsure = {}
    for (a, x), (b, y) in zip(have, have[1:]):
        if shape(x) == shape(y) and times(x) != times(y):
            unsure[a["id"]] = unsure[b["id"]] = None
    ids = list(unsure)
    for sid, got in zip(ids, pool.map(lambda sid: or_error(node_at, reader, sid, [found[sid][1]]), ids)):
        unsure[sid] = got[0] if isinstance(got, tuple) else None

    def same(a, b):
        (s, x), (t, y) = a, b
        if shape(x) != shape(y) or times(x) == times(y):
            return shape(x) == shape(y)
        p, q = unsure.get(s["id"]), unsure.get(t["id"])
        # Not found in its folder's tree: shown, as a version too many loses nothing
        return bool(p and q) and holds(p) == holds(q)
    try:
        st = os.lstat(path)
    except OSError:
        st = None
    last = None
    for one in have:
        if last is None or not same(last, one):
            s, node = one
            yield {"version": {"snapshot": s["id"], "time": local(s["time"]), "kind": KINDS[node["type"]],
                               "size": node.get("size", 0), "items": None, "modified": local(node["mtime"]),
                               "current": bool(st) and stat.S_ISREG(st.st_mode) and st.st_size == node.get("size", 0)
                               and st.st_mtime_ns // 1000 == micros(node["mtime"])}}
        last = one


def folder_versions(reader, pool, snaps, path, paths):
    """Each as it is known: the first comes after one look, however many snapshots there are."""
    last = None
    looks = pool.map(lambda s: or_error(folder_at, reader, s["id"], paths), snaps)

    def deep(older, newer):
        # Not to be told apart: shown, as a version too many loses nothing
        return or_error(reader.differ, older, newer) is not False
    for i, (s, got) in enumerate(zip(snaps, looks), 1):
        if isinstance(got, RuntimeError):
            yield {"unread": got}
        elif got is not None:
            entries, at = got
            here = {n: holds(e) for n, e in entries.items()}
            trees_ = {n: e.get("subtree") for n, e in entries.items()}
            if last is None or here != last[1] or (trees_ != last[2] and deep((s["id"], at), last[0])):
                yield {"version": {"snapshot": s["id"], "time": local(s["time"]), "kind": "dir", "size": None,
                                   "items": len(entries), "modified": None, "current": False}}
            last = ((s["id"], at), here, trees_)
        yield {"looked": i, "of": len(snaps)}


def look(cfg, path, tell):
    """The versions of path, each given to tell as --json prints them."""
    reach(cfg)
    cfg = trees.session(cfg)
    snaps = own(cfg)
    paths = names(roots_of(cfg, snaps), path)
    snaps, reader, n, unread = holding(snaps, paths), trees.Reader(cfg), 0, []
    tell({"looked": 0, "of": len(snaps), "linked": path.endswith("/") and os.path.islink(path.rstrip("/"))})
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        try:
            folder = is_folder(reader, snaps, path, paths) if snaps else None
            # What is there now first; when no backup has it so, the other: a file that was a folder before
            ways = [folder_versions, file_versions] if folder else [file_versions, folder_versions]
            for look_as in [] if not snaps else ways[:1] if path.endswith("/") else ways:
                unread = []
                for line in look_as(reader, pool, snaps, path, paths):
                    if "unread" in line:
                        unread.append(line["unread"])
                        continue
                    n += "version" in line
                    tell(line)
                if n or folder is None:
                    break
            if unread and len(unread) == len(snaps):
                raise unread[0]
        except BaseException:
            reader.stop()                   # before the pool is waited for: its restics would run on to their end
            pool.shutdown(cancel_futures=True)
            raise
    tell({"done": True, "versions": n, "snapshots": len(snaps), "unread": len(unread),
          "left_out": leftout.reason(cfg, paths[-1])})


def contents(cfg, snapshot, path):
    """What the folder had in the snapshot: [{name, path, kind, size, modified, here}], here: there is one now."""
    reach(cfg)
    reader = trees.Reader(trees.session(cfg))
    try:
        got = folder_at(reader, snapshot, names(cfg["path"], path.rstrip("/") + "/"))
    except BaseException:
        reader.stop()
        raise
    if got is None:
        raise RuntimeError("That backup has no folder %s" % path)
    return [{"name": name, "path": os.path.join(path, name), "kind": KINDS[e["type"]], "size": e.get("size", 0),
             "modified": local(e["mtime"]), "here": os.path.lexists(os.path.join(path, name))}
            for name, e in sorted(got[0].items()) if e["type"] in KINDS]


def dated(name, when, is_dir):
    """"report (2026-12-10 21.10).pdf": sorts by time, and no region's separators that a name can't have. A long name is
    cut to leave room for the date."""
    stem, suffix = (name, "") if is_dir else os.path.splitext(name)
    if stem.endswith(".tar"):
        stem, suffix = stem[:-4], ".tar" + suffix
    if len(os.fsencode(suffix)) > 32:       # no ending, only a dot in a long name
        stem, suffix = stem + suffix, ""
    end = " (%s)%s" % (when, suffix)
    raw, room = os.fsencode(stem), NAME_MAX - len(os.fsencode(end))
    if len(raw) > room:
        # Not through half a character; a name that isn't UTF-8 anyway is cut by its bytes
        cut = raw[:room]
        while cut and raw[len(cut)] & 0xC0 == 0x80:
            cut = cut[:-1]
        stem = os.fsdecode(cut)
    return stem + end


def free(folder, name, when, is_dir):
    """The version's own name when it is free there, else with the backup's date, else numbered too."""
    if not os.path.lexists(os.path.join(folder, name)):
        return name
    for n in range(1, 1000):
        candidate = dated(name, when if n == 1 else "%s, %d" % (when, n), is_dir)
        if not os.path.lexists(os.path.join(folder, candidate)):
            return candidate
    raise RuntimeError("Too many named %s in %s" % (name, folder))


def fetch(cfg, snapshot, path, into=None, progress=None):
    """The path as the snapshot had it, into the folder (its own by default, made again if it is gone). Returns the
    path it got."""
    here, base = os.path.split(path.rstrip("/"))
    if not base:
        raise RuntimeError("One file or folder at a time: / can't be brought back whole")
    reach(cfg)
    cfg = trees.session(cfg)
    snaps = [s for s in restic.snapshots(cfg, "--no-lock") if s["id"].startswith(snapshot)]
    if len(snaps) != 1:
        raise RuntimeError("No backup %s (nightdrive backup snapshots lists them)" % snapshot)
    # Taken from where that backup has it, put where it was asked for
    paths = names(roots_of(cfg, snaps), path)
    if len(paths) > 1:
        reader = trees.Reader(cfg)
        paths = [p for p in paths for got in [node_at(reader, snaps[0]["id"], [p])]
                 if got and (got[0]["type"] == "dir" or not path.endswith("/"))]
        if not paths:
            raise RuntimeError("That backup has no %s" % path)
    up, name = os.path.split(paths[0])
    folder, to, new = into or here, None, []
    gone = folder
    while not os.path.lexists(gone):        # the folders made here go again if it doesn't come
        new.append(gone)
        gone = os.path.dirname(gone)
    try:
        os.makedirs(folder, exist_ok=True)
        part = tempfile.mkdtemp(dir=folder, prefix=".restoring-", suffix=".part")
    except OSError as e:
        raise RuntimeError("Nothing can be restored into %s: %s" % (folder, e.strerror)) from None

    def on_line(line):
        try:
            msg = json.loads(line)
        except ValueError:
            return
        if progress and isinstance(msg, dict) and msg.get("message_type") == "status":
            progress(msg.get("bytes_restored", 0), msg.get("total_bytes", 0))
    try:
        code, err = restic.streamed(cfg, ["restore", "--json", "--no-lock", "%s:%s" % (snapshot, up), "--target", part,
                                          "--include", "/" + trees.escape(name)], on_line)
        if code:
            raise RuntimeError("restic restore: %s" % (restic.last_error(err) or "exit %d" % code))
        # restic gives the part the folder's own mode, which may be read-only
        os.chmod(part, stat.S_IRWXU)
        got = os.path.join(part, name)
        if not os.path.lexists(got):
            raise RuntimeError("That backup has no %s" % path)
        is_dir = os.path.isdir(got) and not os.path.islink(got)
        when = moment(snaps[0]["time"]).strftime("%Y-%m-%d %H.%M")
        mode = stat.S_IMODE(os.lstat(got).st_mode)
        if is_dir and not mode & stat.S_IWUSR:
            os.chmod(got, mode | stat.S_IRWXU)  # a folder moves to another parent only while it can be written to
        # The name is looked for at the end of a restore that may have taken minutes: another (a second call of
        # Claude's, an app, a sync) may take it meanwhile, so it is taken only if still free, else the next one
        for _ in range(100):
            place = os.path.join(folder, free(folder, base, when, is_dir))
            if put(got, place):
                break
        else:
            raise RuntimeError("No free name for %s in %s" % (base, folder))
        if is_dir and not mode & stat.S_IWUSR:
            os.chmod(place, mode)
        to = place
        return to
    finally:
        remove(part)
        for d in new if to is None else []:
            try:
                os.rmdir(d)
            except OSError:
                break


RENAME_NOREPLACE = 1
_libc = None


def put(src, dst):
    """src renamed to dst only while nothing is at dst: True, or False when something is (os.rename would replace a
    file there). renameat2's RENAME_NOREPLACE; where it isn't (an old kernel, a file system without it) a file is
    linked and unlinked, which fails the same way, and a folder renamed, which fails over anything but an empty one."""
    global _libc
    try:
        if _libc is None:
            _libc = ctypes.CDLL(None, use_errno=True)
        fn = _libc.renameat2
    except (OSError, AttributeError):
        fn = None
    if fn is not None:
        at = -100      # AT_FDCWD
        if fn(at, os.fsencode(src), at, os.fsencode(dst), RENAME_NOREPLACE) == 0:
            return True
        err = ctypes.get_errno()
        if err == errno.EEXIST:
            return False
        if err not in (errno.ENOSYS, errno.EINVAL, errno.ENOTSUP):
            raise OSError(err, os.strerror(err), dst)
    if os.path.isdir(src) and not os.path.islink(src):
        if os.path.lexists(dst):
            return False
        os.rename(src, dst)
        return True
    try:
        os.link(src, dst, follow_symlinks=False)
    except FileExistsError:
        return False
    except OSError:             # no hard links there (exFAT): as before, a rename once the name is seen free
        if os.path.lexists(dst):
            return False
        os.rename(src, dst)
        return True
    os.unlink(src)
    return True


def remove(part):
    """The part gone, read-only folders in it too."""
    for root, dirs, _ in os.walk(part):
        for d in [root] + [os.path.join(root, d) for d in dirs]:
            if not os.path.islink(d):
                try:
                    os.chmod(d, stat.S_IRWXU)
                except OSError:
                    pass
    shutil.rmtree(part, ignore_errors=True)


def size(n):
    import cli          # here: it imports this file
    return cli.size(n)


def print_version(line):
    v = line.get("version")
    if v:
        print("%s  %s  %s%s" % (v["snapshot"][:8], v["time"].replace("T", " "),
                                "%d items" % v["items"] if v["kind"] == "dir" else size(v["size"]),
                                "  (as it is now)" if v["current"] else ""), flush=True)
    elif line.get("done"):
        if line["unread"]:
            print("%d of the %d backups couldn't be read." % (line["unread"], line["snapshots"]), file=sys.stderr)
        if not line["versions"]:
            print("No backup holds it%s." % (": " + line["left_out"] if line["left_out"] else ""))


def stoppable(fn):
    watch_stop()
    try:
        return fn()
    except Stopped:
        return 130


def cmd_versions(a, cfg):
    path = full(a.path)
    if not a.at:
        return stoppable(lambda: look(cfg, path, say if a.json else print_version)) or 0

    def show():
        rows = contents(cfg, a.at, path)
        if a.json:
            say({"entries": rows})
            return
        for e in rows:
            print("%s  %9s  %s%s" % (e["modified"].replace("T", " "), "" if e["kind"] == "dir" else size(e["size"]),
                                     printable(e["name"]) + ("/" if e["kind"] == "dir" else ""),
                                     "" if e["here"] else "  (not here now)"))
    return stoppable(show) or 0


def printable(name):
    return os.fsencode(name).decode("utf-8", "replace")


def cmd_fetch(a, cfg):
    def go():
        made = fetch(cfg, a.snapshot, full(a.path), a.into and (full(a.into).rstrip("/") or "/"),
                     (lambda done, total: say({"restored": done, "total": total})) if a.json else None)
        if a.json:
            say({"made": made})
        else:
            print("Restored %s" % printable(made))
    return stoppable(go) or 0


def add_commands(sub, need_cfg):
    v = sub.add_parser("versions", help="a file's or folder's earlier versions, newest first")
    v.add_argument("path")
    v.add_argument("--at", metavar="SNAPSHOT", help="what the folder had in this backup")
    v.add_argument("--json", action="store_true", help="an object a line, as they are found")
    v.set_defaults(fn=lambda a: cmd_versions(a, need_cfg()))
    f = sub.add_parser("fetch", help="one file or folder back from a backup, beside the present one")
    f.add_argument("snapshot", help="its id, as versions gives it")
    f.add_argument("path")
    f.add_argument("--into", help="another folder than its own")
    f.add_argument("--json", action="store_true")
    f.set_defaults(fn=lambda a: cmd_fetch(a, need_cfg()))


if __name__ == "__main__":
    sys.exit("Run it as: nightdrive backup versions PATH")
