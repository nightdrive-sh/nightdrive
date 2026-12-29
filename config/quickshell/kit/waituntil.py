"""Waiting for a state in a test (#6214), one for all: a window's test waits for what it needs to be so, never for a time
it is likely to take. draftapp.py (and so placeapp.py), Mail's writing_app.py and Photos' windowcase.py wait with it; a
test found unsteady that has a wait of its own takes this in its place, and a new test starts with it.

The ceiling is for a hang and not for a slow machine: a wait ends as soon as its state has come, so a long one costs a
passing test nothing, and a short one fails in CI, where a window is ten times slower than on the desk (claudefolders_test:
1.6 s and 23 s)."""
import time

HANG = 60           # seconds
EVERY = 0.05


def seen(check, seconds=HANG, every=EVERY):
    """What check() gives once it is true, or what it gave last when it never was: for a test with words of its own."""
    end = time.monotonic() + seconds        # not time.time(): a clock set meanwhile ends or stretches that
    while True:
        late = time.monotonic() >= end      # before the look: held up between the two, it looks once more
        got = check()
        if got or late:
            return got
        time.sleep(every)


def until(check, what="it", seconds=HANG, every=EVERY, alive=None, said=None):
    """What check() gives once it is true. Else the test fails, saying what never came, what check() gave last and
    said() (the program's log). alive() raises when the program has ended: at once, rather than after the ceiling with
    the state blamed for it (#5655)."""
    def look():
        if alive:
            alive()
        return check()
    got = seen(look, seconds, every)
    if not got:
        raise AssertionError("never came in %g s: %s (last: %r)%s" % (seconds, what, got, "\n" + said() if said else ""))
    return got
