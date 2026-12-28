#!/usr/bin/env python3
"""The lines the default excludes gained (conf.EXCLUDES_NEW) into a list written before them; `nightdrive update` runs
this. Each goes in once, below the line it belongs with, and only while the list still has that one: whoever took
Steam's line out wants its games backed up. Nothing else in the list changes. Prints what it added."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conf  # noqa: E402
import leftout  # noqa: E402


def add():
    """Adds what is missing; the lines added."""
    path = conf.EXCLUDES.resolve()      # a link into someone's own dotfiles stays a link
    try:
        with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
            lines = f.read().splitlines(keepends=True)
    except FileNotFoundError:
        return []                       # no backup here: the default, written at its setup, has them all
    had, settled, added = conf.excludes_had(), [], []
    for new, beside in conf.EXCLUDES_NEW:
        if new in had:
            continue
        # As restic reads them, so a full path or a wider pattern (Steam*) counts too
        want, near = leftout.patterns(new)[0], leftout.patterns(beside)[0]
        pats = leftout.patterns("".join(lines))
        # A ! line for it is the person's choice to back it up
        if leftout.excluded(want, pats) or "!" + want in [p.rstrip("/") for p in pats]:
            settled.append(new)
            continue
        at = [i for i, line in enumerate(lines) if [p.rstrip("/") for p in leftout.patterns(line)] == [near]]
        if not at:
            continue
        i = at[-1]
        text = lines[i].rstrip("\r\n")
        end = lines[i][len(text):]
        lines[i:i + 1] = [text + (end or "\n"), new + end]
        added.append(new)
    if added:
        mode = path.stat().st_mode
        conf.write_atomic(path, "".join(lines))
        os.chmod(path, mode & 0o777)
    # After the list: cut off in between, the next update finds the line there and only records it
    conf.excludes_had(settled + added)
    return added


def main():
    try:
        for line in add():
            print("left out of the backup from now on: %s (%s)" % (line, conf.EXCLUDES))
    except OSError as e:
        print("%s: %s" % (e.filename or conf.EXCLUDES, e.strerror or e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
