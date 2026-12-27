"""Files' Previous versions (#5042): what `nightdrive backup versions` and `fetch` (config/backup/lib/versions.py) say,
for the window, and a version brought back with Undo. cli.py's version-* commands run these.

- A version restored goes beside the present one, with its backup's date in its name, or to its own place when nothing
  is there. Undo trashes it.
- Replacing the present one (--replace) fetches beside it first, so a connection lost on the way changes nothing, and
  only then trades the two: the present one goes to the trash. Undo trades them back.
- One looked at goes into the window's slot (members.py), gone with it, read-only.
"""
import hashlib, json, os, signal, subprocess
from pathlib import Path

import fsops, members, peek, trash
from fsops import Refused

NIGHTDRIVE = Path(__file__).resolve().parents[3] / "bin/nightdrive"
PREVIEW_MAX = 200 * 2**20        # a larger file isn't fetched for a look: it comes over the network into memory


def command(*args):
    return [str(NIGHTDRIVE), "backup", *args]


def become(*args):
    """This process is the backup's command from here on: its lines and its SIGTERM are the window's own."""
    os.execv(command()[0], command(*args))


def fetch(snapshot, path, into=None, report=None):
    """The version's path once it is here; None when stopped (SIGTERM), which leaves nothing behind."""
    stopped, proc = [], [None]

    def stop(*_):
        stopped.append(True)
        if proc[0]:
            proc[0].terminate()
    before = signal.signal(signal.SIGTERM, stop)
    try:
        p = proc[0] = subprocess.Popen(command("fetch", "--json", *(["--into", str(into)] if into else []), "--", snapshot, path),
                                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if stopped:                        # it came before there was anything to stop
            p.terminate()
        made = None
        for line in p.stdout:
            d = json.loads(line)
            made = d.get("made", made)
            if report and d.get("total"):
                report(d["restored"], d["total"], os.path.basename(path))
        err = p.stderr.read().strip()
        p.wait()
    finally:
        signal.signal(signal.SIGTERM, before)
    if made:
        return made                        # whole and in its place, even when Stop came just then
    if stopped:
        return None
    raise Refused(err.splitlines()[-1] if err else "The version didn't come from the backup.")


def restore(snapshot, path, replace=False, report=None):
    """{made: [path]}, replaced and inode: the trash's id and the inode of the one it took the place of; error when it only got beside it."""
    if replace and os.path.lexists(path):
        trash._refuse_kept(Path(path))     # asked before anything is fetched
    if report:
        report(0, 1, os.path.basename(path))   # the first seconds go to finding it: the row says so at once
    made = fetch(snapshot, path, None, report)
    if not made:
        return {"made": [], "stopped": True}
    if not replace or made == path:
        return {"made": [made]}
    beside = f"The version is beside it as {os.path.basename(made)}."
    try:
        item = trash.trash_one(path)
    except (OSError, Refused) as e:
        return {"made": [made], "error": f"{e} {beside}"}
    try:
        if os.path.lexists(path):          # its app saved it again this very moment
            raise OSError("it was written again meanwhile")
        fsops.shift(made, path)
    except (OSError, Refused) as e:
        trash.restore([item])
        return {"made": [made], "error": f"Not replaced ({getattr(e, 'strerror', None) or e}). {beside}"}
    return {"made": [path], "replaced": item, "inode": trash._parts(item)[1].lstat().st_ino}


def back(path, item, inode):
    """The undo of a replace: the version to the trash, the one it replaced back. Only while that one is in the trash:
    once it has been emptied another file may have its name there, and the version is then all there is."""
    gone = Refused(f"Not undone: the {os.path.basename(path)} from before isn't in the trash any more.")
    try:
        info, held = trash._parts(item)
        if held.lstat().st_ino != inode or trash.read_info(info)[0] != path:
            raise gone
    except OSError:
        raise gone
    version = trash.trash_one(path) if os.path.lexists(path) else None
    out = trash.restore([item])
    if out["left"] and version:
        trash.restore([version])
    return out


def look(snapshot, path, slot, size=0, long=False):
    """What the big preview shows of a version, as peek.peek gives it; path names the version, file the copy here."""
    if not members.SLOT.match(slot or ""):
        raise Refused("No slot for the preview.")
    if size > PREVIEW_MAX:
        raise Refused(f"Larger than {PREVIEW_MAX // 2**20} MB: restore it to look at it.")
    slot_dir = members.runtime_dir() / slot
    d = slot_dir / hashlib.sha1(f"{snapshot}\0{path}".encode("utf-8", "surrogateescape")).hexdigest()[:20]
    f = d / os.path.basename(path)
    if not os.path.lexists(f):
        members._prune(slot_dir)
        d.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not fetch(snapshot, path, d):
            raise Refused("Stopped.")
        if not f.is_symlink():
            os.chmod(f, 0o400)
    if f.is_symlink():                     # the link itself, not what it points to now
        st = f.lstat()
        seen = {"type": "", "kind": f"Link to {os.readlink(f)}", "size": st.st_size, "dir": False,
                "modified": peek.iso(st.st_mtime), "executable": False}
    else:
        seen = peek.peek(f, long)
    return dict(seen, path=f"{snapshot}:{path}", name=f.name, file=str(f))
