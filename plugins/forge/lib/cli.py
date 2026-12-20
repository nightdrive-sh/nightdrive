#!/usr/bin/env python3
"""nightforge's own commands (#4468; bin/nightforge has the window's): the library, slicing and the printer. The window,
the top bar and Claude's tools run the same ones with --json."""
import argparse
import contextlib
import getpass
import json
import lzma
import os
import subprocess
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))          # python3 -I leaves it out

import choices  # noqa: E402
import clock  # noqa: E402
import groups  # noqa: E402
import join  # noqa: E402
import later  # noqa: E402
import layers  # noqa: E402
import library  # noqa: E402
import materials as tuning_materials  # noqa: E402
import printer  # noqa: E402
import split  # noqa: E402
import tuning  # noqa: E402
import tuning_cli  # noqa: E402
from words import and_text, copies_text, duration  # noqa: E402


WATCH_UNIT = "nightdrive-forge-watch.service"
SOON = 60                   # seconds: a print that would begin this soon begins now
# What a Forge conversation's Claude may not run (design_chat.py, #4789): the printer, when it prints, and settings (#5491)
DESIGN_CHAT_REFUSES = ("print", "pause", "resume", "stop", "cancel", "quiet", "printer", "material", "set")


class Stop(Exception):
    """An error for the user, from the commands themselves."""


def engine():
    """prepare.py, loaded only where a mesh is needed: numpy takes longer to load than a whole `status`."""
    try:
        import prepare
        return prepare
    except ModuleNotFoundError as e:
        if e.name != "numpy":
            raise
        raise Stop("numpy isn't installed: sudo dnf install python3-numpy") from None


def out(args, data, lines):
    print(json.dumps(data, ensure_ascii=False) if args.json else "\n".join(lines))


def picture(p):
    """The camera's of the finished print, else the model's where it has been drawn."""
    own = p.path("thumb.jpg")
    return own if os.path.exists(own) else library.cached_picture(p)


def amount(d):
    """"3 copies", or of a plate of several, "3 models"."""
    n = len(d.get("parts", []))
    return "%d model%s" % (n, "" if n == 1 else "s") if n else copies_text(d["copies"])


def times(name, copies):
    return name if copies == 1 else "%s × %d" % (name, copies)


def made_from(p):
    """{ id, values } when it is made from a template (templates.py); one of the user's own also with its `form`, the print's
    own copy of the template, which the window fills in."""
    t = p.data.get("template")
    if not t or not t.get("own"):
        return t
    import templates
    form = None
    with contextlib.suppress(templates.TemplateError, OSError):
        form = templates.used(p)
    return {**t, "form": form}


def public(p, drawn=None):
    """A print as --json gives it."""
    d, history = p.data, p.history()
    s = d.get("slice")
    return {"id": p.id, "name": d["name"], "folder": p.folder, "added": d["added"], "url": d.get("url"),
            "model": d["model"], "models": d["models"], "material": d["material"], "copies": d["copies"],
            "max_copies": d["max_copies"], "size": d["size"], "settings": d["settings"], "changes": d["changes"],
            "parts": [{k: part[k] for k in ("id", "name", "copies")} for part in d.get("parts", [])],
            "template": made_from(p),
            "estimate": {k: s[k] for k in ("seconds", "grams", "layers", "warnings")} if s else None,
            "plate": p.path("plate.3mf"), "picture": picture(p) or drawn, **choices.now(d),
            "prints": len(history), "last": history[-1] if history else None, "group": d.get("group") or None,
            "printed": any(h.get("result") == "done" for h in history)}


def estimate_line(p):
    s = p.data["slice"]
    return "%s · %s · %s · %g g · %d layers" % (tuning_materials.label(p.data["material"]), amount(p.data),
                                                duration(s["seconds"]), round(s["grams"] or 0, 1), s["layers"])


def about(p):
    d = p.data
    lines = ["%s  (%s)" % (d["name"], p.id), "  %g × %g × %g mm, " % tuple(d["size"])
             + ("together: " + ", ".join(times(part["name"], part["copies"]) for part in d["parts"]) if d.get("parts")
                else "at most %s on the bed" % copies_text(d["max_copies"]))]
    if d.get("group"):
        lines.append("  in the group " + d["group"])
    lines += ["  " + c for c in d["changes"]]
    if len(d["models"]) > 1:
        lines.append("  %s, of %d models in it (--model): %s" % (d["model"], len(d["models"]), ", ".join(d["models"])))
    if d.get("slice"):
        lines.append("  " + estimate_line(p))
    return lines


def add(args):
    prepare = engine()
    p, new = prepare.add(args.file, args.name, args.url, args.model)
    out(args, {**drawn(prepare, p), "new": new},
        about(p) + ([] if new else ["  It was in the library already."]))


def plate(args):
    """Several prints on one plate, a print of its own: `print` prints it."""
    engine()
    import together
    projects = [library.find(name) for name in args.prints]
    choices = together.materials(projects)
    if len(choices) > 1 and not args.material and sys.stdin.isatty() and not args.json:
        args.material = input("They have different materials. Which one for them all? [%s] " % "/".join(choices)).strip().lower()
    p, new, left = together.make(projects, args.material, args.name)
    rest = and_text([x["name"] if x["all"] else "%d of %s" % (x["copies"], x["name"]) for x in left]) if left else ""
    out(args, {**drawn(engine(), p), "new": new, "left": left},
        about(p) + ([] if new else ["  It was in the library already."])
        + (["  Left for the next plate: " + rest] if left else []))


def field_line(f, value):
    limits = "at most %d letters" % f["most"] if f["kind"] == "text" else "%g to %g" % (f["min"], f["max"])
    return "  %-10s %-24s %-10s %s" % (f["id"], f["label"] + (" (%s)" % f["hint"] if f["hint"] else ""), value, limits)


def templates_(args):
    import templates
    found = templates.all_templates()
    out(args, {"ready": bool(templates.command()), "templates": found},
        [line for t in found for line in ["%s  (%s)" % (t["name"], t["id"]), "  %s" % t["about"],
                                          *(field_line(f, f["default"]) for f in t["fields"])]])


def shown(args, d):
    out(args, d, ["%s: %g × %g × %g mm" % (d["name"], *d["size"]), "  " + d["mesh"]])


def make(args):
    prepare = engine()
    import making
    given = making.templates.pairs(args.fields)
    if args.preview:
        return shown(args, making.preview(making.templates.find(args.template), given))
    p, new = making.make(args.template, given, args.name)
    out(args, {**drawn(prepare, p), "new": new}, about(p) + ([] if new else ["  It was in the library already."]))


def change(args):
    prepare = engine()
    import making
    p = library.find(args.print)
    if args.preview:
        template = making.templates.used(p)
        return shown(args, making.preview(template, making.templates.pairs(args.fields), p.data["template"]["values"]))
    changed = making.change(p, making.templates.pairs(args.fields))
    out(args, {**drawn(prepare, p), "changed": changed}, about(p) + ([] if changed else ["  It had these already."]))


def list_(args):
    library.sweep()             # the window lists the library as it starts
    projects = library.all_projects()
    beside = library.last_on_plate(projects)
    if args.json:
        # The path alone, without loading numpy to draw a missing one: `show` draws it
        return print(json.dumps([{**public(p), "on_plate": beside.get(p.id)} for p in projects], ensure_ascii=False))
    if not projects:
        print("Nothing in the library yet: nightforge add MODEL")
    # A group's parts under its name, where its latest part is (groups.py)
    shown = set()
    for p in projects:
        g = p.data.get("group")
        if g and g in shown:
            continue
        mine = [q for q in projects if q.data.get("group") == g] if g else [p]
        if g:
            shown.add(g)
            print(g + ":")
        for q in mine:
            d, s = q.data, q.data.get("slice")
            print("%s%-32s %-5s %-10s %-11s %s" % ("  " if g else "", q.id, tuning_materials.label(d["material"]), amount(d),
                                                   duration(s["seconds"]) if s else "not sliced", last_text(q, beside.get(q.id))))


def result_text(h):
    """"came loose", "failed: the printer went off", "started"."""
    if h.get("result") == "done":
        return h.get("note") or library.RATINGS.get(h.get("rating"), "done")
    return (h.get("result") or "started") + (": " + h["why"] if h.get("why") else "")


def last_text(p, beside=None):
    """`beside`: its latest print on a plate with others, which counts when it is the later one."""
    last = max([h for h in (*p.history()[-1:], beside) if h], key=lambda h: h["at"], default=None)
    if not last:
        return "never printed"
    return "%s %s%s" % (result_text(last), time.strftime("%Y-%m-%d %H:%M", time.localtime(last["at"])),
                        ", with others" if last is beside else "")


def drawn(prepare, p, copies=None):
    """A print with what the window draws it from: its picture, its model and where the copies lie."""
    # A slice of a material's values from before (#5491: changed for every print) has no estimate, so the page slices it
    stale = p.data.get("slice") and p.data["slice"].get("key") != prepare.slice_key(p.data)
    return {**public(p, prepare.ensure_picture(p)), "mesh": prepare.ensure_mesh(p), "layout": prepare.layout(p, copies),
            "tuned": tuning.print_settings(p.data), **({"estimate": None} if stale else {})}


def show(args):
    prepare = engine()
    p = library.find(args.print)
    if args.copies is not None and not 1 <= args.copies <= p.data["max_copies"]:
        raise Stop("from 1 to %d copies fit on the bed" % p.data["max_copies"])
    history = ["  %s  %s, %s" % (time.strftime("%Y-%m-%d %H:%M", time.localtime(h["at"])), result_text(h),
                                 amount({**p.data, "copies": h["copies"]})) for h in p.history()]
    out(args, {**drawn(prepare, p, args.copies), "history": p.history()}, about(p) + history + ["  " + p.folder])


def chosen(args):
    """--infill, --supports, --down, --scale and --mirror, those given (choices.py)"""
    return {k: getattr(args, k) for k in ("infill", "supports", "down", "scale", "mirror") if getattr(args, k) is not None}


def slice_(args):
    prepare = engine()
    p = library.find(args.print)
    prepare.slice_project(p, args.material, args.copies, args.model, **chosen(args))
    out(args, drawn(prepare, p),
        about(p) + ["  PrusaSlicer: " + w for w in p.data["slice"]["warnings"]])


def print_(args):
    """Slices if needed and prints. Nobody but the user knows whether the last print is still on the bed, so it is
    asked; --yes says it was. With --ready it begins later (later.py)."""
    p = library.find(args.print)
    nothing_waits()
    if not args.yes and not sys.stdin.isatty():
        raise Stop("is the bed empty and the filament the right one? Then add --yes")
    s = printer.status()
    if s["busy"]:
        raise Stop("the printer is busy with %s" % named(s)["name"])
    if s["state"] == "offline":
        raise Stop("OctoPrint doesn't answer at %s" % printer.address())
    driver = printer.driver()
    prepare = engine()
    prepare.slice_project(p, args.material, args.copies, args.model, **chosen(args))
    d = p.data
    if not args.yes:
        print("\n".join(about(p)))
        if input("Is the bed empty and %s loaded? Print it? [y/N] " % tuning_materials.label(d["material"])).strip().lower() not in ("y", "yes"):
            raise Stop("not printed")
    now = time.time()
    ready = ready_time(args, now, now + d["slice"]["seconds"])
    if ready and ready - d["slice"]["seconds"] - now >= SOON:
        w = later.schedule(p, ready, driver, now)
        watch_service()
        return out(args, {**public(p, prepare.ensure_picture(p)), "waiting": w}, [waiting_line(w, now)])
    driver.start(p.path("plate.gcode"), p.id + ".gcode")
    p.started({"material": d["material"], "copies": d["copies"], "model": d["model"],
               "estimate": d["slice"]["seconds"], "grams": d["slice"]["grams"]})
    watch_service()
    tell_bar()
    out(args, public(p, prepare.ensure_picture(p)), ["Printing %s: %s" % (d["name"], estimate_line(p))])


def ready_time(args, now, finish):
    """When it is to be ready; None: begin it now. In a terminal a finish in the quiet hours is asked about."""
    if args.ready:
        return clock.wanted(args.ready, finish)
    morning = clock.morning(finish, clock.quiet())
    if not morning or args.yes:
        return None
    answer = input("It would be ready %s. Start at %s instead, so it is ready %s? [Y/n] " % (
        clock.text(finish, now), clock.text(now + morning - finish, now), clock.text(morning, now)))
    return None if answer.strip().lower() in ("n", "no") else morning


def waiting_line(w, now):
    return "%s starts by itself at %s and is ready %s%s" % (
        w["name"], clock.text(w["start"], now), clock.text(w["ready"], now),
        ": keep this computer on" if w["by"] == "here" else "")


def nothing_waits():
    w = later.load()
    if w:
        raise Stop("%s waits to be printed at %s: nightforge cancel" % (w["name"], clock.text(w["start"], time.time())))


def cancel(args):
    w = later.cancel(printer.driver)
    out(args, {"id": w["id"], "name": w["name"]}, ["%s won't be printed" % w["name"]])


def quiet(args):
    if args.hours is not None:
        printer.save_settings(quiet=clock.parse_quiet(args.hours))
    hours = clock.quiet()
    out(args, {"quiet": hours}, ["no print finishes between %s and %s without asking" % tuple(hours) if hours else "no quiet hours"])


def watch_service():
    """The watch for this print (watch.py), where its unit is installed. It knows the settings' printer and library only:
    a trial with others runs `nightforge watch` itself."""
    if any(os.environ.get(k) for k in ("FORGE_OCTOPRINT_URL", "FORGE_LIBRARY")):
        return
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    if os.path.exists(os.path.join(config, "systemd/user", WATCH_UNIT)):
        subprocess.run(["systemctl", "--user", "start", "--no-block", WATCH_UNIT], capture_output=True)


def tell_bar():
    """The top bar's icon at once: it keeps a free printer's answer for a minute (../status). Not for a trial with another
    printer, which isn't the bar's."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if os.environ.get("FORGE_OCTOPRINT_URL") or not runtime:
        return
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        if os.path.exists(os.path.join(runtime, "nightforge-bar.json")):
            os.unlink(os.path.join(runtime, "nightforge-bar.json"))
        subprocess.run(["qs", "ipc", "call", "bar", "refreshModule", "forge"], capture_output=True, timeout=5)


def watch_(args):
    import watch
    watch.run()


def keep_awake(args):
    import awake
    awake.run()


def rate(args):
    p = library.find(args.print)
    if not p.rate(args.rating, args.note, args.at):
        raise Stop("%s hasn't been printed to the end" % p.data["name"])
    out(args, {"id": p.id, "rating": args.rating}, ["%s: %s" % (p.data["name"], args.note or library.RATINGS[args.rating])])


def rename(args):
    p = library.find(args.print)
    was = library.rename(p, args.name)
    out(args, {"id": p.id, "name": p.data["name"], "was": was}, ["%s is now %s" % (was, p.data["name"])])


def may_trash(p):
    """Refuses a print under way; one that waits for its time waits no more"""
    if (later.load() or {}).get("id") == p.id:
        nothing_waits()
    # Its history is written there when it ends. The printer is asked only when a print of it may be under way
    if any(not h.get("result") for h in p.history()[-1:]):
        s = named(printer.status())
        if s["busy"] and s["project"] == p.id:
            raise Stop("%s is being printed" % p.data["name"])


def throw_away(p):
    """To the trash, as the window's d does (split.py too): its name there, for restore"""
    may_trash(p)
    import printlog
    printlog.keep_trashed(p)             # its prints stay in `history`, as deleted
    return library.trash(p)


def trash(args):
    p = library.find(args.print)
    out(args, {"id": p.id, "name": p.data["name"], "trashed": throw_away(p)}, ["%s is in the trash" % p.data["name"]])


def history_(args):
    import printlog
    if args.limit is not None and args.limit < 1:
        raise Stop("--limit is 1 or more")
    # A model's own (#5442): one in the library by its name, else a deleted one's id as `history --json` gives it
    # The exact id first, a live or a deleted one's: find() also takes a part of an id, which a deleted "hook" would
    # be of a live "hook-2"
    only = args.print or None
    if only and not any(p.id == only for p in library.all_projects()) \
            and not any(i == only for i, _ in printlog.read_trashed()):
        only = library.find(only).id
    rows = printlog.gather(args.limit, only)
    out(args, rows, [printlog.line(r) for r in rows] or ["Nothing printed yet"])


def restore(args):
    library.restore(args.name)
    out(args, {"restored": args.name}, ["It is back in the library"])


def named(s):
    """A status with the print's name: the library's when Forge sent it (its file is named for its folder)."""
    s = dict(s, name=None, project=None, material=None, copies=None, models=None, picture=None, layer=None, layers=None)
    f, position, size = (s.pop(k) for k in ("file", "position", "size"))
    if f:
        s["name"] = os.path.splitext(os.path.basename(f))[0]
        p = library.sent(f)
        if p:
            last = (p.history() or [p.data])[-1]          # what was sent: the project may have other choices by now
            s.update(name=p.data["name"], project=p.id, material=last.get("material"), copies=last.get("copies"),
                     models=len(p.data.get("parts", [])) or None, picture=picture(p))
            if s["busy"]:
                s["layer"], s["layers"] = layers.layer(p.path("plate.gcode"), position, size)
    return s


STATES = {"unset": "No printer yet: nightforge printer http://ADDRESS", "offline": "The printer's server doesn't answer",
          "off": "The printer is off or not connected", "idle": "The printer is free", "error": "The printer has an error"}


def status(args):
    import slicer
    s = {**named(printer.status()), "printer": slicer.printer_name(), "waiting": later.load(),
         "quiet": clock.quiet()}
    if s["busy"]:
        line = "%s %s: %g %%, %s left" % ("Paused:" if s["state"] == "paused" else "Printing", s["name"], s["progress"],
                                          duration(s["left"]))
    else:
        line = STATES[s["state"]] + (": " + s["message"] if s["message"] else "")
        if s["done"]:
            line += "; %s is done" % s["name"]
    if s["waiting"]:
        line += "; " + waiting_line(s["waiting"], time.time())
    heat = ["%s %d °C" % (n, s[k]["actual"]) + (" → %d" % s[k]["target"] if s[k]["target"] else "")
            for n, k in (("nozzle", "nozzle"), ("bed", "bed")) if s[k]]
    out(args, s, [" · ".join([line] + heat)])


def control(args):
    driver = printer.driver()
    before = named(printer.status())
    getattr(driver, args.command)()
    did = {"pause": "Paused", "resume": "Going on with", "stop": "Stopped"}[args.command]
    out(args, {"did": args.command, "name": before["name"]}, ["%s %s" % (did, before["name"] or "the print")])
    if args.command == "stop" and before["project"]:
        library.load(os.path.join(library.root(), before["project"])).ended("stopped", before["elapsed"])


def camera(args):
    library.write_bytes(args.file, printer.driver().camera())


def printer_(args):
    if args.address:
        url = args.address.rstrip("/")
        if "://" not in url:
            url = "http://" + url
        if not url.startswith(("http://", "https://")):
            raise Stop("not an address: %s" % args.address)
        if url != printer.address():
            nothing_waits()             # its G-code is on that server
        have = printer.secret("lookup", "service", printer.KEYRING_SERVICE, "octoprint", url)
        ask = "OctoPrint's API key (its Settings › Application Keys)%s: " % (", empty to keep the one there is" if have else "")
        key = (getpass.getpass(ask) if sys.stdin.isatty() else sys.stdin.read()).strip()
        if key:
            printer.store_key(url, key)
        elif not have:
            raise Stop("no key given")
        printer.save_settings(octoprint=url)
        tell_bar()
    elif printer.address() and not args.json:
        print(printer.address())
    status(args)


def library_(args):
    if args.folder:
        nothing_waits()
        folder = os.path.abspath(os.path.expanduser(args.folder))
        os.makedirs(folder, exist_ok=True)
        printer.save_settings(library=folder)
    out(args, {"library": library.root()}, [library.root()])


def config(args):
    """For the window's settings. Whether there is a key, never the key."""
    url = printer.address()
    d = {"address": url, "key": bool(url and printer.key_for(url)), "library": library.root(), "quiet": clock.quiet()}
    out(args, d, ["printer: " + (url or "none yet") + ("" if d["key"] or not url else ", without its key"), "library: " + d["library"],
                  "quiet hours: " + ("-".join(d["quiet"]) if d["quiet"] else "off")])


def parser():
    ap = argparse.ArgumentParser(prog="nightforge")
    sub = ap.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def command(name, run, text, *words, as_json=True):
        c = sub.add_parser(name, help=text, description=text)
        for w in words:
            c.add_argument(w)
        if as_json:
            c.add_argument("--json", action="store_true")
        c.set_defaults(run=run)
        return c
    c = command("add", add, "a model into the library: STL, 3MF, OBJ, STEP or a zip of them", "file")
    c.add_argument("--name")
    c.add_argument("--url", help="where it is from")
    c.add_argument("--model", help="which one of a zip's models")
    c = command("plate", plate, "several prints on one plate, as a print of its own")
    c.add_argument("prints", nargs="+", metavar="print")
    c.add_argument("--material", type=str.lower, help="for them all, when they have different ones")
    c.add_argument("--name")
    command("templates", templates_, "models made from a few fields: the templates and their fields")
    c = command("make", make, "a print from a template, its fields as NAME=VALUE", "template")
    c.add_argument("fields", nargs="*", metavar="FIELD=VALUE")
    c.add_argument("--name")
    c.add_argument("--preview", action="store_true", help="only the model, for the window: nothing in the library")
    c = command("change", change, "other fields for a print made from a template", "print")
    c.add_argument("fields", nargs="+", metavar="FIELD=VALUE")
    c.add_argument("--preview", action="store_true", help="only the model, for the window: the print stays as it is")
    command("list", list_, "the library, the latest added first")
    c = command("show", show, "one print: its size, what was changed, its history", "print")
    c.add_argument("--copies", type=int, help="with --json: where this many would lie, without choosing them")
    c = command("history", history_, "every print there has been, the latest first, a deleted model's too")
    c.add_argument("--limit", type=int, metavar="N", help="only the latest N")
    c.add_argument("--print", metavar="NAME", help="only this print's, a deleted one's by its id")
    command("rename", rename, "another name for a print", "print", "name")
    command("trash", trash, "a print and its files to the trash", "print")
    command("restore", restore, "back from the trash, by the name trash --json gave", "name")
    groups.commands(command)
    split.commands(command)
    join.commands(command)
    tuning_cli.commands(command)
    for name, run, text in (("slice", slice_, "the time and filament it takes"), ("print", print_, "print it")):
        c = command(name, run, text, "print")
        c.add_argument("--material", type=str.lower)
        c.add_argument("--copies", type=int)
        c.add_argument("--model")
        c.add_argument("--infill", help="a percentage, or auto: the designer's or the profile's")
        c.add_argument("--supports", choices=choices.SUPPORTS, help="auto: where parts of it hang in the air")
        c.add_argument("--down", choices=["auto", *choices.SIDES], help="the side on the bed, of the file's own way up; auto: Forge's way")
        c.add_argument("--scale", help="its size, a percentage of the file's own (120); auto: the file's own")
        c.add_argument("--mirror", choices=["off", *choices.MIRRORS], help="mirrored left to right (x) or front to back (y)")
    c.add_argument("--yes", action="store_true", help="the bed is empty and the filament the right one: don't ask")
    c.add_argument("--ready", metavar="TIME", help="begin it later, so that it is ready at TIME: 7, 7:30")
    command("cancel", cancel, "don't print the one that waits for its time")
    command("quiet", quiet, "the hours in which no print should finish, as 23-7, or off").add_argument("hours", nargs="?")
    command("status", status, "what the printer does")
    command("pause", control, "pause the print")
    command("resume", control, "go on with it")
    command("stop", control, "stop the print for good")
    c = command("rate", rate, "how a finished print came out", "print")
    c.add_argument("rating", choices=list(library.RATINGS))
    c.add_argument("--note", help="in your own words")
    c.add_argument("--at", type=int, help="the one that began then (history's at), not the latest")
    command("watch", watch_, "follow the print under way to its end: its history, signals and picture", as_json=False)
    command("keep-awake", keep_awake, "keep this computer from sleeping while the printer on it prints", as_json=False)
    command("camera", camera, "the camera's picture into a file", "file", as_json=False)
    command("printer", printer_, "the printer's address, or set it and its key").add_argument("address", nargs="?")
    command("library", library_, "the library's folder, or another one").add_argument("folder", nargs="?")
    command("config", config, "the settings: the printer's address, whether its key is there, the library, the quiet hours")
    return ap


def errors():
    """What is told in a line, not as a traceback. mesh's only when it is loaded: see engine()."""
    kinds = [Stop, split.SplitError, join.JoinError, choices.ChoiceError, tuning.TuningError, library.LibraryError, printer.PrinterError,
             later.LaterError, clock.TimeError, OSError,
             zlib.error, lzma.LZMAError]          # a damaged zip or 3MF read anywhere (#4792)
    for module, names in (("mesh", ["ModelError"]), ("slicer", ["SliceError"]), ("prepare", ["PlateError"]),
                          ("together", ["TogetherError"]), ("templates", ["TemplateError"])):
        if module in sys.modules:
            kinds += [getattr(sys.modules[module], n) for n in names if hasattr(sys.modules[module], n)]
    return tuple(kinds)


def main():
    args = parser().parse_args()
    try:
        # Only the user sees whether the bed is empty: a template designed with Claude (design_chat.py) may carry words
        # that ask for a print, and its conversation's rules deny these, but a rule goes by how a command is spelled (#4789)
        if os.environ.get("NIGHTDRIVE_CHAT", "").startswith("forge:") and args.command in DESIGN_CHAT_REFUSES:
            raise Stop("the printer is the user's: Forge's Claude doesn't %s" % args.command)
        args.run(args)
        if args.command == "status":
            # A name lookup left behind (printer.status) would hold the exit until it gives up, 5 s or more
            sys.stdout.flush()
            os._exit(0)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:
        if not isinstance(e, errors()):
            raise
        sys.exit("nightforge: %s" % e)


if __name__ == "__main__":
    sys.modules["cli"] = sys.modules[__name__]      # split.py's import of it is this one, its Stop the one caught
    main()
