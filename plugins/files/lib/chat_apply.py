"""The user's yes to what Files' Claude proposed (chat_offer.py, #5154), run by the window as Files' own change
(cli.py offer-accept, through Ops.qml), so its toast's Undo and ⌘Z take it back as one (offer-back). Claude never
reaches this: it can only write the proposal.

Each change is claimed first under the conversation's lock, so a second press or a proposal replaced meanwhile makes
nothing twice. Then it is made only while the disk is as the card showed it: the same file (device, inode, size and
modified time; a folder's device and inode) in the same folder, resolved, so one changed, moved, replaced or reached
through a link put there since is left alone, and the card says why. Nothing is ever written over: a move or rename
is renameat2's RENAME_NOREPLACE (an existing name fails it, also one that came in the moment between), a new folder
mkdir. A move stays on its disk. The trash is Files' own, which puts back.

A conversion (#5169) is convert.py's, one picture after another with a progress line each, so a long one shows in the
card and its toast and the toast's Stop ends it between pictures. One that fails is named and the rest go on. An
original that was to go once converted goes right after its own new file is written and opens, never when it
wasn't made. Undo removes the new files (only while each is the one made) and puts the originals back.

What an accept made (a folder, a file moved, renamed or converted; not the trash) is a card in the conversation
(claude_chat.added, #5471), by its new path: many are their folders instead, as a card each would fill the pane."""

import errno
import json
import os
from pathlib import Path

import chat_offer
import convert
from chat_guard import files_rules
import fsops
import trash
import trash_signal
from files_chat import ChatError
from fsops import Refused, rename_noreplace

CARDS_MOST = 6          # cards of an accept's own things; past this, the files' folders instead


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


def converted(item, done):
    try:
        made = convert.convert(item["path"], item["format"], item.get("most"))
    except convert.Failed as e:
        raise Refused(str(e)) from None
    done["converted"].append([made["path"], made["fp"]])


def waited(item, made_now):
    """Why an original that goes once converted can't go yet; "" when its new file is there and opens"""
    if item["after"] not in made_now and chat_offer.state(item["oid"], item["after"]) != "accepted":
        return f"kept, as its {Path(item['made']).name} isn't made"
    return convert.opens(item["made"]) and f"kept, as its {Path(item['made']).name} doesn't open"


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
    if action == "convert":
        converted(item, done)
        return
    if action == "trash" and "after" in item:
        why = waited(item, done["made_now"])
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


def order(items):
    """In the proposal's order, but an original that goes once converted right after its conversion"""
    return sorted(items, key=lambda i: (i["after"], 1) if "after" in i else (i["n"], 0))


def accept(oid, which, report=None):
    """{made, failed: [{n, from, why}], moved, made_folders, trashed, converted, undo}: what was made of the
    proposal's changes which (all that wait, or their n comma-separated), in order. report(done, total, name) before
    each picture converted"""
    try:
        items = chat_offer.claim(oid, which)
    except ChatError as e:
        raise Refused(str(e)) from None
    if not items:
        raise Refused("That proposal has been answered already, or Claude replaced it.")
    done = {"moved": [], "made": [], "trashed": [], "converted": [], "made_now": set()}
    results, failed = {}, []
    pictures, tried = sum(i["action"] == "convert" for i in items), 0
    try:
        for item in order(items):
            if fsops.stopping():
                break
            if item["action"] == "convert":
                if report:
                    report(tried, pictures, Path(item["path"]).name)
                tried += 1          # a failed one counts too, or the bar would never reach its end
            try:
                one(dict(item, oid=oid), done)
                results[item["n"]] = ("accepted", "")
                done["made_now"].add(item["n"])
            except Exception as e:      # noqa: BLE001  (any: the claim is given back below, and the rest goes on)
                why = str(e) if isinstance(e, Refused) else (getattr(e, "strerror", None) or str(e))
                results[item["n"]] = ("open", why)
                failed.append({"n": item["n"], "from": item.get("from", ""), "why": why})
    finally:
        # What wasn't reached (a signal, an error above) waits again rather than staying claimed for good
        for item in items:
            results.setdefault(item["n"], ("open", "stopped before it" if fsops.stopping() else "not made: try again"))
        chat_offer.settle(oid, results)
    done.pop("made_now")
    told([i for i in order(items) if results[i["n"]][0] == "accepted"], done)
    accepted = sum(r[0] == "accepted" for r in results.values())
    out = {"accepted": accepted, "failed": failed, "moved": done["moved"], "made": done["made"],
           "trashed": done["trashed"], "converted": [c[0] for c in done["converted"]]}
    if fsops.stopping():
        out["stopped"] = True
    if failed:
        f = failed[0]
        out["error"] = (f"Not made: {f['from']} ({f['why']})" if not out["accepted"] else
                        f"Made {out['accepted']}, not {len(failed)}: {f['from']} ({f['why']})")
    if done["moved"] or done["made"] or done["trashed"] or done["converted"]:
        out["undo"] = ["offer-back", json.dumps(done, ensure_ascii=True)]
    return out


def made_things(items, done):
    """[(path, its name)] of what the accepted items made, in their order: a folder proposed, a file where it went"""
    converted = iter(c[0] for c in done["converted"])
    out = []
    for item in items:
        if item["action"] == "mkdir":
            out.append((item["path"], True))
        elif item["action"] == "convert":
            out.append((next(converted, ""), False))
        elif item["action"] != "trash":
            out.append((item["to"], False))
    out = [(p, d) for p, d in out if p]
    if len(out) > CARDS_MOST:
        out = [(p if d else os.path.dirname(p), True) for p, d in out]
    seen = set()
    return [(p, Path(p).name) for p, _ in out if not (p in seen or seen.add(p))]


def told(items, done):
    """Their cards in the conversation; only a card, so nothing here fails the accept"""
    things = made_things(items, done)
    if not things:
        return
    try:
        import files_chat
        files_chat.claude_chat.added(files_chat.KEY, things)
    except Exception:       # noqa: BLE001  (the changes are made, and the accept says so)
        pass


def back(step):
    """offer-accept undone: the trashed put back, the moved moved back (the last first), the pictures converted
    removed while each is the one made, the folders made removed while they are empty. {moved, restored, removed,
    left: [names not taken back]}"""
    done = json.loads(step)
    restored = trash.restore(done.get("trashed", []))
    moved = fsops.move_back(done.get("moved", []))
    left = restored["left"] + moved["left"]
    removed = []
    for path, fp in done.get("converted", []):
        try:
            gone = convert.remove(path, fp)
        except OSError:
            gone = False
        if gone:
            removed.append(path)
        else:
            left.append(Path(path).name)
    for folder in reversed(done.get("made", [])):
        try:
            os.rmdir(folder)
        except FileNotFoundError:
            pass
        except OSError:
            left.append(Path(folder).name)
    return {"moved": moved["moved"], "restored": restored["restored"], "removed": removed, "left": left}
