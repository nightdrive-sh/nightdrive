#!/usr/bin/env python3
"""Waits for the user's finger beside the lock's password prompt (FingerAuth.qml runs it), through the system's PAM
service for it, fingerprint-auth: the one GNOME's and KDE's lock screens use, Touch ID's on Aurora (#6149).

It says on stdout, a line each:
  wait     the reader waits for a finger: the lock says so
  off      it doesn't for now (the reader is busy or gone); asked again in a moment
  miss     a finger that isn't the user's
  locked   too many of those: only the password until the unlock
  rest     the reader wants the password first (Touch ID after a start, or locked by sudo's misses): nothing to say
  match    the user's finger: the lock opens
and ends after match, locked and rest, and when there is no reader or no finger enrolled.

A program of its own, not a second PamContext in lock.qml: Quickshell's forks the lock, and a child that waits all the
time has the lock's own command line and Wayland connection. locks.sh would count it as another lock, and after a lock
that crashed hypr/scripts/lock would think one is still up and not start it again. Here a crash or a hang of the
reader's side leaves the password as it was, too.
"""
import ctypes
import os
import pwd
import signal
import sys
import threading
import time

SERVICE = "fingerprint-auth"
RUNTIME = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
# The misses since the last unlock, over a lock started again (after sleep, ⌃⌥F3), which would give new tries.
# hypr/scripts/lock removes it at the unlock
TRIES_FILE = os.path.join(RUNTIME, "nightdrive-finger-tries")
MAX_TRIES = 5
# Seconds before asking again when the reader didn't wait for a finger to the end: the lock this one replaces may hold
# it, and it comes back a moment after sleep. After the last, REST between tries if it has ever waited, else it is over
RETRIES = (1, 2, 4, 8, 16)
REST = 30
SLEEP_POLL = 2

PAM_SUCCESS, PAM_CONV_ERR, PAM_MAXTRIES = 0, 19, 11
PAM_ERROR_MSG, PAM_TEXT_INFO = 3, 4
PR_SET_PDEATHSIG = 1


class Message(ctypes.Structure):
    _fields_ = [("style", ctypes.c_int), ("text", ctypes.c_char_p)]


class Response(ctypes.Structure):
    _fields_ = [("text", ctypes.c_char_p), ("code", ctypes.c_int)]


CONVERSE = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.POINTER(Message)),
                            ctypes.POINTER(ctypes.POINTER(Response)), ctypes.c_void_p)


class Conversation(ctypes.Structure):
    _fields_ = [("converse", CONVERSE), ("data", ctypes.c_void_p)]


def authenticate(heard, service=SERVICE, confdir=None):
    """One round of PAM's: its result. Each message goes to heard(text, is_error)."""
    pam, libc = ctypes.CDLL("libpam.so.0"), ctypes.CDLL(None)
    libc.calloc.restype = ctypes.c_void_p
    libc.calloc.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
    pam.pam_authenticate.argtypes = pam.pam_end.argtypes = [ctypes.c_void_p, ctypes.c_int]

    def converse(count, messages, responses, _data):
        for i in range(count):
            style = messages[i].contents.style
            # A stack that asks for something to be typed isn't one for a finger alone
            if style not in (PAM_ERROR_MSG, PAM_TEXT_INFO):
                return PAM_CONV_ERR
            heard((messages[i].contents.text or b"").decode("utf-8", "replace"), style == PAM_ERROR_MSG)
        # PAM frees it
        responses[0] = ctypes.cast(libc.calloc(count, ctypes.sizeof(Response)), ctypes.POINTER(Response))
        return PAM_SUCCESS

    conversation = Conversation(CONVERSE(converse), None)
    handle = ctypes.c_void_p()
    user = pwd.getpwuid(os.getuid()).pw_name.encode()
    if confdir:   # the tests'
        result = pam.pam_start_confdir(service.encode(), user, ctypes.byref(conversation), confdir.encode(),
                                       ctypes.byref(handle))
    else:
        result = pam.pam_start(service.encode(), user, ctypes.byref(conversation), ctypes.byref(handle))
    if result != PAM_SUCCESS:
        return result
    result = pam.pam_authenticate(handle, 0)
    pam.pam_end(handle, result)
    return result


class Tries:
    def __init__(self, path=TRIES_FILE):
        self.path = path
        try:
            with open(path) as f:
                self.count = int(f.read())
        except FileNotFoundError:
            self.count = 0
        except (OSError, ValueError):
            self.count = MAX_TRIES   # not known: only the password

    def add(self, n=1):
        self.count += n
        try:
            with open(self.path, "w") as f:
                f.write(str(self.count))
        except OSError:
            pass


class Round:
    """What one round of PAM's came to, from pam_fprintd's messages (in English: python leaves LC_MESSAGES at C)."""

    def __init__(self, tries, say, stop):
        self.tries, self.say, self.stop = tries, say, stop
        self.asked = self.missed = self.timed_out = self.password = False

    def heard(self, text, is_error):
        low = text.lower()
        if not is_error:
            if "timed out" in low:
                self.timed_out = True
            else:
                self.asked = True
                self.say("wait")
        elif "password" in low:       # Aurora's: locked out, or the password first
            self.password = True
        elif "failed to match" in low:
            self.missed = True
            self.miss()

    def miss(self, n=1):
        self.tries.add(n)
        if self.tries.count >= MAX_TRIES:
            # At once: pam_fprintd would go on to its next try
            self.say("locked")
            self.stop()
        else:
            self.say("miss")


def run(ask, tries, say, stop, sleep=time.sleep):
    waits, ever = 0, False
    if tries.count >= MAX_TRIES:
        say("rest")
        return
    while True:
        this = Round(tries, say, stop)
        result = ask(this.heard)
        if result == PAM_SUCCESS:
            say("match")
            return
        if this.password:
            say("rest")
            return
        if result == PAM_MAXTRIES and not this.missed:   # its words have changed: count them all the same
            this.miss(3)
        ever = ever or this.asked
        # Waited to the end, or missed: straight on, the prompt stays
        if this.asked and (this.timed_out or result == PAM_MAXTRIES):
            waits = 0
            continue
        if waits >= len(RETRIES) and not ever:
            return
        say("off")
        sleep(RETRIES[waits] if waits < len(RETRIES) else REST)
        waits += 1


def watch_sleep():
    """After a sleep it starts itself again: the reader may have forgotten the wait. The clocks tell of it: only
    BOOTTIME counts the time asleep."""
    def asleep():
        return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)
    before = asleep()
    while asleep() - before < 1:
        time.sleep(SLEEP_POLL)
    os.execv(sys.executable, [sys.executable, "-I", os.path.abspath(__file__), *sys.argv[1:]])


def say(line):
    print(line, flush=True)


def main():
    # The lock killed (hypr/scripts/lock --replace) or crashed: the reader is let go for the next one's. Its pid comes as
    # the argument, as it may be gone by now: python was starting, or watch_sleep's exec had cleared the signal
    ctypes.CDLL(None).prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)
    if sys.argv[1:] != [str(os.getppid())]:
        return
    threading.Thread(target=watch_sleep, daemon=True).start()
    run(authenticate, Tries(), say, lambda: os._exit(0))


if __name__ == "__main__":
    main()
