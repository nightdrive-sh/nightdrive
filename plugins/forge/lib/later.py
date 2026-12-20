"""A print that begins later, so that it is ready when it is wanted (#4584).

Its G-code goes to the printer's server at once, and what begins it is a Forge that is awake then. The server has no clock
for it, but it is where every Forge can look, so the plan is a file there: forge/STATE-START-SAID-ID.gcode, with the start
and when the user said the bed is empty (Unix times). Only a rename changes its state, so two can't begin it:

  waiting   the computer it was set on begins it, and has to stay awake
  held      Forge on the printer's own computer has taken it (awake.py), and the other one may sleep
  MISSED's  it couldn't begin; the computer it was set on tells why and deletes it (wait.py)

Begun, it is ID.gcode in the server's root, as any print Forge sends. The computer it was set on keeps what its history
needs in the library's .waiting.json. Both are files, so a restart of either computer loses nothing: the services go on
from them at login. A start missed by more than GRACE is left out, as nobody expects it any more.
"""
import collections
import contextlib
import fcntl
import json
import os
import re
import time

import library
import printer

FOLDER = "forge"
GRACE = 15 * 60             # seconds after its time that a start is still made
CLAIM = 60                  # and before it, after which the printer's computer no longer takes it over
MISSED = {"off": "the printer is off or not connected",
          "used": "something else was printed meanwhile, so the bed may not be empty",
          "error": "the printer has an error",
          "late": "the computer that was to start it was off or asleep",
          "silent": "the printer's server doesn't answer",
          "gone": "it is no longer on the printer's server"}


class LaterError(Exception):
    """Its text is for the user."""


class Job(collections.namedtuple("Job", "state start said id")):
    @property
    def path(self):
        return "%s/%s-%d-%d-%s.gcode" % (FOLDER, *self)

    @property
    def name(self):
        """The library may be on another computer: its folder's name will do."""
        return self.id.replace("-", " ")


def jobs(driver):
    found = [re.fullmatch(r"([a-z]+)-(\d+)-(\d+)-(.+)\.gcode", name) for name in driver.files(FOLDER)]
    return [Job(m[1], int(m[2]), int(m[3]), m[4]) for m in found if m]


# --- What this computer has set ---

def record_path():
    return os.path.join(library.root(), ".waiting.json")


def load():
    """{id, name, start, ready, said, material, copies, model, estimate, grams, by}; None when nothing waits. `by`: "here"
    when this computer has to be on at the start, "printer" when the printer's does it."""
    try:
        with open(record_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if {"id", "name", "start", "ready", "said", "by"} <= set(data) else None
    except (OSError, ValueError, TypeError):
        return None


def save(record):
    library.write_json(record_path(), record)


def forget():
    with contextlib.suppress(FileNotFoundError):
        os.unlink(record_path())


@contextlib.contextmanager
def locked():
    """The commands and the service that waits, one at a time."""
    with open(os.path.join(library.root(), ".waiting.lock"), "w", encoding="ascii") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def schedule(project, ready, driver, now=None, guard=False):
    """The user has said that the bed is empty and the filament the right one. Returns the record."""
    now = int(now or time.time())
    d, s = project.data, project.data["slice"]
    job = Job("waiting", int(ready - s["seconds"]), now, project.id)
    with locked():
        if load():
            raise LaterError("%s waits to be printed already" % load()["name"])
        driver.ready()
        for other in jobs(driver):
            if other.state in ("waiting", "held") and now <= other.start + GRACE:
                raise LaterError("%s waits to be printed already, set on another computer" % other.name)
            driver.delete(other.path)           # one that nobody came back for
        record = {"id": project.id, "name": d["name"], "start": job.start, "ready": int(ready), "said": now,
                  "material": d["material"], "copies": d["copies"], "model": d["model"], "estimate": s["seconds"],
                  "grams": s["grams"], "by": "here", **({"guard": True} if guard else {})}
        save(record)                            # first: what is on the server may begin
        try:
            driver.send(project.path("plate.gcode"), job.path)
        except BaseException:
            forget()
            raise
    return record


def of(record, driver):
    """The record's job on the server, None when it isn't there."""
    return next((j for j in jobs(driver) if (j.id, j.said) == (record["id"], record["said"])), None)


def cancel(make_driver, now=None):
    """Returns the record of what was cancelled."""
    with locked():
        record = load()
        if not record:
            raise LaterError("nothing waits to be printed")
        try:
            driver = make_driver()
            # Twice, as the printer's computer may rename it in between
            gone = any((job := of(record, driver)) and driver.delete(job.path) for _ in range(2))
        except printer.PrinterError as e:
            if (now or time.time()) <= record["start"] + GRACE:
                raise LaterError("%s may still start: %s" % (record["name"], e)) from None
            gone = True
        if not gone:
            raise LaterError("%s has begun, or is no longer on the printer's server" % record["name"])
        forget()
        return record


# --- What begins it: the printer's computer, or the one it was set on ---

def claim(driver, now):
    """The job the printer's computer looks after, None when there is none."""
    for job in jobs(driver):
        if job.state == "waiting" and job.start - now > CLAIM:
            held = job._replace(state="held")
            if driver.move(job.path, held.path):
                return held
        elif job.state == "held":
            return job
    return None


def attend(driver, job, status, now):
    """Begins it when it is time; True when it did. One that can't begin is renamed for the reason."""
    if status["busy"]:
        why = "used"
    elif now < job.start:
        return False
    elif now > job.start + GRACE:
        why = "late"
    else:
        why = obstacle(driver, job, status)
    path, plain = job.path, job.id + ".gcode"
    if not why:
        driver.delete(plain)                    # an earlier print's: a rename doesn't replace it
        if not driver.move(path, plain):
            return False                        # cancelled, or the printer's computer has just taken it
        path = plain
        if driver.run(plain):
            return True
        why = "off"
    driver.move(path, job._replace(state=why).path)
    return False


def obstacle(driver, job, status):
    if status["state"] == "error":
        return "error"
    if driver.printed_since(job.said):
        return "used"
    if status["state"] != "idle":
        try:
            driver.connect()
        except printer.PrinterError:
            return "off"
    return None
