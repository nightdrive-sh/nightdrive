"""`nightdrive backup versions` and `fetch` (#5042): one file's or folder's earlier versions in this computer's
snapshots, and one of them brought back. Files' Previous versions is a window over these (plugins/files/lib/versions.py).

    nightdrive backup versions PATH [--json]            the backups that hold it, newest first
    nightdrive backup versions PATH --at SNAPSHOT       what the folder had in that one
    nightdrive backup fetch SNAPSHOT PATH [--into FOLDER] [--json]

A version is shown when it differs from the one after it, at the newest backup that still had it so. A file's: its size
and time tell, and where only its times differ, what it holds. A folder's: anything under it.

--json is a JSON object a line, as they are found, since the repository may be far away: {"looked", "of"} and
{"version": {snapshot, time, kind, size, items, modified, current}}, last {"done", "versions", "snapshots", "left_out"}.
current: the file is the same now. left_out: why the backups don't hold the path (leftout.py), or null.

fetch never writes over anything: where the name is taken, the version goes beside with its backup's date in its name.
It is restored under a hidden name in the folder first, so one cut short leaves nothing that looks whole.
"""
import concurrent.futures
import datetime
import json
import os
import shutil
import signal
import stat
import sys
import tempfile

import kept
import leftout
import restic
import trees

# restic runs at a time over a folder's snapshots: each is an ssh connection of its own (a Storage Box takes 10)
AT_ONCE = 4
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
    return os.path.abspath(os.path.expanduser(path))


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


def holding(cfg, path):
    """This computer's snapshots that may hold path, newest first."""
    return [s for s in kept.own(restic.snapshots(cfg, "--no-lock"))
            if any(leftout.inside(path, p) or leftout.inside(p, path) for p in s.get("paths") or [])]


def holds(node):
    """What an entry is, apart from its times, owner and inode: the same means the same content."""
    return (node["type"], node.get("size", 0), tuple(node.get("content") or ()), node.get("linktarget"))


def is_folder(reader, snaps, path):
    """Whether path is a folder: as it is now, else as the newest snapshot that has it knew it. None: none has it."""
    if os.path.lexists(path):
        return os.path.isdir(path) and not os.path.islink(path)
    up, name = os.path.split(path)
    for s in snaps:
        node = (reader.entries(s["id"], up) or {}).get(name)
        if node:
            return node["type"] == "dir"
    return None


def file_versions(reader, pool, snaps, path):
    found = reader.find([s["id"] for s in snaps], path)
    have = [(s, found[s["id"]]) for s in snaps if s["id"] in found and found[s["id"]]["type"] in ("file", "symlink")]
    up, name = os.path.split(path)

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
    for sid, entries in zip(ids, pool.map(lambda sid: reader.entries(sid, up), ids)):
        unsure[sid] = (entries or {}).get(name)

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


def folder_versions(reader, pool, snaps, path):
    """Each as it is known: the first comes after one look, however many snapshots there are."""
    last = None
    looks = pool.map(lambda s: reader.entries(s["id"], path), snaps)
    for i, (s, entries) in enumerate(zip(snaps, looks), 1):
        if entries is not None:
            here = {n: holds(e) for n, e in entries.items()}
            trees_ = {n: e.get("subtree") for n, e in entries.items()}
            if last is None or here != last[1] or (trees_ != last[2] and reader.differ(s["id"], last[0], path)):
                yield {"version": {"snapshot": s["id"], "time": local(s["time"]), "kind": "dir", "size": None,
                                   "items": len(entries), "modified": None, "current": False}}
            last = (s["id"], here, trees_)
        yield {"looked": i, "of": len(snaps)}


def look(cfg, path, tell):
    """The versions of path, each given to tell as --json prints them."""
    reach(cfg)
    cfg = trees.session(cfg)
    snaps, reader, n = holding(cfg, path), trees.Reader(cfg), 0
    tell({"looked": 0, "of": len(snaps)})
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        try:
            folder = is_folder(reader, snaps, path) if snaps else None
            if folder is not None:
                for line in (folder_versions if folder else file_versions)(reader, pool, snaps, path):
                    n += "version" in line
                    tell(line)
        except BaseException:
            reader.stop()                   # before the pool is waited for: its restics would run on to their end
            pool.shutdown(cancel_futures=True)
            raise
    tell({"done": True, "versions": n, "snapshots": len(snaps), "left_out": leftout.reason(cfg, path)})


def contents(cfg, snapshot, path):
    """What the folder had in the snapshot: [{name, path, kind, size, modified, here}], here: there is one now."""
    reach(cfg)
    reader = trees.Reader(trees.session(cfg))
    try:
        entries = reader.entries(snapshot, path)
    except BaseException:
        reader.stop()
        raise
    if entries is None:
        raise RuntimeError("That backup has no folder %s" % path)
    return [{"name": name, "path": os.path.join(path, name), "kind": KINDS[e["type"]], "size": e.get("size", 0),
             "modified": local(e["mtime"]), "here": os.path.lexists(os.path.join(path, name))}
            for name, e in sorted(entries.items()) if e["type"] in KINDS]


def dated(name, when, is_dir):
    """"report (2026-12-10 21.10).pdf": sorts by time, and no region's separators that a name can't have."""
    stem, suffix = (name, "") if is_dir else os.path.splitext(name)
    if stem.endswith(".tar"):
        stem, suffix = stem[:-4], ".tar" + suffix
    return "%s (%s)%s" % (stem, when, suffix)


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
    up, name = os.path.split(path)
    if not name:
        raise RuntimeError("One file or folder at a time: / can't be brought back whole")
    reach(cfg)
    cfg = trees.session(cfg)
    when = [s["time"] for s in restic.snapshots(cfg, "--no-lock") if s["id"].startswith(snapshot)]
    if len(when) != 1:
        raise RuntimeError("No backup %s (nightdrive backup snapshots lists them)" % snapshot)
    folder, to, new = into or up, None, []
    gone = folder
    while not os.path.lexists(gone):        # the folders made here go again if it doesn't come
        new.append(gone)
        gone = os.path.dirname(gone)
    os.makedirs(folder, exist_ok=True)
    part = tempfile.mkdtemp(dir=folder, prefix=".restoring-", suffix=".part")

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
        place = os.path.join(folder, free(folder, name, moment(when[0]).strftime("%Y-%m-%d %H.%M"), is_dir))
        mode = stat.S_IMODE(os.lstat(got).st_mode)
        if is_dir and not mode & stat.S_IWUSR:
            os.chmod(got, mode | stat.S_IRWXU)  # a folder moves to another parent only while it can be written to
            os.rename(got, place)
            os.chmod(place, mode)
        else:
            os.rename(got, place)
        to = place
        return to
    finally:
        remove(part)
        for d in new if to is None else []:
            try:
                os.rmdir(d)
            except OSError:
                break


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
        made = fetch(cfg, a.snapshot, full(a.path), a.into and full(a.into),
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
