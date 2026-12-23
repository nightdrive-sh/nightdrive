"""What wakes the service besides MIDI and the bus: the settings' files changing (inotify) and the computer waking from sleep
(a timer the kernel cancels then), so it asks about neither by the clock (#5774)."""
import ctypes
import errno
import os
import struct
import sys
import time

import mapping

# inotify's events: a file written, moved in or out, made or removed
CLOSE_WRITE, MOVED, CREATE, DELETE = 0x8, 0xC0, 0x100, 0x200
ATTRIB = 0x4                # its permissions: udev lets the user in a moment after a device's file has come
FAR = 10 * 365 * 86400      # s: the timer never comes by itself
# Where sync keeps this machine's name, which picks its own folder: a join writes it after it has moved the folder
SYNC = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "nightdrive/sync")
SLEPT = 1.0                 # s: asleep for less is the clocks' own difference


class Settings:
    """Readable when something in the settings changed: this machine's own folder may come later, so the folders are
    watched again after each. Without inotify (its limits used up) the service runs all the same, and a change counts
    from its next start: said in the journal"""

    def __init__(self):
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.fd = self.libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0:
            self.failed()
        self.watch()

    def failed(self):
        print(f"controllers: {type(self).__name__.lower()} aren't followed: {os.strerror(ctypes.get_errno())}", file=sys.stderr, flush=True)

    def fileno(self):
        return self.fd

    def watch(self):
        shared = os.path.dirname(mapping.ndsettings.path(mapping.AREA))
        here = os.path.dirname(mapping.ndsettings.here_path(mapping.AREA))
        os.makedirs(shared, exist_ok=True)
        for d in (shared, os.path.dirname(here), here, SYNC) if self.fd >= 0 else ():
            if os.path.isdir(d) and self.libc.inotify_add_watch(self.fd, os.fsencode(d),
                                                                CLOSE_WRITE | MOVED | CREATE | DELETE) < 0:
                self.failed()

    def read(self):
        try:
            os.read(self.fd, 65536)
        except BlockingIOError:
            pass
        self.watch()

    def close(self):
        if self.fd >= 0:
            os.close(self.fd)
        self.fd = -1


class Inputs(Settings):
    """Readable when an input device came or went (gamepad.py looks which)"""

    def __init__(self, folder="/dev/input"):
        self.folder = folder
        super().__init__()

    def watch(self):
        if self.fd >= 0 and self.libc.inotify_add_watch(self.fd, os.fsencode(self.folder), CREATE | ATTRIB | DELETE) < 0:
            self.failed()


class Resume:
    """Readable once the clock was set, which a wake from sleep does too; read() tells the two apart. fd None: a Python
    or a kernel without it"""

    def __init__(self):
        self.fd = None
        try:
            self.fd = os.timerfd_create(time.CLOCK_REALTIME, flags=os.TFD_NONBLOCK | os.TFD_CLOEXEC)
            self.arm()
        except (AttributeError, OSError):
            self.close()

    def arm(self):
        """Again if the clock was set just now too: the kernel says so here (ECANCELED), with the timer armed all the same"""
        while True:
            try:
                os.timerfd_settime(self.fd, flags=os.TFD_TIMER_ABSTIME | os.TFD_TIMER_CANCEL_ON_SET, initial=time.time() + FAR)
                break
            except OSError as e:
                if e.errno != errno.ECANCELED:
                    raise
        self.asleep = self.slept()

    @staticmethod
    def slept():
        """Seconds asleep since the start: the clock that counts sleep less the one that doesn't"""
        return time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()

    def read(self):
        """Whether the computer slept since the last"""
        try:
            os.read(self.fd, struct.calcsize("Q"))
        except OSError:         # ECANCELED: the clock was set
            pass
        before = self.asleep
        self.arm()
        return self.asleep - before > SLEPT

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
        self.fd = None
