"""Several prints as one model and one print (#5495), split's opposite: a group's parts back as the whole, later than
Undo, or parts glued to print as one. `nightforge join PRINT…` (or --group NAME, its parts) writes a model of them all
and makes a print of it; the prints joined go to the trash as `trash` sends them (restore brings each back), so the
library doesn't hold the whole and its parts at once.

Parts of one split (split.py keeps where each of its pieces was in the whole) go back where the whole had them, its
way up, size and mirror with them, so a split joined again is the same model. Any other print, or a split's parts
chosen apart since (another way up, size or mirror), is laid beside the others as its own page has it, all of them as
one on the bed (pack.py, as a plate's), and the joined print lies as they do. A print joins with one copy, a split's
part with each of its pieces where its split's other parts join with it (alone, it is a print as any other). Only all of
a split's parts are the whole again (back): its name, copies, source and group; some of them keep their places but not
its name.

A plate of several (together.py) keeps its models as prints of their own; this makes one. Claude proposes it
(model_join.py); the user's accept, or the window's Join, runs make() here."""
import contextlib
import os
import shutil
import tempfile

import numpy as np

import groups
import importer
import library
import mesh
import split
from words import and_text

SHAPE = ("down", "scale", "mirror")          # what puts a split's part where the whole had it: the same in all of them
SAME = ("infill", "supports", "tuned", "tuned_material")    # kept when every print joined has the same
MOST = 50                                    # prints joined at once
QUARTER = np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]])      # pack's turn of 90, as threemf.write_plate's items have it


class JoinError(Exception):
    """A line for the user, or for Claude"""


def split_of(p):
    """The split a print is a part of, with where its pieces were (split.py since #5495), or None"""
    s = p.data.get("split")
    return s if isinstance(s, dict) and s.get("id") and s.get("places") else None


def blocks(projects):
    """[[prints]]: the parts of one split together, those to go back where the whole had them, and each other print
    alone; in the order given"""
    out, by = [], {}
    for p in projects:
        s = split_of(p)
        if s and s["id"] in by:
            by[s["id"]].append(p)
            continue
        out.append([p])
        if s:
            by[s["id"]] = out[-1]
    # Parts chosen apart since the split (another way up, size or mirror) no longer stand where the whole had them
    return [b for block in out for b in ([block] if len({tuple(p.data.get(k) for k in SHAPE) for p in block}) == 1
                                         else [[p] for p in block])]


def checked(projects):
    projects = list({p.id: p for p in projects}.values())
    if len(projects) < 2:
        raise JoinError("join two or more prints")
    if len(projects) > MOST:
        raise JoinError("at most %d prints at once" % MOST)
    for p in projects:
        if p.data.get("parts"):
            raise JoinError("%s is a plate of several models: join the models themselves" % p.data["name"])
    if len({p.data["printer"] for p in projects}) > 1:
        raise JoinError("they are for different printers")
    return projects


def look(projects):
    """What a join of them would be, made of nothing: {name, back (a split put back as it was), group, materials}"""
    projects = checked(projects)
    found = blocks(projects)
    back = whole(found)
    return {"name": named(projects, back), "back": back, "in_place": len(found) == 1, "group": group_of(projects, back),
            "materials": sorted({p.data["material"] for p in projects})}


def named(projects, back):
    """The whole's name when it is a split put back, else theirs"""
    if back and projects[0].data.get("split_from"):
        return projects[0].data["split_from"]
    return and_text([p.data["name"] for p in projects], 3)


def whole(found):
    """Whether they are all of one split's parts: the whole again"""
    if len(found) != 1 or not split_of(found[0][0]):
        return False
    s = split_of(found[0][0])
    return s.get("parts") == len(found[0])


def group_of(projects, back=False):
    """The group they all are in when it has other prints too: the joined one stays among them. A split's group with
    all its parts joined is the whole again, in the group the whole was in, if any"""
    if back and split_of(projects[0]).get("group"):
        return split_of(projects[0])["group"]
    names = {groups.name_of(p).casefold() for p in projects}
    if len(names) != 1 or not groups.name_of(projects[0]):
        return None
    there = groups.find(groups.name_of(projects[0]))
    ids = {p.id for p in projects}
    return there["name"] if there and any(i not in ids for i in there["parts"]) else None


def source(p):
    """(its model as its file has it, the designer's settings), as make_printable reads it"""
    read, designer, _ = importer.read(p.path("source", p.data["model"]))
    return mesh.repair(read)[0], designer


def put_back(block):
    """(the block's pieces where the whole had them, the designer's settings of its first): a split's parts each at
    their places; a print alone (a split's part too) as its file has it, once"""
    meshes, designer = [], None
    for n, p in enumerate(block):
        m, theirs = source(p)
        designer = theirs if n == 0 else designer
        s = split_of(p) if len(block) > 1 else None
        for place in s["places"] if s else [{"turn": np.eye(3).tolist(), "move": [0, 0, 0]}]:
            meshes.append(mesh.Mesh(m.v @ np.array(place["turn"], dtype=float) + place["move"], m.f))
    return mesh.join(meshes), designer


def side_by_side(found, bed):
    """Each block laid as its page has it (its mirror, way up and size), beside the others as a plate's are"""
    import pack
    import prepare
    laid = []
    for block in found:
        m, designer = put_back(block)
        laid.append(prepare.shaped(block[0].data, m, designer)[0].on_bed())
    places = pack.lay([(m.size(), 0, 1) for m in laid], bed)
    if not all(places):
        raise JoinError("%s don't fit on the bed side by side: join fewer"
                        % and_text([b[0].data["name"] for b in found], 3))
    out = []
    for m, [(x, y, turn)] in zip(laid, places, strict=True):
        v = m.v @ QUARTER if turn else m.v
        out.append(mesh.Mesh(v + [x, y, 0], m.f))
    return mesh.join(out)


def common(projects, keys):
    """Of these keys, those all of them have alike"""
    first = projects[0].data
    return {k: first.get(k) for k in keys if all(p.data.get(k) == first.get(k) for p in projects)}


def make(projects, name=None, material=None):
    """The model of them all as a new print, and them to the trash: {id, name, copies, back, group, joined: [{id,
    name}], trashed: [names for restore], notes}"""
    import cli
    import prepare
    import slicer
    projects = checked(projects)
    for p in projects:
        cli.may_trash(p)                    # before anything is made: a print under way or waiting stays whole
    materials = sorted({p.data["material"] for p in projects})
    if not material and len(materials) > 1:
        raise JoinError("which material for them all? (%s)"
                        % ", ".join("%s: %s" % (p.data["name"], p.data["material"]) for p in projects))
    material = material or materials[0]
    found = blocks(projects)
    in_place = len(found) == 1              # one split's parts: where the whole had them
    back = whole(found)                     # all of them: the whole again
    name = " ".join(str(name or "").split())[:split.NAME] or named(projects, back)
    group = group_of(projects, back)
    if in_place:
        m, designer = put_back(found[0])
    else:
        m, designer = side_by_side(found, slicer.bed(projects[0].data["printer"])), None
    notes = [] if in_place else ["%s joined with one copy" % p.data["name"] for p in projects
                                 if p.data.get("copies", 1) > 1 and not any(p in b and len(b) > 1 for b in found)]
    urls = {p.data.get("url") for p in projects}
    url = urls.pop() if len(urls) == 1 else None        # a split's, from its whole
    made, trashed = None, []
    try:
        with tempfile.TemporaryDirectory(prefix=".join-", dir=library.root()) as tmp:
            path = os.path.join(tmp, importer.free_name(tmp, library.slug(name) + ".3mf"))
            split.write_part(path, m, designer)
            made, _ = prepare.add(path, name=name, url=url)
        with made.locked():
            # Laid already when they are side by side: as the file has it, which is as each page had them
            chosen = common(projects, SHAPE) if in_place else {"down": "bottom"}
            kept = common(projects, SAME)
            prepare.choose(made, material, None, None, **{k: v for k, v in chosen.items() if v is not None},
                           **{k: kept[k] for k in ("infill", "supports") if kept.get(k) is not None})
            if kept.get("tuned"):           # its own settings too (#5491), as a split's parts keep the whole's
                made.data.update(tuned=kept["tuned"], tuned_material=kept.get("tuned_material"))
                prepare.relay(made)
            copies = {split_of(p)["copies"] for p in projects} if back else {1}
            want = copies.pop() if len(copies) == 1 else 1
            prepare.choose(made, None, max(1, min(want, made.data["max_copies"])))
            if want > made.data["copies"]:
                notes.append("only %d of %d copies fit on the bed" % (made.data["copies"], want))
            made.data.update(slice=None, joined_from=[p.data["name"] for p in projects])
            made.save()
        if group:
            groups.put([made], group)
        # Last: one that can't go (started printing meanwhile, a trash that fails) brings back those gone before it,
        # and the joined print goes, so a second try doesn't make it twice
        for p in projects:
            trashed.append(cli.throw_away(p))
    except BaseException:
        for t in trashed:
            with contextlib.suppress(Exception):
                library.restore(t)
        if made:
            with contextlib.suppress(Exception):
                shutil.rmtree(made.folder)
        raise
    return {"id": made.id, "name": made.data["name"], "copies": made.data["copies"], "back": back, "in_place": in_place, "group": group,
            "joined": [{"id": p.id, "name": p.data["name"]} for p in projects], "trashed": trashed, "notes": notes}


def join_cmd(args):
    import cli
    found = groups.prints(args, args.prints)
    if args.group:
        g = groups.find(args.group)
        if not g:
            raise JoinError("no group %s" % args.group)
        found += [library.load(os.path.join(library.root(), i)) for i in g["parts"]]
    done = make(found, args.name, args.material)
    cli.out(args, done, ["%s joined as %s%s. They are in the trash: %s" % (
        and_text([x["name"] for x in done["joined"]], 3), done["name"],
        ", put back as the whole was" if done["back"] else ", where the split had them" if done["in_place"] else ", side by side",
        "; ".join("nightforge restore %s" % t for t in done["trashed"]))] + done["notes"])


def commands(command):
    """Adds join to cli.py's parser; command is its helper"""
    c = command("join", join_cmd, "prints as one model and one print, them to the trash; a split's parts as the whole was")
    c.add_argument("prints", nargs="*", metavar="print", help="the prints, by name (or folder, with --id)")
    c.add_argument("--group", help="all of this group's prints")
    c.add_argument("--id", action="store_true", help="the prints are folders (the window's ids)")
    c.add_argument("--name", help="the joined print's name: the whole's, or theirs")
    c.add_argument("--material", type=str.lower, help="its material, when theirs differ")
