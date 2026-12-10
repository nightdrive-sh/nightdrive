"""Keeps the computer the printer is on from sleeping while it prints (#4570), run by nightdrive-forge-awake.service: the
printer takes its G-code line by line over USB, so a sleep stops the print in the middle.

It also takes over a print that begins later (later.py, #4584), whichever computer it was set on: keeps this one awake for
it and begins it. And tells the phone its end when that computer sleeps through it (ends.py, #4981).

Apart from the watch (watch.py), which follows a print begun in Forge on this computer, wherever the printer is. This one
is for the printer's server on this computer, whoever began the print: Forge on another one, or OctoPrint's own page.

Keep Awake does the holding (plugins/keep-awake, `keep-awake hold`), installed as a plugin or not: its cup in the top bar
tells why. The hold is a lease in a unit of its own: it stays over a crash or a restart of this, and ends by itself when
nobody asks for more.
"""
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.parse

import clock
import ends
import later
import library
import printer

KEEP_AWAKE = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "keep-awake", "bin", "keep-awake")
POLL = 10                   # seconds between two looks at a printer on this computer
IDLE = 60                   # and at the settings, when it is on another one or can't be asked
LEASE = 15                  # minutes a hold lasts without being asked for again
RENEW = 300                 # seconds after which it is
TELLS = "Forge tells your phone that a print ended"


def is_here(url):
    """Whether the address is this computer's: only its own can be bound to."""
    try:
        host = urllib.parse.urlsplit(url).hostname
        found = socket.getaddrinfo(host, 0, type=socket.SOCK_STREAM) if host else []
    except (OSError, ValueError):
        return False
    for family, kind, proto, _, address in found:
        try:
            with socket.socket(family, kind, proto) as s:
                s.bind(address)
            return True
        except OSError:
            pass
    return False


def keep_awake(*args):
    """Whether it went through."""
    try:
        return subprocess.run([KEEP_AWAKE, *args], stdin=subprocess.DEVNULL, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired) as e:
        print("forge: keep-awake: %s" % e, flush=True)
        return False


class Hold:
    """One of Keep Awake's holds, asked for again as its lease runs."""

    def __init__(self, name, keep, wall):
        self.name, self.keep, self.wall = name, keep, wall
        self.why = None             # what it is held for; "" when it isn't, None before the first look: one may be left
        self.asked = 0

    def ask(self, why):
        # The wall clock: a sleep forced on it counts against the lease too
        if why == self.why and 0 <= self.wall() - self.asked < RENEW:
            return
        if self.keep("hold", self.name, why, str(LEASE)):
            self.why, self.asked = why, self.wall()

    def release(self):
        if self.why != "" and self.keep("release", self.name):
            self.why = ""


class Keeper:
    """step() looks once and returns the seconds to the next look."""

    def __init__(self, driver=printer.quiet_driver, here=is_here, keep=keep_awake, wall=time.time, phone=ends.companion):
        self.make_driver, self.here, self.wall = driver, here, wall
        self.hold = Hold("forge", keep, wall)
        self.ends = ends.Ends(wall, phone)
        self.url = self.driver = None

    def step(self):
        url = printer.address()
        if url != self.url:
            self.url, self.driver = url, None
        if not url or not self.here(url):
            self.hold.release()
            return IDLE
        try:
            self.driver = self.driver or self.make_driver()     # not while the keyring is locked, after a login
            s = self.driver.look()
        except printer.PrinterError:
            # OctoPrint may be busy, or gone with the print: the lease decides
            self.driver = None                                  # the key may be another one by now
            return POLL if self.hold.why else IDLE
        if s["busy"]:
            self.hold.ask("Forge prints " + name(s["file"]))
        idle = False                # nothing printing or waiting: the hold may go
        try:
            now = self.wall()
            job = later.claim(self.driver, now)
            if job and not s["busy"]:
                p = library.sent(job.id + ".gcode")             # not when it was set on another computer
                self.hold.ask(waits(p.data["name"] if p else job.name, job.start))
            if job and later.attend(self.driver, job, s, now):  # held until the next look, which sees it print
                ends.mark(self.driver, job.id, now)
            idle = not job and not s["busy"]
        except printer.PrinterError as e:
            print("forge: the print that waits: %s" % e, flush=True)
        try:
            self.ends.look(self.driver, s)
        except printer.PrinterError as e:
            print("forge: the end of a print: %s" % e, flush=True)
        if idle and self.ends.pending():
            self.hold.ask(TELLS)    # a lid closed now would keep the end from the phone (ends.WAIT)
        elif idle:
            self.hold.release()
        return POLL


def waits(name, start):
    """Keep Awake's "On while …" before a print that begins later."""
    return "Forge waits to print %s at %s" % (name, clock.text(start, start))


def name(file):
    """The print's name in the library, else its file's."""
    p = library.sent(file) if file else None
    return p.data["name"] if p else os.path.splitext(os.path.basename(file or "something"))[0]


def run():
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))       # the hold stays: a restart takes it over
    keeper = Keeper()
    while True:
        time.sleep(keeper.step())
