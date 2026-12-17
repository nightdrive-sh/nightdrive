"""Which computer tells the phone how a print that began later ended (#4981).

Companion pushes a print's end from the computer whose signal bus has it (config/companion/lib/pushwatch.py). The watch
(watch.py) tells it on the computer the print was set on; but one that the printer's computer began for it (later.py's
held) may end while that one sleeps, and the phone would hear of it only once it wakes, if at all.

So the printer's computer (awake.py) leaves a mark on the server as it begins one: forge/end.AT.ID.gcode, AT its Unix
time then (dots, so that later.py takes it for no job of its own). The end goes from whichever computer takes the mark
first: the watch as soon as it sees the end, the printer's computer only WAIT after, so that a starter that is awake
always tells it itself. A rename or a delete succeeds only once, so only one of them takes it.

- The watch takes it by deleting it, and tells the phone as before.
- The printer's computer takes it only when its own Companion would push it now (on, a phone subscribed there, nobody
  at it, no Do not disturb), and pushes it itself, as the watch's signal would go (pushwatch.Outside), not through its bus,
  where it would be a second done for its rules. It renames the mark telling.AT.ID.gcode first, and once a relay took
  it, told.AT.ID.DEVICES.gcode: the devices it reached (Companion's ids, joined by _). Nothing reached, a failure or a
  stop puts it back to end.
- The watch that finds it told marks its done or failed told_by "printer", told_to the devices, and Companion pushes it
  to its other devices only: a phone subscribed on one computer alone still hears. One that finds it telling waits for
  it up to TELLING, then takes it: told twice rather than never.

A mark that no watch comes for goes after KEEP, and an end that OctoPrint dates more than STALE ago isn't pushed. With a
Forge from before this on the computer it was set on, its watch doesn't take the mark nor its Companion skip told_to: the
phone hears twice until both are updated, never not at all.
"""
import os
import re
import sys
import tempfile
import time

import later
import library
from words import duration

WAIT = 90                   # seconds the printer's computer leaves the end to the watch
STARTING = 60               # a print begun this recently may not show as printing yet
SAME = later.GRACE + 300    # a mark this near the watch's begin is of its print: a start may be late by GRACE, and the
                            # watch of one that ended in its sleep has the planned start; the two clocks differ too
TELLING = 60                # seconds the watch waits for a push under way on the printer's computer
KEEP = 30 * 24 * 3600       # a mark is deleted after this, when no watch came for it
STALE = 3600                # an end older than this isn't news for the phone any more
NAME_MAX = 200              # characters of a told mark's name: the devices beyond are left out (and told twice)
MARK = re.compile(r"(end|telling|told)\.(\d+)\.([a-z0-9-]+)(?:\.([A-Za-z0-9_-]+))?\.gcode")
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


def path(kind, at, id, devices=()):
    """A mark's path on the server; a told one's name lists the devices (no _ in a device's id) as far as it fits."""
    name, shown = "%s.%d.%s" % (kind, at, id), []
    for d in devices:
        if len(name) + len("_".join(shown + [d])) + len(".gcode") + 1 > NAME_MAX:
            break
        shown.append(d)
    return "%s/%s%s.gcode" % (later.FOLDER, name, "." + "_".join(shown) if shown else "")


def marks(driver):
    """[(kind, at, id, devices)] on the server."""
    found = [MARK.fullmatch(name) for name in driver.files(later.FOLDER)]
    return [(m[1], int(m[2]), m[3], tuple(m[4].split("_")) if m[4] else ()) for m in found if m]


def mark(driver, id, at):
    """Left by the printer's computer as it begins a print for another one."""
    with tempfile.TemporaryDirectory(prefix="forge-") as tmp:
        file = os.path.join(tmp, "end.gcode")
        with open(file, "w", encoding="ascii") as f:
            f.write("; Forge: the computer that tells the end of %s (#4981)\n" % id)
        driver.send(file, path("end", int(at), id))


def told_elsewhere(driver, id, at, sleep=time.sleep):
    """For the watch, as its print ends: the devices the printer's computer told already, None when it didn't. Then the
    watch takes the mark, so that it never will."""
    for _ in range(TELLING // 2 + 2):
        mine = [m for m in marks(driver) if m[2] == id and abs(m[1] - at) <= SAME]
        if any(m[0] == "told" for m in mine):
            for m in mine:
                driver.delete(path(*m))
            return sorted({d for m in mine if m[0] == "told" for d in m[3]})
        if any(m[0] == "telling" for m in mine) and _ < TELLING // 2:
            sleep(2)                    # a push under way there
            continue
        if not mine or any([driver.delete(path(*m)) for m in mine]):
            return None
    return None                         # renamed each time: tell it here


class Ends:
    """On the printer's computer: look() tells the phone the end of each print it began whose watch hasn't told it within
    WAIT. `phone` makes Companion's pushwatch.Outside, or None."""

    def __init__(self, wall, phone=companion):
        self.wall, self.phone = wall, phone
        self.ended = {}             # mark -> (when its print was first seen over, the printer's status then)
        self.left = set()           # marks left to the watch, as the phone couldn't be told from here
        self.unfinished = {}        # (at, id) -> the devices a push reached, while its told rename hasn't gone through

    def pending(self):
        """An end it may still tell: the computer stays awake for it."""
        return any(m not in self.left for m in self.ended)

    def look(self, driver, s):
        now, open_ = self.wall(), set()
        for m in marks(driver):
            kind, at, id, _ = m
            if now - at > KEEP:
                driver.delete(path(*m))
                continue
            if kind == "telling":
                end = ("end", at, id, ())
                if (at, id) not in self.unfinished:     # a stop in the middle of a push: it may not have gone
                    driver.move(path(*m), path(*end))
                    continue
                open_.add(end)                          # ours, whose rename failed: tried once all the same
                self.finish(driver, at, id)
                continue
            if kind == "told":
                continue
            open_.add(m)
            if (s["busy"] and s["file"] == id + ".gcode") or now - at < STARTING:
                self.ended.pop(m, None)
                continue
            since, first = self.ended.setdefault(m, (now, s))
            if now - since >= WAIT and m not in self.left:
                self.tell(driver, m, now, *about(driver, first, at, id))
        self.ended = {m: v for m, v in self.ended.items() if m in open_}
        self.left &= open_

    def tell(self, driver, m, now, topic, data, ended):
        phone = self.phone()
        why = phone.why_not(topic, data) if phone else "no Companion here"
        if not why and ended is not None and now - ended > STALE:
            why = "it ended long ago"
        self.left.add(m)                # tried once: else the watch tells it as it wakes, as before
        if why:
            print("forge: the end of %s is left to the computer it was set on: %s" % (data["name"], why), flush=True)
            return
        kind, at, id, _ = m
        telling, took = path("telling", at, id), []
        if not driver.move(path(*m), telling):
            return                      # the watch took it meanwhile
        try:
            phone.push(topic, data, took)
        except Exception as e:          # noqa: BLE001  whatever it was, the mark goes back
            print("forge: the end of %s didn't reach the phone: %s" % (data["name"], e), flush=True)
        finally:
            self.unfinished[at, id] = took
            self.finish(driver, at, id)

    def finish(self, driver, at, id):
        """telling becomes told with the devices reached, or end again when none was. Kept for the next look while the
        server doesn't answer."""
        took = self.unfinished[at, id]
        driver.move(path("telling", at, id), path("told", at, id, took) if took else path("end", at, id))
        del self.unfinished[at, id]


def about(driver, s, at, id):
    """The topic and data of the watch's done or failed for it, and when OctoPrint says it ended (None when it doesn't).
    `s` is the printer as it was first seen after the end."""
    file = id + ".gcode"
    p = library.sent(file)          # the library is on the computer it was set on, unless that is this one
    out = {"id": id, "name": p.data["name"] if p else id.replace("-", " ").capitalize(),
           "copies": p.data.get("copies") if p else None, "material": p.data.get("material") if p else None}
    past = driver.outcome(file, at)
    ended = past and past.get("date")
    if s["done"] and s["file"] == file:
        return "forge.print.done", {**out, "seconds": s["elapsed"], "took": duration(s["elapsed"])}, ended
    seconds = past and past["seconds"]
    if past and past["done"]:
        return "forge.print.done", {**out, "seconds": seconds, "took": duration(seconds)}, ended
    if s["state"] in ("off", "error"):
        return "forge.print.failed", {**out, "reason": "printer", "message": s["message"] or "the printer went off",
                                      "seconds": seconds}, ended
    return "forge.print.failed", {**out, "reason": "stopped", "message": "stopped", "seconds": seconds}, ended
