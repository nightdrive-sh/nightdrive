"""Which computer tells the phone how a print that began later ended (#4981).

Companion pushes a print's end from the computer whose signal bus has it (config/companion/lib/pushwatch.py). The watch
(watch.py) tells it on the computer the print was set on; but one that the printer's computer began for it (later.py's
held) may end while that one sleeps, and the phone would hear of it only once it wakes, if at all.

So the printer's computer (awake.py) leaves a mark on the server as it begins one: forge/end.AT.ID.gcode, AT its Unix
time then (dots, so that later.py takes it for no job of its own). The end goes from whichever computer takes the mark
first: the watch as soon as it sees the end, the printer's computer only WAIT after, so that a starter that is awake
always tells it itself. The watch takes it by deleting it. The printer's computer takes it by renaming it
told.AT.ID.gcode, and only when its own Companion would push it now (a phone subscribed there, nobody at it, no Do not
disturb): it pushes it itself, as the watch's signal would go (pushwatch.Outside), not through its bus, where the
signal would be a second done for its rules. A relay that takes nothing puts the mark back. The watch, on waking,
finds it told and marks its own done or failed told_by "printer", which Companion doesn't push again. A rename or a
delete succeeds only once, so the phone hears of it once. A told mark that no watch comes for goes after KEEP.
"""
import os
import re
import sys
import tempfile

import later
import library
from words import duration

WAIT = 90                   # seconds the printer's computer leaves the end to the watch
STARTING = 60               # a print begun this recently may not show as printing yet
SAME = later.GRACE + 300    # a mark this near the watch's begin is of its print: a start may be late by GRACE, and the
                            # watch of one that ended in its sleep has the planned start; the two clocks differ too
KEEP = 7 * 24 * 3600        # a told mark is deleted after this, when no watch came for it
MARK = re.compile(r"(end|told)\.(\d+)\.(.+)\.gcode")
COMPANION = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "config", "companion", "lib")


def companion():
    """Companion's push from outside its server (pushwatch.Outside), None where it can't be had."""
    where = os.path.realpath(COMPANION)
    if where not in sys.path:
        sys.path.append(where)          # last: none of its names hide ours
    try:
        import pushwatch
        return pushwatch.Outside()
    except (ImportError, OSError) as e:
        print("forge: no Companion to tell the phone: %s" % e, flush=True)
        return None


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
    """On the printer's computer: look() tells the phone the end of each print it began whose watch hasn't told it within
    WAIT. `phone` makes Companion's pushwatch.Outside, or None."""

    def __init__(self, wall, phone=companion):
        self.wall, self.phone = wall, phone
        self.ended = {}             # mark -> (when its print was first seen over, the printer's status then)
        self.left = set()           # marks left to the watch, as the phone couldn't be told from here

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
            if now - since >= WAIT and m not in self.left:
                self.tell(driver, m, *about(driver, first, at, id))
        self.ended = {m: v for m, v in self.ended.items() if m in open_}
        self.left &= open_

    def tell(self, driver, m, topic, data):
        phone = self.phone()
        why = phone.why_not(topic, data) if phone else "no Companion here"
        if why:
            # Once: the watch tells it as it wakes, as before
            print("forge: the end of %s is left to the computer it was set on: %s" % (data["name"], why), flush=True)
            self.left.add(m)
            return
        told = path("told", *m[1:])
        if not driver.move(path(*m), told):
            return                      # the watch took it meanwhile
        if not phone.push(topic, data):
            driver.move(told, path(*m))
            self.left.add(m)


def about(driver, s, at, id):
    """The topic and data of the watch's done or failed for it. `s` is the printer as it was first seen after the end."""
    file = id + ".gcode"
    p = library.sent(file)          # the library is on the computer it was set on, unless that is this one
    out = {"id": id, "name": p.data["name"] if p else id.replace("-", " ").capitalize(),
           "copies": p.data.get("copies") if p else None, "material": p.data.get("material") if p else None}
    if s["done"] and s["file"] == file:
        return "forge.print.done", {**out, "seconds": s["elapsed"], "took": duration(s["elapsed"])}
    past = driver.outcome(file, at)
    seconds = past and past["seconds"]
    if past and past["done"]:
        return "forge.print.done", {**out, "seconds": seconds, "took": duration(seconds)}
    if s["state"] in ("off", "error"):
        return "forge.print.failed", {**out, "reason": "printer", "message": s["message"] or "the printer went off",
                                      "seconds": seconds}
    return "forge.print.failed", {**out, "reason": "stopped", "message": "stopped", "seconds": seconds}
