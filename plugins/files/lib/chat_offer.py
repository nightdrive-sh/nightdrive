"""What Files' own Claude proposes (files_chat.py, #5154): moves, renames, new folders, trash and pictures converted
(#5169), together as one plan (files_propose). Nothing here changes a file: a proposal is a file the window shows as
a card (app/FileOfferCard.qml), and the user's press there makes it (chat_apply.py), with Files' own changes, so
Files' Undo takes it back.

A file's name or text can be anyone's words, so assume that one has talked Claude over. Then it can only fill such a
card, and the card tells what is true of the disk, not what Claude says of it: each path is one this conversation was
given (chat_read.known), and its kind, size and where it goes are read here, by the rules of Claude's own file tools
(files_rules: the folders Claude can use, nothing hidden, nothing in mail, notes, projects or a git repository, not
home's own folders). Its fingerprint (device, inode, size, modified) is kept: a file changed, moved or replaced after
the proposal isn't touched, and nothing is ever written over (chat_apply.py).

A conversion is Files' own fixed converter (convert.py) with only a format and a size to choose. One whose new name is
taken is shown skipped, not refused, as a folder of 24 HEICs with one JPG already there is the usual case. A trash of a
file the same plan converts waits for it (after: the conversion's n): the original goes only once its new file is
written and opens, and not at all when the conversion is skipped or dropped."""

import os
import secrets
import stat
import time
import unicodedata
from pathlib import Path

import chat_guard
import chat_read
import convert as converter
import files_chat
from chat_guard import files_rules, rule
from files_chat import ChatError

MOST = 200            # changes in a proposal
OPEN = 10             # proposals waiting at once: the oldest goes
ACTIONS = ("move", "rename", "mkdir", "trash", "convert")
INVISIBLE = ("Cc", "Cf", "Zl", "Zp", "Co", "Cn")


def fingerprint(path):
    st = path.lstat()
    return {"dev": st.st_dev, "ino": st.st_ino, "size": st.st_size, "mtime": st.st_mtime_ns,
            "kind": "link" if stat.S_ISLNK(st.st_mode) else "folder" if stat.S_ISDIR(st.st_mode) else "file",
            "parent": str(path.parent.resolve())}


def spelled(text):
    """Characters that hide or reorder text (bidi controls, zero-width ones) spelled out, so a card can't show one name
    for another, as confirm.py's cards do"""
    return "".join(f"\\u{ord(c):04x}" if unicodedata.category(c) in INVISIBLE else c for c in text)


def shown(path):
    try:
        return spelled(files_rules.shown(Path(path)))
    except ValueError:
        return spelled(str(path))


def plain(name, arg):
    """A new name Claude gives: none that hides or reorders its text"""
    if any(unicodedata.category(c) in INVISIBLE for c in name):
        raise ChatError(f"{spelled(arg)} has an invisible or text-reordering character in it")
    return name


def source(arg, doing):
    """An existing path a change takes: given in this conversation, and Claude's to change by the rules"""
    path = rule(files_rules.checked, str(arg), moving=True, doing=doing)
    if not chat_read.known(path) and not chat_read.known(chat_guard.absolute(arg)):
        raise ChatError(f"{arg} isn't a path files_list, files_find, files_read or files_here gave in this conversation")
    fp = fingerprint(path)
    item = {"path": str(path), "from": shown(path), "kind": fp["kind"], "fp": fp}
    if fp["kind"] == "folder":
        item["files"] = files_rules.count(path)[0]
    elif fp["kind"] == "file":
        item["size"] = fp["size"]
    return item


def free(target):
    if os.path.lexists(target):
        raise ChatError(f"{shown(target)} exists already: nothing is written over. Pick another name, or ask the user")


def move(c):
    item = source(c.get("path"), "move anything out of there")
    into, makes = rule(files_rules.destination, str(c.get("into") or ""))
    if makes:
        plain(into.name, str(c.get("into")))
    target = into / Path(item["path"]).name
    if Path(item["path"]).parent.resolve() == into:
        raise ChatError(f"{item['from']} is in {shown(into)} already")
    if item["kind"] == "folder" and (into == Path(item["path"]) or Path(item["path"]) in into.parents):
        raise ChatError(f"{item['from']} can't go inside itself")
    free(target)
    return dict(item, to=str(target), to_shown=shown(target), **({"makes": str(into)} if makes else {}))


def rename(c):
    item = source(c.get("path"), "rename anything there")
    name = plain(rule(files_rules.valid_name, str(c.get("name") or "")), str(c.get("name") or ""))
    target = Path(item["path"]).parent / name
    if name == Path(item["path"]).name:
        raise ChatError(f"{item['from']} has that name already")
    free(target)
    return dict(item, to=str(target), to_shown=shown(target))


def mkdir(c):
    path, makes = rule(files_rules.destination, str(c.get("path") or ""), new=True)
    plain(path.name, str(c.get("path")))
    return {"path": str(path), "from": shown(path), "kind": "folder", "makes": str(path),
            "fp": {"parent": str(path.parent)}}


def trash(c):
    return source(c.get("path"), "move anything there to the trash")


def convert(c):
    item = source(c.get("path"), "convert anything there")
    to = str(c.get("to") or "").lower().lstrip(".")
    to = "jpg" if to == "jpeg" else to
    most = c.get("most")
    if most is not None and (not isinstance(most, int) or not converter.MOST[0] <= most <= converter.MOST[1]):
        raise ChatError(f"most is the longer side in pixels, {converter.MOST[0]}–{converter.MOST[1]}")
    why = "it is a folder" if item["kind"] != "file" else converter.can(item["path"], to) or converter.ready()
    if why:
        raise ChatError(f"{item['from']} can't be converted: {why}")
    target = converter.target(item["path"], to)
    item.update(to=str(target), to_shown=shown(target), format=to, **({"most": most} if most else {}))
    if os.path.lexists(target):
        item.update(state="skipped", why=f"{target.name} is there already: nothing is written over")
    return item


def expand(changes):
    """A change with paths (several moves into one folder, several to the trash) as one change each"""
    out = []
    for c in changes:
        if isinstance(c, dict) and isinstance(c.get("paths"), list) and c.get("action") in ("move", "trash", "convert"):
            out += [dict({k: v for k, v in c.items() if k != "paths"}, path=p) for p in c["paths"]]
        else:
            out.append(c)
    return out


def propose(args):
    changes = args.get("changes")
    if not isinstance(changes, list) or not changes:
        raise ChatError("Give the changes")
    changes = expand(changes)
    if len(changes) > MOST:
        raise ChatError(f"At most {MOST} changes in one proposal: propose the rest after the user has answered")
    trashes = files_chat.rights().get("delete") != "no"
    items = []
    for n, c in enumerate(changes):
        if not isinstance(c, dict) or c.get("action") not in ACTIONS:
            raise ChatError(f"Change {n + 1}: action is move, rename, mkdir, trash or convert")
        if c["action"] == "trash" and not trashes:
            raise ChatError("Settings › Claude › Access › Apps and files keeps the trash from you: propose none. "
                            "Nothing proposed.")
        try:
            item = {"move": move, "rename": rename, "mkdir": mkdir, "trash": trash, "convert": convert}[c["action"]](c)
        except ChatError as error:
            raise ChatError(f"Change {n + 1}: {str(error).rstrip('.')}. Nothing proposed.") from None
        item.update(n=n, action=c["action"], state=item.get("state", "open"))
        items.append(item)
    after(items)
    if not any(i["state"] == "open" for i in items):
        raise ChatError("Every new name is taken already: nothing is written over. Nothing proposed.")
    taken = [i["path"] for i in items if i["action"] != "mkdir" and "after" not in i]
    targets = [i.get("to") or i["path"] for i in items if i["action"] != "trash"]
    made = {i["path"] for i in items if i["action"] == "mkdir"}
    if len(set(taken)) < len(taken) or len(set(targets) - made) < len([t for t in targets if t not in made]):
        raise ChatError("A path is changed twice, or two changes end at one name: give each once. Nothing proposed.")
    with files_chat.alone():
        oid = put({"items": items}, str(args.get("replaces") or ""))
    out = {"proposal": oid, "changes": len(items),
           "note": "Nothing has been changed: the user sees each change in a card and accepts it, or not."}
    skipped = [{"n": i["n"], "from": i["from"], "why": i["why"]} for i in items if i["state"] == "skipped"]
    return dict(out, skipped=skipped) if skipped else out


def after(items):
    """A trash of a file this plan converts waits for that conversion (its n), and is skipped with it"""
    converts = {i["path"]: i for i in items if i["action"] == "convert"}
    for i in items:
        c = converts.get(i["path"]) if i["action"] == "trash" else None
        if c is None:
            continue
        i.update(after=c["n"], made=c["to"])
        if c["state"] == "skipped":
            i.update(state="skipped", why=f"kept, as its {Path(c['to']).name} wasn't made")


def put(offer, replaces=""):
    """The proposal among those that wait, in the place of the one it replaces. With files_chat.alone()"""
    offers = files_chat.load("offers").get("offers", [])
    if replaces and not any(o["id"] == replaces and o["state"] == "open" for o in offers):
        raise ChatError(f"No proposal {replaces!r} waits: the user has answered it, or it isn't there. Propose without replaces.")
    if any(o["id"] == replaces and any(i["state"] == "accepting" for i in o["items"]) for o in offers):
        raise ChatError("The user is accepting that proposal now: propose without replaces, after files_here shows what was made.")
    for o in offers:
        if o["id"] == replaces:
            o["state"] = "replaced"
    offer.update(id=secrets.token_hex(4), state="open", made=int(time.time()))
    offers.append(offer)
    # The oldest that wait go, but not one being accepted now: its results come back to it (settle)
    waiting = [o for o in offers if o["state"] == "open" and not any(i["state"] == "accepting" for i in o["items"])]
    for o in waiting[:-OPEN]:
        o["state"] = "dropped"
    files_chat.store("offers", {"offers": [o if o["state"] == "open" else brief(o) for o in offers[-50:]]})
    return offer["id"]


def brief(o):
    """An answered proposal as Claude is told of it: what became of each change"""
    return {"id": o["id"], "state": o["state"], "made": o["made"],
            "items": [{k: i.get(k) for k in ("n", "action", "from", "to_shown", "state", "why", "after")
                       if i.get(k) is not None}
                      for i in o.get("items", [])]}


def summary():
    return [brief(o) for o in files_chat.load("offers").get("offers", [])]


def window():
    with files_chat.alone():
        return {"offers": [o for o in files_chat.load("offers").get("offers", []) if o["state"] == "open"]}


def close(offers, hit):
    """A proposal none of whose changes waits any more: answered, kept in brief"""
    if all(i["state"] not in ("open", "accepting") for i in hit["items"]):
        hit["state"] = "accepted" if any(i["state"] == "accepted" for i in hit["items"]) else "dropped"
        offers[offers.index(hit)] = brief(hit)


def chosen(item, which):
    """which: "all", or the changes' n, comma-separated (a conversion with its original's trash)"""
    return which == "all" or str(item["n"]) in which.split(",")


def state(oid, n):
    """What became of change n of the proposal: open, accepted… ("" when it isn't there)"""
    with files_chat.alone():
        for o in files_chat.load("offers").get("offers", []):
            if o["id"] == oid:
                return next((i["state"] for i in o.get("items", []) if i.get("n") == n), "")
    return ""


def claim(oid, which):
    """The window's Accept: the changes that still wait in a proposal that still waits, marked accepting, so a second
    press, or Claude's replaces meanwhile, makes nothing twice. [] when none is left"""
    with files_chat.alone():
        offers = files_chat.load("offers").get("offers", [])
        hit = next((o for o in offers if o["id"] == oid and o["state"] == "open"), None)
        found = [] if hit is None else [i for i in hit["items"] if i["state"] == "open" and chosen(i, which)]
        for i in found:
            i["state"] = "accepting"
        files_chat.store("offers", {"offers": offers})
        return [dict(i) for i in found]


def settle(oid, results):
    """What became of the claimed changes: {n: (state, why)}, accepted or open again with why"""
    with files_chat.alone():
        offers = files_chat.load("offers").get("offers", [])
        hit = next((o for o in offers if o["id"] == oid and o.get("state") == "open"), None)
        if hit is None:
            return
        for i in hit["items"]:
            if i["n"] in results and i["state"] == "accepting":
                i["state"], why = results[i["n"]]
                if why:
                    i["why"] = why
                else:
                    i.pop("why", None)
        close(offers, hit)
        files_chat.store("offers", {"offers": offers})


def drop(oid, which):
    """The user's No to one change (its n) or to all that wait: nothing on the disk changes"""
    with files_chat.alone():
        offers = files_chat.load("offers").get("offers", [])
        hit = next((o for o in offers if o["id"] == oid and o["state"] == "open"), None)
        found = [] if hit is None else [i for i in hit["items"] if i["state"] == "open" and chosen(i, which)]
        # An original that was to go once converted stays when its conversion is dropped
        gone = {i["n"] for i in found if i["action"] == "convert"}
        if hit:
            found += [i for i in hit["items"] if i["state"] == "open" and i.get("after") in gone and i not in found]
        for i in found:
            i["state"] = "dropped"
        if found:
            close(offers, hit)
            files_chat.store("offers", {"offers": offers})
    return {"settled": bool(found)}
