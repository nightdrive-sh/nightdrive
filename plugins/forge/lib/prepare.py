"""From a file to G-code (#4468): added to the library, made printable (repair, way up, rules), laid out and sliced."""
import contextlib
import copy
import hashlib
import json
import os
import shutil

import choices
import glb
import importer
import library
import materials
import mesh
import orient
import plate
import render
import rules
import slicer
import threemf
import together
import tuning

MATERIAL = "pla"


class PlateError(Exception):
    """Its text is for the user."""


def brim(project):
    """Its brim in effect: the rules' or designer's, or the print's own (tuning.py)"""
    return float(choices.settings(project.data).get("brim_width", 0))


def lay_out(project, model, copies):
    places = plate.places(copies, project.data["size"], slicer.bed(project.data["printer"]), brim(project))
    if places is None:
        raise PlateError("%d copies don't fit on the bed: at most %d do" % (copies, project.data["max_copies"])
                         if copies > 0 else "at least one copy")
    tmp = project.path(".plate.tmp")
    threemf.write(tmp, model, places)
    os.replace(tmp, project.path("plate.3mf"))


def make_printable(project, name, brim=0):
    """Reads source/<name>, repairs it, turns it the best way up, applies the rules, and writes plate.3mf and what was
    changed to the project (not saved here)."""
    d = project.data
    read, designer, notes = importer.read(project.path("source", name))
    model, fixed = mesh.repair(read)
    changes = list(notes)
    if fixed["filled"]:
        changes.append("Repaired: %d hole%s closed" % (fixed["filled"], "" if fixed["filled"] == 1 else "s"))
    if fixed["open"]:
        changes.append("The model isn't quite whole: check the result")
    model, lines = shaped(d, model, designer)
    changes += lines
    bed = slicer.bed(d["printer"])
    drawn = [round(float(x), 2) for x in model.size()]           # a measure's axes (choices.scale_to)
    model, lines, smaller = rules.fitted(model, bed)
    changes += lines
    d["scale_now"] = round((d.get("scale") or 100) * smaller, 1)
    model = model.on_bed()
    settings, lines = rules.settings(model, bed, designer, brim)
    size = [round(float(x), 2) for x in model.size()]
    d.update(model=name, size=size, drawn_size=drawn, settings=settings,
             changes=changes + lines, from_designer=bool(designer), brim=brim,
             slice=None)
    # The brim in effect, the print's own among it (the parameter brim is the template's, a default of the rules')
    d["max_copies"] = plate.most(size, bed, float(choices.settings(d).get("brim_width", 0)))
    d["copies"] = min(d["copies"], d["max_copies"])
    # Named for what it is made from, so a changed model gets a new one. Drawn before plate.3mf changes: a picture that
    # fails (a full disk, a cache not writable) would leave plate.3mf another model's than project.json's (#4792)
    # A mirrored one has the same size: its own picture (#5494), and the unmirrored keep theirs
    key = json.dumps([d["sha256"], name, size, render.VERSION] + (["mirror", d["mirror"]] if d.get("mirror") else []))
    d["picture"] = hashlib.sha256(key.encode()).hexdigest()[:24] + ".png"
    render.picture(model, os.path.join(library.cache(), d["picture"]))
    lay_out(project, model, d["copies"])
    with contextlib.suppress(FileNotFoundError):
        os.unlink(project.path("plate.gcode"))          # another model's


def shaped(d, model, designer):
    """(the model as the user chose it, the lines saying so): mirrored, turned and sized, before Forge fits it to the bed.
    join.py lays a print so too"""
    changes = []
    # Mirrored as the user chose (#5494), first: its sides and way up are then the mirrored one's, as the page shows it
    if d.get("mirror"):
        model = choices.mirrored(model, d["mirror"])
        changes.append("Mirrored %s, as you chose" % choices.MIRRORS[d["mirror"]].lower())
    # Saved in a slicer: its designer chose the way up. A template's lies the way it is meant to (templates.py)
    # The side the user chose to lie on the bed, of the model as its file has it (#5403), else Forge's own way
    turned = (choices.turn(model, d["down"]) if d.get("down")
              else None if designer or d.get("template") else orient.best(model))
    if turned is not None:
        model = turned
        changes.append(choices.SAID[d["down"]] if d.get("down") else "Turned to print with less hanging in the air")
    # The size the user chose (#5493), of the file's own: the source stays as it is
    if d.get("scale"):
        model = model.scaled(d["scale"] / 100)
        changes.append("Made %g %% of its file's size, as you chose" % d["scale"])
    return model, changes


def ensure_picture(project):
    """The model's picture in the cache, made again when that was emptied; None when it can't be."""
    path = os.path.join(library.cache(), os.path.basename(project.data["picture"]))
    if not os.path.exists(path):
        try:
            render.picture(together.whole(project) if project.data.get("parts")
                           else threemf.read_object(project.path("plate.3mf")), path)
        except (OSError, KeyError, mesh.ModelError, ValueError):
            return None
    return path


def ensure_mesh(project):
    """The model for the window's 3D view, in the cache beside its picture; None when it can't be made, or
    for a plate of several, whose models are in its layout."""
    if project.data.get("parts"):
        return None
    path = glb.cached(library.cache(), project.data["picture"])
    if not os.path.exists(path):
        try:
            glb.write(threemf.read_object(project.path("plate.3mf")), path)
        except (OSError, KeyError, mesh.ModelError, ValueError):
            return None
    return path


def layout(project, copies=None):
    """Where the copies lie, for the window to draw: the bed (mm), each copy's middle from the bed's corner, and the brim.
    A plate of several models has its own (together.py)."""
    if project.data.get("parts"):
        return together.layout(project)
    d, b = project.data, slicer.bed(project.data["printer"])
    copies = min(copies or d["copies"], d["max_copies"])
    return {"copies": copies, "bed": list(b), "brim": brim(project), "places": plate.places(copies, d["size"], b, brim(project))}


def add(path, name=None, url=None, model=None):
    """(project, whether it is new): the same file twice is the print that is there already."""
    if not os.path.isfile(path):
        raise mesh.ModelError("no such file: %s" % path)
    sha = library.digest(path)
    there = library.same_source(sha)
    if there and not name and (not model or model == there.data["model"]):
        return there, False
    with library.new(name or library.title(path)) as p:
        models = importer.bring(path, p.path("source"))
        if model and model not in models:
            raise mesh.ModelError("no model %s in it: there are %s" % (model, ", ".join(models)))
        if url:
            with open(p.path("source", "source.url"), "w", encoding="utf-8") as f:
                f.write("[InternetShortcut]\nURL=%s\n" % " ".join(url.split()))
        p.data.update(sha256=sha, url=url, models=models, printer=slicer.PRINTER, material=MATERIAL, copies=1)
        make_printable(p, model or models[0])
    return p, True


# What a new print of the same file takes from the one it is made from (copy_of): its file and choices, not its name,
# history, slice or the conversations about it
COPIED = ("version", "sha256", "url", "models", "model", "printer", "material", "copies", "infill", "supports", "down",
          "scale", "mirror", "tuned", "tuned_material", "brim", "template", "group")


def copy_of(project, name, mark=None):
    """A new print of project's file with its choices (#5494: a left-hand version beside the right), made printable
    again; project stays as it is. mark goes in its data, so a retry finds it made (model_offer.apply)"""
    with library.new(name) as p:
        for f in os.listdir(project.path("source")):
            src = project.path("source", f)
            if os.path.isfile(src):
                shutil.copy2(src, p.path("source", f))
        p.data.update({k: copy.deepcopy(project.data[k]) for k in COPIED if k in project.data}, copied_from=project.id)
        if mark:
            p.data["made_by"] = mark
        make_printable(p, p.data["model"], own_brim(p.data))
    return p


def slice_key(d):
    """What the G-code depends on: a change in any of it, a profile's too, and it is sliced again."""
    h = hashlib.sha256(json.dumps([d["sha256"], d["model"], d["size"], d["settings"], d["material"], d["copies"],
                                   *choices.key(d)], sort_keys=True).encode())
    for p in (("printer", d["printer"]), ("print", slicer.QUALITY), ("filament", materials.base(d["material"]))):
        with open(slicer.profile(*p), "rb") as f:
            h.update(f.read())
    # #5491's: the print's own and the material's as the user has it, which the profiles' files don't show
    h.update(json.dumps([choices.settings(d), tuning.slicer_pairs(d)], sort_keys=True).encode())
    return h.hexdigest()


def relay(project):
    """Laid out again for a brim of another width (tuning_cli.tune): as many copies as then fit"""
    d = project.data
    d["max_copies"] = plate.most(d["size"], slicer.bed(d["printer"]), brim(project))
    d["copies"] = min(d["copies"], d["max_copies"])
    lay_out(project, threemf.read_object(project.path("plate.3mf")), d["copies"])


def own_brim(d):
    """The brim a template gives its prints whatever their base (make_printable's brim), kept since #5403; one made
    before has it from its template, if that is still there"""
    if "brim" in d or not d.get("template"):
        return d.get("brim", 0)
    import templates
    try:
        return templates.find(d["template"]["id"])["brim"]
    except templates.TemplateError:
        return 0


def choose(project, material=None, copies=None, model=None, **chosen):
    """The choices into project.data (saved by the caller, under project.locked()), without slicing: the window slices
    them, as Print does. chosen: infill, supports, down, scale, mirror (choices.py), each only when given; "auto" gives it back to
    Forge. Another side down, size or mirror is another shape, as another model is: made printable again, and fewer copies may
    fit."""
    d = project.data
    if material and material not in materials.ids():
        raise PlateError("no such material: %s (there are %s)" % (material, ", ".join(materials.ids())))
    given = {k: getattr(choices, k)(v) for k, v in chosen.items() if v is not None}
    if d.get("parts") and (any(v != d.get(k) for k, v in given.items()) or copies is not None and copies != d["copies"]):
        raise PlateError("a plate of several models has no copies or choices of its own: choose each model's, and lay them out again")
    for k in ("infill", "supports"):
        if k in given:
            d[k] = given[k]
    turned = False
    if model and model != d["model"]:
        if model not in d["models"]:
            raise PlateError("no model %s in it: there are %s" % (model, ", ".join(d["models"])))
        d["down"] = d["scale"] = None   # of another shape: a side of the one before isn't one of it, nor its size
        given.pop("down", None)
        given.pop("scale", None)
        make_printable(project, model, own_brim(d))
        turned = True
    reshaped = [k for k in ("down", "scale", "mirror") if k in given and given[k] != d.get(k)]
    if reshaped:
        d.update({k: given[k] for k in reshaped})
        make_printable(project, d["model"], own_brim(d))
        turned = True
    d["material"] = material or d["material"]
    # Turned, fewer may fit than were asked for: as many as do, as the page then shows, never a plate that has
    # another number of copies than project.json says (make_printable has laid out the ones that fit already)
    if copies is not None and turned:
        copies = min(copies, d["max_copies"])
    if copies is not None and copies != d["copies"]:
        lay_out(project, threemf.read_object(project.path("plate.3mf")), copies)
        d["copies"] = copies


def slice_project(project, material=None, copies=None, model=None, **chosen):
    """plate.gcode for these choices, which the project then keeps. Sliced only when something changed."""
    with project.locked():
        d = project.data
        choose(project, material, copies, model, **chosen)
        key, gcode = slice_key(d), project.path("plate.gcode")
        if not d.get("slice") or d["slice"]["key"] != key or not os.path.exists(gcode):
            d["slice"] = None
            project.save()          # the choices stay even if slicing fails
            d["slice"] = {"key": key, **slicer.slice_plate(project.path("plate.3mf"), gcode, d["material"],
                                                           choices.settings(d), d["printer"],
                                                           extra=tuning.slicer_pairs(d))}
        project.save()
    return d["slice"]
