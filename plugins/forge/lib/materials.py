"""Materials of the user's own (#5525): "PLA+" made from PLA, with a name of its own and its own values over PLA's.

Forge's own materials are its filament profiles (slicer.materials(): pla, petg), never changed. One of the user's has:
- an id made from its name ("PLA+" is pla-plus), which prints keep in their project.json's material and which stays
  when it is renamed, so a rename changes no print;
- a base, one of Forge's own: the slicer loads its profile, and the material's values go over it as the user's values
  of PLA do (tuning.py's three layers). So its values are kept where PLA's are, `materials` in the shared settings,
  by its id; the material itself is `custom_materials` there ({"pla-plus": {"name": "PLA+", "base": "pla"}}), so
  every machine printing to the printer has it (docs/sync.md).

Deleted, its prints go back to its base; their own values for it (tuned_material) stay, as they do when a print is
changed to another material."""
import re

import slicer
import tuning

AREA, KEY = tuning.AREA, "custom_materials"     # ndsettings: ~/.config/nightdrive/settings/forge.json
NAME_MOST = 40                                  # characters: a name fits the window's list and a menu row
ID_FORM = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


class MaterialError(tuning.TuningError):
    """Its text is for the user (or Claude)."""


def builtin():
    return slicer.materials()


def custom():
    """{id: {"name", "base"}} of the user's, in the order made. Checked as read: the shared settings come from other
    machines, and an id reaches a file name (the base's profile) only through a base that is one of Forge's own"""
    import ndsettings
    found = ndsettings.get(AREA, KEY)
    out = {}
    for mid, m in (found.items() if isinstance(found, dict) else ()):
        if isinstance(mid, str) and ID_FORM.fullmatch(mid) and mid not in builtin() and isinstance(m, dict) \
                and m.get("base") in builtin() and isinstance(m.get("name"), str) and m["name"].strip():
            out[mid] = {"name": m["name"].strip()[:NAME_MOST], "base": m["base"]}
    return out


def ids():
    """Every material a print can have: Forge's own, then the user's"""
    return builtin() + list(custom())


def base(material):
    """The profile a material is sliced with: Forge's own material itself, the base of one of the user's"""
    if material in builtin():
        return material
    m = custom().get(material)
    if not m:
        raise MaterialError("no such material: %s (there are %s)" % (material, ", ".join(ids())))
    return m["base"]


def label(material):
    """As a person reads it: "PLA", "PLA+". One that is gone (a print's history) is its id in capitals"""
    m = custom().get(material)
    if m:
        return m["name"]
    return tuning.profile("filament", material)["filament_type"] if material in builtin() else str(material or "?").upper()


def find(text):
    """A material by its id or its name, in any case: "pla-plus", "PLA+" """
    t = str(text).strip().lower()
    for mid in ids():
        if t in (mid, label(mid).lower()):
            return mid
    raise MaterialError("no such material: %s (there are %s)" % (text, ", ".join(ids())))


def slug(name):
    """An id for a name: lower case letters, digits and dashes, a + as "plus" ("PLA+" is pla-plus)"""
    s = re.sub(r"[^a-z0-9]+", "-", name.lower().replace("+", " plus ")).strip("-")
    return s or "material"


def checked_name(name, but=None):
    name = " ".join(str(name or "").split())
    if not name:
        raise MaterialError("a material needs a name")
    if len(name) > NAME_MOST:
        raise MaterialError("a material's name is at most %d characters" % NAME_MOST)
    for mid in ids():
        if mid != but and name.lower() in (mid, label(mid).lower()):
            raise MaterialError("there is a material %s already" % label(mid))
    return name


def new(name, source, values=None):
    """One of the user's, made from `source` (Forge's own or the user's): its base is the source's, and its values the
    source's as the user has them, with `values` ({key: value}) over them. Returns its id"""
    source = find(source)
    name = checked_name(name)
    root = base(source)
    given = {}
    for k, v in (values or {}).items():
        key = tuning.key(k)
        if not key.material:
            raise MaterialError("%s is a print's setting, not a material's" % key.label)
        given[key.name] = tuning.parse(key, v)
    mine = {**tuning.own(source), **given}
    mine = {k: v for k, v in mine.items() if not tuning.redundant(k, v, root)}
    taken = set(ids())
    mid, n = slug(name), 2
    while mid in taken:
        mid, n = "%s-%d" % (slug(name), n), n + 1
    import ndsettings

    def change(now):
        made = now.get(KEY) if isinstance(now.get(KEY), dict) else {}
        own = now.get(tuning.KEY) if isinstance(now.get(tuning.KEY), dict) else {}
        out = {KEY: {**made, mid: {"name": name, "base": root}}}
        # Values left over under this id (a material of the name deleted on a machine that had none of it) go
        if mine or mid in own:
            out[tuning.KEY] = {**{m: x for m, x in own.items() if m != mid}, **({mid: mine} if mine else {})} or None
        return out
    ndsettings.update(AREA, change)
    return mid


def theirs(material):
    """The id of one of the user's, or why it isn't one"""
    mid = find(material)
    if mid in builtin():
        raise MaterialError("%s is one of Forge's own materials: it can't be renamed or deleted (material reset %s "
                            "takes your values of it away)" % (label(mid), mid))
    return mid


def rename(material, name):
    """A new name; the id stays, and with it every print in it. Returns the id"""
    mid = theirs(material)
    name = checked_name(name, but=mid)
    import ndsettings

    def change(now):
        made = dict(now.get(KEY) or {})
        made[mid] = {**made[mid], "name": name}
        return {KEY: made}
    ndsettings.update(AREA, change)
    return mid


def delete(material):
    """Gone, with its values. Its prints go back to its base first, so none is left in a material there isn't; they
    are sliced again when next opened. Returns (its base, the prints moved)"""
    import library
    mid = theirs(material)
    root = base(mid)
    moved = []
    for p in library.all_projects():
        if p.data.get("material") == mid:
            with p.locked():                        # read again under its lock
                if p.data.get("material") == mid:
                    p.data["material"], p.data["slice"] = root, None
                    p.save()
                    moved.append(p)
    import ndsettings

    def change(now):
        made = {m: x for m, x in (now.get(KEY) or {}).items() if m != mid}
        own = now.get(tuning.KEY) if isinstance(now.get(tuning.KEY), dict) else {}
        out = {KEY: made or None}
        if mid in own:
            out[tuning.KEY] = {m: x for m, x in own.items() if m != mid} or None
        return out
    ndsettings.update(AREA, change)
    return root, moved
