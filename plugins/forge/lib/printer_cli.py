"""`nightforge status`, `pause`, `resume`, `stop` and `camera`: the print on the printer, for the window, the top bar and
Claude (#5538: forge_print_status, forge_print_camera, forge_print_pause and forge_print_resume in ../mcp.json). cli.py's
parser gets them from commands().

    nightforge status [--json] [--last]   what the printer does; --last adds the latest print's outcome when none is
                                          under way (Claude's "how did it go"), which reads every history, so the bar's
                                          status, asked every few seconds, goes without
    nightforge pause|resume|stop [--json]
    nightforge camera FILE                the camera's picture into a file
    nightforge camera --json              the same as {taken, image: {mimeType, data}} in base64: MCP's image content
"""
import base64
import os
import time

import clock
import later
import layers
import library
import printer
from tell import material_label
from words import duration

STATES = {"unset": "No printer yet: nightforge printer http://ADDRESS", "offline": "The printer's server doesn't answer",
          "off": "The printer is off or not connected", "idle": "The printer is free", "error": "The printer has an error"}
# What Claude takes as one picture: the API's limit is 5 MB of base64, and a camera's still is far below it
CLAUDE_PICTURE_MAX = 3_700_000


def named(s):
    """A status with the print's name: the library's when Forge sent it (its file is named for its folder)."""
    import cli
    s = dict(s, name=None, project=None, material=None, copies=None, models=None, picture=None, layer=None, layers=None,
             guard=None)
    f, position, size = (s.pop(k) for k in ("file", "position", "size"))
    if f:
        s["name"] = os.path.splitext(os.path.basename(f))[0]
        p = library.sent(f)
        if p:
            last = (p.history() or [p.data])[-1]          # what was sent: the project may have other choices by now
            s.update(name=p.data["name"], project=p.id, material=last.get("material"), copies=last.get("copies"),
                     models=len(p.data.get("parts", [])) or None, picture=cli.picture(p))
            if s["busy"] and not last.get("result"):
                s["guard"] = guard_view(last.get("guard"))
            if s["busy"]:
                s["layer"], s["layers"] = layers.layer(p.path("plate.gcode"), position, size)
    return s


def guard_view(g):
    """Claude's watch over the print under way (#4477) as the window and the menu show it: on, its looks and tokens, what
    its last look said."""
    g = g or {}
    last = g.get("last") or {}
    return {"on": bool(g.get("on")), "looks": g.get("looks", 0), "tokens": g.get("tokens", 0),
            "verdict": last.get("verdict"), "says": last.get("says")}


def last_print():
    """The latest print's outcome, as Claude reads it: what history --json has, without the window's picture paths."""
    import printlog
    rows = printlog.gather(1)
    if not rows:
        return None
    r = rows[0]
    keep = ("id", "name", "deleted", "state", "seconds", "why", "rating", "note", "material", "copies", "models")
    return {**{k: r[k] for k in keep}, "material_name": material_label(r["material"]) if r["material"] else None,
            "began": time.strftime("%Y-%m-%d %H:%M", time.localtime(r["at"])),
            "rating_text": library.RATINGS.get(r["rating"]) if r["rating"] not in (None, "none") else None}


def status(args):
    import cli
    import slicer
    s = {**named(printer.status()), "printer": slicer.printer_name(), "waiting": later.load(),
         "quiet": clock.quiet()}
    s["material_name"] = material_label(s["material"]) if s["material"] else None
    now = time.time()
    s["ends"] = clock.text(now + s["left"], now) if s["state"] == "printing" and s["left"] else None
    if s["busy"]:
        line = "%s %s: %g %%, %s left" % ("Paused:" if s["state"] == "paused" else "Printing", s["name"], s["progress"],
                                          duration(s["left"]))
    else:
        line = STATES[s["state"]] + (": " + s["message"] if s["message"] else "")
        if s["done"]:
            line += "; %s is done" % s["name"]
    if getattr(args, "last", False) and not s["busy"]:
        s["last"] = last_print()
        if s["last"] and not s["done"]:
            line += "; the last print, %s, %s" % (s["last"]["name"], s["last"]["state"])
    if s["waiting"]:
        line += "; " + cli.waiting_line(s["waiting"], now)
    heat = ["%s %d °C" % (n, s[k]["actual"]) + (" → %d" % s[k]["target"] if s[k]["target"] else "")
            for n, k in (("nozzle", "nozzle"), ("bed", "bed")) if s[k]]
    cli.out(args, s, [" · ".join([line] + heat)])


def control(args):
    import cli
    driver = printer.driver()
    before = named(printer.status())
    getattr(driver, args.command)()
    did = {"pause": "Paused", "resume": "Going on with", "stop": "Stopped"}[args.command]
    cli.out(args, {"did": args.command, "name": before["name"], "progress": before["progress"]},
            ["%s %s" % (did, before["name"] or "the print")])
    if args.command == "stop" and before["project"]:
        library.load(os.path.join(library.root(), before["project"])).ended("stopped", before["elapsed"])


def camera(args):
    import cli
    if not args.file and not args.json:
        raise cli.Stop("camera FILE, or --json")
    data = printer.driver().camera()
    if args.file:
        library.write_bytes(args.file, data)
    if args.json:
        if len(data) > CLAUDE_PICTURE_MAX:
            raise cli.Stop("the camera's picture is %d MB, too big to pass on" % (len(data) >> 20))
        kind = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"     # octoprint.camera takes only these
        cli.out(args, {"taken": time.strftime("%Y-%m-%d %H:%M:%S"), "bytes": len(data),
                       "image": {"mimeType": kind, "data": base64.b64encode(data).decode()}}, [])


def commands(command):
    """Adds status, pause, resume, stop and camera to cli.py's parser; command is its helper."""
    command("status", status, "what the printer does").add_argument(
        "--last", action="store_true", help="with the latest print's outcome when none is under way")
    command("pause", control, "pause the print")
    command("resume", control, "go on with it")
    command("stop", control, "stop the print for good")
    command("camera", camera, "the camera's picture into a file, or with --json as base64").add_argument("file", nargs="?")
