#!/usr/bin/python3 -I
"""Lets go of every modifier on the other computer as the pointer gets there (#5272), for lanmouse-watchdog.

Crossing with ⌘, ⇧ or Hyper held left the modifier down on the Mac: Lan Mouse hands the peer the keyboard's modifier
state as its capture starts, and the key's release goes to this computer, where it was pressed. So the watchdog
writes `release` here once the peer has acknowledged a crossing, and this taps each modifier, one at a time, on a
virtual keyboard of its own (uinput). The capture sends the taps on, and the peer ends with none held: its emulation
takes a modifier's press and release (and the state that follows, none held, none locked) as any other. A lone
modifier tap does nothing on macOS. Caps Lock isn't tapped: the Mac would toggle its lock with it.

The keyboard is made at start, so the compositor knows it before the first crossing. Without python3-evdev or write
access to /dev/uinput this says why and ends, and the watchdog goes on without it.

    modifiers.py    reads `release` lines on stdin until it closes
"""
import sys
import time

# Left and right meet in one flag on the Mac, so one key of each does; Right Alt is AltGr, a flag of its own
KEYS = ("KEY_LEFTMETA", "KEY_LEFTSHIFT", "KEY_LEFTCTRL", "KEY_LEFTALT", "KEY_RIGHTALT")
NAME = "Nightdrive Lan Mouse modifiers"
# Between a press and its release, and between keys: each one its own event for the capture to pass on
GAP = 0.004


def taps(codes):
    """The (code, value) events of tapping each key once, one key at a time."""
    for code in codes:
        yield code, 1
        yield code, 0


def release(device, codes, sleep=time.sleep):
    from evdev import ecodes as e
    for code, value in taps(codes):
        device.write(e.EV_KEY, code, value)
        device.syn()
        sleep(GAP)


def main():
    try:
        from evdev import UInput, ecodes as e
        codes = [getattr(e, k) for k in KEYS]
        device = UInput({e.EV_KEY: codes}, name=NAME)
    except Exception as err:   # no python3-evdev, or no access to /dev/uinput
        print(f"lanmouse: modifiers aren't released on the other computer: {err}", file=sys.stderr)
        return 0
    with device:
        for line in sys.stdin:
            if line.strip() == "release":
                release(device, codes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
