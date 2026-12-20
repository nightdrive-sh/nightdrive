"""Waits for a print that begins later (later.py), on the computer it was set on: run by nightdrive-forge-watch.service
(watch.py) before it follows the print. It begins the print itself when the printer's computer has no Forge to do it, and
keeps this one awake until then. Otherwise it only sees that it began, and on waking from a sleep that it had begun, for the
history; or tells why it didn't."""
import os
import time

import awake
import later
import library
import octoprint
import printer
import tell

NEAR = 5                    # seconds between two looks once it is time
MINE, OTHERS = 20, 60       # before it, when this computer begins it and when the printer's does
SLACK = 120                 # what the printer's computer has over GRACE to say why it didn't begin
APPEARS = 60                # for a print just begun to show on the printer


class Wait:
    """step() looks once: the seconds to the next look, None when there is nothing to wait for any more."""

    def __init__(self, driver=printer.quiet_driver, tell=tell, wall=time.time, here=awake.is_here, keep=awake.keep_awake):
        self.make_driver, self.driver, self.tell, self.wall, self.here = driver, None, tell, wall, here
        self.hold = awake.Hold("forge-wait", keep, wall)
        self.gone = None            # since when it is neither on the server nor being printed

    def step(self):
        with later.locked():
            record = later.load()
            pause = self.look(record, self.wall()) if record else None
        if pause is None:
            self.hold.release()
        return pause

    def look(self, record, now):
        try:
            self.driver = self.driver or self.make_driver()     # not while the keyring is locked, after a login
            status, job = self.driver.look(), later.of(record, self.driver)
            if not job:
                return self.begun(record, status, now)
            self.gone = None
            if job.state in later.MISSED:
                self.driver.delete(job.path)
                return self.missed(record, job.state)
            mine = job.state == "waiting"
            by = "here" if mine or self.here(printer.address()) else "printer"
            if by != record["by"]:
                later.save({**record, "by": by})
            if mine:
                self.hold.ask(awake.waits(record["name"], record["start"]))
                later.attend(self.driver, job, status, now)
            else:
                self.hold.release()
                if now > record["start"] + later.GRACE + SLACK:
                    self.driver.delete(job.path)
                    return self.missed(record, "late")
        except printer.PrinterError as e:
            # Out of reach the driver is kept, as the watch keeps it: making one runs the keyring check and secret-tool,
            # every few seconds for as long as the laptop is away (#4791). Another error may be a key changed since.
            if not isinstance(e, octoprint.Unreachable):
                self.driver = None
            left = record["start"] - now
            # With the printer's computer to begin it this one may only be out of its reach, away from home, for hours
            # or days: nothing here is near then, and the record waits for begun() once the server answers again
            if record["by"] != "here":
                return OTHERS if left < NEAR else min(left, OTHERS)
            if now > record["start"] + later.GRACE:
                return self.missed(record, "silent")
            self.hold.ask(awake.waits(record["name"], record["start"]))
            mine = True
        left = record["start"] - now
        return NEAR if left < NEAR else min(left, MINE if mine else OTHERS)

    def begun(self, record, status, now):
        file = record["id"] + ".gcode"
        busy = status["busy"] and status["file"] == file
        if busy or self.driver.outcome(file, record["said"]):
            # The watch asks the server how a print since `at` ended, so it is never after the real start
            at = max(record["start"], int(now - (status["elapsed"] or 0)) - NEAR) if busy else record["start"]
            later.forget()
            try:
                library.load(os.path.join(library.root(), record["id"])).started(
                    {"at": at, **{k: record.get(k) for k in ("material", "copies", "model", "estimate", "grams")},
                     **({"guard": {"on": True}} if record.get("guard") else {})})       # Claude's watch (#4477)
            except library.LibraryError as e:
                print("forge: %s" % e, flush=True)              # its folder was deleted: it prints, without a history
            return None
        self.gone = now if self.gone is None else self.gone
        return NEAR if now - self.gone < APPEARS else self.missed(record, "gone")

    def missed(self, record, reason):
        later.forget()
        self.tell.missed({"id": record["id"], "name": record["name"], "copies": record.get("copies"),
                          "material": record.get("material"), "reason": reason, "message": later.MISSED[reason]})
        return None


def until_begun(sleep=time.sleep):
    if not later.load():
        return
    wait = Wait()
    while (pause := wait.step()) is not None:
        sleep(pause)
