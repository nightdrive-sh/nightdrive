"""Claude beside the models proposes a material of the user's own (#5527): a new one from one there is ("PLA+ from
PLA, nozzle 240 °C"), a new name for one of theirs, or one of theirs deleted. As model_offer.py's proposals, nothing
changes while Claude proposes: the card (ChoiceCard.qml) shows what accept will do, read here, and the user's press
runs materials.py's new, rename or delete, as `nightforge material` does.

A new one's card shows each value it will have that differs from the one it is made from, so a label's range Claude
picked a value in ("230–250 °C") is seen before anything is kept."""
import materials
import model_chat
import model_offer
import tuning
from model_chat import ChatError

ACTIONS = ("new", "rename", "delete")


def plain(text):
    return " ".join(str(text or "").split())


def propose(cid, s, args):
    del s                                   # a material is the user's, not the conversation's prints'
    action = args.get("action")
    if action not in ACTIONS:
        raise ChatError("action is new, rename or delete")
    try:
        offer = {"new": made, "rename": renamed, "delete": deleted}[action](args)
    except tuning.TuningError as e:         # materials.MaterialError too
        raise ChatError("%s. Nothing proposed." % e) from None
    offer.update(kind="material", items=[], action=action, why=plain(args.get("why"))[:model_offer.WHY])
    with model_chat.alone(cid):
        oid = model_offer.put(cid, offer, str(args.get("replaces") or ""))
    card = {k: offer[k] for k in ("action", "name", "was", "from_name") if offer.get(k)}
    if offer.get("lines"):
        card["values"] = ["%s: %s → %s" % (x["label"], x["was"], x["now"]) for x in offer["lines"]]
    if action == "delete":
        card["prints_back_in_base"] = offer["prints"]
    return {"proposal": oid, "card": card,
            "note": "Nothing has changed: the user sees the card and accepts it, or not."}


def made(args):
    """A new one: its name checked free, and its values as the one it is made from has them, then those given"""
    name = materials.plain_name(args.get("name"))
    materials.name_free(name, materials.custom())
    source = materials.find(args.get("from") or "")
    values = args.get("settings") or {}
    if not isinstance(values, dict):
        raise ChatError("settings is an object of key and value")
    if any(v is None for v in tuning.material_given(source, values).values()):
        raise ChatError("a new material's values are values: leave out those it takes from %s" % materials.label(source))
    lines = [model_offer.line(tuning.KEYS[k], was, now) for k, was, now in tuning.material_preview(source, values)]
    return {"name": name, "from": source, "from_name": materials.label(source), "lines": lines,
            "settings": {tuning.key(k).name: v for k, v in values.items()}}


def renamed(args):
    mid = materials.theirs(args.get("material") or "")
    name = materials.plain_name(args.get("name"))
    materials.name_free(name, materials.custom(), but=mid)
    was = materials.label(mid)
    if name == was:
        raise ChatError("%s is its name already. Nothing proposed." % name)
    return {"material": mid, "name": name, "was": was}


def deleted(args):
    """Its prints here go back to its base: the card says how many"""
    import library
    mid = materials.theirs(args.get("material") or "")
    root = materials.base(mid)
    prints = sum(1 for p in library.all_projects() if p.data.get("material") == mid)
    return {"material": mid, "name": materials.label(mid), "base": root, "from_name": materials.label(root),
            "prints": prints}


def accept(offer):
    """The user's press: the material made, renamed or deleted. Returns {action, id, name, moved}"""
    action = offer["action"]
    try:
        if action == "new":
            mid = materials.new(offer["name"], offer["from"], offer["settings"])
            return {"action": action, "id": mid, "name": materials.label(mid)}
        if action == "rename":
            mid = materials.rename(offer["material"], offer["name"])
            return {"action": action, "id": mid, "name": materials.label(mid), "was": offer["was"]}
        name = materials.label(materials.find(offer["material"]))
        root, moved = materials.delete(offer["material"])
        return {"action": action, "id": offer["material"], "name": name, "base": root, "moved": len(moved)}
    except tuning.TuningError as e:
        raise ChatError(str(e)) from None


def summary(o):
    """For forge_model_look's proposals: what it was, and what the user did"""
    return {"id": o["id"], "state": o["state"], "material": {k: o.get(k) for k in ("action", "name", "was", "from_name")
                                                             if o.get(k)},
            "values": ["%s: %s → %s" % (x["label"], x["was"], x["now"]) for x in o.get("lines") or ()]}
