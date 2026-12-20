"""A model's separate pieces as prints of their own (#5490): a Fidget Clicker's base and its four key caps, to print in
two colours. `nightforge split MODEL` lists the pieces; with --part it writes them as new prints, in a group named for
the model, and the model itself goes to the trash as `trash` sends it (restore brings it back), so the library doesn't
hold the whole and its parts at once.

A piece is what the slicer would print apart: faces that share no point with the rest. Pieces whose boxes overlap stay
one (a hollow model's inner wall, a print-in-place hinge, a chain), and a crumb of under CRUMB mm³ goes with the nearest
piece, so a split never takes apart what only works together. Pieces of the same shape, turned by quarter turns or not
at all (a mirrored one is another shape), are one kind: one print of it with as many copies.

Each new print is a 3MF of its piece as the file had it, with the designer's settings when it had any (so a model its
designer laid keeps its way up), and the original's material, infill, supports, way up, size, mirror and copies (times its count),
and its own settings (#5491).
Claude proposes a split (model_split.py); the user's accept runs make() here."""
import contextlib
import os
import secrets
import shutil
import tempfile
import zipfile

import numpy as np

import groups
import importer
import library
import mesh
import threemf

CRUMB = 1.0                 # mm³: a piece smaller than this is a crumb of the nearest one, never a print of its own
OVERLAP = 0.01              # mm: boxes that overlap by more than this in every direction are one piece
# Two pieces are one shape when they are this close: their volume and area (a share of them), their size (mm), and their
# moments over the size (facts). A slicer's cut gave a Fidget Clicker's caps other triangles: 2e-5 apart; mirrored 1.5e-4
SAME_SHARE, SAME_SIZE, SAME_M2, SAME_M3 = 2e-3, 0.1, 2e-4, 6e-5
MOST_PIECES = 200           # pieces at most: more (a lattice, a broken mesh) are no parts to print apart
MOST_ISLANDS = 2000         # before overlapping ones are joined: past this not even looked at
SAMPLES = 9                 # a grid of 9³ points through a piece's box, to tell whether two pieces fill the same space
DIFFER = 0.06               # of the points inside either: more inside only one, and they are two shapes
NAME = 120                  # characters of a part's name


class SplitError(Exception):
    """A line for the user, or for Claude"""


def components(m):
    """Each face's piece: a label per face, faces that share a point having the same one"""
    labels = np.arange(len(m.v))
    while True:
        low = labels[m.f].min(axis=1)
        new = labels.copy()
        for k in range(3):
            np.minimum.at(new, m.f[:, k], low)
        new = new[new]                      # jump to the label's own label: converges in a few rounds
        if np.array_equal(new, labels):
            return labels[m.f[:, 0]]
        labels = new


def sub(m, faces):
    used, back = np.unique(m.f[faces], return_inverse=True)
    return mesh.Mesh(m.v[used], back.reshape(-1, 3))


def pieces(m):
    """The model's separate pieces as meshes, the biggest first"""
    labels = components(m)
    order = np.argsort(labels, kind="stable")
    cuts = np.flatnonzero(np.diff(labels[order])) + 1
    if len(cuts) >= MOST_ISLANDS:          # before comparing each with each: a lattice of thousands takes minutes
        raise SplitError("it has %d separate pieces: too many to split" % (len(cuts) + 1))
    parts = [sub(m, faces) for faces in np.split(order, cuts)]
    lows, highs = np.array([p.low() for p in parts]), np.array([p.high() for p in parts])
    # Overlapping boxes are one piece: joined by a union of their indices, as far as it reaches
    root = list(range(len(parts)))

    def top(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i
    for i in range(len(parts)):
        hits = np.all(np.minimum(highs[i], highs[i + 1:]) - np.maximum(lows[i], lows[i + 1:]) > OVERLAP, axis=1)
        for j in np.flatnonzero(hits) + i + 1:
            if top(i) != top(j):
                root[top(j)] = top(i)
    together = {}
    for i in range(len(parts)):
        together.setdefault(top(i), []).append(parts[i])
    found = [mesh.join(ps) for ps in together.values()]
    # A crumb goes with the nearest piece, by the middles of their boxes
    whole = [p for p in found if abs(p.volume()) >= CRUMB] or found
    for crumb in [p for p in found if not any(p is w for w in whole)]:
        mid = (crumb.low() + crumb.high()) / 2
        near = min(range(len(whole)), key=lambda i: np.linalg.norm((whole[i].low() + whole[i].high()) / 2 - mid))
        whole[near] = mesh.join([whole[near], crumb])
    return sorted(whole, key=lambda p: -abs(p.volume()))


def turns():
    """The 24 quarter-turn rotations: no mirror among them, as a mirrored piece is another shape"""
    out = []
    for perm in ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)):
        for signs in np.ndindex(2, 2, 2):
            r = np.zeros((3, 3))
            for row, (col, s) in enumerate(zip(perm, signs)):
                r[row, col] = -1 if s else 1
            if np.linalg.det(r) > 0:
                out.append(r)
    return out


# A rule exact for cubes and less over a tetrahedron: its middle, and a point near each corner (barycentric, weights)
RULE = np.array([[.25, .25, .25, .25], [.5, 1 / 6, 1 / 6, 1 / 6], [1 / 6, .5, 1 / 6, 1 / 6], [1 / 6, 1 / 6, .5, 1 / 6],
                 [1 / 6, 1 / 6, 1 / 6, .5]])
WEIGHTS = np.array([-4 / 5, 9 / 20, 9 / 20, 9 / 20, 9 / 20])


def facts(m):
    """What a shape is whatever its triangles (the same cap cut by a slicer has others): its volume, area and size, and
    how its volume lies about its middle (the moments of the second and third order, over its size to that power)"""
    c = m.corners() - m.v[np.unique(m.f)].mean(axis=0)
    vols = np.einsum("ij,ij->i", c[:, 0], np.cross(c[:, 1], c[:, 2])) / 6
    volume = float(vols.sum())
    points = np.einsum("qk,fkj->fqj", RULE, np.concatenate([np.zeros((len(c), 1, 3)), c], axis=1))
    middle = np.einsum("f,q,fqi->i", vols, WEIGHTS, points) / volume
    points -= middle
    size = m.size()
    span = float(size.max()) or 1.0
    v = m.v - (m.v[np.unique(m.f)].mean(axis=0) + middle)            # about its volume's middle, as the moments are
    return {"v": v, "f": m.f, "mid": m.v[np.unique(m.f)].mean(axis=0) + middle, "volume": abs(volume), "area": float(np.linalg.norm(m.cross(), axis=1).sum() / 2), "size": np.sort(size),
            "m2": np.einsum("f,q,fqi,fqj->ij", vols, WEIGHTS, points, points) / volume / span ** 2,
            "m3": np.einsum("f,q,fqi,fqj,fqk->ijk", vols, WEIGHTS, points, points, points) / volume / span ** 3}


def close(a, b):
    return abs(a - b) <= SAME_SHARE * max(abs(a), abs(b), 1)


def same_shape(a, b, fill=True):
    """Two pieces' facts: the same shape, turned by quarter turns or not at all. The third moments tell a mirrored one.
    fill False: by the moments alone, which take a second where the space filled takes minutes (model_look.handed)"""
    return turn_to(a, b, fill) is not None


def turn_to(a, b, fill=True):
    """The quarter turn r that makes b a about their middles (a ≈ b @ r.T, so b ≈ a @ r), or None: another shape"""
    if not close(a["volume"], b["volume"]) or not close(a["area"], b["area"]) \
            or np.abs(a["size"] - b["size"]).max() > SAME_SIZE:
        return None
    for r in turns():
        if np.abs(r @ b["m2"] @ r.T - a["m2"]).max() <= SAME_M2 \
                and np.abs(np.einsum("ia,jb,kc,abc->ijk", r, r, r, b["m3"]) - a["m3"]).max() <= SAME_M3 \
                and (not fill or fill_same(a, b, r)):
            return r
    return None


def inside(v, f, points):
    """Whether each point is inside the closed mesh: the solid angle its triangles make there, summed (winding number)"""
    out = np.zeros(len(points))
    for start in range(0, len(f), 4000):                # in slices: points × triangles of them at once
        c = v[f[start:start + 4000]][None, :, :, :] - points[:, None, None, :]
        a, b, d = c[:, :, 0], c[:, :, 1], c[:, :, 2]
        la, lb, ld = (np.linalg.norm(x, axis=2) for x in (a, b, d))
        top = np.einsum("pfi,pfi->pf", a, np.cross(b, d))
        below = la * lb * ld + np.einsum("pfi,pfi->pf", a, b) * ld + np.einsum("pfi,pfi->pf", a, d) * lb \
            + np.einsum("pfi,pfi->pf", b, d) * la
        out += 2 * np.arctan2(top, below).sum(axis=1)
    return np.abs(out) > 2 * np.pi


def fill_same(a, b, r):
    """Whether b turned by r fills the space a does: the moments don't tell a mirrored piece of three or four like
    blades (a propeller turning the other way) from the piece itself, the space it fills does"""
    low, high = a["v"].min(axis=0), a["v"].max(axis=0)
    steps = (np.arange(SAMPLES) + 0.5137) / SAMPLES      # off the middles, where a flat face would lie
    grid = np.stack(np.meshgrid(*[low[k] + steps * (high[k] - low[k]) for k in range(3)], indexing="ij"), -1).reshape(-1, 3)
    in_a, in_b = inside(a["v"], a["f"], grid), inside(b["v"] @ r.T, b["f"], grid)
    return np.count_nonzero(in_a != in_b) <= DIFFER * max(1, np.count_nonzero(in_a | in_b))


def kinds(m):
    """[{kind, count, size_mm, volume_cm3, pieces: [meshes]}]: the pieces, those of one shape together, the biggest kind
    first"""
    found = pieces(m)
    if len(found) > MOST_PIECES:
        raise SplitError("it has %d separate pieces: too many to split" % len(found))
    out = []
    for p in found:
        f = facts(p)
        kin, r = next(((k, r) for k in out for r in [turn_to(k["facts"], f)] if r is not None), (None, None))
        if kin:
            kin["pieces"].append(p)
            kin["turns"].append(r)
            kin["mids"].append(f["mid"])
        else:
            out.append({"facts": f, "pieces": [p], "turns": [np.eye(3)], "mids": [f["mid"]]})
    return [{"kind": n, "count": len(k["pieces"]), "size_mm": [round(float(x), 1) for x in k["pieces"][0].size()],
             "volume_cm3": round(k["facts"]["volume"] / 1000, 2), "pieces": k["pieces"], "turns": k["turns"],
             "mids": k["mids"]} for n, k in enumerate(out, 1)]


def shown(found):
    """The kinds without their meshes: for --json and Claude"""
    return [{k: v for k, v in x.items() if k not in ("pieces", "turns", "mids")} for x in found]


def source_of(p):
    d = p.data
    if d.get("parts"):
        raise SplitError("%s is a plate of several models: split each model instead" % d["name"])
    path = p.path("source", d["model"])
    read, designer, _ = importer.read(path)
    return mesh.repair(read)[0], designer


def look(p):
    """What `split MODEL` lists: its kinds, and the group the parts would go in"""
    model, _ = source_of(p)
    found = kinds(model)
    return {"print": p.id, "name": p.data["name"], "group": p.data.get("group") or p.data["name"],
            "pieces": sum(k["count"] for k in found), "kinds": shown(found)}


def planned(found, parts):
    """parts: [{name, kinds: [kind numbers]}], every kind in one of them: checked, names cleaned"""
    if not isinstance(parts, list) or len(parts) < 2:
        raise SplitError("give two or more parts, each with its name and kinds")
    if len(found) < 2:
        raise SplitError("it is one piece: there is nothing to split")
    seen, out = {}, []
    for part in parts:
        if not isinstance(part, dict):
            raise SplitError("each part is {name, kinds}")
        name = " ".join(str(part.get("name") or "").split())[:NAME]
        ks = part.get("kinds")
        if not name:
            raise SplitError("each part needs a name")
        if not isinstance(ks, list) or not ks or not all(isinstance(k, int) and 1 <= k <= len(found) for k in ks):
            raise SplitError("%s: kinds are numbers from 1 to %d" % (name, len(found)))
        for k in ks:
            if k in seen:
                raise SplitError("kind %d is in %s and %s: give it once" % (k, seen[k], name))
            seen[k] = name
        if any(groups.same(name, o["name"]) for o in out):
            raise SplitError("two parts are called %s" % name)
        out.append({"name": name, "kinds": sorted(set(ks))})
    left = [k["kind"] for k in found if k["kind"] not in seen]
    if left:
        raise SplitError("kind %s isn't in any part: every piece goes in one" % ", ".join(map(str, left)))
    return out


def part_mesh(found, part):
    """(the mesh, how many times it is printed, its places): one kind's one piece, printed as many times as it has;
    several kinds, all their pieces as the file laid them. Its places put each piece back where the whole had it, from
    the part's file as it is read (standing on the bed: threemf.read): {turn, move}, a piece being read @ turn + move,
    for join.py (#5495)"""
    ks = [found[k - 1] for k in part["kinds"]]
    if len(ks) == 1:
        k = ks[0]
        first, low = k["mids"][0], k["pieces"][0].low()[2]
        return k["pieces"][0], k["count"], [
            {"turn": np.rint(r).astype(int).tolist(), "move": [round(float(x), 5) for x in ([0, 0, low] - first) @ r + mid]}
            for r, mid in zip(k["turns"], k["mids"], strict=True)]
    m = mesh.join([p for k in ks for p in k["pieces"]])
    return m, 1, [{"turn": np.eye(3, dtype=int).tolist(), "move": [0, 0, round(float(m.low()[2]), 5)]}]


def write_part(path, m, designer):
    """A 3MF of the piece where the file had it; the designer's settings beside it, as PrusaSlicer keeps a project's"""
    threemf.write(path, m, [(0, 0)])
    if designer:
        with zipfile.ZipFile(path, "a") as z:
            z.writestr("Metadata/Slic3r_PE.config", "".join("; %s = %s\n" % kv for kv in sorted(designer.items())))


def make(p, parts, group=None):
    """The parts as new prints, in the group, and p to the trash. {prints: [{id, name, copies}], group, trashed}"""
    import cli
    import prepare
    cli.may_trash(p)                        # before anything is made: a print under way or waiting stays whole
    model, designer = source_of(p)
    found = kinds(model)
    plan = planned(found, parts)
    d = p.data
    group = groups.clean(group or d.get("group") or d["name"])
    url = None
    with contextlib.suppress(OSError), open(p.path("source", "source.url"), encoding="utf-8") as f:
        url = next((line[4:].strip() for line in f if line.startswith("URL=")), None)
    made, notes = [], []
    whole = secrets.token_hex(6)            # the parts of one split, for a join that puts them back (join.py)
    try:
        with tempfile.TemporaryDirectory(prefix=".split-", dir=library.root()) as tmp:
            for part in plan:
                m, count, places = part_mesh(found, part)
                path = os.path.join(tmp, importer.free_name(tmp, library.slug(part["name"]) + ".3mf"))
                write_part(path, m, designer)
                q, _ = prepare.add(path, name=part["name"], url=url)
                made.append(q)
                with q.locked():
                    chosen = {k: d[k] for k in ("infill", "supports", "down", "scale", "mirror") if d.get(k) is not None}
                    prepare.choose(q, d["material"], None, None, **chosen)
                    # Its own settings too (#5491): a brim of its own lays it out again
                    q.data.update(tuned=d.get("tuned"), tuned_material=d.get("tuned_material"))
                    if q.data["tuned"]:
                        prepare.relay(q)
                    want = count * d.get("copies", 1)
                    prepare.choose(q, None, max(1, min(want, q.data["max_copies"])))
                    if want > q.data["copies"]:
                        notes.append("%s: only %d of %d fit on the bed" % (part["name"], q.data["copies"], want))
                    q.data.update(slice=None, split_from=d["name"],
                                  split={"id": whole, "places": places, "copies": d.get("copies", 1), "parts": len(plan),
                                         "group": d.get("group")})
                    q.save()
        group, _ = groups.put(made, group)
        # Last, and within: a whole that can't go (started printing meanwhile, a trash that fails) keeps none of its
        # parts, so a second try doesn't make them twice
        trashed = cli.throw_away(p)
    except BaseException:
        for q in made:                      # none of it, as the original stays
            with contextlib.suppress(Exception):
                shutil.rmtree(q.folder)
        raise
    return {"prints": [{"id": q.id, "name": q.data["name"], "copies": q.data["copies"]} for q in made],
            "group": group, "trashed": trashed, "was": {"id": p.id, "name": d["name"]}, "notes": notes}


def parsed_parts(given):
    """--part NAME=KINDS (Base=1, "Key cap=2,3") as make() takes them"""
    out = []
    for text in given:
        name, sep, ks = text.rpartition("=")
        try:
            numbers = [int(k) for k in ks.split(",")]
        except ValueError:
            numbers = None
        if not sep or not numbers:
            raise SplitError("--part is NAME=KINDS, as Base=1 or \"Key cap=2,3\"")
        out.append({"name": name, "kinds": numbers})
    return out


def split_cmd(args):
    import cli
    p = library.find(args.print)
    if not args.part:
        seen = look(p)
        cli.out(args, seen, ["%s: %d pieces, %d kinds" % (seen["name"], seen["pieces"], len(seen["kinds"]))]
                + ["  %d  ×%-3d %s mm, %s cm³" % (k["kind"], k["count"], " × ".join("%g" % x for x in k["size_mm"]),
                                                  k["volume_cm3"]) for k in seen["kinds"]]
                + ([] if len(seen["kinds"]) < 2 and seen["pieces"] < 2 else
                   ["Split it: nightforge split %s --part NAME=1 --part NAME=2 …" % library.slug(seen["name"])]))
        return
    done = make(p, parsed_parts(args.part), args.group)
    cli.out(args, done, ["%s is now the group %s: %s. The whole is in the trash (nightforge restore %s)."
                         % (done["was"]["name"], done["group"], ", ".join(
                             x["name"] + ("" if x["copies"] == 1 else " ×%d" % x["copies"]) for x in done["prints"]),
                            done["trashed"])] + done["notes"])


def commands(command):
    """Adds split to cli.py's parser; command is its helper"""
    c = command("split", split_cmd, "a model's separate pieces, or with --part, them as prints of their own in a group", "print")
    c.add_argument("--part", action="append", metavar="NAME=KINDS", help="a new print of these kinds (split lists them)")
    c.add_argument("--group", help="the group's name: the model's group or name")
