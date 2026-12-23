"""`photos cloud upload`: the plan (plan.py) carried out. In this order, so that a place is free before something comes to it:
what an earlier run left halfway, the trash, the moves, the copies, and last what has been in the cloud's trash for 30 days.

Each step is on record before the cloud is touched, and settled by what the cloud then has, by the same code whether that is a
moment later or in the next run after a crash."""
import datetime
import hashlib
import os
import posixpath
import time

import library

from . import Stop, aside, conf, keep, local, plan, progress, remote, state

BATCH, BATCH_BYTES = 200, 2 << 30   # how much is copied between two checks, and so sent again at most after a cut
MOVES = 500                         # moves between two looks at how they went
DAYS = 30                           # in the cloud's trash
DAY = 86400
TRUSTED = 7 * DAY       # the most a day of the trash ages between two runs, however far the clock went
FAILING = 3             # batches with nothing that came, one after the other, and the rest aren't tried
OTHERS = "the cloud has another file at its place, which Photos didn't put there: rename this one"


def now():
    return time.time()


def today():
    return datetime.datetime.fromtimestamp(now(), datetime.timezone.utc).date()


def enter(cloud, there, st=None):
    """Checks that the remote is this library's own cloud, that this machine writes it, and that the record has all that was
    done there. The remote itself says so: an empty folder where a disk isn't mounted has no library.json"""
    got = there.library()
    if not got or got["id"] != cloud:
        raise Stop("elsewhere", f"{there.spec} isn't the cloud this library was in: nothing is done there.")
    if got["machine"] != conf.machine():
        raise Stop("writer", f"{got['host']} writes this cloud, and only one computer can. If that one is no longer in use: "
                   f"photos cloud setup {there.spec} --take-over")
    if st and there.last_run() > st["run"]:
        raise Stop("state", f"The record of what the cloud has is older than the cloud; {state.REBUILD}.")


class Run:
    def __init__(self, source, there, st, cloud, told, hold=None, patient=False):
        self.source, self.there, self.st, self.cloud = source, there, st, cloud
        self.told, self.hold = told, hold or (lambda: "")
        self.problems, self.lost, self.failing = {}, {}, 0
        self.got = {"uploaded": 0, "bytes": 0, "moved": 0, "trashed": 0, "held": 0, "purged": 0, "unmounted": []}
        self.before = st.problems()
        self.later = self.before if patient else {}

    def look_here(self):
        if self.st["root"] != self.source.root:
            raise Stop("setup", f"This cloud has the library that was at {self.st['root']}. If it is this one, moved: "
                       f"photos cloud setup {self.there.spec} --moved")
        if self.there.spec.startswith("/") and local.overlaps(self.source, self.there.spec):
            raise Stop("setup", f"{self.there.spec} is in the library itself, or the library in it.")
        aside.recover(self.source.root)
        # Before the walk: a photo fetched meanwhile then has come here, where one after it would have gone
        self.rows = self.st.rows()
        self.local = local.Local(self.source, self.st)
        if self.local.away:
            raise Stop("library", f"{self.source.root} can't be read: nothing is done in the cloud.")

    def plan(self, case=False, deleted=False):
        """deleted: True, or held_key() of those the user was asked about: when others are gone by now, they are asked again"""
        todo = plan.make(self.rows, self.local, case, deleted is True, self.later)
        if isinstance(deleted, str) and held_key(todo.held) == deleted:
            todo = plan.make(self.rows, self.local, case, True, self.later)
        return todo

    def go(self, deleted=False, disk=None):
        if disk is not None and not self.st.forget_mount(disk):
            raise Stop("setup", f"{disk or 'The library'} hasn't been on a disk of its own.")
        self.look_here()
        todo = self.plan(deleted=deleted)
        behind = self.st.moves() or self.st.rows("sending")
        if todo.work() or behind or self.st["purged"] != str(today()):
            enter(self.cloud, self.there, self.st)
            self.st["run"] += 1         # here first: a mark in the cloud without it would look like another's run
            self.there.mark(self.st["run"], self.cloud)
            case = self.there.folds()
            if behind:
                self.settle()
                self.look_here()
            if behind or case:
                todo = self.plan(case, deleted)
        self.problems.update(todo.problems)
        self.touch(todo)
        self.got["held"], self.got["unmounted"] = len(todo.held), self.local.unmounted
        with self.st.at_once():         # the count that is asked about and which ones they are, however this run ends
            self.st["held"], self.st["held_key"] = len(todo.held), held_key(todo.held)
        if todo.work():
            self.trash(todo.trash, todo.gone)
            for pairs in todo.rounds:
                self.move(pairs, todo.digests)
            # What didn't go last time goes last: it would hold up the others each time
            self.send(sorted(todo.send, key=lambda p: p in self.before), todo.digests)
        self.purge()
        keep.follow(self.cloud, self.st)
        return self.done()

    def done(self, stopped=False):
        self.problems.update(self.lost)
        if stopped:             # those it didn't come to are as they were
            whole = self.st.rows("verified")
            self.problems = {**{p: w for p, w in self.before.items() if p not in whole}, **self.problems}
        self.st.problems(self.problems)
        self.got["failed"] = [{"file": p, "why": w} for p, w in sorted(self.problems.items())]
        return self.got

    def row(self, path, how, found):
        return state.Row(path, how, 1, *found.stat, *(found.sums[k] for k in state.SUMS), int(now()))

    def touch(self, todo):
        with self.st.at_once():
            for p, r in self.st.rows().items():
                if p in todo.touch:
                    self.st.put([self.row(p, "verified", todo.digests[p])._replace(checked=r.checked, fetched=r.fetched, sent=r.sent)])

    # ── What an earlier run left ──

    def settle(self):
        if pending := self.st.moves():
            self.settle_moves(pending)
        rows = self.st.rows("sending")
        bad = self.checked(rows, dropped=True)
        # What is there under our own name isn't the photo: a copy cut short on a remote that shows those
        self.trash([p for p, r in bad.items() if r != remote.UNREAD])
        whole = self.st.rows("verified")
        self.trash(self.parts([p for p in rows if p not in whole]))
        self.problems.clear()           # what didn't go then is planned anew

    def parts(self, paths):
        """The beginnings that copies cut short left beside their places"""
        out = []
        for folder in {posixpath.dirname(p) for p in paths}:
            names = {posixpath.basename(p) for p in paths if posixpath.dirname(p) == folder}
            for n in self.there.names(folder) or []:
                stem = n.removesuffix(remote.PART)
                if n != stem and posixpath.splitext(stem)[0] in names:      # IMG.jpg.1a2b3c4d.ndpart
                    out.append(posixpath.join(folder, n))
        return out

    # ── Moves in the cloud, to its trash too ──

    def trash(self, paths, gone=()):
        """Photos in the cloud to its trash. gone: those that go as they aren't here, which is asked again right before"""
        day = max(str(today()), self.st["day"] or "")       # a clock that has fallen back would have them go early
        self.st["day"] = day
        for some in _parts(paths, MOVES):
            some = [p for p in some if p not in gone or self.local.gone(p)]
            pairs = [(p, f"{remote.TRASH}/{day}/{self.st['run']}/{p}") for p in some]
            if pairs:
                self.told(f"{len(pairs)} to the cloud's trash")
                self.shift(pairs, True)

    def move(self, pairs, digests):
        for some in _parts(pairs, MOVES):
            taken = self.there.sizes([b for _, b in some])
            rows = {b: self.row(b, "verified", digests[b]) for _, b in some if b in taken}
            self.adopt(rows, taken)
            if pairs := [(a, b) for a, b in some if b not in taken]:
                self.told(f"{len(pairs)} moved in the cloud")
                self.shift(pairs, False)
                new = {b for _, b in pairs}
                with self.st.at_once():         # with what the file is at its new place
                    self.st.put([self.row(p, r.state, digests[p])._replace(checked=r.checked, fetched=r.fetched, sent=r.sent)
                                 for p, r in self.st.rows().items() if p in new])

    def shift(self, pairs, trash):
        self.st.begin(pairs, trash)
        self.there.move(pairs)
        self.settle_moves([(a, b, trash) for a, b in pairs])

    def settle_moves(self, moves):
        """How moves went, by what is at both ends of each"""
        there = self.there.sizes([p for a, b, _ in moves for p in (a, b)])
        rows = self.st.rows()
        came = {b: rows[a] for a, b, trash in moves if not trash and b in there and a in rows}
        looks = self.there.look({b: _wanted(r) for b, r in came.items()})
        enter(self.cloud, self.there, self.st)      # a remote that went away meanwhile has neither end, and lost nothing
        for a, b, trash in moves:
            with self.st.at_once():
                self.st.settled(a)
                if b in came:
                    look = looks[b]
                    how = "sending" if look in (remote.MISSING, remote.UNREAD) else \
                        "verified" if state.same(came[b], dict([look])) else "wrong"
                    if how == "verified" or a not in there:
                        self.st.put([came[b]._replace(path=b, state=how, checked=int(now()), sent=int(now()))])
                    else:                       # another file is there, and the photo where it was: nothing of ours moved
                        self.problems[b] = OTHERS
                    self.got["moved"] += how == "verified" and a not in there
                if a not in there:              # both ends: the copy came and the original is still to go
                    self.st.drop([a])
                    self.got["trashed"] += trash and b in there and not a.endswith(remote.PART)
                    if b not in there and a in rows:
                        self.lost[a] = "it isn't in the cloud any more, though nothing here took it away"
                elif b not in there or trash:
                    self.problems[a if trash else b] = f"it couldn't be moved in the cloud: {self.there.fault or 'cut short'}"
        if self.there.full:
            raise Stop("full", f"{self.there.spec}: {self.there.fault}")

    # ── Copies ──

    def send(self, paths, digests):
        size = lambda some: sum(self.local.files[p][0] for p in some)       # noqa: E731
        total, sent, whole, gone = len(paths), 0, size(paths), 0
        self.told(done=0, of=total, bytes=0, all=whole)
        for some in self.batches(paths):
            if why := self.hold():          # days may have gone by since the run began
                raise Stop("held", why)
            found = {}
            for p in some:
                try:
                    had = digests.get(p)
                    if not had or had.stat != local.stat(os.stat(os.path.join(self.source.root, p))):
                        had = local.digest(self.source.root, p)
                    found[p] = had
                except OSError as e:
                    if not isinstance(e, FileNotFoundError):        # gone meanwhile: the next run sees where to
                        self.problems[p] = e.strerror or str(e)
            self.batch(found, lambda n, before=gone: self.told(bytes=before + n))
            sent, gone = sent + len(some), gone + size(some)
            self.told(f"{sent} of {total} sent", done=sent, bytes=gone)

    def batches(self, paths):
        some, size = [], 0
        for p in paths:
            some.append(p)
            size += self.local.files[p][0]
            if len(some) == BATCH or size >= BATCH_BYTES:
                yield some
                some, size = [], 0
        if some:
            yield some

    def batch(self, found, told=None):
        if not found:
            return
        there = self.there.sizes(found)
        rows = {p: self.row(p, "sending", d) for p, d in found.items()}
        free = {p: r for p, r in rows.items() if p not in there}
        with self.st.at_once():
            self.st.put(free.values())
        if free:
            self.there.copy(self.source.root, {p: r.size for p, r in free.items()}, told)
        fault, full = self.there.fault, self.there.full
        bad = self.checked(free)
        good = len(free) - len(bad)
        for p in bad:
            self.problems[p] = "it was sent, but can't be read back yet" if bad[p] == remote.UNREAD else \
                f"it didn't come to the cloud whole: {fault or 'it is sent again next time'}"
        self.adopt({p: r for p, r in rows.items() if p in there}, there)
        # A batch that the remote won't take doesn't hold up the others, but when it takes nothing, that is it
        self.failing = self.failing + 1 if fault and free and not good else 0
        if full or self.failing == FAILING:
            raise Stop("full" if full else "failed", f"{self.there.spec}: {fault}")

    def adopt(self, same, there):
        """What was at a place before the photo, known to nobody: the same photo is as good as sent, another one isn't ours to
        touch"""
        looks = self.there.look({p: _wanted(r) for p, r in same.items() if there[p] == r.size})
        if same:
            enter(self.cloud, self.there, self.st)
        for p, r in same.items():
            if looks.get(p) and state.same(r, dict([looks[p]])):
                self.st.put([r._replace(state="verified", sent=int(now()))])
            else:
                self.problems.setdefault(p, self.taken(p) if looks.get(p) != remote.UNREAD else "the cloud's file at its place can't be read")

    def taken(self, path):
        why = self.there.odd.get(path)
        return f"it can't be at this place in the cloud: {why}" if why else OTHERS

    def checked(self, rows, dropped=False):
        """Copies read back: those that are what was sent are verified, the rest given, {path: what look() saw}. dropped:
        ones that never came are off the record"""
        looks = self.there.look({p: _wanted(r) for p, r in rows.items()})
        enter(self.cloud, self.there, self.st)      # still the same place: a disk unmounted meanwhile takes copies as well
        bad = {}
        with self.st.at_once():
            for p, r in rows.items():
                if looks[p] and state.same(r, dict([looks[p]])):
                    self.st.put([r._replace(state="verified", checked=int(now()), sent=int(now()))])
                    if not dropped:
                        self.got["uploaded"] += 1
                        self.got["bytes"] += r.size
                elif looks[p] is remote.MISSING and dropped:
                    self.st.drop([p])
                else:
                    bad[p] = looks[p]
        return bad

    # ── The cloud's trash ──

    def purge(self):
        """Deletes the days of the cloud's trash that are over, once a day. A day goes when both its name and this record's own
        count say 30 days: a clock that was years behind or ahead gives a name wrong, but adds a week at most to the count"""
        if self.st["purged"] == str(today()):
            return
        days, ages = self.there.trash_days(), dict(self.st.db.execute("SELECT day, age FROM trash"))
        since = min(max(0, now() - (self.st["aged"] or now())), TRUSTED)
        ages = {d: int(ages[d] + since) if d in ages else 0 for d in days}
        for day in sorted(days):
            if ages[day] < DAYS * DAY or (_age(day) or 0) <= DAYS or self.needed(day):
                continue
            if self.there.drop_day(day):
                self.got["purged"] += 1
                del ages[day]
            else:
                self.problems[f"{remote.TRASH}/{day}"] = f"it couldn't be deleted: {self.there.fault}"
        with self.st.at_once():
            self.st.db.execute("DELETE FROM trash")
            self.st.db.executemany("INSERT INTO trash VALUES (?, ?)", ages.items())
            self.st["aged"], self.st["purged"] = now(), str(today())

    def needed(self, day):
        """Whether a day of the trash may have the cloud's only copy of a photo that is here and hasn't come there: an edited one
        whose new version won't go, by its path, or one that moved, by its size"""
        whole = self.st.rows("verified")
        unsent = {p: s[0] for p, s in self.local.files.items() if p not in whole}
        sizes = set(unsent.values())
        return bool(unsent) and any(p in unsent or n in sizes for p, n in self.there.trash_files(day))


def held_key(paths):
    """Which photos these are, in a word"""
    return hashlib.sha256("\0".join(sorted(paths)).encode(errors="surrogateescape")).hexdigest()[:16]


def _age(day):
    try:
        return (today() - datetime.date.fromisoformat(day)).days
    except ValueError:
        return None


def _wanted(row):
    return [k for k in state.SUMS if getattr(row, k)], row.size


def _parts(items, n):
    items = list(items)
    return (items[i:i + n] for i in range(0, len(items), n))


def upload(source, deleted=False, told=None, disk=None, hold=None, patient=False):
    """disk: a folder whose disk is no longer in use, "" the library's own. hold: why nothing more is to be sent now, "" when
    there is nothing against it (auto.hold). patient: those that couldn't go last time wait. (what was done, the Stop that ended it or None)"""
    set_up = conf.need(source.root)
    there = remote.Remote(set_up["remote"])
    with state.using(set_up["id"]) as st, progress.Now(set_up["id"], "upload", told) as now_:
        run = Run(source, there, st, set_up["id"], now_, hold, patient)
        try:
            got = run.go(deleted, disk)
            st["uploaded"], st["error"] = int(now()), None
            return got, None
        except Stop as e:
            if e.kind != "held":
                st.failed(e)
            return run.done(True), e
        except (OSError, library.LibraryError) as e:
            stop = Stop("failed", str(e))
            st.failed(stop)
            return run.done(True), stop
