"""Claude's watch over a print (#4477), for the print it is turned on for only (`nightforge guard on`, the window's and
the menu's switch, Ask Claude's forge_print_watch, or print --guard): never on by itself. The watch service (watch.py)
calls tick() at each of its looks at the printer; once the first layer is done, and then every EVERY seconds, this takes
the camera's still and asks Claude about it alone (guard_claude.py), in a thread, so the watch goes on meanwhile.

What Claude says goes into the print's line in its history (`guard`: on, looks, tokens, cost, last, found) and to the bus:
- failed (sure it is ruined): by the user's choice (`nightforge guard sure`, the setting guard_sure) paused and an alarm
  raised (alarm, the default), paused only (pause), or only told (tell); forge.watch.failed in every case, whose default
  notification has Go on and Stop. Claude never stops a print: that stays the user's.
- unsure: forge.watch.unsure, a notification, once until a look is fine again; it looks again sooner.
- ok: nothing but the history's count.
"""
import contextlib
import os
import threading
import time

import guard_claude
import layers
import library
import printer

FIRST_LAYER = 2         # the layer being printed when the first is done
FIRST_SECONDS = 600     # without layers known (sliced again since), the first look after this long
EVERY = 600             # seconds between two looks
SOON = 180              # again this soon after a doubt, or after the print goes on from a pause
FOUND_MAX = 20          # the doubts and faults kept in the history's line
SURE = ("alarm", "pause", "tell")
PICTURE_MAX = 3_000_000     # the model's picture beside the camera's, when it isn't bigger


def sure():
    """What a sure fault does: the user's setting, alarm (pause and an alarm) unless they chose otherwise."""
    v = printer.settings().get("guard_sure")
    return v if v in SURE else "alarm"


def entry_of(project, at):
    return next((h for h in project.history() if h.get("at") == at), None)


def set_on(project, at, on):
    """Turns it on or off in the print's line; returns whether it was on. LibraryError when the line is gone."""
    was = []

    def change(entries):
        e = next((h for h in entries if h.get("at") == at), None)
        if e is None:
            raise library.LibraryError("that print has no line in its history")
        g = e.setdefault("guard", {})
        was.append(bool(g.get("on")))
        g["on"] = bool(on)
        return was[0] != bool(on)
    project.change_history(change)
    return was[0]


class Guard:
    """One print's watch. ask and threaded are the tests' (a stand-in Claude, the look done at once)."""

    def __init__(self, project, at, about, tell, make_driver, wall=time.time, ask=guard_claude.ask, threaded=True):
        self.project, self.at, self.about, self.tell = project, at, about, tell
        self.make_driver, self.wall, self.ask, self.threaded = make_driver, wall, ask, threaded
        self.due = None             # the next look (wall time); None: once the first layer is done
        self.thread = None
        self.state = None           # the printer's, at the last tick: a pause's end looks again soon
        self.ending = False         # the watch saw the print end: a look still under way acts on nothing
        self.failing = False        # Claude couldn't look: told once until it can again

    def tick(self, s, entry):
        g = (entry or {}).get("guard") or {}
        if not g.get("on"):
            return
        before, self.state = self.state, s["state"]
        if s["state"] != "printing" or (self.thread and self.thread.is_alive()):
            return
        now = self.wall()
        if self.due is None and g.get("last"):          # the watch began again in the middle of it
            self.due = g["last"]["t"] + EVERY
        if before == "paused" and self.due is not None:
            self.due = now + SOON
        layer, count = layers.layer(self.project.path("plate.gcode"), s.get("position"), s.get("size"))
        if self.due is None:
            if (layer < FIRST_LAYER) if layer is not None else (s.get("elapsed") or 0) < FIRST_SECONDS:
                return
        elif now < self.due:
            return
        self.due = now + EVERY
        about = {**self.about, "layer": layer, "layers": count, "progress": s.get("progress"),
                 "before": (g.get("last") or {}).get("says")}
        if self.threaded:
            self.thread = threading.Thread(target=self.look, args=(about, g), daemon=True)
            self.thread.start()
        else:
            self.look(about, g)

    def look(self, about, g):
        try:
            driver = self.make_driver()             # its own: the watch's is used meanwhile in another thread
            shot = driver.camera()
        except printer.PrinterError as e:
            return self.seen(about, g, {"verdict": "unsure", "says": "The camera gives no picture: %s" % e,
                                        "tokens": 0, "cost": None}, None, None)
        try:
            a = self.ask(shot, about, self.model_picture())
        except guard_claude.GuardError as e:
            return self.unable(about, str(e))
        self.failing = False
        return self.seen(about, g, a, driver, shot)

    def unable(self, about, why):
        """Claude couldn't look (signed out, its limit, not installed): the user thinks it watches, so they are told,
        once until a look comes again, and it is tried again at the next look's time."""
        print("forge: watch: %s" % why, flush=True)
        self.record({"t": int(self.wall()), "verdict": "error", "says": why[:guard_claude.SAYS_MAX],
                     "layer": about["layer"]}, 0, None)
        if not self.failing and not self.ending and self.still_on():
            self.tell.signal("forge.watch.unsure", {**self.about, "says": "Claude couldn't look: " + why,
                                                    "layer": about["layer"], "layers": about["layers"], "picture": None})
        self.failing = True

    def still_on(self):
        e = entry_of(self.project, self.at)
        return bool(e and (e.get("guard") or {}).get("on") and not e.get("result"))

    def model_picture(self):
        path = library.cached_picture(self.project)
        with contextlib.suppress(OSError, TypeError):
            if os.path.getsize(path) <= PICTURE_MAX:
                with open(path, "rb") as f:
                    return f.read()
        return None

    def seen(self, about, g, a, driver, shot):
        look = {"t": int(self.wall()), "verdict": a["verdict"], "says": a["says"], "layer": about["layer"]}
        self.record(look, a["tokens"], a["cost"])
        if a["verdict"] == "ok":
            return look
        if a["verdict"] == "unsure":
            self.due = self.wall() + SOON
        # Still on, and still this print printing: the user may have turned it off, paused or stopped it meanwhile
        if self.ending or not self.still_on():
            return look
        picture = self.keep(shot)
        data = {**self.about, "says": a["says"], "layer": about["layer"], "layers": about["layers"], "picture": picture}
        if a["verdict"] == "unsure":
            if (g.get("last") or {}).get("verdict") != "unsure":       # told once until a look is fine again
                self.tell.signal("forge.watch.unsure", data)
            return look
        self.failed(data, driver)
        return look

    def failed(self, data, driver):
        how = sure()
        paused = False
        if how in ("alarm", "pause"):
            try:
                s = driver.look()
                if s["state"] == "printing" and s["file"] == self.project.id + ".gcode":     # not another's
                    driver.pause()
                    paused = True
            except (printer.PrinterError, KeyError) as e:
                print("forge: watch: couldn't pause: %s" % e, flush=True)
        message = ("Paused: " if paused else "") + (data["says"] or "The print looks wrong").rstrip(".")
        self.tell.signal("forge.watch.failed", {**data, "paused": paused, "printing": not paused, "message": message})
        if how == "alarm":
            self.tell.alarm("%s looks wrong" % data["name"],
                            message + (". Go on or stop it in Forge." if paused else ". Look at it in Forge."))

    def keep(self, shot):
        """The still Claude found a fault in, beside the print's photos (history's photos/AT.jpg is its end's)."""
        if not shot:
            return None
        path = self.project.path("photos", "%d-watch.jpg" % self.at)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            library.write_bytes(path, shot)
            return path
        except OSError:
            return None

    def record(self, look, tokens, cost):
        def change(entries):
            e = next((h for h in entries if h.get("at") == self.at), None)
            if e is None:
                return False
            g = e.setdefault("guard", {"on": True})
            g["looks"] = g.get("looks", 0) + (look["verdict"] != "error")
            g["tokens"] = g.get("tokens", 0) + int(tokens or 0)
            if cost is not None:
                g["cost"] = round(g.get("cost", 0) + float(cost), 4)
            g["last"] = look
            if look["verdict"] in ("unsure", "failed"):
                g["found"] = (g.get("found", []) + [look])[-FOUND_MAX:]
            return True
        with contextlib.suppress(library.LibraryError, OSError):
            self.project.change_history(change)

    def wait(self, seconds=30):
        """A look under way when the print ends gets its line written, not cut off, and tells nothing."""
        self.ending = True
        if self.thread and self.thread.is_alive():
            self.thread.join(seconds)
