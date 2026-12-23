"""What wakes the service besides MIDI and the bus: the settings' files changing (inotify) and the computer waking from sleep
(a timer the kernel cancels then), so it asks about neither by the clock (#5774)."""
import ctypes
import os
import struct
import time

import mapping

# inotify's events: a file written, moved in or out, made or removed
CLOSE_WRITE, MOVED, CREATE, DELETE = 0x8, 0xC0, 0x100, 0x200
FAR = 10 * 365 * 86400      # s: the timer never comes by itself
SLEPT = 1.0                 # s: asleep for less is the clocks' own difference


class Settings:
    """Readable when something in the settings changed: this machine's own folder may come later, so the folders are
    watched again after each"""

    def __init__(self):
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.fd = self.libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify")
        self.watch()

    def fileno(self):
        return self.fd

    def watch(self):
        shared = os.path.dirname(mapping.ndsettings.path(mapping.AREA))
        here = os.path.dirname(mapping.ndsettings.here_path(mapping.AREA))
        os.makedirs(shared, exist_ok=True)
        for d in (shared, os.path.dirname(here), here):
            if os.path.isdir(d):
                self.libc.inotify_add_watch(self.fd, os.fsencode(d), CLOSE_WRITE | MOVED | CREATE | DELETE)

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
        self.asleep = self.slept()
        os.timerfd_settime(self.fd, flags=os.TFD_TIMER_ABSTIME | os.TFD_TIMER_CANCEL_ON_SET, initial=time.time() + FAR)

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
