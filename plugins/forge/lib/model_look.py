"""What Claude beside the models sees (#5403, model_chat.py): each model's size, bodies, choices and what Forge changed to
make it print, each way down it could lie with its size and overhang, the printer, its bed and the materials; and a
model's picture. Files not in the library are studied as `add` would make them (importer's and threemf's limits, #4788),
in a folder of their own that is gone afterwards: only what was found is kept, by the file's sha256, with its picture
in Forge's cache.

Nothing here changes the library: model_offer.py proposes, the user's press makes."""
import base64
import os
import tempfile

import numpy as np

import choices
import importer
import library
import materials as made
import mesh
import model_chat
import orient
import plate
import prepare
import rules
import slicer
import together
from model_chat import ChatError


GROUPS, GROUP_PARTS = 40, 12  # of the library's groups shown to Claude: enough to find the one a part belongs to
BODIES_MOST = 300_000       # faces counted without scipy, a point at a time; more: not counted (None)
# handed(): past this the mirror is told by the moments alone (a propeller of three blades turning the other way may
# then read as the same shape); under it also by the space it fills, a few seconds at most (#5494)
HANDED_FILL_FACES = 20_000


def bodies(m):
    """How many separate pieces it has: faces that share no point are another piece"""
    try:
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
    except ImportError:
        coo_matrix = None
    used = np.unique(m.f)
    if coo_matrix is not None:
        a, b = np.concatenate([m.f[:, 0], m.f[:, 1]]), np.concatenate([m.f[:, 1], m.f[:, 2]])
        graph = coo_matrix((np.ones(len(a)), (a, b)), shape=(len(m.v), len(m.v)))
        labels = connected_components(graph, directed=False)[1]
        return len(np.unique(labels[used]))
    if len(m.f) > BODIES_MOST:
        return None
    parent = np.arange(len(m.v))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for a, b, c in m.f:
        for x, y in ((a, b), (b, c)):
            rx, ry = root(x), root(y)
            if rx != ry:
                parent[rx] = ry
    return len({root(i) for i in used})


def shape(path):
    """The model of a source file as its designer drew it, repaired as Forge repairs it"""
    read, _, _ = importer.read(path)
    return mesh.repair(read)[0]


def ways(model, bed, brim):
    """Each side it could lie on: its size, the overhang nothing would hold, its footprint on the bed, and the copies
    that fit. The sides are of the file as drawn (choices.SIDES); Forge's own way up may be another (now)"""
    out = []
    for side in choices.SIDES:
        m = choices.turn(model, side).on_bed()
        normals, areas = orient.faces(m)
        size = [round(float(x), 1) for x in m.size()]
        out.append({"side": side, "size_mm": size, "overhang_mm2": round(rules.hanging(m)),
                    "base_mm2": round(float(areas[orient.lying(m, normals)[0]].sum())),
                    "fits": bool(rules.best_spin(m, bed)[0] >= 1), "max_copies": plate.most(size, bed, brim)})
    return out


def shaped(cid, d, path, bed):
    """Its volume, bodies and ways down, kept by the file and its brim: repairing a big model takes seconds, and Claude
    looks at every message"""
    brim = float(choices.settings(d).get("brim_width", 0))
    scale = d.get("scale") or 100                                  # its size as chosen (#5493): each way down's
    mirror = d.get("mirror") or ""                                 # mirrored (#5494): its sides are the mirrored one's
    key = "%s:%s:%g:%g:%s:handed" % (d["sha256"], d["model"], brim, scale, mirror)    # :handed since #5494 told it
    with model_chat.alone(cid):
        kept = model_chat.load(cid, "shapes").get(key)
    if kept:
        return kept
    model = shape(path)
    if mirror:
        model = choices.mirrored(model, mirror)
    if scale != 100:
        model = model.scaled(scale / 100)
    # Forge's own way up, as make_printable turns it: for a proposal that gives the way up back to Forge
    own = None if d.get("from_designer") or d.get("template") else orient.best(model)
    found = {"volume_cm3": round(abs(model.volume()) / 1000, 1), "bodies": bodies(model), "pieces": pieces(model),
             "handed": handed(model),
             "ways_down": ways(model, bed, brim),
             "own_way_max_copies": plate.most([float(x) for x in (own or model).size()], bed, brim)}
    with model_chat.alone(cid):
        all_ = model_chat.load(cid, "shapes")
        all_[key] = found
        model_chat.store(cid, "shapes", all_)
    return found


def handed(model):
    """Whether its mirror is another shape (#5494): a right-hand bracket's is a left-hand one, a box's is the box. As split
    tells a mirrored piece from its original (the third moments, and the space it fills); None when it can't be told"""
    import split
    try:
        # The space filled is sampled over every triangle: a model of a million takes minutes, past the look's time
        return not split.same_shape(split.facts(model), split.facts(choices.mirrored(model, "x")),
                                    fill=len(model.f) <= HANDED_FILL_FACES)
    except (ValueError, ZeroDivisionError, FloatingPointError):
        return None


def pieces(model):
    """The pieces a split would make (#5490), by kind: one kind of one piece is nothing to split"""
    import split
    try:
        found = split.shown(split.kinds(model))
    except split.SplitError as e:
        return str(e)
    return found if len(found) > 1 or found[0]["count"] > 1 else None


def facts(d, shape_facts):
    """What both kinds share: of project.json's fields (a print's, or a file's as it would be added)"""
    now = choices.now(d)
    s = d.get("slice")
    return {"file": d["model"], "files_in_it": d["models"], "size_mm": d["size"], "material": d["material"],
            "copies": d["copies"], "max_copies": d["max_copies"],
            "infill_percent": {"now": now["infill_now"], "chosen": now["infill"]},
            "supports": {"now": "on" if now["supports_now"] else "off", "chosen": now["supports"]},
            "side_down": d.get("down") or "Forge's own way", "laid_by_its_designer": bool(d.get("from_designer")),
            "scale_percent": {"now": now["scale_now"], "chosen": now["scale"]},
            # Too big for the bed, made smaller by Forge: its size as chosen, which a cut (#5496) is measured on
            **({"size_before_fitting_mm": d["drawn_size"]} if d.get("drawn_size")
               and now["scale_now"] < (now["scale"] or 100) - 0.05 else {}),
            "mirrored": choices.MIRRORS[now["mirror"]].lower() if now["mirror"] else None,
            "brim_mm": float(choices.settings(d).get("brim_width", 0)),
            "changes_by_forge": d["changes"], **({"settings": settings_of(d)} if "settings" in d else {}),
            "estimate": {"minutes": round(s["seconds"] / 60), "grams": s["grams"], "warnings": s["warnings"]} if s else None,
            **shape_facts}


def settings_of(d):
    """Its other settings (#5491), short: each key's value, and the default where it has its own"""
    import tuning
    return {r["key"]: r["text"] + (" (its own; default %s)" % r["default_text"] if r["own"] else "")
            for r in tuning.print_settings(d)}


def print_facts(cid, n, item, bed):
    try:
        p = model_chat.same(library.load(os.path.join(library.root(), item["print"])), item)
    except (library.LibraryError, ChatError):
        # Split into its parts (#5490) or put in the trash: the conversation goes on about what is left
        names = model_chat.load(cid, "subject").get("names") or []
        return {"n": n, "name": names[n - 1] if n <= len(names) else item["print"], "in_library": False,
                "note": "Not in the library any more: split into its parts, or put in the trash (the user can restore it)"}
    d = p.data
    history = p.history()
    out = {"n": n, "name": d["name"], "in_library": True, "group": d.get("group") or None, "prints_so_far": len(history),
           "last_print": {k: history[-1].get(k) for k in ("result", "rating", "note", "material", "copies")} if history else None}
    if d.get("parts"):
        return {**out, "plate_of": [{"name": x["name"], "copies": x["copies"]} for x in d["parts"]],
                "size_mm": d["size"], "material": d["material"], "changes_by_forge": d["changes"],
                "settings": settings_of(d),
                "note": "A plate of several models: only its material and its plate-wide settings can be changed here"}
    return {**out, **facts(d, shaped(cid, d, p.path("source", d["model"]), bed))}


def study(cid, item):
    """A file as `add` would make it, by its sha256: studied once"""
    path = item["file"]
    if not os.path.isfile(path):
        raise ChatError("%s isn't there any more" % path)
    sha = library.digest(path)
    with model_chat.alone(cid):
        kept = model_chat.load(cid, "studied").get(sha)
    if kept:
        return kept
    with tempfile.TemporaryDirectory(prefix=".study-", dir=model_chat.folder(cid)) as tmp:
        os.mkdir(os.path.join(tmp, "source"))
        models = importer.bring(path, os.path.join(tmp, "source"))
        p = library.Project(tmp, {"version": 1, "name": library.title(path), "sha256": sha, "models": models,
                                  "printer": slicer.PRINTER, "material": prepare.MATERIAL, "copies": 1})
        prepare.make_printable(p, models[0])
        bed = slicer.bed(slicer.PRINTER)
        there = library.same_source(sha)
        found = {"sha256": sha, "picture": p.data["picture"],
                 **facts(p.data, shaped(cid, p.data, p.path("source", models[0]), bed)),
                 "in_library": bool(there), **({"in_library_as": there.data["name"]} if there else {})}
    with model_chat.alone(cid):
        all_ = model_chat.load(cid, "studied")
        all_[sha] = found
        model_chat.store(cid, "studied", all_)
    return found


def file_facts(cid, n, item):
    found = study(cid, item)
    there = library.same_source(found["sha256"])        # now: study() keeps what it found when the file was first studied
    return {"n": n, "name": library.title(item["file"]), "file_name": os.path.basename(item["file"]),
            **{k: v for k, v in found.items() if k not in ("sha256", "picture")},
            **({"group": there.data.get("group") or None} if there else {})}


def look(cid, s):
    bed = slicer.bed(slicer.PRINTER)
    files = s["key"].startswith(model_chat.FILES)
    items = [file_facts(cid, n, i) if files else print_facts(cid, n, i, bed) for n, i in enumerate(s["items"], 1)]
    out = {"kind": "files" if files else "models", "printer": slicer.printer_name(), "bed_mm": list(bed),
           "materials": [materials(m) for m in made.ids()], "setting_keys": setting_keys(), "items": items}
    if not files and len(items) > 1 and all(i["in_library"] for i in items):
        out["together"] = on_one_plate(s)
    out["groups"] = library_groups()
    import model_offer
    out["proposals"] = model_offer.summary(cid)
    return out


def materials(m):
    """A material with its values in effect, and which of them the user changed from its profile (#5491)"""
    import tuning
    info = tuning.material_info(m)
    mine = {r["key"] for r in info["settings"] if r["own"]}
    return {"id": m, "name": info["name"],
            # The user's own (#5527): the one it is made from; Forge's own (PLA, PETG) can't be renamed or deleted
            **({"made_from": info["base"], "yours": True} if info["custom"] else {}),
            "values": {r["key"]: r["text"] + (" (moves with %s)" % tuning.FOLLOWS[r["key"]]
                                              if r["key"] in tuning.FOLLOWS and r["key"] not in mine else "")
                       for r in info["settings"]},
            "changed_by_user": {r["key"]: "profile's %s" % r["bundled_text"] for r in info["settings"] if r["own"]}}


def setting_keys():
    """What settings take: each key's label, limits and what it does"""
    import tuning
    return {k.name: "%s, %s%s%s" % (k.label, tuning.limits(k), "; " + k.about if k.about else "",
                                     "; the material's" if k.material else "; a plate of several: each model's own"
                                     if k.where == "object" else "")
            for k in tuning.PRINT_KEYS + tuning.MATERIAL_KEYS}


def library_groups():
    """The library's groups and their parts' names (#5456): a part made for a whole that has one joins it"""
    import groups
    projects = library.all_projects()
    names = {p.id: p.data["name"] for p in projects}
    return [{"name": g["name"], "parts": [names[pid] for pid in g["parts"]][:GROUP_PARTS]}
            for g in groups.all_groups(projects)][:GROUPS]


def on_one_plate(s):
    """Whether the prints fit on one plate as they are (together.py's layout), and what would be left for the next"""
    import pack
    projects = [library.load(os.path.join(library.root(), i["print"])) for i in s["items"]]
    found = together.collect(projects)
    places = pack.lay([(p["size"], together.brim(p), p["copies"]) for p, _ in found], slicer.bed(slicer.PRINTER))
    left = [{"name": p["name"], "copies_left": p["copies"] - len(at)} for (p, _), at in zip(found, places) if len(at) < p["copies"]]
    return {"all_fit": not left, "left_for_another_plate": left, "materials": together.materials(projects)}


def picture(cid, s, n):
    """A model's picture as Forge drew it, laid on the bed, for Claude to look at"""
    try:
        item = s["items"][int(n) - 1]
    except (ValueError, TypeError, IndexError):
        raise ChatError("n is from 1 to %d" % len(s["items"])) from None
    if "file" in item:
        path = os.path.join(library.cache(), study(cid, item)["picture"])
    else:
        path = prepare.ensure_picture(library.load(os.path.join(library.root(), item["print"])))
    if not path or not os.path.isfile(path):
        raise ChatError("its picture can't be drawn")
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode()
    names = s.get("names") or []
    name = names[int(n) - 1] if int(n) <= len(names) else ""
    return {"n": int(n), "name": name, "image": {"mimeType": "image/png", "data": data}}
