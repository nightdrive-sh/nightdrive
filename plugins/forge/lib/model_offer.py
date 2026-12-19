"""What Claude beside the models proposes (#5403, model_chat.py): materials, infill, supports, the side down and copies
for the prints talked about, several of them on one plate, or the files dropped there added with them. Nothing here
prints, and nothing changes while Claude proposes: a proposal is a card in the window (ChoiceCard.qml), and the user's
one press runs accept, which writes the choices into the library as the page would (prepare.choose: no slicing, and
never the printer), or adds the files as `add` does (prepare.add, with #4788's limits), and opens the page.

A model's name or a 3MF may have been written to talk Claude over, so the card shows what accept will do, read here,
not what Claude says of it: each change's value now and after, checked as the page checks a choice. A print is the one
the conversation began with (model_chat.since), and a file is the one Claude looked at (its sha256), or nothing is done."""
import os
import secrets
import time

import choices
import groups
import library
import model_chat
import prepare
import slicer
from model_chat import ChatError

FIELDS = ("material", "infill", "supports", "down", "copies")
OPEN = 5                # proposals waiting at once: the oldest goes
WHY = 300               # characters of a change's why
SAID = {"material": "Material", "infill": "Infill", "supports": "Supports", "down": "Way up", "copies": "Copies"}


def now_of(d):
    """Its choices as a proposal's are given (None: Forge's own), and what Forge's own come to now"""
    c = choices.now(d)
    return {"material": d["material"], "infill": d.get("infill"), "supports": d.get("supports"), "down": d.get("down"),
            "copies": d["copies"], "infill_now": c["infill_now"], "supports_now": c["supports_now"], "group": d.get("group") or ""}


def checked(field, value, most):
    """A proposed value as the page would take it, or a line for Claude"""
    if field == "material":
        if value not in slicer.materials():
            raise ChatError("material is one of %s" % ", ".join(slicer.materials()))
        return value
    if field == "copies":
        if not isinstance(value, int) or not 1 <= value <= most:
            raise ChatError("copies from 1 to %d fit on the bed that way" % most)
        return value
    try:
        return getattr(choices, field)(value)
    except choices.ChoiceError as e:
        raise ChatError(str(e)) from None


def item_of(cid, s, change, files):
    n = change.get("model")
    if not isinstance(n, int) or not 1 <= n <= len(s["items"]):
        raise ChatError("model is the n of one of them, 1 to %d" % len(s["items"]))
    subject = s["items"][n - 1]
    if files:
        import model_look
        found = model_look.study(cid, subject)
        d = {"material": found["material"], "copies": found["copies"], "max_copies": found["max_copies"]}
        item = {"n": n, "name": s["names"][n - 1], "file": subject["file"], "sha256": found["sha256"],
                "was": {"material": found["material"], "infill": None, "supports": None, "down": None, "copies": 1,
                        "infill_now": found["infill_percent"]["now"], "supports_now": found["supports"]["now"] == "on"}}
        # The same file added before: accepting changes that print (prepare.add gives it), and the card says so
        there = library.same_source(found["sha256"])
        if there:
            d = there.data
            item.update(existing=d["name"], print=there.id, was=now_of(d))
    else:
        p = model_chat.same(library.load(os.path.join(library.root(), subject["print"])), subject)
        d = p.data
        item = {"n": n, "name": d["name"], "print": p.id, "since": subject["since"], "was": now_of(d)}
        if d.get("parts") and any(change.get(f) is not None for f in FIELDS if f != "material"):
            raise ChatError("%s is a plate of several models: only its material can be changed" % d["name"])
    return item, d


def most_copies(cid, s, item, d, down):
    """How many fit with the side down it will have: the one it has, that side's, or Forge's own way's. Near enough:
    Forge may lay it a little otherwise, and accept gives as many as then fit (apply)"""
    if down == item["was"]["down"]:
        return d["max_copies"]
    import model_look
    if "print" in item:
        found = model_look.shaped(cid, d, os.path.join(library.root(), item["print"], "source", d["model"]),
                                  slicer.bed(d["printer"]))
        own = found["own_way_max_copies"]
    else:
        found = model_look.study(cid, s["items"][item["n"] - 1])
        own = found["max_copies"]               # a file's facts are of Forge's own way
    return own if down is None else next(w["max_copies"] for w in found["ways_down"] if w["side"] == down)


def propose(cid, s, args):
    files = s["key"].startswith(model_chat.FILES)
    changes = args.get("changes")
    if not isinstance(changes, list) or not 1 <= len(changes) <= len(s["items"]):
        raise ChatError("Give 1 to %d changes, one a model" % len(s["items"]))
    items = []
    group = args.get("group")
    if group is not None and not isinstance(group, str):
        raise ChatError("group is the whole's name")
    for c in changes:
        if not isinstance(c, dict):
            raise ChatError("Each change is an object: model, and what changes")
        try:
            item, d = item_of(cid, s, c, files)
            if any(i["n"] == item["n"] for i in items):
                raise ChatError("%s is in it twice: give it once" % item["name"])
            item["to"] = {}
            fresh = files and "existing" not in item         # a file to add: all it is given, as it has nothing yet
            for f in ("material", "infill", "supports", "down"):
                if f in c and c[f] is not None:
                    v = checked(f, c[f], 0)
                    if fresh or v != item["was"][f]:
                        item["to"][f] = v
            if c.get("copies") is not None:
                v = checked("copies", c["copies"], most_copies(cid, s, item, d, item["to"].get("down", item["was"]["down"])))
                if fresh or v != item["was"]["copies"]:
                    item["to"]["copies"] = v
            if not item["to"] and not fresh and not group_news(group, item):
                raise ChatError("it is so already")
        except ChatError as e:
            raise ChatError("Model %s: %s. Nothing proposed." % (c.get("model"), e)) from None
        item["why"] = str(c.get("why") or "").strip()[:WHY]
        items.append(item)
    if group:
        group = grouped(group, items)
    plate = args.get("together")
    if plate is not None:
        if files or len(s["items"]) < 2:
            raise ChatError("together is for two or more prints of the library: add the files first")
        if not isinstance(plate, dict) or plate.get("material") not in slicer.materials():
            raise ChatError("together gives the plate's material: %s" % ", ".join(slicer.materials()))
        # All the conversation's prints, not only those with changes
        plate = {"material": plate["material"], "why": str(plate.get("why") or "").strip()[:WHY],
                 "prints": [{"print": i["print"], "since": i["since"]} for i in s["items"]], "names": s["names"]}
    with model_chat.alone(cid):
        oid = put(cid, {"kind": "files" if files else "models", "items": items, "together": plate, "group": group},
                  str(args.get("replaces") or ""))
    return {"proposal": oid, "note": "Nothing has changed: the user sees the card and accepts it, or not. They still print "
                                     "it themselves."}


def group_news(group, item):
    """Whether putting it in the group changes something: a print that isn't in it yet"""
    return bool(group) and not groups.same(item["was"].get("group") or "", group)


def grouped(name, items):
    """The group a proposal's prints go in (#5456): {name, joins}. A new group is for two or more parts of one whole, so
    one part alone gets none; one part may join a group the library has. An existing group's spelling is kept."""
    try:
        name = groups.clean(name)
    except library.LibraryError as e:
        raise ChatError(str(e)) from None
    there = groups.find(name)
    # Distinct prints: two dropped files of the same contents are one print once added
    if not there and len({i.get("print") or i.get("sha256") for i in items}) < 2:
        raise ChatError("a new group is for two or more parts of one whole: one part alone gets no group (or give the "
                        "name of a group it joins, of forge_model_look's groups). Nothing proposed.")
    return {"name": there["name"] if there else name, "joins": bool(there)}


def put(cid, offer, replaces=""):
    """Among those that wait, in the place of the one it replaces. With model_chat.alone()"""
    offers = model_chat.load(cid, "offers").get("offers", [])
    if replaces and not any(o["id"] == replaces and o["state"] == "open" for o in offers):
        raise ChatError("No proposal %r waits: the user has answered it. Propose without replaces." % replaces)
    for o in offers:
        if o["id"] == replaces:
            o["state"] = "replaced"
    offer.update(id=secrets.token_hex(4), state="open", made=int(time.time()))
    offers.append(offer)
    for o in [o for o in offers if o["state"] == "open"][:-OPEN]:
        o["state"] = "dropped"
    model_chat.store(cid, "offers", {"offers": offers[-30:]})
    return offer["id"]


def summary(cid):
    """Claude's proposals so far, and what the user did with each"""
    import model_split
    return [model_split.summary(o) if o.get("kind") == "split" else
            {"id": o["id"], "state": o["state"], "models": [i["name"] for i in o["items"]], "changes": [i["to"] for i in o["items"]],
             "together": o.get("together"), "group": (o.get("group") or {}).get("name")} for o in model_chat.load(cid, "offers").get("offers", [])]


def waiting(cid):
    with model_chat.alone(cid):
        return {"offers": [o for o in model_chat.load(cid, "offers").get("offers", []) if o["state"] == "open"]}


def settle(cid, oid, was, state):
    """The proposal from one state to another, if it is still in the first: False when another answer came first"""
    with model_chat.alone(cid):
        offers = model_chat.load(cid, "offers").get("offers", [])
        hit = next((o for o in offers if o["id"] == oid and o["state"] == was), None)
        if hit:
            hit["state"] = state
            model_chat.store(cid, "offers", {"offers": offers})
        return hit


def drop(cid, oid):
    return {"dropped": bool(settle(cid, oid, "open", "dropped"))}


def accept(cid, oid):
    """The user's press: each change made, and the page to open. Claimed first (accepting), so a second press or a
    replacing proposal meanwhile makes nothing twice; open again when it fails before anything was made"""
    offer = settle(cid, oid, "open", "accepting")
    if not offer:
        raise ChatError("That proposal isn't waiting any more")
    if offer.get("kind") == "split":
        return accept_split(cid, oid, offer)
    made, ids, left, notes, new = [], [], [], [], []
    try:
        g = offer.get("group")
        if g and g["joins"] and not groups.find(g["name"]):
            # Renamed or taken apart since Claude proposed it: the part would make a group of one under the old name
            raise ChatError("The group %s isn't there any more: ask Claude again" % g["name"])
        key = model_chat.subject(cid)["key"]
        for item in offer["items"]:
            pid, note, fresh = apply(item, key)
            made.append(item["name"])
            ids.append(pid)
            new += [pid] if fresh else []
            notes += [note] if note else []
        opened = ids[0] if len(ids) == 1 else None
        if offer.get("group"):              # the group was checked for before anything was made, above
            groups.put([library.load(os.path.join(library.root(), pid)) for pid in ids], offer["group"]["name"])
        if offer.get("together"):
            import together
            plate, fresh, left = together.make([model_chat.same(library.load(os.path.join(library.root(), i["print"])), i)
                                         for i in offer["together"]["prints"]], offer["together"]["material"])
            opened = plate.id
            new += [plate.id] if fresh else []
    except BaseException as e:
        # Open again, to be accepted once what failed is put right: what was made is made again the same (a print's
        # choices, a file that is in the library by then, the same plate), never twice
        settle(cid, oid, "accepting", "open")
        # What was added before it failed stays added, and the retry finds it there (not new): its card now
        told(cid, new)
        if made and isinstance(e, Exception):
            raise ChatError("%s changed, then: %s" % (", ".join(made), e)) from None
        raise
    settle(cid, oid, "accepting", "accepted")
    told(cid, new)
    return {"accepted": oid, "prints": ids, "open": opened, "left": [x["name"] for x in left],
            "notes": notes}


def accept_split(cid, oid, offer):
    """A split (model_split.py): its parts made and the whole in the trash, or nothing and the proposal open again"""
    import model_split
    try:
        done, notes = model_split.accept(cid, offer)
    except BaseException:
        settle(cid, oid, "accepting", "open")
        raise
    settle(cid, oid, "accepting", "accepted")
    ids = [x["id"] for x in done["prints"]]
    told(cid, ids)
    return {"accepted": oid, "prints": ids, "open": None, "left": [], "notes": notes,
            "split": {"group": done["group"], "trashed": done["trashed"], "was": done["was"]}}


def told(cid, pids):
    """The prints the accept added (files, a plate), a card each in the conversation where it was proposed (#5469):
    the thread shows them by their id with the library's picture, size and time"""
    if not pids:
        return
    try:
        named = [(pid, library.load(os.path.join(library.root(), pid)).data["name"]) for pid in pids]
        model_chat.claude_chat.added(model_chat.subject(cid)["key"], named)
    except Exception:       # noqa: BLE001  (only the card: the prints are added, and the accept said so)
        pass


def apply(item, key):
    """One change into the library: the print's choices, or the file added with them. (its id, a line when fewer
    copies fit than were proposed, whether it is new to the library). A file new to the library keeps the key of the
    conversation that added it (model_chat.TALKED): its page resumes that one while it has none of its own (#5475)"""
    to = item["to"]
    if "file" in item:
        if not os.path.isfile(item["file"]) or library.digest(item["file"]) != item["sha256"]:
            raise ChatError("%s changed since Claude looked at it: nothing of it was added" % os.path.basename(item["file"]))
        p, new = prepare.add(item["file"])          # the print it is already, if it was added meanwhile or before
    else:
        p, new = model_chat.same(library.load(os.path.join(library.root(), item["print"])), item), False
    with p.locked():
        chosen = {f: ("auto" if to[f] is None else to[f]) for f in ("infill", "supports", "down") if f in to}
        prepare.choose(p, to.get("material"), None, None, **chosen)
        # After the turn: Forge may lay it a little otherwise than the way Claude was shown, and fewer fit
        note = "" if "file" not in item or new else "%s was in the library already: its settings changed" % p.data["name"]
        if "copies" in to:
            prepare.choose(p, None, min(to["copies"], p.data["max_copies"]))
            if to["copies"] > p.data["max_copies"]:
                note = "%s: only %d fit that way" % (p.data["name"], p.data["max_copies"])
        p.data["slice"] = None              # sliced again on its page, with what is on show
        if "file" in item and new:
            p.data[model_chat.TALKED] = key
        p.save()
    return p.id, note, new
