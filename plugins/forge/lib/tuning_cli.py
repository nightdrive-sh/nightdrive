"""`nightforge set`, `nightforge material` and `nightforge materials` (#5491): a print's settings and a material's, one key at a time, by the
names tuning.py lists. cli.py's parser gets them from commands(); tune() is also what accepting Claude's proposal runs
(model_offer.apply), so the two change a print the same way.

    nightforge set PRINT [--json]                 its settings: each one's value, default, and whether it is its own
    nightforge set PRINT KEY VALUE [--json]       one changed; VALUE default: back to the default (KEY=VALUE too)
    nightforge set PRINT scale 120                its size, a percentage of its file's; width, depth or height 50:
                                                  so many mm on that axis as it lies on the bed (#5493)
    nightforge set PRINT mirror x                 mirrored left to right (x) or front to back (y); off: as its file (#5494)
    nightforge material show MATERIAL [--json]    a material's values, the profile's beside the user's
    nightforge material set MATERIAL KEY VALUE …  the user's values for every print in it ("PLA's default")
    nightforge material reset MATERIAL [KEY …]    back to its profile's
    nightforge material [--json]                  every material, Forge's own and the user's (as `materials`)
    nightforge material new NAME --from MATERIAL [KEY=VALUE …]   one of the user's (materials.py, #5525)
    nightforge material rename MATERIAL NAME      the user's one only; its id, and so its prints, stay
    nightforge material delete MATERIAL           the user's one only; its prints go back to its base
    nightforge material restore JSON              delete --json's kept: it back, with its values and prints (an Undo)

A change to a print is sliced again when it is next opened or printed (`nightforge slice` does it now)."""
import json

import choices
import library
import materials
import tuning

# The choices of #5403 and the copies, which `set` takes as `slice` does
CHOICES = {"material": "Material", "copies": "Copies", "infill": "Infill", "supports": "Supports", "down": "Way up",
           "scale": "Size", "mirror": "Mirror"}
# A size as a measure on one axis (choices.AXES), made its scale
MEASURES = tuple(choices.AXES)


def choice_text(field, d):
    now = choices.now(d)
    if field == "infill":
        return "%d %%" % now["infill_now"] + ("" if d.get("infill") is not None else " (Forge's own)")
    if field in ("supports", "down"):
        return now[field]
    if field == "mirror":
        return choices.MIRRORS[d["mirror"]] if d.get("mirror") else "Off"
    if field == "scale":
        return "%g %% (%s mm)" % (now["scale_now"], " × ".join("%g" % x for x in d["size"]))
    return materials.label(d[field]) if field == "material" else str(d[field])


def tune(project, changes):
    """{key: value} into the print, its choices as the page makes them (prepare.choose) and the rest its own (tuning).
    Under project.locked(), saved by the caller; the slice is left for the next one. Returns the changes made, each
    {key, label, scope, was, now} with the values as the window says them"""
    import prepare
    d = project.data
    changes = dict(changes)
    for axis in [k for k in changes if k in MEASURES]:
        if "scale" in changes:
            raise tuning.TuningError("give its scale or one measure, not both")
        changes["scale"] = choices.scale_to(d, axis, changes.pop(axis))
    chosen = {k: "auto" if k != "copies" and str(v).strip().lower() in tuning.DEFAULT_WORDS else v
              for k, v in changes.items() if k in CHOICES}
    tuned = {tuning.key(k).name: v for k, v in changes.items() if k not in CHOICES}
    made = []
    if chosen:
        before = {f: choice_text(f, d) for f in chosen}
        copies = chosen.pop("copies", None)
        if copies is not None and not str(copies).strip().isdigit():
            raise tuning.TuningError("copies is a number: 1 to %d fit on the bed" % d["max_copies"])
        prepare.choose(project, chosen.pop("material", None), None if copies is None else int(copies), None,
                       **{k: str(v) for k, v in chosen.items()})
        made += [{"key": f, "label": CHOICES[f], "scope": "print", "was": before[f], "now": choice_text(f, d)}
                 for f in before if choice_text(f, d) != before[f]]
    if tuned:
        material = d["material"]
        for k, was, now in tuning.set_print(d, tuned):
            k = tuning.KEYS[k]
            made.append({"key": k.name, "label": k.label, "scope": "material" if k.material else "print",
                         "material": material if k.material else None,
                         "was": tuning.text(k, was), "now": tuning.text(k, now)})
        if "brim" in tuned:
            prepare.relay(project)
    if made:
        d["slice"] = None
    return made


def line(c, name=""):
    of = " (%s, this print only)" % materials.label(c["material"]) if c.get("material") else ""
    return "%s%s%s: %s → %s" % (name + ": " if name else "", c["label"], of, c["was"], c["now"])


def settings_lines(rows):
    out = []
    for r in rows:
        mark = "  own, default %s" % r["default_text"] if r["own"] else ""
        out.append("  %-20s %-22s %-12s%s" % (r["key"], r["label"], r["text"], mark))
    return out


def set_cmd(args):
    import cli
    p = library.find(args.print)
    if args.key is None:
        rows = tuning.print_settings(p.data)
        return cli.out(args, {"id": p.id, "name": p.data["name"], "material": p.data["material"], "settings": rows},
                       ["%s, in %s:" % (p.data["name"], materials.label(p.data["material"]))] + settings_lines(rows)
                       + ["  also: " + ", ".join(CHOICES) + " (as slice takes them; scale a percentage), "
                          + ", ".join(MEASURES) + " (mm, made its scale); mirror x or y"])
    if args.value is None and "=" in args.key:
        args.key, args.value = args.key.split("=", 1)
    if args.value is None:
        raise cli.Stop("give %s a value, or default" % args.key)
    key = args.key.lower()
    with p.locked():
        made = tune(p, {key: args.value})
        p.save()
    cli.out(args, {"id": p.id, "name": p.data["name"], "changed": made},
            [line(c, p.data["name"]) for c in made] or ["%s has that already" % p.data["name"]])


def pairs(words):
    """KEY=VALUE or KEY VALUE, one after another: {key: value}"""
    out, i = {}, 0
    while i < len(words):
        if "=" in words[i]:
            k, v = words[i].split("=", 1)
            i += 1
        elif i + 1 < len(words):
            k, v = words[i], words[i + 1]
            i += 2
        else:
            raise tuning.TuningError("give %s a value: %s=VALUE" % (words[i], words[i]))
        out[k] = v
    return out


def given_values(text):
    """--values '{"nozzle": 240}': Claude's tool gives a material's values as one JSON object (mcp.json)"""
    if not text:
        return {}
    try:
        found = json.loads(text)
    except ValueError:
        found = None
    if not isinstance(found, dict):
        raise tuning.TuningError('--values is a JSON object: {"nozzle": 240, "bed": 65}')
    return found


def own_cmd(args):
    """new, rename and delete: the user's own materials"""
    import cli
    if args.action == "new":
        if not args.base:
            raise cli.Stop("material new NAME --from MATERIAL [KEY=VALUE …]: which one is it made from? (%s)"
                           % ", ".join(materials.ids()))
        m = materials.new(args.material, args.base, {**given_values(args.values), **pairs(args.words)})
        info = tuning.material_info(m)
        return cli.out(args, info, ["%s made from %s (%s)%s" % (
            info["name"], materials.label(info["base"]), m,
            ": " + ", ".join("%s %s" % (s["label"].lower(), s["text"]) for s in info["settings"] if s["own"])
            if info["changed"] else "")])
    if args.action == "rename":
        if len(args.words) != 1:
            raise cli.Stop('material rename MATERIAL NAME ("NAME" in quotes when it has spaces)')
        was = materials.label(materials.find(args.material))
        m = materials.rename(args.material, args.words[0])
        info = tuning.material_info(m)
        return cli.out(args, {**info, "was": was}, ["%s is %s now" % (was, info["name"])])
    if args.action == "restore":
        try:
            kept = json.loads(args.material)
        except ValueError:
            raise cli.Stop("material restore takes what material delete --json printed") from None
        info = tuning.material_info(materials.restore(kept))
        return cli.out(args, info, ["%s is back" % info["name"]])
    mid = materials.find(args.material)
    name = materials.label(mid)
    values = tuning.own(mid) if mid not in materials.builtin() else {}
    base, moved = materials.delete(mid)
    gone = {"deleted": mid, "name": name, "base": base, "values": values,
            "moved": [{"id": p.id, "name": p.data["name"]} for p in moved]}
    # kept: all of it again in one field, the argument of the Undo of Claude's delete (material restore, mcp.json)
    cli.out(args, {**gone, "kept": gone},
            ["%s deleted%s" % (name, ": %d print%s back in %s" % (
                len(moved), "" if len(moved) == 1 else "s", materials.label(base)) if moved else "")])


def material_cmd(args):
    import cli
    if args.action is None:
        return materials_cmd(args)
    if args.material is None:
        raise cli.Stop("material %s MATERIAL" % args.action)
    if args.action in ("new", "rename", "delete", "restore"):
        return own_cmd(args)
    if args.base or args.values:
        raise cli.Stop("--from and --values are for material new")
    m = materials.find(args.material)
    words = args.words
    if args.action == "set":
        if not words or len(words) % 2:
            raise cli.Stop("material set MATERIAL KEY VALUE [KEY VALUE …]")
        before = tuning.material_info(m)
        tuning.set_material(m, dict(zip(words[::2], words[1::2])))       # all checked before any is written
    elif args.action == "reset":
        before = tuning.material_info(m)
        tuning.set_material(m, {k: None for k in (words or [k.name for k in tuning.MATERIAL_KEYS])})
    else:
        before = None
    info = tuning.material_info(m)
    changed = [] if before is None else [
        {"key": a["key"], "label": a["label"], "was": a["text"], "now": b["text"]}
        for a, b in zip(before["settings"], info["settings"]) if a["text"] != b["text"]]
    lines = ["%s: %s → %s" % (info["name"] + " " + c["label"].lower(), c["was"], c["now"]) for c in changed]
    if before is None:
        lines = ["%s:" % info["name"]] + ["  %-20s %-22s %-12s%s" % (
            s["key"], s["label"], s["text"], "  yours, its profile's %s" % s["bundled_text"] if s["own"] else "")
            for s in info["settings"]]
    elif not changed:
        lines = ["%s has that already" % info["name"]]
    cli.out(args, {**info, "changed": changed}, lines)


def materials_cmd(args):
    import cli
    found = [tuning.material_info(m) for m in materials.ids()]
    cli.out(args, found, ["%-10s %s%s, nozzle %d °C, bed %d °C%s" % (
        m["id"], m["name"], " (from %s)" % materials.label(m["base"]) if m["custom"] else "", m["nozzle"], m["bed"],
        ", yours: " + ", ".join(m["changed"]) if m["changed"] else "") for m in found])


def commands(command):
    """Adds set, material and materials to cli.py's parser; command is its helper."""
    command("materials", materials_cmd, "the materials there are profiles for, with the values you changed")
    keys = ", ".join(list(CHOICES) + list(MEASURES) + list(tuning.KEYS))
    c = command("set", set_cmd, "a print's settings, or one of them changed (VALUE default: back to it). Keys: " + keys, "print")
    c.add_argument("key", nargs="?")
    c.add_argument("value", nargs="?")
    c = command("material", material_cmd, "the materials; a material's values for every print in it: show, set KEY VALUE "
                "…, reset [KEY …]; one of your own: new NAME --from MATERIAL [KEY=VALUE …], rename MATERIAL NAME, "
                "delete MATERIAL. Keys: " + ", ".join(k.name for k in tuning.MATERIAL_KEYS))
    c.add_argument("action", nargs="?", choices=("show", "set", "reset", "new", "rename", "delete",
                                                            "restore"))
    c.add_argument("material", nargs="?")
    c.add_argument("--from", dest="base", metavar="MATERIAL")
    c.add_argument("--values", metavar="JSON", help="new: its values as one JSON object, as Claude's tool gives them")
    c.add_argument("words", nargs="*", metavar="KEY [VALUE]")
