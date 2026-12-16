#!/usr/bin/python3 -I
"""Lets go of every modifier on the other computer as the pointer gets there (#5272), for lanmouse-watchdog.

Crossing with ⌘, ⇧ or Hyper held left the modifier down on the Mac: Lan Mouse hands the peer the keyboard's modifier
state as its capture starts, and the key's release goes to this computer, where it was pressed. So the watchdog
writes `release` here once the peer has acknowledged a crossing, and this presses and lets go of the modifiers on a
virtual keyboard of its own (uinput). The capture sends them on, and the peer ends with none held: its emulation takes a
modifier's press and release (and the state that follows, none held, none locked) as any other. Caps Lock isn't among
them: the Mac would toggle its lock with it.

Never a modifier alone: a lone Super opens Windows' Start menu and GNOME's overview, a lone Alt a menu bar. So they go
in pairs that mean nothing on any of them (Super with Shift, Alt with Ctrl, AltGr inside that), the second one pressed
while the first is held, which takes away the lone tap's meaning.

A crossing that bounces straight back (Lan Mouse logs enter, acknowledged and leave within 10 ms) is over before its
lines get here, and the keys would land on this computer. So this waits GRACE s and reads the watchdog's state first:
only while the pointer is still on the peer of that crossing does it press anything.

The keyboard is made at start, so the compositor knows it before the first crossing. Without python3-evdev or write
access to /dev/uinput this says why and ends, and the watchdog goes on without it.

    modifiers.py    reads `release AT` lines on stdin until it closes (AT: the crossing's time in the state)
"""
import os
import sys
import time

# Left and right meet in one flag on the Mac, so one key of each does. Each group is pressed in order and let go of in
# reverse: Super under Shift, Alt under Ctrl with AltGr inside (AltGr is Ctrl+Alt on Windows: inside it, nothing more)
GROUPS = (("KEY_LEFTMETA", "KEY_LEFTSHIFT"), ("KEY_LEFTALT", "KEY_LEFTCTRL", "KEY_RIGHTALT"))
KEYS = tuple(k for g in GROUPS for k in g)
NAME = "Nightdrive Lan Mouse modifiers"
# Between events: each one its own for the capture to pass on
GAP = 0.004
# How long a crossing must have held before anything is pressed (a bounce back logs its leave within ~10 ms)
GRACE = 0.15


def presses(groups):
    """The (code, value) events: each group pressed in order and let go of in reverse."""
    for group in groups:
        for code in group:
            yield code, 1
        for code in reversed(group):
            yield code, 0


def still_there(state_path, at):
    """True while the watchdog's state says the pointer is on a peer since the crossing at AT."""
    try:
        with open(state_path) as f:
            state = dict(line.strip().split("=", 1) for line in f if "=" in line)
    except OSError:
        return False
    return state.get("on", "-1") != "-1" and state.get("at") == at


def release(device, groups, sleep=time.sleep):
    from evdev import ecodes as e
    for code, value in presses(groups):
        device.write(e.EV_KEY, code, value)
        device.syn()
        sleep(GAP)


def main():
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    if not runtime:
        print("lanmouse: no XDG_RUNTIME_DIR: modifiers aren't released", file=sys.stderr)
        return 0
    state_path = os.path.join(runtime, "nightdrive-lan-mouse.state")
    try:
        from evdev import UInput, ecodes as e
        groups = [[getattr(e, k) for k in g] for g in GROUPS]
        device = UInput({e.EV_KEY: [c for g in groups for c in g]}, name=NAME)
    except Exception as err:   # no python3-evdev, or no access to /dev/uinput
        print(f"lanmouse: modifiers aren't released on the other computer: {err}", file=sys.stderr)
        return 0
    with device:
        for line in sys.stdin:
            words = line.split()
            if len(words) == 2 and words[0] == "release":
                time.sleep(GRACE)
                if still_there(state_path, words[1]):
                    release(device, groups)
    return 0


if __name__ == "__main__":
    sys.exit(main())
