"""Claude beside the models proposes a split (#5490): a print's separate pieces as prints of their own, named as the user
would call them ("Base", "Key cap" ×4), in a group named for the whole, the whole itself to the trash (split.py). As
every proposal of Claude's (model_offer.py), nothing is made until the user's press: the card shows the parts as read
here, from the print's own file, not as Claude tells them, and accept makes them only if the print and its pieces are
still the ones Claude looked at."""
import os

import groups
import library
import model_chat
import model_offer
import split
from model_chat import ChatError


def kinds_of(p):
    """The print's pieces, by kind, as split lists them"""
    try:
        return split.look(p)["kinds"]
    except split.SplitError as e:
        raise ChatError(str(e)) from None


def propose(cid, s, args):
    if s["key"].startswith(model_chat.FILES):
        raise ChatError("Files are split once they are in the library: propose adding them first. Nothing proposed.")
    n = args.get("model")
    if not isinstance(n, int) or not 1 <= n <= len(s["items"]):
        raise ChatError("model is the n of one of them, 1 to %d" % len(s["items"]))
    item = s["items"][n - 1]
    p = model_chat.same(library.load(os.path.join(library.root(), item["print"])), item)
    d = p.data
    found = kinds_of(p)
    try:
        parts = split.planned(found, args.get("parts"))
        name = groups.clean(args.get("group") or d.get("group") or d["name"])
    except (split.SplitError, library.LibraryError) as e:
        raise ChatError("%s. Nothing proposed." % e) from None
    there = groups.find(name)
    out = []
    for part in parts:
        ks = [found[k - 1] for k in part["kinds"]]
        one = len(ks) == 1
        out.append({"name": part["name"], "kinds": part["kinds"],
                    "copies": ks[0]["count"] * d.get("copies", 1) if one else d.get("copies", 1),
                    "pieces": sum(k["count"] for k in ks), "size_mm": ks[0]["size_mm"] if one else None})
    offer = {"kind": "split", "items": out, "why": str(args.get("why") or "").strip()[:model_offer.WHY],
             "source": {"print": p.id, "since": item["since"], "name": d["name"], "sha256": d.get("sha256"),
                        "model": d["model"], "kinds": [[k["count"], k["size_mm"]] for k in found]},
             "group": {"name": there["name"] if there else name, "joins": bool(there)}}
    with model_chat.alone(cid):
        oid = model_offer.put(cid, offer, str(args.get("replaces") or ""))
    return {"proposal": oid, "note": "Nothing has changed: the user sees the card and accepts it, or not. Accepting makes "
                                     "the parts and puts %s in the trash, from where it can be restored." % d["name"]}


def accept(cid, offer):
    """The split made, if the print and its pieces are still those Claude looked at. Called by model_offer.accept with
    the proposal claimed, which opens it again on an error"""
    src = offer["source"]
    try:
        p = model_chat.same(library.load(os.path.join(library.root(), src["print"])), src)
    except library.LibraryError:
        raise ChatError("%s isn't in the library any more" % src["name"]) from None
    if p.data.get("sha256") != src["sha256"] or p.data["model"] != src["model"] \
            or [[k["count"], k["size_mm"]] for k in kinds_of(p)] != src["kinds"]:
        raise ChatError("%s has changed since Claude looked at it: ask again" % src["name"])
    g = offer["group"]
    if g["joins"] and not groups.find(g["name"]):
        raise ChatError("The group %s isn't there any more: ask Claude again" % g["name"])
    try:
        done = split.make(p, [{"name": i["name"], "kinds": i["kinds"]} for i in offer["items"]], g["name"])
    except split.SplitError as e:
        raise ChatError(str(e)) from None
    notes = ["%s: only %d fit on the bed" % (x["name"], x["copies"])
             for x, i in zip(done["prints"], offer["items"]) if x["copies"] < i["copies"]]
    return done, notes


def summary(o):
    """What model_offer.summary tells Claude of a split proposal"""
    return {"id": o["id"], "state": o["state"], "split": o["source"]["name"],
            "parts": ["%s ×%d" % (i["name"], i["copies"]) for i in o["items"]], "group": o["group"]["name"]}
