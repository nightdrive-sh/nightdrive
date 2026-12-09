"""What Claude runs on the draft it wrote (#4626): does it read as a template, does it make a model at its own sizes and at
each field's limits, does that fit the printer and print, and how does it look. What passes is the template from then on.

Problems are what must be put right before it is; notes are worth knowing, and Claude weighs them.
"""
import concurrent.futures
import os
import re
import tempfile
import time

import numpy as np

import design
import mesh
import prepare
import render
import rules
import scad
import slicer
import templates
import threemf
from templates import TemplateError
from words import duration

ICONS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "Icons.qml")
FIELDS = 8                  # more than this is a form, not a template
LABEL = 36                  # letters of a label and its hint: more don't fit over the field
LIMIT = 30                  # seconds one model may take here
SLOW = 4                    # and what the window, which makes it again at every pause in the typing, is slow with
MOST_AT_ONCE = 4            # models made at the same time, where the RAM has room for each one's scad.MEMORY
LIFTED = 0.3                # mm over the bed: a piece that begins there is printed on nothing
VIEWS = ((-30, 28), (150, 28), (0, 89.9), (-30, -35))
VIEWS_SAID = "from the front left, from the back right, from straight above, and from below"


def at_once():
    """How many models are made at once: each may take scad.MEMORY, so 4 on 16 GiB, 1 on 8 GB (#4792)."""
    try:
        ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError):
        return 1
    return max(1, min(MOST_AT_ONCE, ram // scad.MEMORY))


def icons():
    with open(ICONS, encoding="utf-8") as f:
        return set(re.findall(r'^\s*"([a-z0-9-]+)": \d+', f.read(), re.M))


def pieces(m):
    """[(its lowest point, its volume)] of the parts that don't touch each other. A hollow inside has a volume below 0."""
    label = rules.patches(len(m.f), rules.neighbours(m.f)[0])
    out = []
    for one in np.unique(label):
        c = m.corners()[label == one]
        out.append((float(c[:, :, 2].min()), float(np.einsum("ij,ij->", c[:, 0], np.cross(c[:, 1], c[:, 2])) / 6)))
    return out


def model(path, vals, folder, name):
    """(its mesh on the bed, what is left open in it, OpenSCAD's warnings, the seconds it took)"""
    out, began = os.path.join(folder, name + ".stl"), time.monotonic()
    warned = scad.make(path, vals, out, own=True, timeout=LIMIT)
    took = time.monotonic() - began
    m, fixed = mesh.repair(mesh.read_stl(out))
    return m, fixed["open"] + fixed["filled"], warned, took


def too_big(m, bed):
    return None if rules.best_spin(m, bed)[0] >= 1 else "%d × %d × %d mm is too big: the printer takes %d × %d × %d" % (*(round(float(x)) for x in m.size()), *bed)


def faults(m, left):
    """What is wrong with a model whatever its size."""
    out = []
    if left:
        out.append("its surface isn't whole: parts that only touch at an edge or a face must overlap by 0.01 mm or more")
    low = float(m.low()[2])
    floating = [z - low for z, volume in pieces(m) if volume > 0 and z - low > LIFTED]
    if floating:
        out.append("%d piece%s in the air, from %.1f mm up: each part stands on the bed or is joined to another"
                   % (len(floating), " floats" if len(floating) == 1 else "s float", min(floating)))
    return out


def extremes(template, path, vals, folder, bed):
    """Each number at its least and its most with the others as they are, then all of them at once: the problems, the notes."""
    numbers = [f for f in template["fields"] if f["kind"] == "number"]
    tries = [("%s at %g" % (f["label"], f[end]), {**vals, f["id"]: f[end]}, True) for f in numbers for end in ("min", "max")]
    if len(numbers) > 1:
        tries += [("every field at its %s" % said, {**vals, **{f["id"]: f[end] for f in numbers}}, False)
                  for end, said in (("min", "least"), ("max", "most"))]
    problems, notes = [], []

    def one(i):
        said, v, _ = tries[i]
        try:
            m, left, warned, _ = model(path, v, folder, "try-%d" % i)
            return [("%s: %s" % (said, x)) for x in [*warned[:1], *faults(m, left), too_big(m, bed)] if x]
        except (TemplateError, mesh.ModelError) as e:
            return ["%s: %s" % (said, e)]
    with concurrent.futures.ThreadPoolExecutor(at_once()) as pool:
        for (_, _, alone), found in zip(tries, pool.map(one, range(len(tries))), strict=True):
            (problems if alone else notes).extend(found)
    return problems, notes


def sliced(m, settings, bed, folder):
    """(the estimate, notes)"""
    if not slicer.command():
        return None, ["not sliced: PrusaSlicer isn't installed"]
    plate = os.path.join(folder, "plate.3mf")
    threemf.write(plate, m, [(bed[0] / 2, bed[1] / 2)])
    try:
        s = slicer.slice_plate(plate, os.path.join(folder, "plate.gcode"), prepare.MATERIAL, settings)
    except slicer.SliceError as e:
        return None, [str(e)]
    return {k: s[k] for k in ("seconds", "grams", "layers")}, ["the slicer says: " + w for w in s["warnings"]]


def check(name):
    """{ok, problems, notes, size, estimate, picture}. With no problems the draft is the template."""
    folder = design.folder(name)
    content = design.text(os.path.join(folder, design.DRAFT))
    asked = design.text(os.path.join(folder, templates.ASKED)) or ""      # a rename while it is checked: accept keeps it
    if content is None:
        raise TemplateError("there is no %s in %s yet" % (design.DRAFT, folder))
    r = {"id": name, "ok": False, "problems": [], "notes": [], "size": None, "estimate": None, "picture": None}
    with tempfile.TemporaryDirectory(prefix="forge-check-") as tmp:
        path = os.path.join(tmp, design.DRAFT)          # what is checked is what is accepted, whatever is written meanwhile
        design.write(path, content)
        try:
            t = templates.read(path, name)
            vals = templates.values(t, {})
            m, left, warned, took = model(path, vals, tmp, "model")
        except (TemplateError, mesh.ModelError) as e:
            return {**r, "problems": [str(e)]}
        m, bed = m.on_bed(), slicer.bed()
        r["size"] = [round(float(x), 1) for x in m.size()]
        r["picture"] = os.path.join(folder, design.PICTURE)
        render.sheet(m, r["picture"], VIEWS)
        big = too_big(m, bed)
        r["problems"] += warned[:5] + faults(m, left) + ([big] if big else [])
        if t["icon"] not in icons():
            r["problems"].append("there is no icon %s: another Lucide name" % t["icon"])
        if not t["fields"]:
            r["problems"].append("it has no fields: the sizes the user may want to change are fields")
        if len(t["fields"]) > FIELDS:
            r["problems"].append("%d fields are too many: at most %d, the ones that matter" % (len(t["fields"]), FIELDS))
        r["problems"] += ["%s (%s) is too long over its field: at most %d letters, the hint with it" % (f["label"], f["hint"], LABEL)
                          for f in t["fields"] if len(f["label"] + f["hint"]) > LABEL]
        if took > SLOW:
            r["notes"].append("it takes %d s to make, at every change of a field: a lower $fn, fewer minkowski and hull" % took)
        solid = sum(volume > 0 for _, volume in pieces(m))
        if solid > 1:
            r["notes"].append("it is %d separate pieces" % solid)
        if not r["problems"]:
            problems, notes = extremes(t, path, vals, tmp, bed)
            r["problems"] += problems
            r["notes"] += notes
        if not r["problems"]:
            settings, lines = rules.settings(m, bed, {}, t["brim"])
            r["estimate"], said = sliced(m, settings, bed, tmp)
            r["notes"] += lines + said
    r["ok"] = not r["problems"]
    if r["ok"]:
        design.accept(name, content, asked)
    return r


def said(r):
    """The same in lines, as Claude reads it."""
    lines = ["It passed, and the user sees it now." if r["ok"] else "Not yet: the user still sees the one before. Put these right and check again."]
    lines += ["PROBLEM " + x for x in r["problems"]] + ["note    " + x for x in r["notes"]]
    if r["size"]:
        lines.append("size    %g × %g × %g mm at its own values" % tuple(r["size"]))
    if r["estimate"]:
        lines.append("print   %s, %g g in %s" % (duration(r["estimate"]["seconds"]), round(r["estimate"]["grams"] or 0, 1), prepare.MATERIAL.upper()))
    if r["picture"]:
        lines.append("picture %s (%s): look at it with Read" % (r["picture"], VIEWS_SAID))
    return lines
