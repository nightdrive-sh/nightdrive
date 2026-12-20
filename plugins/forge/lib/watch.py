"""Follows the print under way to its end (#4470), run by nightdrive-forge-watch.service for as long as there is one: its
result into the history, the camera's picture of it into the library, and the signals (tell.py).

It asks the printer every few seconds, so a computer that slept through the end learns it on waking: OctoPrint shows the
finished job, or remembers it (outcome) when the printer has been switched off since.

Every forge.print.started is followed by done or failed, whatever happens: `nightforge stop` and a cancel on the printer's
own page end it as failed with the reason "stopped", a server out of reach for LOST as "lost". A lost print stays open in
the history and is still asked after: its real end is told once the server answers.

One that the printer's computer began for this one (later.py) may have had its end told to the phone by that computer
while this one slept: then the end says told_by "printer", told_to its devices (ends.py, #4981).
"""
import contextlib
import fcntl
import os
import signal
import sys
import time

import ends
import guard         # Claude's look now and then, where the user turned it on (#4477)
import printlog      # every print, for the window's History (#5441)
import library
import printer
import tell
import wait
from words import duration

POLL, POLL_LOST = 5, 60     # seconds between two looks, and when the server has been silent for long
STARTING = 60               # an idle printer this soon after the start hasn't begun yet
SILENT = 30                 # without an answer before the state says offline: Wi-Fi is slow to wake
LOST = 3600                 # and before what was begun for the print is told to let go
FRESH_PICTURE = 120         # a picture later than this after the end may be of an empty bed
# The print's last stretch, from which the camera keeps its latest still for the finished print's picture (#5558):
# seconds left, or percent of the file read, whichever comes first, and seconds between two stills
NEAR_END_SECONDS, NEAR_END_PERCENT, STILL_EVERY = 120, 99.0, 15


class Watch:
    """One print: step() looks once and returns whether it is over. `at` is its line in the history."""

    def __init__(self, project, entry, driver=printer.quiet_driver, tell=tell, wall=time.time, awake=time.monotonic):
        self.project, self.at = project, entry["at"]
        self.make_driver, self.driver, self.tell, self.wall, self.awake = driver, None, tell, wall, awake
        self.about = {"id": project.id, "name": project.data["name"], "copies": entry.get("copies"),
                      "material": entry.get("material")}
        self.grams = entry.get("grams")
        self.new = wall() - self.at < STARTING      # else the watch began again in the middle of it
        self.phase = None               # what was told of it last: printing, paused, lost
        self.told_state = None
        self.seen = None                # when it was last on the printer
        self.elapsed = None
        self.answered = awake()         # monotonic, which stands still in sleep
        self.guard = guard.Guard(project, self.at, self.about, tell, driver, wall)
        self.still, self.still_at, self.still_tried = None, None, None     # the last still of the print's end (wall)

    @property
    def pause(self):
        return POLL_LOST if self.phase == "lost" else POLL

    def event(self, name, **data):
        self.tell.signal("forge.print." + name, {**self.about, **data})

    def state(self, state):
        if state != self.told_state:
            self.told_state = state
            self.tell.state({"state": state, "busy": state in ("printing", "paused"), "name": self.about["name"]})

    def look(self):
        """The printer's status, None when it can't be asked."""
        try:
            self.driver = self.driver or self.make_driver()     # not while the keyring is locked, after a login
            s = self.driver.look()
        except printer.PrinterError:
            return None
        self.answered = self.awake()
        return s

    def step(self):
        s, history = self.look(), self.project.history()
        entry = next((h for h in history if h["at"] == self.at), None)
        ours = s is not None and s["file"] == self.project.id + ".gcode"
        if entry is None or entry.get("result"):        # `nightforge stop` wrote it, or the print's folder is gone
            if ours and s["busy"] and history and history[-1] is entry:
                return False                            # the printer is still at it, cooling and parking
            return self.over(s, entry["result"] if entry else "stopped", entry and entry.get("seconds"))
        if s is None:
            return self.unseen()
        if s["busy"] and ours:
            return self.on_printer(s, entry)
        if self.seen is None and self.wall() - self.at < STARTING:
            return False
        if s["done"] and ours:
            return self.over(s, "done", s["elapsed"])
        try:
            past = self.driver.outcome(self.project.id + ".gcode", self.at)
        except printer.PrinterError:
            return self.unseen()
        if past and past["done"]:
            return self.over(s, "done", past["seconds"])
        if s["state"] in ("off", "error"):
            return self.over(s, "failed", self.elapsed, s["message"] or "the printer went off")
        return self.over(s, "stopped", self.elapsed)

    def on_printer(self, s, entry=None):
        self.seen, self.elapsed = self.wall(), s["elapsed"]
        self.guard.tick(s, entry)
        self.keep_still(s)
        self.state(s["state"])
        before, self.phase = self.phase, s["state"]
        if before is None and self.new:
            self.event("started", resumed=False)
            before = "printing"
        elif before == "lost" or (before == "paused" and self.phase == "printing"):
            self.event("started", resumed=True)
            before = "printing"
        if self.phase == "paused" and before == "printing":
            self.event("paused", seconds=self.elapsed)
        return False

    def keep_still(self, s):
        """In the print's last stretch, the camera's still every STILL_EVERY seconds: the latest of them is the finished
        print's picture (#5558). One taken once OctoPrint says it is done may show an empty bed: that comes after the end
        G-code has run, and a sheet is lifted off with the print on it as soon as the printer stops."""
        left, progress = s.get("left"), s.get("progress")
        near = (left is not None and left <= NEAR_END_SECONDS) or (progress is not None and progress >= NEAR_END_PERCENT)
        now = self.wall()
        if s["state"] != "printing" or not near or (self.still_tried is not None and now - self.still_tried < STILL_EVERY):
            return
        self.still_tried = now
        try:
            self.still, self.still_at = self.driver.camera(), now
        except printer.PrinterError:
            pass            # no camera, or not now: the end's own still, as before

    def unseen(self):
        silent = self.awake() - self.answered
        if silent >= SILENT:
            self.state("offline")
        if silent >= LOST and self.phase != "lost":
            self.phase = "lost"
            self.event("failed", reason="lost", message="the printer's server doesn't answer", seconds=self.elapsed)
        return False

    def over(self, s, result, seconds, why=None):
        self.guard.wait()
        if result == "done":
            picture = self.picture()            # first, so the library has it when the window sees the result
        with contextlib.suppress(library.LibraryError):
            self.project.ended(result, seconds, why)
        # Busy with another's print: this watch won't see that one end, so it can't leave a state that holds something on
        self.state("offline" if not s else "unknown" if s["busy"] else s["state"])
        told = self.told_elsewhere()
        if told is not None:
            self.about.update(told_by="printer", told_to=told)
        if result == "done":
            self.event("done", seconds=seconds, took=duration(seconds), grams=self.grams, picture=picture)
            if self.tell.away():
                self.tell.inbox({**self.about, "seconds": seconds}, picture)
        else:
            self.event("failed", reason="stopped" if result == "stopped" else "printer", message=why or "stopped",
                       seconds=seconds)
        return True

    def told_elsewhere(self):
        """The devices the printer's computer told of the end already, None when it didn't. Out of the server's reach,
        None: told twice rather than never."""
        try:
            self.driver = self.driver or self.make_driver()
            return ends.told_elsewhere(self.driver, self.project.id, self.at)
        except printer.PrinterError:
            return None

    def picture(self):
        """The finished print on the bed, as the library's picture of it: the last still of its end when there is one,
        else the camera's now. Without a camera, or long after, the one there is: an earlier print's or the model's."""
        path = self.project.path("thumb.jpg")
        fresh = self.seen is not None and self.wall() - self.seen < FRESH_PICTURE
        shot = self.still if self.still_at is not None and self.wall() - self.still_at < FRESH_PICTURE else None
        if shot or fresh:
            try:
                shot = shot or self.driver.camera()
                library.write_bytes(path, shot)
                # Each print's own too, for the history (#5441): thumb.jpg is the next one's once it ends
                os.makedirs(self.project.path(printlog.PHOTOS), exist_ok=True)
                library.write_bytes(printlog.photo_path(self.project, self.at), shot)
            except (printer.PrinterError, OSError) as e:
                print("forge: no picture: %s" % e, flush=True)
        return path if os.path.exists(path) else library.cached_picture(self.project)


def follow(watch, sleep=time.sleep):
    try:
        while not watch.step():
            sleep(watch.pause)
    finally:
        # The service stopped in the middle of a print: nobody knows how it goes on
        if watch.told_state in ("printing", "paused"):
            watch.state("unknown")


def run():
    """Each print in turn until none waits or is open. A second watch leaves it to the first."""
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    if not os.path.isdir(library.root()):
        return
    with open(os.path.join(library.root(), ".watch.lock"), "w", encoding="ascii") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        while True:
            wait.until_begun()                      # one that begins later (#4584) has no line in the history before it does
            project, entry = library.latest()       # an older one left open was never seen to end: nothing to ask about
            if not project or entry.get("result"):
                return
            follow(Watch(project, entry))
