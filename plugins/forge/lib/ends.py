"""Which computer tells the phone how a print that began later ended (#4981).

Companion pushes a print's end from the computer whose signal bus has it (config/companion/lib/pushwatch.py). The watch
(watch.py) tells it on the computer the print was set on; but one that the printer's computer began for it (later.py's
held) may end while that one sleeps, and the phone would hear of it only once it wakes, if at all.

So the printer's computer (awake.py) leaves a mark on the server as it begins one: forge/end.AT.ID.gcode, AT its Unix
time then (dots, so that later.py takes it for no job of its own). The end goes from whichever computer takes the mark
first: the watch as soon as it sees the end, the printer's computer only WAIT after, so that a starter that is awake
always tells it itself. The printer's computer takes it by renaming it told.AT.ID.gcode, its signal being
forge.print.ended, for Companion alone; the watch, on waking, finds it so and marks its own done or failed told_by
"printer", which Companion doesn't push again. The watch takes it by deleting it. Either succeeds only once, so the
phone hears of it once. A told mark that no watch comes for goes after KEEP.
"""
import os
import re
import tempfile

import later
import library
from words import duration

WAIT = 90                   # seconds the printer's computer leaves the end to the watch
STARTING = 60               # a print begun this recently may not show as printing yet
SAME = 600                  # a mark this near the watch's begin is of its print: the two computers' clocks differ
KEEP = 7 * 24 * 3600        # a told mark is deleted after this, when no watch came for it
MARK = re.compile(r"(end|told)\.(\d+)\.(.+)\.gcode")


def path(kind, at, id):
    return "%s/%s.%d.%s.gcode" % (later.FOLDER, kind, at, id)


def marks(driver):
    """[(kind, at, id)] on the server."""
    found = [MARK.fullmatch(name) for name in driver.files(later.FOLDER)]
    return [(m[1], int(m[2]), m[3]) for m in found if m]


def mark(driver, id, at):
    """Left by the printer's computer as it begins a print for another one."""
    with tempfile.TemporaryDirectory(prefix="forge-") as tmp:
        file = os.path.join(tmp, "end.gcode")
        with open(file, "w", encoding="ascii") as f:
            f.write("; Forge: the computer that tells the end of %s (#4981)\n" % id)
        driver.send(file, path("end", int(at), id))


def told_elsewhere(driver, id, at):
    """For the watch, as its print ends: whether the printer's computer has told the phone already. When it hasn't, the
    watch takes the mark, so that it never will."""
    for _ in range(2):                  # the printer's computer may rename it in between
        mine = [m for m in marks(driver) if m[2] == id and abs(m[1] - at) <= SAME]
        if any(m[0] == "told" for m in mine):
            for m in mine:
                driver.delete(path(*m))
            return True
        if not mine or any([driver.delete(path(*m)) for m in mine]):
            return False
    return False


class Ends:
    """On the printer's computer: look() tells the end of each print it began whose watch hasn't told it within WAIT."""

    def __init__(self, tell, wall):
        self.tell, self.wall = tell, wall
        self.ended = {}             # mark -> (when its print was first seen over, the printer's status then)

    def look(self, driver, s):
        now, open_ = self.wall(), set()
        for m in marks(driver):
            kind, at, id = m
            if kind == "told":
                if now - at > KEEP:
                    driver.delete(path(*m))
                continue
            open_.add(m)
            if (s["busy"] and s["file"] == id + ".gcode") or now - at < STARTING:
                self.ended.pop(m, None)
                continue
            since, first = self.ended.setdefault(m, (now, s))
            if now - since >= WAIT and driver.move(path(*m), path("told", at, id)):
                del self.ended[m]
                self.tell.signal("forge.print.ended", about(driver, first, at, id))
        self.ended = {m: v for m, v in self.ended.items() if m in open_}


def about(driver, s, at, id):
    """The signal's data, as the watch's done or failed has it. `s` is the printer as it was first seen after the end."""
    file = id + ".gcode"
    p = library.sent(file)          # the library is on the computer it was set on, unless that is this one
    out = {"id": id, "name": p.data["name"] if p else id.replace("-", " ").capitalize(),
           "copies": p.data.get("copies") if p else None, "material": p.data.get("material") if p else None}
    if s["done"] and s["file"] == file:
        return {**out, "result": "done", "seconds": s["elapsed"], "took": duration(s["elapsed"])}
    past = driver.outcome(file, at)
    seconds = past and past["seconds"]
    if past and past["done"]:
        return {**out, "result": "done", "seconds": seconds, "took": duration(seconds)}
    if s["state"] in ("off", "error"):
        return {**out, "result": "failed", "reason": "printer", "message": s["message"] or "the printer went off",
                "seconds": seconds}
    return {**out, "result": "failed", "reason": "stopped", "message": "stopped", "seconds": seconds}
