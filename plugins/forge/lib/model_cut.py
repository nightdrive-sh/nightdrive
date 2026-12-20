"""Claude beside the models proposes a cut (#5496): a print in two by a plane (cut.py), a model too big for the bed in
halves that fit, or a part in two colours, each half a print of its own with its material, in a group named for the
whole, the whole itself to the trash. As every proposal of Claude's (model_offer.py), nothing is made until the user's
press: the card shows the cut on the model (its halves drawn apart, in two tints) and each half as cut here, not as
Claude tells it, and accept makes them only if the print is still the one Claude looked at, sized, turned and mirrored
as it was."""
import hashlib
import json
import os

import choices
import cut
import groups
import library
import mesh
import model_chat
import model_offer
import slicer
import split
from model_chat import ChatError

SHAPE = ("sha256", "model", "down", "scale", "mirror")      # what the cut was of: changed, the halves would be others


def picture_path(d, args):
    key = json.dumps([d.get(k) for k in SHAPE] + [args.get("axis"), args.get("at"), args.get("down")])
    return os.path.join(library.cache(), "cut-%s.png" % hashlib.sha256(key.encode()).hexdigest()[:24])


def propose(cid, s, args):
    if s["key"].startswith(model_chat.FILES):
        raise ChatError("Files are cut once they are in the library: propose adding them first. Nothing proposed.")
    n = args.get("model")
    if not isinstance(n, int) or not 1 <= n <= len(s["items"]):
        raise ChatError("model is the n of one of them, 1 to %d" % len(s["items"]))
    item = s["items"][n - 1]
    p = model_chat.same(library.load(os.path.join(library.root(), item["print"])), item)
    d = p.data
    axis, down = args.get("axis"), args.get("down")
    try:
        if down is not None and down not in choices.SIDES:
            raise cut.CutError("down is a side of the file: %s" % ", ".join(choices.SIDES))
        parts = cut.planned(args.get("parts"), axis if axis in cut.AXES else "z", d["material"])
        model, _ = cut.frame(p, down)
        halves = cut.cut_mesh(model, axis, args.get("at"))
        name = groups.clean(args.get("group") or d.get("group") or d["name"])
    except (cut.CutError, split.SplitError, mesh.ModelError, library.LibraryError) as e:   # a plate, a broken file too
        raise ChatError("%s. Nothing proposed." % e) from None
    found = cut.facts(halves, axis, slicer.bed(d["printer"]))
    path = picture_path(d, args)
    cut.picture(halves, axis, path)
    there = groups.find(name)
    at = round(float(args["at"]), 2)
    offer = {"kind": "cut", "axis": axis, "at": at, "down": down, "picture": path,
             "size_mm": [round(float(x), 1) for x in model.size()],
             "items": [{**part, **half, "copies": d.get("copies", 1)} for part, half in zip(parts, found, strict=True)],
             "why": str(args.get("why") or "").strip()[:model_offer.WHY],
             "source": {"print": p.id, "since": item["since"], "name": d["name"], **{k: d.get(k) for k in SHAPE}},
             "group": {"name": there["name"] if there else name, "joins": bool(there)}}
    with model_chat.alone(cid):
        oid = model_offer.put(cid, offer, str(args.get("replaces") or ""))
    left = [x["name"] for x in offer["items"] if not x["fits"]]
    return {"proposal": oid, "parts": [{k: x[k] for k in ("name", "side", "size_mm", "fits", "material")} for x in offer["items"]],
            "note": "Nothing has changed: the user sees the card, with the cut on the model, and accepts it, or not. "
                    "Accepting makes the two prints and puts %s in the trash, from where it can be restored." % d["name"]
                    + (" %s doesn't fit the bed: Forge would make it smaller. To fit, propose another cut with replaces."
                       % " and ".join(left) if left else "")}


def accept(cid, offer):
    """The cut made, if the print is still as Claude looked at it. Called by model_offer.accept with the proposal
    claimed, which opens it again on an error"""
    src = offer["source"]
    try:
        p = model_chat.same(library.load(os.path.join(library.root(), src["print"])), src)
    except library.LibraryError:
        raise ChatError("%s isn't in the library any more" % src["name"]) from None
    if any(p.data.get(k) != src[k] for k in SHAPE):
        raise ChatError("%s has changed since Claude looked at it: ask again" % src["name"])
    g = offer["group"]
    if g["joins"] and not groups.find(g["name"]):
        raise ChatError("The group %s isn't there any more: ask Claude again" % g["name"])
    try:
        done = cut.make(p, offer["axis"], offer["at"], [{"name": i["name"], "material": i["material"]} for i in offer["items"]],
                        g["name"], offer.get("down"))
    except cut.CutError as e:
        raise ChatError(str(e)) from None
    return done, done["notes"]


def summary(o):
    """What model_offer.summary tells Claude of a cut proposal"""
    return {"id": o["id"], "state": o["state"], "cut": o["source"]["name"], "axis": o["axis"], "at_mm": o["at"],
            "parts": ["%s (%s, %s)" % (i["name"], i["side"], i["material"]) for i in o["items"]], "group": o["group"]["name"]}
