"""Groups in the library (#5455): the prints that make one whole (a case's lid and base halves, its locks) under one
name, one row in the window's library that opens to a list of its own.

A print's group is the "group" field of its own project.json, not a list kept beside the library: it goes wherever the
print's folder goes (a backup, a copy to another computer, the trash and back), and there is nothing to keep in step
with the prints. A group is there while a print has its name, so the last part trashed or taken out ends it.
Its commands (`nightforge group`, `ungroup`, `groups`) are here too, added to cli.py's parser by commands()."""
import json
import os

import library
from words import duration

LONGEST = 120               # characters: a group's name, as a row shows it


def name_of(p):
    return p.data.get("group") or ""


def clean(name):
    name = " ".join((name or "").split())
    if not name:
        raise library.LibraryError("a group needs a name")
    if len(name) > LONGEST:
        raise library.LibraryError("a group's name is at most %d characters" % LONGEST)
    return name


def same(a, b):
    """One group whatever its letters' case: "alch case" joins "Alch Case"."""
    return a.casefold() == b.casefold()


def all_groups(projects=None):
    """[{name, parts: [ids], added}], in the library's order: a group where its latest added part is."""
    found = {}
    for p in library.all_projects() if projects is None else projects:
        g = name_of(p)
        if g:
            key = g.casefold()
            found.setdefault(key, {"name": g, "parts": [], "added": p.data.get("added", 0)})["parts"].append(p.id)
    return list(found.values())


def find(text, projects=None):
    """The group by its name (any case), or by its slug ("alch-case-4x3"); None when no group has it."""
    groups = all_groups(projects)
    for test in (lambda g: same(g["name"], text), lambda g: library.slug(g["name"]) == library.slug(text)):
        hits = [g for g in groups if test(g)]
        if len(hits) == 1:
            return hits[0]
    return None


def put(projects, name):
    """These prints into the group `name`, made if there is none; an existing one's spelling is kept. Each print's former
    group comes back, {id: name or ""}, for an Undo."""
    name = clean(name)
    there = find(name)
    if there:
        name = there["name"]
    was = {}
    for p in projects:
        with p.locked():
            was[p.id] = name_of(p)
            p.data["group"] = name
            p.save()
    return name, was


def take_out(projects):
    """These prints out of their groups. {id: the group it was in}, only of those that were in one."""
    was = {}
    for p in projects:
        with p.locked():
            if name_of(p):
                was[p.id] = p.data.pop("group")
                p.save()
    return was


def ungroup(name):
    """The group apart: its prints stay in the library, each a row of its own again."""
    g = find(name)
    if not g:
        raise library.LibraryError("no such group: %s (nightforge groups)" % name)
    projects = [library.load(os.path.join(library.root(), pid)) for pid in g["parts"]]
    return g["name"], take_out(projects)


def rename(name, new):
    g = find(name)
    if not g:
        raise library.LibraryError("no such group: %s (nightforge groups)" % name)
    new = clean(new)
    other = find(new)
    if other and other["name"] != g["name"]:
        raise library.LibraryError("there is a group by that name already: %s" % other["name"])
    for pid in g["parts"]:
        p = library.load(os.path.join(library.root(), pid))
        with p.locked():
            p.data["group"] = new
            p.save()
    return g["name"], new


def printed(p, beside=None):
    """Whether it has come out once: a print of its own that got done, or one on a plate with others (cli's beside)."""
    return any(h.get("result") == "done" for h in p.history()) or bool(beside and beside.get("result") == "done")


def summary(g, projects, beside):
    """A group as `groups --json` gives it: its parts, how many have been printed and the time they all take."""
    mine = [p for p in projects if p.id in g["parts"]]
    times = [p.data["slice"]["seconds"] for p in mine if (p.data.get("slice") or {}).get("seconds") is not None]
    return {"name": g["name"], "parts": [{"id": p.id, "name": p.data["name"]} for p in mine],
            "printed": sum(printed(p, beside.get(p.id)) for p in mine), "seconds": sum(times) if times else None,
            "unsliced": len(mine) - len(times)}


# --- The commands ---

def out(args, data, lines):
    print(json.dumps(data, ensure_ascii=False) if args.json else "\n".join(lines))


def prints(args, texts):
    """Prints by name, or with --id by their folders exactly: the window's ids, where one gone since must not match another
    print loosely (library.find takes a part of a name)."""
    if not args.id:
        return [library.find(t) for t in texts]
    out_ = []
    for t in texts:
        if "/" in t or t.startswith("."):
            raise library.LibraryError("no such print: %s" % t)
        out_.append(library.load(os.path.join(library.root(), t)))
    return out_


def group_cmd(args):
    if args.name_to is not None:
        if args.prints:
            raise library.LibraryError("either prints to put in the group, or --name for it: not both")
        was, now = rename(args.group, args.name_to)
        return out(args, {"name": now, "was": was}, ["%s is now %s" % (was, now)])
    if not args.prints:
        raise library.LibraryError("which prints? nightforge group NAME PRINT…")
    projects = prints(args, args.prints)
    name, was = put(projects, args.group)
    out(args, {"name": name, "parts": [p.id for p in projects], "was": was},
            ["%s: %s" % (name, ", ".join(p.data["name"] for p in projects))])


def ungroup_cmd(args):
    """Groups by their names; with --print, prints taken out of their groups instead. A name that is no group's is an
    error, not a print's: a group just taken apart would else match some print by a part of its name."""
    gone, taken = [], {}
    if args.print:
        taken.update(take_out(prints(args, args.names)))
    for text in [] if args.print else args.names:
        name, was = ungroup(text)
        gone.append(name)
        taken.update(was)
    lines = ["%s is taken apart" % n for n in gone] + ["%s out of %s" % (pid, g) for pid, g in taken.items() if g not in gone]
    out(args, {"groups": gone, "was": taken}, lines or ["Nothing was in a group"])


def groups_cmd(args):
    projects = library.all_projects()
    beside = library.last_on_plate(projects)
    found = [summary(g, projects, beside) for g in all_groups(projects)]
    if args.json:
        return print(json.dumps(found, ensure_ascii=False))
    if not found:
        print("No groups yet: nightforge group NAME PRINT…")
    for g in found:
        took = duration(g["seconds"]) if g["seconds"] is not None else "not sliced"
        print("%s  (%d parts, %d / %d printed, %s)" % (g["name"], len(g["parts"]), g["printed"], len(g["parts"]), took))
        for part in g["parts"]:
            print("  %s" % part["id"])


def commands(command):
    """Adds group, ungroup and groups to cli.py's parser; command is its helper."""
    c = command("group", group_cmd, "prints into a group (made if there is none), or the group renamed with --name", "group")
    c.add_argument("prints", nargs="*", metavar="print")
    c.add_argument("--name", dest="name_to", metavar="NEW", help="the group's new name")
    c.add_argument("--id", action="store_true", help="the prints by their folders' names exactly")
    c = command("ungroup", ungroup_cmd, "a group taken apart (its prints stay), or a print out of its group")
    c.add_argument("names", nargs="+", metavar="name")
    c.add_argument("--print", action="store_true", help="the names are prints', each taken out of its group")
    c.add_argument("--id", action="store_true", help="with --print: the prints by their folders' names exactly")
    command("groups", groups_cmd, "the groups, their parts and how many are printed")
