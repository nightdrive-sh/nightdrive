"""A print cut in two by a plane (#5496): a model too big for the bed in halves that fit, or a part in two colours, its
bottom in one material and its top in another. split.py only takes apart pieces a file already has apart; this cuts
one piece, and the cut faces are closed, so each half is a solid of its own.

PrusaSlicer's cut does the cutting and closing (`--cut Z`, slicer.py's command line), not geometry of Forge's own. It
cuts only at a height, so a cut across x or y turns the model that axis up first (a turn, never a mirror) and the halves
back. The halves are where they were in the whole: their measures add up to its.

The cut is of the model as the print lies, at its chosen size, way up and mirror, before Forge fits it to the bed (so
one too big is cut at its full size): at is mm from its left (x), front (y) or the bed (z). Each half is a new print
lying as it was cut (Way up: as its file has it), with the whole's material unless given another, infill, supports,
copies and own settings, in a group named for the whole as a split's parts are, and the whole goes to the trash, from
where restore brings it back. Claude proposes a cut (model_cut.py); the user's accept runs make() here."""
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
import threemf

AXES = {"x": 0, "y": 1, "z": 2}
# The axis cut put up, as PrusaSlicer cuts only at a height: its columns in that order. Turns of the axes, no mirror
UP = {"x": [1, 2, 0], "y": [2, 0, 1], "z": [0, 1, 2]}
SIDES = {"x": ("left", "right"), "y": ("front", "back"), "z": ("bottom", "top")}
EDGE = 1.0                  # mm: a cut nearer an end than this cuts off nothing worth a print
OFF = 0.05                  # mm: the halves' measures together may be this far from the whole's
GAP = 0.08                  # of the model's longest side: the halves drawn apart by this, so the cut shows
TINTS = (np.array([205.0, 208.0, 214.0]), np.array([236.0, 168.0, 92.0]))    # the first half grey, the other warm


class CutError(Exception):
    """A line for the user, or for Claude"""


def frame(p, down=None):
    """(the model as the print lies at its chosen size, way up and mirror, standing on the bed, before Forge fits it to
    the bed; the designer's settings). down: another side of the file on the bed (choices.SIDES), as the cut wants it"""
    import prepare
    model, designer = split.source_of(p)
    d = dict(p.data, **({"down": down} if down else {}))
    model, _ = prepare.shaped(d, model, designer)
    return model.on_bed(), designer


def checked(model, axis, at):
    if axis not in AXES:
        raise CutError("axis is x (left to right), y (front to back) or z (up)")
    try:
        at = float(at)
    except (TypeError, ValueError):
        raise CutError("at is mm from its %s" % SIDES.get(axis, SIDES["z"])[0]) from None
    long = float(model.size()[AXES[axis]])
    if not EDGE <= at <= long - EDGE:
        raise CutError("it is %g mm along %s: cut between %g and %g mm" % (round(long, 1), axis, EDGE, round(long - EDGE, 1)))
    return at


def objects(path):
    """Each object PrusaSlicer wrote, as it had it: the halves of one cut share their places"""
    r = threemf.Reader(path)
    with r.zip:
        found = r.model("3D/3dmodel.model").objects
    return [mesh.Mesh(np.frombuffer(o["v"], dtype=np.float64), np.frombuffer(o["f"], dtype=np.int64))
            for o in found.values() if len(o["f"])]


def cut_mesh(model, axis, at):
    """(the half below, left or in front of the cut, the other), closed, where they were in model"""
    import slicer
    at = checked(model, axis, at)
    up = UP[axis]
    with tempfile.TemporaryDirectory(prefix="forge-cut-") as tmp:
        whole, out = os.path.join(tmp, "whole.3mf"), os.path.join(tmp, "cut.3mf")
        threemf.write(whole, mesh.Mesh(model.v[:, up], model.f), [(0, 0)])
        try:
            # PrusaSlicer stands the model on the bed as it reads it: the height is from its bottom
            code, output = slicer.run(["--cut", "%.4f" % at, "--export-3mf", "-o", out, whole])
        except slicer.SliceError as e:
            raise CutError(str(e)) from None
        if code != 0 or not os.path.exists(out):
            raise CutError("PrusaSlicer couldn't cut it: " + (" ".join(slicer.said(output))[-300:] or "it gave no reason"))
        found = objects(out)
    if len(found) < 2:
        raise CutError("PrusaSlicer's cut left it whole")
    # Below the cut: what ends at its height, counted from the lowest of them all
    plane = min(m.low()[2] for m in found) + at
    low = [m for m in found if m.high()[2] <= plane + OFF]
    high = [m for m in found if m.high()[2] > plane + OFF]
    if not low or not high:
        raise CutError("PrusaSlicer's cut left nothing on one side")
    halves = []
    for ms in (low, high):
        m = mesh.join(ms)
        v = np.empty_like(m.v)
        v[:, up] = m.v                      # the axis back where it was
        halves.append(mesh.Mesh(v, m.f))
    both = mesh.join(halves)
    if np.abs(both.size() - model.size()).max() > OFF:
        raise CutError("PrusaSlicer's cut changed its size: it can't be cut so")
    shift = model.low() - both.low()
    return tuple(mesh.Mesh(h.v + shift, h.f) for h in halves)


def facts(halves, axis, bed):
    """Each half for a card or Claude: its side, size as it lies (mm), whether it fits the bed and whether it is closed"""
    import rules
    out = []
    for side, h in zip(SIDES[axis], halves, strict=True):
        fixed = mesh.repair(h)[1]
        out.append({"side": side, "size_mm": [round(float(x), 1) for x in h.size()],
                    # Printed at full size: Forge lays a half on another side before it makes one smaller (rules.fitted)
                    "fits": bool(rules.fitted(h.on_bed(), bed)[2] >= 1), "closed": fixed["open"] == 0})
    return out


def picture(halves, axis, path):
    """The cut on the model: its halves drawn apart along the axis, in two tints, as the library's picture is drawn"""
    import render
    k = AXES[axis]
    gap = np.zeros(3)
    gap[k] = GAP * float(mesh.join(halves).size().max())
    second = mesh.Mesh(halves[1].v + gap, halves[1].f)
    tint = np.concatenate([np.tile(TINTS[0], (len(halves[0].f), 1)), np.tile(TINTS[1], (len(second.f), 1))])
    render.picture(mesh.join([halves[0], second]), path, tint)


def planned(parts, axis, material):
    """parts: two of {name, material}, the first the half below, left or in front: checked, names cleaned"""
    import materials
    if not isinstance(parts, list) or len(parts) != 2 or not all(isinstance(x, dict) for x in parts):
        raise CutError("give two parts, each {name, material}: the %s half first" % SIDES[axis][0])
    out = []
    for x in parts:
        name = " ".join(str(x.get("name") or "").split())[:split.NAME]
        if not name:
            raise CutError("each part needs a name")
        m = x.get("material") or material
        if m not in materials.ids():
            raise CutError("no such material: %s (there are %s)" % (m, ", ".join(materials.ids())))
        out.append({"name": name, "material": m})
    if groups.same(out[0]["name"], out[1]["name"]):
        raise CutError("the two parts are both called %s" % out[0]["name"])
    return out


def make(p, axis, at, parts, group=None, down=None):
    """The halves as new prints, in the group, and p to the trash. {prints: [{id, name, copies}], group, trashed, was,
    notes}"""
    import cli
    import prepare
    cli.may_trash(p)                        # before anything is made: a print under way or waiting stays whole
    d = p.data
    model, designer = frame(p, down)
    plan = planned(parts, axis, d["material"])
    halves = cut_mesh(model, axis, at)
    group = groups.clean(group or d.get("group") or d["name"])
    url = None
    with contextlib.suppress(OSError), open(p.path("source", "source.url"), encoding="utf-8") as f:
        url = next((line[4:].strip() for line in f if line.startswith("URL=")), None)
    made, notes = [], []
    try:
        with tempfile.TemporaryDirectory(prefix=".cut-", dir=library.root()) as tmp:
            for part, half, side in zip(plan, halves, SIDES[axis], strict=True):
                path = os.path.join(tmp, importer.free_name(tmp, library.slug(part["name"]) + ".3mf"))
                split.write_part(path, half, designer)
                q, _ = prepare.add(path, name=part["name"], url=url)
                made.append(q)
                with q.locked():
                    # Lying as it was cut: its size, mirror and way up are the whole's already
                    chosen = {k: d[k] for k in ("infill", "supports") if d.get(k) is not None}
                    prepare.choose(q, part["material"], None, None, down="bottom", **chosen)
                    q.data.update(tuned=d.get("tuned"), tuned_material=d.get("tuned_material"))
                    if q.data["tuned"]:
                        prepare.relay(q)
                    want = d.get("copies", 1)
                    prepare.choose(q, None, max(1, min(want, q.data["max_copies"])))
                    if want > q.data["copies"]:
                        notes.append("%s: only %d of %d fit on the bed" % (part["name"], q.data["copies"], want))
                    if q.data.get("scale_now", 100) < 100:
                        notes.append("%s is too big for the bed: Forge makes it %g %%" % (part["name"], q.data["scale_now"]))
                    q.data.update(slice=None, cut_from=d["name"], cut={"axis": axis, "at": round(float(at), 2), "side": side})
                    q.save()
        group, _ = groups.put(made, group)
        # Last: a whole that can't go (started printing meanwhile, a trash that fails) keeps none of its halves
        trashed = cli.throw_away(p)
    except BaseException:
        for q in made:
            with contextlib.suppress(Exception):
                shutil.rmtree(q.folder)
        raise
    return {"prints": [{"id": q.id, "name": q.data["name"], "copies": q.data["copies"]} for q in made],
            "group": group, "trashed": trashed, "was": {"id": p.id, "name": d["name"]}, "notes": notes}


def look(p, axis, at, down=None):
    """What a cut would make, made of nothing: the whole's measures as cut and each half's"""
    import slicer
    model, _ = frame(p, down)
    halves = cut_mesh(model, axis, at)
    return {"print": p.id, "name": p.data["name"], "size_mm": [round(float(x), 1) for x in model.size()],
            "axis": axis, "at": float(at), "parts": facts(halves, axis, slicer.bed(p.data["printer"]))}


def cut_cmd(args):
    import cli
    p = library.find(args.print)
    if not args.name:
        seen = look(p, args.axis, args.at, args.down)
        cli.out(args, seen, ["%s, %s mm, cut along %s at %g mm:" % (seen["name"], " × ".join("%g" % x for x in seen["size_mm"]),
                                                                     args.axis, args.at)]
                + ["  %-6s %s mm%s%s" % (x["side"], " × ".join("%g" % n for n in x["size_mm"]),
                                         "" if x["fits"] else ", too big for the bed", "" if x["closed"] else ", not closed")
                   for x in seen["parts"]]
                + ["Cut it: nightforge cut %s %s %g --name NAME --name NAME" % (library.slug(seen["name"]), args.axis, args.at)])
        return
    if len(args.name) != 2:
        raise CutError("give --name twice: the %s half's, then the other's" % SIDES.get(args.axis, SIDES["z"])[0])
    given = (args.material or []) + [None] * 2
    done = make(p, args.axis, args.at, [{"name": n, "material": m} for n, m in zip(args.name, given[:2], strict=True)],
                args.group, args.down)
    cli.out(args, done, ["%s is now the group %s: %s. The whole is in the trash (nightforge restore %s)."
                         % (done["was"]["name"], done["group"], ", ".join(x["name"] for x in done["prints"]),
                            done["trashed"])] + done["notes"])


def commands(command):
    """Adds cut to cli.py's parser; command is its helper"""
    import choices
    c = command("cut", cut_cmd, "a model in two by a plane: what the halves would be, or with --name, them as prints in a group",
                "print")
    c.add_argument("axis", choices=list(AXES), help="x left to right, y front to back, z up")
    c.add_argument("at", type=float, help="mm from its left, front or the bed, as it lies at its chosen size")
    c.add_argument("--name", action="append", help="twice: the half below, left or in front, then the other")
    c.add_argument("--material", action="append", type=str.lower, help="the halves' materials, in that order (the whole's)")
    c.add_argument("--down", choices=list(choices.SIDES), help="the side of the file on the bed, as cut (its own way)")
    c.add_argument("--group", help="the group's name: the model's group or name")
