"""Several models of the library printed at once (#4585): a plate of them is a print of its own there, with its own
history, so it is printed again like any other. It has the models in it (plate.3mf), and stays as it is when one of them
is changed or thrown away.

Each model keeps what was chosen for it alone: its way up is in its mesh, its brim, supports and the designer's settings
go into plate.3mf beside it. Only the material is the whole plate's.
"""
import hashlib
import json
import os

import choices
import glb
import library
import materials as made
import mesh
import pack
import render
import rules
import slicer
import threemf
from words import and_text


class TogetherError(Exception):
    """Its text is for the user."""


def brim(part):
    return float(part["settings"].get("brim_width", 0))


def parts_of(project):
    """[(what project.json says of a model, its mesh)]: the print's own, or each one of a plate."""
    with project.locked():
        d, path = project.data, project.path("plate.3mf")
        if d.get("parts"):
            return [({k: v for k, v in part.items() if k != "places"}, threemf.read_object(path, n))
                    for n, part in enumerate(d["parts"], 1)]
        # The skirt goes around them all: the plate's
        settings = {k: v for k, v in choices.settings(d).items() if k != "skirts"}      # its infill and supports too (#5403)
        return [({"id": project.id, "name": d["name"], "sha256": d["sha256"], "model": d["model"], "size": d["size"],
                  "settings": settings, "changes": d["changes"], "copies": d["copies"], "picture": d["picture"],
                  # A mirrored copy (#5494) has the file, size and settings of its original: the other hand all the same
                  **({"mirror": d["mirror"]} if d.get("mirror") else {})},
                 threemf.read_object(path))]


def collect(projects):
    """The models of them all, one that is there twice (alone and on a plate) with its copies added up."""
    found = {}
    for part, model in (x for p in projects for x in parts_of(p)):
        key = json.dumps([part["sha256"], part["model"], part["size"], part["settings"], part.get("mirror")], sort_keys=True)
        if key in found:
            found[key][0]["copies"] += part["copies"]
        else:
            found[key] = (part, model)
    return list(found.values())


def materials(projects):
    return sorted({p.data["material"] for p in projects})


def make(projects, material=None, name=None):
    """(the plate, whether it is new, what is left for the next one: id, name, copies and whether all of it is). The same
    models again are the plate that is there already."""
    projects = list({p.id: p for p in projects}.values())
    if len(projects) < 2:
        raise TogetherError("a plate needs at least two different prints")
    printers = {p.data["printer"] for p in projects}
    if len(printers) > 1:
        raise TogetherError("they are for different printers")
    if not material:
        if len(materials(projects)) > 1:
            raise TogetherError("which material for them all? (%s)"
                                % ", ".join("%s: %s" % (p.data["name"], made.label(p.data["material"])) for p in projects))
        material = projects[0].data["material"]
    if material not in made.ids():
        raise TogetherError("no such material: %s (there are %s)" % (material, ", ".join(made.ids())))
    printer = printers.pop()
    bed, found = slicer.bed(printer), collect(projects)
    places = pack.lay([(p["size"], brim(p), p["copies"]) for p, _ in found], bed)
    left = [{"id": p["id"], "name": p["name"], "copies": p["copies"] - len(at), "all": not at}
            for (p, _), at in zip(found, places, strict=True) if len(at) < p["copies"]]
    on = [({**p, "copies": len(at), "places": at}, m) for (p, m), at in zip(found, places, strict=True) if at]
    if len(on) < 2 <= len(found):
        raise TogetherError("%s don't fit on the bed together: print them one at a time" % and_text([p["name"] for p, _ in found]))
    parts = [p for p, _ in on]
    # Not their names, which may change
    same = [[p["sha256"], p["model"], p["size"], p["settings"], p["places"]] + ([p["mirror"]] if p.get("mirror") else [])
            for p in parts]       # a mirror only where there is one: a plate without stays the one it was
    sha = hashlib.sha256(json.dumps([printer, same], sort_keys=True).encode()).hexdigest()
    there = library.same_source(sha)
    if there:
        with there.locked():
            if there.data["material"] != material:
                there.data.update(material=material, slice=None)
                there.save()
        return there, False, left
    with library.new(name or and_text([p["name"] for p in parts], 3)) as plate:
        os.rmdir(plate.path("source"))
        wide, deep = pack.extent([(p["size"], brim(p), p["copies"]) for p in parts], [p["places"] for p in parts])
        room = min(bed[0] - wide, bed[1] - deep) / 2
        names = ", ".join(p["name"] for p in parts)
        plate.data.update(sha256=sha, url=None, model=names, models=[names], printer=printer, material=material, copies=1,
                          max_copies=1, size=[round(wide, 2), round(deep, 2), max(p["size"][2] for p in parts)],
                          settings={"skirts": "0"} if room < rules.SKIRT else {}, from_designer=False, slice=None,
                          changes=["%s: %s" % (p["name"], c[:1].lower() + c[1:]) for p in parts for c in p["changes"]],
                          parts=parts, picture=sha[:24] + ".png")
        threemf.write_plate(plate.path("plate.3mf"), [(m, p["places"], p["settings"]) for p, m in on])
        render.picture(whole(plate), os.path.join(library.cache(), plate.data["picture"]))
    return plate, True, left


def whole(plate):
    """Everything on the bed as one mesh, for its picture."""
    return threemf.read(plate.path("plate.3mf"))[0]


def layout(plate):
    """Where they lie, for the window: prepare.layout's, the plate as one box in the middle of the bed, and in it the parts,
    each with its model (a .glb in the cache: the same file its own page has)."""
    d, bed = plate.data, slicer.bed(plate.data["printer"])
    return {"copies": 1, "bed": list(bed), "brim": 0, "places": [[bed[0] / 2, bed[1] / 2]],
            "parts": [{"mesh": part_mesh(plate, n), "size": p["size"], "brim": brim(p), "places": p["places"]}
                      for n, p in enumerate(d["parts"], 1)]}


def part_mesh(plate, n):
    path = glb.cached(library.cache(), plate.data["parts"][n - 1]["picture"])
    if not os.path.exists(path):
        try:
            glb.write(threemf.read_object(plate.path("plate.3mf"), n), path)
        except (OSError, KeyError, mesh.ModelError, ValueError):
            return None
    return path
