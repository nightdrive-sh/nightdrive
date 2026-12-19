"""`nightforge set`, `nightforge material` and `nightforge materials` (#5491): a print's settings and a material's, one key at a time, by the
names tuning.py lists. cli.py's parser gets them from commands(); tune() is also what accepting Claude's proposal runs
(model_offer.apply), so the two change a print the same way.

    nightforge set PRINT [--json]                 its settings: each one's value, default, and whether it is its own
    nightforge set PRINT KEY VALUE [--json]       one changed; VALUE default: back to the default
    nightforge material show MATERIAL [--json]    a material's values, the profile's beside the user's
    nightforge material set MATERIAL KEY VALUE …  the user's values for every print in it ("PLA's default")
    nightforge material reset MATERIAL [KEY …]    back to its profile's

A change to a print is sliced again when it is next opened or printed (`nightforge slice` does it now)."""
import choices
import library
import tuning

# The choices of #5403 and the copies, which `set` takes as `slice` does
CHOICES = {"material": "Material", "copies": "Copies", "infill": "Infill", "supports": "Supports", "down": "Way up"}


def choice_text(field, d):
    now = choices.now(d)
    if field == "infill":
        return "%d %%" % now["infill_now"] + ("" if d.get("infill") is not None else " (Forge's own)")
    if field in ("supports", "down"):
        return now[field]
    return str(d[field]).upper() if field == "material" else str(d[field])


def tune(project, changes):
    """{key: value} into the print, its choices as the page makes them (prepare.choose) and the rest its own (tuning).
    Under project.locked(), saved by the caller; the slice is left for the next one. Returns the changes made, each
    {key, label, scope, was, now} with the values as the window says them"""
    import prepare
    d = project.data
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
    of = " (%s, this print only)" % c["material"].upper() if c.get("material") else ""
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
                       ["%s, in %s:" % (p.data["name"], p.data["material"].upper())] + settings_lines(rows)
                       + ["  also: " + ", ".join(CHOICES) + " (as slice takes them)"])
    if args.value is None:
        raise cli.Stop("give %s a value, or default" % args.key)
    key = args.key.lower()
    with p.locked():
        made = tune(p, {key: args.value})
        p.save()
    cli.out(args, {"id": p.id, "name": p.data["name"], "changed": made},
            [line(c, p.data["name"]) for c in made] or ["%s has that already" % p.data["name"]])


def material_cmd(args):
    import cli
    m = args.material.lower()
    tuning.known(m)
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
    import slicer
    found = [tuning.material_info(m) for m in slicer.materials()]
    cli.out(args, found, ["%-6s %s, nozzle %d °C, bed %d °C%s" % (m["id"], m["name"], m["nozzle"], m["bed"],
                                                               ", yours: " + ", ".join(m["changed"]) if m["changed"] else "")
                          for m in found])


def commands(command):
    """Adds set, material and materials to cli.py's parser; command is its helper."""
    command("materials", materials_cmd, "the materials there are profiles for, with the values you changed")
    keys = ", ".join(list(CHOICES) + list(tuning.KEYS))
    c = command("set", set_cmd, "a print's settings, or one of them changed (VALUE default: back to it). Keys: " + keys, "print")
    c.add_argument("key", nargs="?")
    c.add_argument("value", nargs="?")
    c = command("material", material_cmd, "a material's values for every print in it: show, set KEY VALUE …, reset [KEY …]. "
                "Keys: " + ", ".join(k.name for k in tuning.MATERIAL_KEYS))
    c.add_argument("action", choices=("show", "set", "reset"))
    c.add_argument("material")
    c.add_argument("words", nargs="*", metavar="KEY [VALUE]")
