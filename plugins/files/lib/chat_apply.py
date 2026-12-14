"""The user's yes to what Files' Claude proposed (chat_offer.py, #5154), run by the window as Files' own change
(cli.py offer-accept, through Ops.qml), so its toast's Undo and ⌘Z take it back as one (offer-back). Claude never
reaches this: it can only write the proposal.

Each change is claimed first under the conversation's lock, so a second press or a proposal replaced meanwhile makes
nothing twice. Then it is made only while the disk is as the card showed it: the same file (device, inode, size and
modified time; a folder's device and inode) in the same folder, resolved, so one changed, moved, replaced or reached
through a link put there since is left alone, and the card says why. Nothing is ever written over: a move or rename
is renameat2's RENAME_NOREPLACE (an existing name fails it, also one that came in the moment between), a new folder
mkdir. A move stays on its disk. The trash is Files' own, which puts back."""

import ctypes
import errno
import json
import os
from pathlib import Path

import chat_offer
from chat_guard import files_rules
import fsops
import trash
import trash_signal
from files_chat import ChatError
from fsops import Refused

AT_FDCWD = -100
RENAME_NOREPLACE = 1
_libc = ctypes.CDLL(None, use_errno=True)


def rename_noreplace(src, dst):
    """src to dst, never over what is at dst"""
    fn = getattr(_libc, "renameat2", None)
    if fn is not None:
        if fn(AT_FDCWD, os.fsencode(src), AT_FDCWD, os.fsencode(dst), RENAME_NOREPLACE) == 0:
            return
        err = ctypes.get_errno()
        if err not in (errno.EINVAL, errno.ENOSYS):     # a disk without it (some network ones): checked by hand
            raise OSError(err, os.strerror(err), str(src))
    if os.path.lexists(dst):
        raise OSError(errno.EEXIST, os.strerror(errno.EEXIST), str(dst))
    os.rename(src, dst)


def unchanged(item):
    """Why the path isn't as the card showed it; "" when it is"""
    fp, path = item["fp"], Path(item["path"])
    try:
        if str(path.parent.resolve(strict=True)) != fp["parent"]:
            return "its folder isn't where it was (a link or a move since)"
        st = path.lstat()
    except OSError:
        return "it isn't there any more"
    if (st.st_dev, st.st_ino) != (fp["dev"], fp["ino"]):
        return "another file has its name now"
    if fp["kind"] == "file" and (st.st_size, st.st_mtime_ns) != (fp["size"], fp["mtime"]):
        return "it has changed since"
    # A folder: what is in it, as the card counted it (a file saved into it since would go along unseen)
    if fp["kind"] == "folder" and "files" in item and files_rules.count(path)[0] != item["files"]:
        return "what is in it has changed since"
    return ""


def make_folder(path, made):
    """A folder a move goes into, made when it isn't there yet: one level, its own folder must exist"""
    if os.path.isdir(path) and not os.path.islink(path):
        return
    if os.path.lexists(path):
        raise Refused(f"{Path(path).name} isn't a folder any more")
    os.mkdir(path)
    made.append(path)


def one(item, done):
    """Makes one change, adding what it did to done; Refused with why it wasn't made"""
    action = item["action"]
    if action == "mkdir":
        if str(Path(item["path"]).parent.resolve()) != item["fp"]["parent"]:
            raise Refused("its folder isn't where it was")
        if os.path.lexists(item["path"]):
            raise Refused("a folder or file by that name is there now")
        make_folder(item["path"], done["made"])
        return
    why = unchanged(item)
    if why:
        raise Refused(why)
    if action == "trash":
        result = trash.trash([item["path"]])
        if result.get("error"):
            raise Refused(result["error"])
        trash_signal.told([item["path"]], result)
        done["trashed"] += result["trashed"]
        return
    if item.get("makes"):
        make_folder(item["makes"], done["made"])
    try:
        rename_noreplace(item["path"], item["to"])
    except OSError as e:
        if e.errno == errno.EEXIST or e.errno == errno.ENOTEMPTY:
            raise Refused(f"{Path(item['to']).name} is there now: nothing is written over") from None
        if e.errno == errno.EXDEV:
            raise Refused("that is on another disk: move it in Files") from None
        raise Refused(e.strerror or str(e)) from None
    done["moved"].append([item["to"], item["path"]])


def accept(oid, which):
    """{made, failed: [{n, from, why}], moved, made_folders, trashed, undo}: what was made of the proposal's change n,
    or all that wait, in order"""
    try:
        items = chat_offer.claim(oid, which)
    except ChatError as e:
        raise Refused(str(e)) from None
    if not items:
        raise Refused("That proposal has been answered already, or Claude replaced it.")
    done = {"moved": [], "made": [], "trashed": []}
    results, failed = {}, []
    try:
        for item in sorted(items, key=lambda i: i["n"]):
            try:
                one(item, done)
                results[item["n"]] = ("accepted", "")
            except Exception as e:      # noqa: BLE001  (any: the claim is given back below, and the rest goes on)
                why = str(e) if isinstance(e, Refused) else (getattr(e, "strerror", None) or str(e))
                results[item["n"]] = ("open", why)
                failed.append({"n": item["n"], "from": item.get("from", ""), "why": why})
    finally:
        # What wasn't reached (a signal, an error above) waits again rather than staying claimed for good
        for item in items:
            results.setdefault(item["n"], ("open", "not made: try again"))
        chat_offer.settle(oid, results)
    out = {"accepted": len(items) - len(failed), "failed": failed, "moved": done["moved"], "made": done["made"],
           "trashed": done["trashed"]}
    if failed:
        f = failed[0]
        out["error"] = (f"Not made: {f['from']} ({f['why']})" if not out["accepted"] else
                        f"Made {out['accepted']}, not {len(failed)}: {f['from']} ({f['why']})")
    if done["moved"] or done["made"] or done["trashed"]:
        out["undo"] = ["offer-back", json.dumps(done, ensure_ascii=True)]
    return out


def back(step):
    """offer-accept undone: the trashed put back, the moved moved back (the last first), the folders made removed
    while they are empty. {moved, restored, left: [names not taken back]}"""
    done = json.loads(step)
    restored = trash.restore(done.get("trashed", []))
    moved = fsops.move_back(done.get("moved", []))
    left = restored["left"] + moved["left"]
    for folder in reversed(done.get("made", [])):
        try:
            os.rmdir(folder)
        except FileNotFoundError:
            pass
        except OSError:
            left.append(Path(folder).name)
    return {"moved": moved["moved"], "restored": restored["restored"], "left": left}
