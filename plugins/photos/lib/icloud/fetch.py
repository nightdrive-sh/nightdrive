"""Going through what iCloud has, the last added first, and bringing what isn't here yet.

The list is by the time a photo was added to a library, so an old one added now is among the newest. The last WINDOW days are looked at each
time, as a photo may be edited on the phone after it came. Once in WHOLE all of it is gone through to its beginning: a phone that has been
without Wi-Fi for weeks sends photos with the times they were taken, and someone may add old ones to the Shared Library; those are further
down than the window. Going through costs a request for each hundred photos, and nothing known is fetched again (ledger.py).

A photo's files come first to .photos-icloud in the library, which nothing shows or sends to Photos Cloud. Only once each is whole, by its
size and iCloud's own checksum, do they go to their place, by a rename that never writes over anything."""
import contextlib
import hashlib
import os
import shutil
from pathlib import Path

import acts
import library
import moves

from . import Stop, clock, here, names, same

ASIDE = ".photos-icloud"
DAY = 86400
WINDOW, WHOLE = 30 * DAY, 7 * DAY
SOONER = 6 * DAY        # how much earlier than that, when something in it didn't come
PAGE, OVERLAP = 100, 10
SPARE = 2 * 10**9       # bytes that stay free on the disk
CUTS = 3                # files cut short one after another: it is the network, not the photo


class Run:
    def __init__(self, source, icloud, ledger, since=0, hold=None, now=None, dry=False, every=False):
        """since: ms, photos added before it are left. hold(): why nothing more is to be fetched now, "" when it may go on.
        now: progress.Now. dry: only looks, and tells what would come.
        every: to the beginning, whenever that was done last"""
        self.root, self.icloud, self.ledger, self.since = source.root, icloud, ledger, since
        self.dry, self.every = dry, every
        self.hold, self.now = hold or (lambda: ""), now or (lambda *_, **__: None)
        self.here = here.Here(source, ledger)
        self.aside = Path(self.root, ASIDE)
        self.seen, self.cuts = set(), 0
        self.sums = set()       # of what a dry run would have fetched by now, as it isn't in the ledger
        self.got = {"photos": 0, "bytes": 0, "known": 0, "files": [], "failed": []}

    def run(self):
        """What came: {photos, bytes, known: how many were found here, files, failed}. Stop when it ended before the end; what came until
        then is in self.got"""
        # A photo from before the last run that saw every disk of the library may be on one that is away now. One added since can't be
        self.clear = clock.now() if not self.here.unread else self.ledger["clear"]
        if self.clear is None:
            raise Stop("library", f"{self.here.unread[0]} in the library can't be read, so what is here already can't be told. Connect its disk, "
                                  "or if it is out of use, take it away from there and choose again what comes: photos icloud setup")
        if not self.dry:        # now, as a first run may be cut short after days
            self.ledger["mounts"] = sorted(self.here.mounts | set(self.ledger["mounts"] or ()))
            self.ledger["clear"] = self.clear
        self._clean()
        try:
            zones = self.icloud.open()
            for z in zones:
                self._library(z)
            if not self.dry:
                self.ledger.libraries([z["zone"] for z in zones])
        finally:
            self._clean()
        return self.got

    def _clean(self):
        """What a run cut short left of files that weren't whole"""
        if not self.dry:
            for part in self.aside.glob("*.part"):
                part.unlink()
            with contextlib.suppress(OSError):
                self.aside.rmdir()

    def _go_on(self):
        if why := self.hold():
            raise Stop("held", why)

    # ── The list ──

    def _library(self, z):
        zone, start, before = z["zone"], clock.now(), len(self.got["failed"])
        whole = self.every or not 0 <= start - self.ledger.whole(zone) < WHOLE
        first = self.since if whole else max(self.since, (start - WINDOW) * 1000)
        for rank, photos in self._pages(zone, first):
            self._page(z, rank, photos)
        if not self.dry:
            self.ledger.gone(zone, first, self.since, self.seen)
        if whole and not self.dry:
            fine = z["ready"] and len(self.got["failed"]) == before
            self.ledger.whole(zone, start if fine else start - SOONER)

    def _pages(self, zone, first):
        """(rank, photos) by the hundred until those added before first. The list moves while it is gone through: a photo added puts the rest a
        rank down, which only shows some twice, and one deleted a rank up, which would leave some out. So each page begins with the end of
        the one before, and when it doesn't, it is looked for further up"""
        rank, last = 0, None
        while True:
            self._go_on()
            photos = self.icloud.page(zone, rank)
            ids = {p["id"] for p in photos}
            if last is not None and rank and not ids & last:
                rank = max(0, rank - PAGE + OVERLAP)
                continue
            if not photos:
                return
            yield rank, [p for p in photos if p["added"] >= first and (zone, p["id"]) not in self.seen]
            if photos[-1]["added"] < first:
                return
            if last is not None and ids <= last:        # nothing new: the end, unless there is more after it
                rank, last = rank + len(photos), None
            else:
                rank, last = rank + max(0, len(photos) - OVERLAP), ids

    def _page(self, z, rank, photos):
        zone, bad = z["zone"], {}
        for p in photos:
            self.seen.add((zone, p["id"]))
            if why := self._try(z, p):
                bad[p["id"]] = p, why
        if bad and not self.dry:
            # The addresses of its files are good for a while only, and the page may have taken hours: asked again, they are new
            self.cuts = 0
            for p in self.icloud.page(zone, rank):
                if p["id"] in bad and not (why := self._try(z, p)):
                    del bad[p["id"]]
        for p, why in bad.values():
            self.got["failed"].append({"file": p["name"] or p["id"], "why": why})
            if not self.dry:
                self.ledger.fail(zone, p["id"], p["name"] or p["id"], p["added"], why)

    # ── A photo ──

    def _try(self, z, p):
        """Why it couldn't be fetched; "" when it was, or nothing was to be"""
        try:
            self._photo(z, p)
        except Stop as e:
            if e.kind == "network":
                self.cuts += 1
            if e.kind not in ("part", "network"):
                raise
            if self.cuts >= CUTS:
                self.icloud.count(z["zone"])        # raises what is wrong when it is the network; else it is those photos, and the rest go on
                self.cuts = 0
            return str(e)
        except (OverflowError, ValueError):
            return "its date can't be a file's"
        except OSError as e:
            return e.strerror or str(e)
        self.cuts = 0
        if not self.dry:
            self.ledger.settled(z["zone"], p["id"])
        return ""

    def _photo(self, z, p, looked=False):
        zone, parts = z["zone"], p["parts"]
        if p["hidden"] or p["deleted"]:
            return
        if "original" not in parts:
            raise Stop("part", "iCloud doesn't have it whole yet")
        new = {part: r for part, r in parts.items() if not self.ledger.has(zone, p["id"], part, r)}
        if not new:
            return
        found = {part: at for part, r in new.items() if (at := self._found(p, part, r))}
        missing = [part for part in new if part not in found]
        if missing and not looked and not self.here.steady():
            return self._photo(z, p, True)      # by what is here now
        beside = None
        if missing and "original" not in missing:
            place = found["original"][0] if "original" in found else self.ledger.place(zone, p["id"])
            if not (beside := self.here.original(p, place)):
                self._away(p, 0)
                missing = []        # deleted here, and so its video and its edit too. Not on record, as it may come back from the Trash
        if "original" in missing:
            self._away(p, self.clear * 1000)
        # Edits before this one: they stay, and this one gets a number
        again = max(0, self.ledger.times(zone, p["id"], "edited") - ("edited" not in new))
        if not self.dry:
            for part, (place, how) in found.items():
                self.ledger.put(zone, p["id"], part, new[part], place, how)
        if not missing:
            self.got["known"] += bool(found)
            return
        perhaps = {part: at for part in missing if (at := self.here.perhaps(p, part, new[part]))}
        size = sum(new[part]["size"] for part in missing)
        if self.dry:
            self.sums |= {(new[part]["sum"], new[part]["size"]) for part in missing if new[part]["sum"]}
            self.got["files"] += [{"file": f"{names.folder(p)}/{names.split(p)[0]}{names.tail(p, part, again)}", "size": new[part]["size"],
                                   "added": p["added"] // 1000, "shared": z["shared"], "burst": p["burst"],
                                   "compare": part in perhaps} for part in missing]
        else:
            came = self._fetch(zone, p, missing, again, size, beside, perhaps)
            if not came:
                self.got["known"] += 1
                return
            size = sum(new[part]["size"] for part in came)
        self.got["photos"] += 1
        self.got["bytes"] += size
        self.now(f"{self.got['photos']} downloaded, {self.got['known']} here already", done=self.got["photos"], bytes=self.got["bytes"])

    def _away(self, p, clear):
        """Stops at a photo that may be on a disk that is away. clear: ms, one added after it can't be; 0: any may"""
        if self.here.unread and (not clear or p["added"] < clear):
            raise Stop("part", f"it may be in {self.here.unread[0]}, which can't be read now")

    def _found(self, p, part, r):
        if same := self.ledger.same(r):
            return same[0] and os.fsdecode(same[0]), "same"
        if (r["sum"], r["size"]) in self.sums:
            return None, "same"
        return self.here.find(p, part, r)

    def _fetch(self, zone, p, missing, again, size, beside, perhaps):
        """The parts that went to the library: not an edit whose picture turned out to be here (perhaps: {part: the files it may be})"""
        self._go_on()
        if shutil.disk_usage(self.root).free < size + SPARE:
            raise Stop("full", "This computer's disk is full: new photos stay in iCloud until there is room.")
        self.aside.mkdir(mode=0o700, exist_ok=True)
        ready = {}
        try:
            for part in missing:
                ready[part] = to = self.aside / f"{hashlib.sha256(repr((zone, p['id'], part)).encode()).hexdigest()[:32]}.part"
                to.unlink(missing_ok=True)
                done = self.got["bytes"]
                self.icloud.get(zone, p["id"], part, to, lambda n, done=done: self.now(bytes=done + n))
                self._check(to, p, p["parts"][part])
            for part, at in perhaps.items():
                if had := next((f for f in at if same.picture(ready[part], os.path.join(self.root, f))), None):
                    ready.pop(part).unlink()
                    self.ledger.put(zone, p["id"], part, p["parts"][part], had, "trash" if library.in_trash(had) else "dated")
            if ready:
                self._place(zone, p, ready, again, beside)
            return list(ready)
        finally:
            for to in ready.values():
                to.unlink(missing_ok=True)

    def _check(self, to, p, r):
        """That it is as iCloud has it; then it gets the photo's own time, by which one without EXIF is dated"""
        if to.stat().st_size != r["size"]:
            raise Stop("network", "it didn't come whole")
        if names.countable(r["sum"]) and names.checksum(to) != r["sum"]:
            raise Stop("part", "it came otherwise than it is in iCloud")
        at = names.taken(p)
        fd = os.open(to, os.O_RDONLY | os.O_CLOEXEC)
        try:
            os.utime(fd, (at, at))
            os.fchmod(fd, 0o666 & ~moves.umask())
            os.fsync(fd)
        finally:
            os.close(fd)

    def _place(self, zone, p, ready, again, beside):
        """The files to their place, all under one name: beside the original when that is here already"""
        with acts.changing():
            if not self.here.steady():
                raise Stop("part", "the library's disks changed while it came")
            folder = os.path.dirname(beside) if beside else names.folder(p)
            os.makedirs(os.path.join(self.root, folder), exist_ok=True)
            self.here.look_again(folder)
            ends = {part: names.tail(p, part, again) for part in ready}
            first = [os.path.splitext(os.path.basename(beside))[0]] if beside else []
            stem = next(s for s in (*first, *names.stems(p)) if self.here.free(folder, s, not beside, ends.values()))
            for part, end in ends.items():
                at = os.path.join(folder, stem + end)
                moves.exact(str(ready[part]), os.path.join(self.root, at))
                self.ledger.put(zone, p["id"], part, p["parts"][part], at, "fetched")
                self.here.came(at, p["parts"][part]["size"], names.taken(p) * 10**9)
            with contextlib.suppress(OSError):
                moves.named(os.path.join(self.root, folder, "x"))
