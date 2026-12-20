"""Materials of the user's own (#5525): "PLA+" made from PLA, with a name of its own and its own values over PLA's.

Forge's own materials are its filament profiles (slicer.materials(): pla, petg), never changed. One of the user's has:
- an id made from its name ("PLA+" is pla-plus), which prints keep in their project.json's material and which stays
  when it is renamed, so a rename changes no print;
- a base, one of Forge's own: the slicer loads its profile, and the material's values go over it as the user's values
  of PLA do (tuning.py's three layers). So its values are kept where PLA's are, `materials` in the shared settings,
  by its id; the material itself is `custom_materials` there ({"pla-plus": {"name": "PLA+", "base": "pla"}}), so
  every machine printing to the printer has it (docs/sync.md).

Deleted, its prints go back to its base; their own values for it (tuned_material) stay, as they do when a print is
changed to another material. Another machine's prints in it go back when read there: the deleted ones' bases are kept
(`deleted_materials`), and a material made again with its name gets another id (pla-plus-2)."""
import re

import slicer
import tuning

AREA, KEY = tuning.AREA, "custom_materials"     # ndsettings: ~/.config/nightdrive/settings/forge.json
GONE = "deleted_materials"                      # {id: base}: where a deleted one's prints go
NAME_MOST = 40                                  # characters: a name fits the window's list and a menu row
ID_FORM = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


class MaterialError(tuning.TuningError):
    """Its text is for the user (or Claude)."""


def builtin():
    return slicer.materials()


def clean(found):
    """{id: {"name", "base"}} as read. Checked: the shared settings come from other machines, and an id reaches a file
    name (the base's profile) only through a base that is one of Forge's own"""
    out = {}
    for mid, m in (found.items() if isinstance(found, dict) else ()):
        if isinstance(mid, str) and ID_FORM.fullmatch(mid) and mid not in builtin() and isinstance(m, dict) \
                and m.get("base") in builtin() and isinstance(m.get("name"), str) and m["name"].strip():
            out[mid] = {"name": m["name"].strip()[:NAME_MOST], "base": m["base"]}
    return out


def custom():
    """{id: {"name", "base"}} of the user's, in the order made"""
    import ndsettings
    return clean(ndsettings.get(AREA, KEY))


def clean_gone(found, made):
    return {mid: b for mid, b in (found.items() if isinstance(found, dict) else ())
            if isinstance(mid, str) and ID_FORM.fullmatch(mid) and mid not in builtin() and mid not in made
            and b in builtin()}


def gone():
    """{id: base} of those deleted. Kept, as a delete moves only its own machine's prints: another machine's prints in
    one are moved when read there (library.load, through moved_to)"""
    import ndsettings
    every = ndsettings.read(AREA)
    return clean_gone(every.get(GONE), clean(every.get(KEY)))


def moved_to(material):
    """The material a print in `material` is in: its base when it was deleted, else itself"""
    if material in builtin() or not isinstance(material, str):
        return material
    return gone().get(material, material)


def ids():
    """Every material a print can have: Forge's own, then the user's"""
    return builtin() + list(custom())


def base(material):
    """The profile a material is sliced with: Forge's own material itself, the base of one of the user's (or of one
    deleted, for a print read before it was moved)"""
    if material in builtin():
        return material
    m = custom().get(material)
    if m:
        return m["base"]
    if material in gone():
        return gone()[material]
    raise MaterialError("no such material: %s (there are %s)" % (material, ", ".join(ids())))


def label(material):
    """As a person reads it: "PLA", "PLA+". One that is gone (a print's history) is its id in capitals"""
    m = custom().get(material)
    if m:
        return m["name"]
    return tuning.profile("filament", material)["filament_type"] if material in builtin() else str(material or "?").upper()


def find(text):
    """A material by its id or its name, in any case: "pla-plus", "PLA+". An id first: the print commands know a
    material only by its id, so a word means the same one in both"""
    t = str(text).strip().lower()
    every = ids()
    if t in every:
        return t
    for mid in every:
        if t == label(mid).lower():
            return mid
    raise MaterialError("no such material: %s (there are %s)" % (text, ", ".join(every)))


def slug(name):
    """An id for a name: lower case letters, digits and dashes, a + as "plus" ("PLA+" is pla-plus)"""
    s = re.sub(r"[^a-z0-9]+", "-", name.lower().replace("+", " plus ")).strip("-")
    return s or "material"


def plain_name(name):
    name = " ".join(str(name or "").split())
    if not name:
        raise MaterialError("a material needs a name")
    if len(name) > NAME_MOST:
        raise MaterialError("a material's name is at most %d characters" % NAME_MOST)
    return name


def names(made, but=None):
    """{word in lower case: the material's name} of every id and name taken, but one's own"""
    out = {}
    for mid in builtin():
        out[mid] = out[label(mid).lower()] = label(mid)
    for mid, m in made.items():
        if mid != but:
            out[mid] = out[m["name"].lower()] = m["name"]
    return out


def name_free(name, made, but=None):
    taken = names(made, but)
    if name.lower() in taken:
        raise MaterialError("there is a material %s already" % taken[name.lower()])


def new(name, source, values=None):
    """One of the user's, made from `source` (Forge's own or the user's): its base is the source's, and its values the
    source's as the user has them, with `values` ({key: value}) over them. Returns its id"""
    source = find(source)
    name = plain_name(name)
    root = base(source)
    given = {}
    for k, v in (values or {}).items():
        key = tuning.key(k)
        if not key.material:
            raise MaterialError("%s is a print's setting, not a material's" % key.label)
        given[key.name] = tuning.parse(key, v)
    mine = {**tuning.own(source), **given}
    mine = {k: v for k, v in mine.items() if not tuning.redundant(k, v, root)}
    import ndsettings
    found = {}

    def change(now):
        # Its name and id checked under the settings' lock, against what is there now: two made at once (Claude and
        # the window) don't take the same id
        made = clean(now.get(KEY))
        name_free(name, made)
        deleted = now.get(GONE) if isinstance(now.get(GONE), dict) else {}
        # No id that is another's id or name (find() would take that one), nor one deleted: prints of it on another
        # machine, not read there since, go to its base, not into a new material of the same name
        taken = {**names(made), **deleted}
        mid, n = slug(name), 2
        while mid in taken:
            mid, n = "%s-%d" % (slug(name), n), n + 1
        found["id"] = mid
        kept = now.get(KEY) if isinstance(now.get(KEY), dict) else {}
        own = now.get(tuning.KEY) if isinstance(now.get(tuning.KEY), dict) else {}
        out = {KEY: {**kept, mid: {"name": name, "base": root}}}
        # Values left over under this id (a material of the name deleted on a machine that had none of it) go
        if mine or mid in own:
            out[tuning.KEY] = {**{m: x for m, x in own.items() if m != mid}, **({mid: mine} if mine else {})} or None
        return out
    ndsettings.update(AREA, change)
    return found["id"]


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
    name = plain_name(name)
    import ndsettings

    def change(now):
        made = clean(now.get(KEY))
        if mid not in made:
            raise MaterialError("no such material: %s" % mid)
        name_free(name, made, but=mid)
        kept = dict(now.get(KEY))
        kept[mid] = {**kept[mid], "name": name}
        return {KEY: kept}
    ndsettings.update(AREA, change)
    return mid


def delete(material):
    """Gone, with its values. Its prints here go back to its base first, so none is left in a material there isn't;
    they are sliced again when next opened. Other machines' are moved when read there (gone()). Returns (its base,
    the prints moved)"""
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
        deleted = now.get(GONE) if isinstance(now.get(GONE), dict) else {}
        out = {KEY: made or None, GONE: {**deleted, mid: root}}
        if mid in own:
            out[tuning.KEY] = {m: x for m, x in own.items() if m != mid} or None
        return out
    ndsettings.update(AREA, change)
    return root, moved


def restore(kept):
    """A delete undone (#5527: Claude's forge_material_delete, its Undo): `kept` is what the delete printed as kept, {deleted:
    its id, name, base, values, moved: [{id}]}. The material again under its id, with its values, and the prints the
    delete moved back in it, those still in its base. Returns its id"""
    if not isinstance(kept, dict):
        raise MaterialError("restore takes what material delete --json printed as kept")
    mid, root = kept.get("deleted"), kept.get("base")
    if not isinstance(mid, str) or not ID_FORM.fullmatch(mid) or mid in builtin() or root not in builtin():
        raise MaterialError("that isn't a material deleted")
    name = plain_name(kept.get("name"))
    values = {}
    for k, v in (kept.get("values") or {}).items():
        key = tuning.key(k)
        if key.material:
            values[key.name] = tuning.parse(key, v)
    import ndsettings

    def change(now):
        made = clean(now.get(KEY))
        if mid in made:
            raise MaterialError("there is a material %s already" % made[mid]["name"])
        name_free(name, made)
        kept_made = now.get(KEY) if isinstance(now.get(KEY), dict) else {}
        deleted = now.get(GONE) if isinstance(now.get(GONE), dict) else {}
        own = now.get(tuning.KEY) if isinstance(now.get(tuning.KEY), dict) else {}
        out = {KEY: {**kept_made, mid: {"name": name, "base": root}},
               GONE: {m: b for m, b in deleted.items() if m != mid} or None}
        if values or mid in own:
            out[tuning.KEY] = {**{m: x for m, x in own.items() if m != mid}, **({mid: values} if values else {})} or None
        return out
    ndsettings.update(AREA, change)
    import library
    back = {str(p.get("id")) for p in kept.get("moved") or () if isinstance(p, dict)}
    for p in library.all_projects():
        if p.id in back and p.data.get("material") == root:
            with p.locked():
                if p.data.get("material") == root:
                    p.data["material"], p.data["slice"] = mid, None
                    p.save()
    return mid
