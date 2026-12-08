"""A template's model (templates.py) for the window to show, and as a print in the library, whose fields can be changed
later (#4586)."""
import os
import shutil

import glb
import library
import mesh
import plate
import prepare
import rules
import slicer
import templates
from templates import TemplateError


def model(template, vals):
    """(the STL, its mesh standing on the bed). One too big is refused: make_printable would make it smaller, and the sizes
    asked for would be wrong."""
    stl = templates.build(template, vals)
    m = mesh.repair(mesh.read_stl(stl))[0].on_bed()
    bed = slicer.bed()
    room, angle = rules.best_spin(m, bed)
    if room < 1:
        raise TemplateError("it would be %d × %d × %d mm, and the printer takes %d × %d × %d" % (*(round(float(x)) for x in m.size()), *bed))
    return stl, m if angle == 0 else m.turned(rules.spin(angle)).on_bed()


def preview(name, given):
    """What the window draws as the user types: the model, its size and its place on the bed. Nothing in the library."""
    template = templates.find(name)
    vals = templates.values(template, given)
    stl, m = model(template, vals)
    path = stl[:-4] + ".glb"
    if not os.path.exists(path):
        glb.write(m, path)
    size, bed = [round(float(x), 2) for x in m.size()], slicer.bed()
    return {"template": name, "values": vals, "name": templates.title(template, vals), "mesh": path, "size": size,
            "layout": {"copies": 1, "bed": list(bed), "brim": 0, "places": plate.places(1, size, bed, 0)}}


def fill(project, template, vals):
    """The model into the print, made ready (not saved here)."""
    stl, _ = model(template, vals)
    name = template["id"] + ".stl"
    tmp = project.path("source", ".tmp")
    shutil.copyfile(stl, tmp)
    os.replace(tmp, project.path("source", name))
    project.data.update(sha256=library.digest(stl), models=[name], template={"id": template["id"], "values": vals})
    prepare.make_printable(project, name, template["brim"])


def make(name, given, title=None):
    """(print, whether it is new): the same fields again are the print that is there already."""
    template = templates.find(name)
    vals = templates.values(template, given)
    own = {"id": name, "values": vals}
    there = next((p for p in library.all_projects() if p.data.get("template") == own), None)
    if there and not title:
        return there, False
    with library.new(title or templates.title(template, vals)) as p:
        p.data.update(url=None, printer=slicer.PRINTER, material=prepare.MATERIAL, copies=1)
        fill(p, template, vals)
    return p, True


def change(project, given):
    """Other fields for a print made from a template. Its name follows them unless the user gave it one. Its material,
    copies and history stay. Returns whether anything changed."""
    with project.locked():
        d = project.data
        if not d.get("template"):
            raise TemplateError("%s isn't made from a template" % d["name"])
        template = templates.find(d["template"]["id"])
        was = d["template"]["values"]
        vals = templates.values(template, given, was)
        if vals == was:
            return False
        if d["name"] == templates.title(template, {**vals, **was}):
            d["name"] = templates.title(template, vals)
        fill(project, template, vals)
        project.save()
    return True
