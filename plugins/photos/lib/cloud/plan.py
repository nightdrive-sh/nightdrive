"""What is to be done for the cloud to have the library as it is here, worked out from the record and the library's files,
without doing any of it. Photos are known by their bytes: one that is at another place now is a move, one whose bytes are new at
the old place is a changed photo, whose old version goes to the cloud's trash first. One that isn't here is known by the record
alone, which has where the user has put it since (state.py's wants), so it moves there too."""
import dataclasses
import os
import unicodedata

import library
import moves as names

from . import local as here
from .state import SUMS, same

# So many gone at once, outside Photos' Trash, look like a disk or a folder that isn't there rather than photos deleted
MANY, SHARE = 50, 0.1
ANOTHER = "the cloud has another photo of this name, which isn't on this computer: rename this one"
CHANGED = "it changed here together with many others, so the cloud keeps the one it has. If you changed them: photos cloud upload --changed"
EMPTY = "it is empty here now, so the cloud keeps the photo it has"


@dataclasses.dataclass
class Plan:
    touch: dict = dataclasses.field(default_factory=dict)       # {path: its stat now}: the bytes are the record's
    trash: list = dataclasses.field(default_factory=list)       # paths in the cloud to its trash
    gone: set = dataclasses.field(default_factory=set)          # those of them that aren't here any more
    held: list = dataclasses.field(default_factory=list)        # gone too, but so many that the user is asked
    changed: list = dataclasses.field(default_factory=list)     # with other bytes here, and so many that the user is asked
    asked: list = dataclasses.field(default_factory=list)       # both, and those from before of which this time tells nothing
    rounds: list = dataclasses.field(default_factory=list)      # [[(from, to)]] in the cloud, one round after the other
    send: list = dataclasses.field(default_factory=list)
    problems: dict = dataclasses.field(default_factory=dict)    # {path: why nothing is done about it}
    digests: dict = dataclasses.field(default_factory=dict)     # counted on the way: {path: Digest}

    def work(self):
        return bool(self.trash or self.rounds or self.send)


def fold(path, case):
    """What a path is to a remote: two ways to write an ä are one file on some, and with case, IMG.jpg and img.jpg"""
    path = unicodedata.normalize("NFC", path)
    return path.casefold() if case else path


def rounds(moves, case=False):
    """[(from, to)] in an order where each goes to a place that is free by then: (rounds, those that can't, as two that
    change places)"""
    left, out, stuck = dict(moves), [], []
    for a, b in moves:          # a name's case alone: the photo itself is in the way
        if fold(a, case) == fold(b, case):
            stuck.append((a, left.pop(a)))
    while left:
        taken = {fold(a, case) for a in left}
        now = [(a, b) for a, b in left.items() if fold(b, case) not in taken]
        if not now:
            stuck.append(left.popitem())
            continue
        out.append(now)
        for a, _ in now:
            del left[a]
    return out, stuck


def make(rows, local, case=False, deleted=False, later=(), wants=None, held=(), changed=False):
    """rows: the record's; case: the remote takes IMG.jpg and img.jpg for one; deleted: the user says that the many that have
    gone are deleted; later: {path: why} of those that didn't go last time, and whose time to be tried again hasn't come;
    wants: the record's; held: paths that the user was asked about last time (Plan.asked), and is until they are back or the user
    has answered, however few are left of them; changed: the user says that the many that have changed are to go"""
    plan, wants = Plan(), {p: to for p, to in (wants or {}).items() if p in rows}
    put = {to: p for p, to in wants.items() if to}      # {place in the library: where the cloud has the photo}
    came = []                   # moves of photos that are here after all: a fetch was killed before the record knew
    want, loose = [], {}        # paths the cloud is to get; {path: Row} of its photos that aren't at their place here

    def digest(path):
        if path not in plan.digests:
            plan.digests[path] = here.digest(local.root, path)
        return plan.digests[path]

    for path, now in local.files.items():
        row = None if path in wants else rows.get(path)         # the one that was here has another place now
        try:
            if why := here.unfit(path):
                plan.problems[path] = why
            elif not row and path in put:
                away = rows[put[path]]
                if not same(away, digest(path).sums):
                    plan.problems[path] = ANOTHER
                elif away.state == "verified":
                    came.append((away.path, path))
                else:                               # damaged in the cloud, and whole here
                    plan.trash.append(away.path)
                    want.append(path)
            elif not row:
                want.append(path)
            elif row.state == "sending":
                plan.problems[path] = "its copy in the cloud can't be read back yet"
            elif row.here and row.size and not now[0]:      # what a program or a full disk leaves behind, and no edit
                plan.problems[path] = EMPTY
            elif row.state == "wrong" and (row.here or same(row, digest(path).sums)):   # else the only copy, damaged or not
                plan.trash.append(path)
                want.append(path)
            elif row.here and now == (row.size, row.mtime, row.ctime):
                pass
            elif same(row, digest(path).sums):
                plan.touch[path] = digest(path).stat
            elif row.here:
                loose[path] = row
                want.append(path)
            else:
                plan.problems[path] = ANOTHER
        except OSError as e:
            plan.problems[path] = e.strerror or str(e)
    gone = [p for p, r in rows.items() if p not in local.files and r.here and r.state != "sending" and not local.kept(p)]
    loose.update((p, rows[p]) for p in gone if rows[p].state == "verified")

    plan.trash += [p for p, to in wants.items() if to is None]
    leaving = {*loose, *plan.trash, *gone, *wants}
    away = _away(rows, put, {p for p, _ in came}, local.files, leaving, plan)
    want = [p for p in want if p not in plan.problems]
    fit = _apart([*want, *away, *(to for _, to in came)], rows, leaving, case, plan)
    want = [p for p in want if p in fit]
    moves = [*_moves(want, local.files, loose, digest, plan), *((p, to) for to, p in away.items() if to in fit),
             *((p, to) for p, to in came if to in fit)]
    plan.rounds, stuck = rounds(moves, case)
    over = set()
    plan.changed = [] if changed else _changed(moves, loose, local.files, plan, rows, held)
    if plan.changed:
        plan.problems.update(dict.fromkeys(plan.changed, CHANGED))
        want = [p for p in want if p not in plan.problems]
        over = {a for a, b in moves if b in plan.problems}      # the photos that were moved there: theirs stay as well
        moves = [(a, b) for a, b in moves if a not in over]
        plan.rounds, stuck = rounds(moves, case)
    # One that is here is sent anew when it can't move. One that isn't goes beside its place, and there once it can. So does one
    # whose new place it can't have in the cloud, when another photo waits for its old one
    going = {p for p, _ in moves}
    asides = [p for p, _ in stuck if p in wants] + [p for p, to in wants.items() if to and p in want and p not in going and p not in plan.trash]
    if asides:
        plan.rounds.insert(0, [(p, spare(p, {*rows, *local.files, *put}, case)) for p in asides])
    moved = {a for a, _ in moves} - {a for a, _ in stuck}
    turned = {a for a, _ in stuck}      # one that made place for another in a circle of moves has gone nowhere
    to = {b for a, b in moves if a in moved}
    plan.send = sorted((p for p in want if p not in to and p not in plan.problems), key=lambda p: -local.files[p][1])
    plan.problems.update({p: later[p] for p in plan.send if p in later})
    plan.send = [p for p in plan.send if p not in later]

    plan.trash += [p for p in loose if p not in moved and p in local.files]
    # Where the new version can't go, the one before it stays
    plan.trash = [p for p in plan.trash if p not in plan.problems]
    # With a disk of the library away, one that has gone may have been moved to it: nothing is deleted until it is back, but for
    # what Photos' Trash has let go
    left = [p for p in gone if p not in moved and (library.in_trash(p) or not local.unmounted)]
    lost = [p for p in left if p not in turned and p not in over and not library.in_trash(p)]
    if not deleted:
        # With nothing here at all, Photos' Trash isn't emptied either
        plan.held = left if not local.files else lost if _many(lost, rows) else [p for p in left if p in held]
    # One that may be here still, under a name or in a state in which it can't go: its bytes stay where they are
    unsent = {local.files[p][0] for p in plan.problems if p in local.files}
    stay = {*plan.held, *over, *(p for p in left if rows[p].size in unsent)}
    plan.gone = {p for p in left if p not in stay}
    plan.trash += sorted(plan.gone)
    plan.trash += _back(rows, {*wants, *local.files, *plan.trash}, {*gone, *loose, *wants, *plan.trash})
    # One from before that is neither back as it was nor dealt with now: its disk may be away, or it can't be read
    done = {*moved, *turned, *plan.trash, *plan.touch}
    plan.asked = sorted({*plan.held, *plan.changed, *(p for p in held if p in rows and rows[p].here and p not in done
                                                      and local.files.get(p) != (rows[p].size, rows[p].mtime, rows[p].ctime))})
    return plan


def _changed(moves, loose, files, plan, rows, held):
    """The photos whose place has other bytes now, sent or moved there, when they are many or were asked about before. With one that
    another photo here was moved over, that one's place too: what it had stays in the cloud, and so does what came to it"""
    left = {a for a, _ in moves}        # they are elsewhere here
    new = [p for p in loose if p in files and p not in left and p not in plan.problems]
    out = set(new if _many(new, rows) else held.intersection(new) if held else ())
    more = out
    while more:
        more = {a for a, b in moves if b in more and a in files} - out
        out |= more
    return sorted(out)


def _back(rows, busy, leaving):
    """The photos on record as missing or damaged in the cloud whose bytes have come there since, to another path, as the user found one
    somewhere and put it in another folder: nothing is left to tell of them. Not by one that is leaving itself, nor by a second copy
    that was there all along"""
    bad = [r for p, r in rows.items() if r.state == "wrong" and not r.here and p not in busy]
    whole = {}
    for p, r in rows.items() if bad else ():
        if r.state == "verified" and p not in leaving:
            for k in SUMS:
                if (v := getattr(r, k)) and (r.sent or 0) >= (whole[k, v].sent or 0 if (k, v) in whole else 0):
                    whole[k, v] = r
    return [r.path for r in bad if any((n := whole.get((k, getattr(r, k)))) and (n.sent or 0) >= (r.checked or 0)
                                       and same(n, {k: getattr(r, k) for k in SUMS}) for k in SUMS)]


def _many(paths, rows):
    return len(paths) >= MANY and len(paths) > SHARE * sum(r.here for r in rows.values())


def _away(rows, put, came, files, leaving, plan):
    """{place: path} of the photos that aren't here and are to move in the cloud"""
    out = {}
    for to, p in put.items():
        # A damaged one goes too, as what it is: at its old place it would be in the way
        if p in came or p in plan.trash or to in plan.problems:
            continue
        if why := here.unfit(to):
            plan.problems[to] = why
        elif to in rows and to not in leaving and rows[to].state == "verified" and same(rows[to], {k: getattr(rows[p], k) for k in SUMS}):
            plan.trash.append(p)                # the same photo is there already
        elif to in files:                       # a program has put another there since, as an edit of the one before even
            plan.problems[to] = ANOTHER
        elif to not in rows or to in leaving:
            out[to] = p
        else:
            plan.problems[to] = "another photo is still at its place in the cloud"
    return out


def spare(path, taken, case, word="moving"):
    """A name beside a photo in the cloud that nothing has"""
    folder, _, name = path.rpartition("/")
    stem, end = os.path.splitext(name)
    taken = {fold(p, case) for p in taken}
    for n in names.names(f"{stem} {word}{end}"):
        if fold(to := f"{folder}/{n}" if folder else n, case) not in taken:
            return to


def _apart(want, rows, leaving, case, plan):
    """want without those that would be one file in the cloud with another that is or comes there"""
    taken = {fold(p, case): p for p in rows if p not in leaving}
    out = []
    for path in sorted(want, key=lambda p: (p not in rows, p)):     # one that the cloud has already keeps its name
        other = taken.setdefault(fold(path, case), path)
        if other == path:
            out.append(path)
        else:
            plan.problems[path] = f"its name is the same as {other} in the cloud: rename one of them"
    return out


def _moves(want, files, loose, digest, plan):
    """[(from, to)]: the photos wanted that the cloud has at a place they have left"""
    sizes, by = {r.size for r in loose.values()}, {}
    for r in loose.values():
        by.setdefault((r.size, r.sha256), []).append(r)
    out = []
    for path in want:
        try:
            # Only the ones whose size one of those has are read for this
            if (size := files[path][0]) not in sizes:
                continue
            for r in by.get((size, digest(path).sums["sha256"]), []):
                if r.path != path and same(r, digest(path).sums):
                    by[size, r.sha256].remove(r)
                    out.append((r.path, path))
                    break
        except OSError as e:
            plan.problems[path] = e.strerror or str(e)
    return out
