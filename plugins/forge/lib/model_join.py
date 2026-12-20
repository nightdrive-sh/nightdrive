"""Claude beside the models proposes a join (#5495): prints talked about as one model and one print (join.py), a
split's parts back as the whole, or parts glued to print as one, the prints themselves to the trash. As every proposal
of Claude's (model_offer.py), nothing is made until the user's press: the card shows what join.py reads of them, and
accept makes it only if they are still the prints Claude looked at."""
import os

import join
import library
import model_chat
import model_offer
from model_chat import ChatError


def chosen(s, ns):
    if s["key"].startswith(model_chat.FILES):
        raise ChatError("Files are joined once they are in the library: propose adding them first. Nothing proposed.")
    if not isinstance(ns, list) or len(set(ns)) < 2:
        raise ChatError("models: two or more n of forge_model_look's items. Nothing proposed.")
    if not all(isinstance(n, int) and 1 <= n <= len(s["items"]) for n in ns):
        raise ChatError("models are n of the items, 1 to %d. Nothing proposed." % len(s["items"]))
    items = [s["items"][n - 1] for n in dict.fromkeys(ns)]
    try:
        return items, [model_chat.same(library.load(os.path.join(library.root(), i["print"])), i) for i in items]
    except library.LibraryError:
        raise ChatError("One of them isn't in the library any more. Nothing proposed.") from None


def propose(cid, s, args):
    items, prints = chosen(s, args.get("models"))
    try:
        seen = join.look(prints)
    except join.JoinError as e:
        raise ChatError("%s. Nothing proposed." % e) from None
    name = " ".join(str(args.get("name") or "").split())[:join.split.NAME] or seen["name"]
    material = args.get("material")
    if material is None and len(seen["materials"]) > 1:
        raise ChatError("They are in %s: give material, the one for them all. Nothing proposed."
                        % ", ".join(seen["materials"]))
    import materials
    if material is not None and material not in materials.ids():
        raise ChatError("no such material: %s (there are %s). Nothing proposed." % (material, ", ".join(materials.ids())))
    offer = {"kind": "join", "name": name, "back": seen["back"], "in_place": seen["in_place"], "in_group": seen["group"],
             "material": material or seen["materials"][0], "why": str(args.get("why") or "").strip()[:model_offer.WHY],
             "items": [{"name": p.data["name"], "print": p.id, "since": i["since"], "sha256": p.data.get("sha256"),
                        "copies": p.data.get("copies", 1)} for i, p in zip(items, prints, strict=True)]}
    with model_chat.alone(cid):
        oid = model_offer.put(cid, offer, str(args.get("replaces") or ""))
    return {"proposal": oid, "back": seen["back"],
            "note": "Nothing has changed: the user sees the card and accepts it, or not. Accepting makes %s and puts the "
                    "prints joined in the trash, from where they can be restored." % name}


def accept(cid, offer):
    """The join made, if the prints are still those Claude looked at. Called by model_offer.accept with the proposal
    claimed, which opens it again on an error"""
    prints = []
    for i in offer["items"]:
        try:
            p = model_chat.same(library.load(os.path.join(library.root(), i["print"])), i)
        except library.LibraryError:
            raise ChatError("%s isn't in the library any more" % i["name"]) from None
        if p.data.get("sha256") != i["sha256"]:
            raise ChatError("%s has changed since Claude looked at it: ask again" % i["name"])
        prints.append(p)
    try:
        return join.make(prints, offer["name"], offer["material"])
    except join.JoinError as e:
        raise ChatError(str(e)) from None


def summary(o):
    """What model_offer.summary tells Claude of a join proposal"""
    return {"id": o["id"], "state": o["state"], "join": [i["name"] for i in o["items"]], "as": o["name"]}
