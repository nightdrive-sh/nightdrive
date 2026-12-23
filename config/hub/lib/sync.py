"""One sync of one collection: first what changed on the Hub, then what changed here (#3391 › Malli).

Every decision compares three things for a path: the file here now, the Hub's version, and the manifest (what both
last agreed on, manifest.py). The rules, in short:

- Nothing is deleted because it is missing. A file here that the Hub doesn't have is sent; a file on the Hub that
  isn't here is fetched, unless the manifest says this computer had it and deleted it. Only a tombstone deletes here,
  and only a file unchanged since the last agreement.
- A deletion never wins over an edit: an edited file comes back over a tombstone (written with the tombstone's version
  as base), and a deletion the Hub refuses because of an edit fetches the edit. Unless the app's rule says its
  deletion wins (Rule.deletion_wins: an Inbox message its sender took back, #4680): then the edit goes, in either
  order, and the deletion is made on the edit's version.
- Both sides edited: the app's rule merges them from the version both last agreed on, which the client keeps for it
  (bases.py); when it can't, it keeps both (apps.py).
- A fresh start (the first sync, another Hub, or this Hub restored from a backup: manifest.start) has no agreement with
  the Hub to go by, so it only adds and merges: identical files match by hash, nothing is deleted on either side, and
  what this computer agreed on before tells which side is newer (fresh.py); only when it can't, both are merged or kept.
- A rename is a new file and a deletion (Notes: a note's file follows its title). When one side renamed a file and
  the other edited it meanwhile, the app's rule may know the new name by its content (Rule.moved): the edit goes there
  instead of bringing the old name back, and the old name goes. An unchanged file renamed elsewhere goes as the rule
  says (Rule.moved_away: Notes without a copy in the trash, its content being in the new name).
- After the fetch and before the send, the app's rule may change what came in (after_pull: Tasks gives a task from
  Companion its number, #4072); those changes go to the Hub in the same sync.
- A name the Hub refuses for its spelling alone (macOS's NFD) is made NFC before the send (nfc.py, #4566).
- A big file (a recording) goes in pieces and is fetched as it comes, both going on after a break; it is never
  merged (sync_big.py, transfer.py).
- Many files gone here at once (emptied by mistake) aren't sent as deletions unless asked: `--allow-deletes`. A folder
  gone altogether, or with none of its files left (a disk not mounted, its mount point empty), stops the collection's
  sync until it is back; another folder (Recorder's changed in its settings) is a fresh start (root_check.py, #4674).
- A file whose content the Hub lost is sent again by a computer that has it, and an edit or deletion here goes over
  it: there is nothing to merge with (sync_damaged.py, #4916).
- A file that can't be read, written or merged is skipped with its reason (trouble.py), and the rest goes on. One that
  can't be read is never taken for deleted; a change from the Hub that couldn't be taken in is tried again each time.

A crash at any point is safe to sync again: a write the Hub already has answers "changed: false", and a file fetched
but not yet in the manifest matches by hash next time.
"""
import contextlib
import os

import apps
import bases as hubbases
import client as hubclient
import fresh
import manifest as mf
import nfc
import root_check
import settings
import sync_big
import sync_damaged
import trouble

# Deletions made here past this many, and past half the files, are held back (a guard, not a rule for daily use)
DELETE_GUARD = 20


class Report:
    """What one sync did, for the status and the command's output."""

    def __init__(self, collection):
        self.collection = collection
        self.fetched = self.sent = self.deleted_here = self.deleted_there = 0
        self.kept_both = []         # paths whose two sides were both kept
        self.merged = []            # paths whose two sides were merged into one
        self.revived = []           # paths deleted elsewhere but edited here: brought back
        self.mended = []            # paths whose content the Hub had lost, sent again from here (sync_damaged.py)
        self.adjusted = []          # paths the app's rule changed after the fetch (after_pull): sent with the rest
        self.renamed = []           # [old, new]: renamed on one side, the old name's edit or deletion followed it
        self.respelled = {}         # old: new path of files whose names weren't NFC (nfc.py)
        self.skipped = {}           # path: why it wasn't synced (refused by the Hub, or a trouble here)
        self.held_deletes = 0       # deletions held back by the guard
        self.fresh = False
        self.missing = False        # the collection's folder is gone: nothing synced (Sync.run)
        self.emptied = False        # its folder has none of its files: nothing synced (root_check.EMPTY)
        self.moved = None           # the folder it synced in before, when it is another now: a fresh start
        self.error = None           # what ended this collection's sync half way (cli.run_sync)

    def skip(self, path, why):
        self.skipped.setdefault(trouble.show(path), why)

    def refused(self, path, e):
        self.skip(path, "the Hub refused it: %s" % e.code)

    def as_json(self):
        return {"collection": self.collection, "fetched": self.fetched, "sent": self.sent,
                "deleted_here": self.deleted_here, "deleted_there": self.deleted_there,
                "kept_both": self.kept_both, "merged": self.merged, "revived": self.revived, "mended": self.mended, "adjusted": self.adjusted, "renamed": self.renamed,
                "respelled": self.respelled, "skipped": self.skipped,
                "held_deletes": self.held_deletes, "fresh": self.fresh, "missing": self.missing,
                "emptied": self.emptied, "moved": self.moved,
                "error": self.error}

    def changed_here(self):
        return self.fetched + self.deleted_here + len(self.kept_both)


class Sync(sync_big.BigFiles, sync_damaged.Damaged):
    def __init__(self, hub, rule, allow_deletes=False):
        self.hub, self.rule, self.allow_deletes = hub, rule, allow_deletes
        self.name = rule.name
        self.man = mf.Manifest(self.name)
        self.bases = hubbases.Bases(self.name, rule)
        self.report = Report(self.name)
        self.pulled = []            # paths written from the Hub in this sync's pull, for the rule's after_pull
        # The paths new to this computer from the Hub, in this sync and lately (Manifest.arrived): where a rename on
        # the Hub may have gone, its deletion of the old name perhaps taken in a sync after the new name's (#4685)
        self.made_there = self.man.recent_arrivals()
        self._made_here = None      # paths new here since the last sync (made_here)
        self.kept = {}              # path: hash of this side as last put aside (keep_both)
        self.damaged = {}           # path: the Hub's live version whose content it lost (sync_damaged.py)
        rule.ours = self.ours       # the rule asks which files here aren't agreed yet (sync_big.py)

    # Files here

    def local_hash(self, path):
        return mf.file_hash(self.rule.full(path))

    def read(self, path):
        with open(self.rule.full(path), "rb") as f:
            return f.read()

    def write(self, path, data, expect):
        """Writes the Hub's content over the file here, only while the file is still as `expect` (its hash, None for
        none): an edit made since the decision (the person typing in Tasks) is kept as the other side instead."""
        with self.rule.locked():
            now = self.local_hash(path)
            if now is not None and now != expect and now != mf.data_hash(data):
                data, _ = self.settle(path, self.read(path), data)
            settings.write_atomic(self.rule.full(path), data, private=self.rule.private)
        self.report.fetched += 1

    def keep_both(self, path, mine):
        h = mf.data_hash(mine)
        if self.kept.get(path) == h:
            return None     # kept already, by a try that then couldn't write the Hub's: not a copy more each sync
        new = self.rule.keep_both(path, mine)
        self.kept[path] = h
        self.report.kept_both.append(path)
        return new

    def settle(self, path, mine, theirs):
        """Both sides changed path since they last agreed: (content to put in place, copy or None). Merged when the
        rule can, from the agreed version (so call it before the manifest moves on; after a fresh start, the agreement
        from before it); else the rule keeps this side aside (a copy's path when it made one in the collection) and
        the Hub's goes in place."""
        m = self.man.get(path)
        base = self.bases.get(path, m["h"] if m else self.man.ancestor(path))
        merged = (self.rule.merge(path, base, mine, theirs)
                  if base is not None or self.rule.merges_without_base else None)
        if merged is not None:
            if path not in self.report.merged:
                self.report.merged.append(path)
            return merged, None
        return theirs, self.keep_both(path, mine)

    # Renames

    def made_here(self):
        """Paths new here since the last agreement (made, or renamed to): where a rename here may have gone. Read once
        per sync, before the push agrees on them."""
        if self._made_here is None:
            self._made_here = [p for p, h in mf.scan(self.rule.root(), self.rule.accept, self.name, self.rule.flat).items()
                               if not (self.man.get(p) or {}).get("h")]
        return self._made_here

    def follow(self, path, m, edit, candidates):
        """path was renamed on one side (to one of candidates) and edited on the other (`edit`): the edit goes into the
        new name when the rule knows it and it wasn't edited there too. Returns the new name, or None."""
        old = self.bases.get(path, m["h"]) if m else None
        to = self.rule.moved(path, old, candidates) if old is not None else None
        if to and self.rule.carry(path, to, edit, old):
            self.report.renamed.append([path, to])
            return to
        return None

    def agreed(self, path, version, hash_, data=None):
        """The manifest's agreement on path, with its content kept as the base of a later merge (hash_ None: deleted)."""
        self.man.set(path, version, hash_)
        if hash_ is None:
            self.bases.drop(path)
        elif data is not None:
            self.bases.put(path, data)

    # From the Hub

    def pull(self):
        tried = set()
        for changes, cursor in self.hub.changes(self.name, self.man.cursor, self.damaged):
            for c in changes:
                self.take(c)
                tried.add(c["path"])
            self.man.cursor = cursor
            self.man.save()     # page by page: a long first sync that breaks off goes on from here
        # What an earlier sync couldn't take in, unless a newer change of it just came
        for c in sorted(self.man.held.values(), key=lambda c: c["version"]):
            if c["path"] not in tried:
                self.take(c)
        self.mend_damaged()

    def take(self, c):
        """pull_one, the change held for the next sync when the file here won't have it."""
        path = c["path"]
        kept = (self.man.held.get(path) or {}).get("kept")
        if kept:
            self.kept[path] = kept
        try:
            try:
                self.pull_one(c)
            except FileNotFoundError:
                self.pull_one(c)        # deleted here between the look at it and the read: as it is now
        except Exception as e:
            if not trouble.of_a_file(e):
                raise
            self.man.hold(c, self.kept.get(path))
            self.report.skip(path, trouble.why(e))
        else:
            self.man.held.pop(path, None)

    def pull_one(self, c):
        path = c["path"]
        if not apps.safe_path(path) or not self.rule.accept(path):
            # A name that would leave the folder ("../x") or a hidden one: the protocol has none, so a hostile or broken
            # Hub's, never written here (#4347). Rule.full refuses it too.
            return
        m = self.man.get(path)
        if m and m["v"] >= c["version"]:
            return      # this computer's own write coming back: nothing new from elsewhere
        if c.get("replaced_lost") and m and m["h"] == c["replaced_lost"] == self.local_hash(path):
            return self.over_lost(c, path, m["h"], m)     # made on a version lost on the Hub but here (#4916)
        if c["deleted"]:
            with self.rule.locked():
                return self.pull_deletion(path, c["version"], m)
        here = self.local_hash(path)
        if here == c["hash"]:
            self.man.set(path, c["version"], here)      # its base is kept by bases.fill, in the push
            return
        way = None
        if here is not None and not m:
            # No agreement with this Hub (a fresh start): which side is newer, if the entry from before can tell
            way = fresh.choose(self.man.before.get(path), here, c["hash"])
            if way == fresh.OURS:
                # The Hub's copy is old: agreed at its version, so the push sends this computer's with it as base
                self.man.set(path, c["version"], c["hash"])
                return
        if here is None and not m and self.rule.deletion_wins(path) and self.went_with(path):
            # New from another device inside what was deleted here (a file an update added to a message taken back
            # here): never fetched; agreed at the Hub's version, so the push deletes it there too
            self.man.set(path, c["version"], c["hash"])
            return
        if (self.damaged.get(path) or {}).get("version") == c["version"]:
            return self.lost_there(path, here, m)      # nothing to fetch (sync_damaged.py)
        if (c.get("size") or 0) > sync_big.transfer.BIG:
            return self.pull_big(c, here, m, way)      # read as it comes, never merged (sync_big.py)
        st = self.hub.get(self.name, path)
        if st.deleted or st.version == 0:
            return      # deleted since the list was made: its tombstone is in a later page
        hubclient.checked_listed(c, st)
        if here is None and m and m["h"] and self.rule.deletion_wins(path):
            # Deleted here, edited on another device: the deletion wins, made by the push on the edit's version
            self.agreed(path, st.version, st.hash, st.body)
            return
        if here is None and m and m["h"] and self.follow(path, m, st.body, self.made_here()):
            # Renamed here, edited on another device: the edit is in the new name; agreed at the Hub's version, the
            # old name's deletion goes with the push
            self.agreed(path, st.version, st.hash, st.body)
            return
        data = st.body
        why = self.rule.refuses(path, data)
        if why:
            # Not agreed either: this computer's next edit goes over it, merged with nothing of it (Rule.refuses)
            self.report.skip(path, "the Hub's not taken: %s" % why)
            return
        if here is not None and not (m and m["h"] == here) and way != fresh.HUBS:
            # Both sides changed (or a fresh start found two different files): merged, or the Hub's in place and ours
            # beside. A merge differs from the Hub's, so the push sends it in this same sync.
            data, _ = self.settle(path, self.read(path), st.body)
        self.write(path, data, here)
        self.agreed(path, st.version, st.hash, st.body)
        self.pulled.append(path)
        self.arrive(path, here, m)

    def arrive(self, path, here, m):
        """path was fetched from the Hub (here: this side's hash before, m: its manifest entry): when it is new to this
        computer, a rename on the Hub may have gone to it. A name used before (A → B → A) has a tombstone, and counts
        as new as in made_here (#4685)."""
        if here is None and not (m and m["h"]):
            if path not in self.made_there:
                self.made_there.append(path)
            self.man.arrive(path)

    def went_with(self, path):
        """Whether what path goes with (Rule.goes_with) was here and is deleted here."""
        whole = self.rule.goes_with(path)
        return bool(whole and self.man.get(whole) and self.local_hash(whole) is None)

    def pull_deletion(self, path, version, m):
        here = self.local_hash(path)
        if here is None:
            pass
        elif m and m["h"] == here:
            to = self.rule.moved(path, self.read(path), self.made_there)
            if to:
                self.rule.moved_away(path, to)
                self.report.renamed.append([path, to])
            else:
                self.rule.put_away(path)
                self.report.deleted_here += 1
        elif m and m["h"] and self.rule.deletion_wins(path):
            # Edited here, deleted on another device: the deletion wins all the same
            self.rule.put_away(path)
            self.report.deleted_here += 1
        elif (to := self.follow(path, m, self.read(path), self.made_there)):
            # Renamed on another device, edited here: the edit is in the new name, which the push sends
            self.rule.moved_away(path, to)
        else:
            # Edited here (or never agreed on): the edit wins. Recorded as the tombstone with no content, so the
            # push sees a difference and writes it back with the tombstone's version as base.
            self.report.revived.append(path)
        self.agreed(path, version, None)

    # To the Hub

    @contextlib.contextmanager
    def one_file(self, path):
        """Around the sending of one file: its own trouble is said in the status, and the next file goes."""
        try:
            yield
        except Exception as e:
            if not trouble.of_a_file(e):
                raise
            if isinstance(e, FileNotFoundError) and not os.path.lexists(os.path.join(self.rule.root(), path)):
                return      # deleted since the scan: the next sync sends that
            self.report.skip(path, trouble.why(e))

    def push(self):
        local = mf.scan(self.rule.root(), self.rule.accept, self.name, self.rule.flat)
        self.report.respelled = nfc.settle(self.rule, list(local))
        if self.report.respelled:
            # The files' names changed, and the texts that name them
            local, self._made_here = mf.scan(self.rule.root(), self.rule.accept, self.name, self.rule.flat), None
        if self._made_here is None:
            self._made_here = [p for p, h in local.items() if not (self.man.get(p) or {}).get("h")]
        self.bases.fill(self.man, local, self.read)
        for path, why in local.blocked.items():
            self.report.skip(path, why)
        for path in self.man.live():
            if path not in local and (by := local.hidden_by(path)):
                self.report.skip(*by)       # a link where the Hub has files: neither synced nor deleted there
        changed, gone = self.man.pending(local)
        for path in changed:
            with self.one_file(path):
                for new in self.push_one(path, local[path]):
                    # The other side of a conflict, kept as a file of its own (a task with a new UID): send it too
                    with self.one_file(new):
                        h = self.local_hash(new)
                        if h:
                            list(self.push_one(new, h))
        for path in [p for p in gone if not self.rule.deletes(p)]:
            gone.remove(path)
            with self.one_file(path):
                self.restore(path)
        many = self.rule.guards_deletions and len(gone) > DELETE_GUARD and len(gone) * 2 > len(self.man.live())
        if many and not self.allow_deletes:
            self.report.held_deletes = len(gone)
            return
        for path in gone:
            with self.one_file(path):
                self.delete_one(path)

    def restore(self, path):
        """A file gone here that the rule never deletes on the Hub (Rule.deletes): the Hub's in its place
        again, as agreed. One deleted on the Hub meanwhile came as a deletion with the pull."""
        st = self.hub.get(self.name, path)
        if st.deleted or st.version == 0 or st.damaged:
            return
        with self.rule.locked():
            if self.local_hash(path) is None:
                settings.write_atomic(self.rule.full(path), st.body, private=self.rule.private)
        self.agreed(path, st.version, st.hash, st.body)
        self.report.fetched += 1

    def push_one(self, path, h):
        """Sends one file; yields the paths of any copies a conflict made."""
        if self.is_big(path):
            yield from self.push_big(path, h)       # in pieces, going on after a break (sync_big.py)
            return
        m = self.man.get(path)
        base = m["v"] if m else 0
        data = self.read(path)
        if mf.data_hash(data) != h:
            return      # changed since the scan: the next sync sends it as it is then
        why = self.rule.refuses(path, data)
        if why:
            self.report.skip(path, "not sent: %s" % why)     # sent once mended; the other computers keep theirs
            return
        for _ in range(3):
            try:
                r = self.hub.put(self.name, path, data, base, h)
            except hubclient.Conflict as e:
                st = e.state
                if st.deleted and m and m["h"] is not None and self.rule.deletion_wins(path):
                    # Deleted on another device since the pull, and the deletion wins over this edit
                    with self.rule.locked():
                        self.rule.put_away(path)
                    self.agreed(path, st.version, None)
                    self.report.deleted_here += 1
                    return
                if st.deleted or st.version == 0:
                    # Deleted on the Hub (or a new Hub): the edit wins over the deletion
                    if m and m["h"] is not None and st.deleted:
                        self.report.revived.append(path)
                    base = st.version
                    continue
                if st.damaged:
                    # The Hub lost its version's content: nothing to merge with, this side's goes over it (#4916)
                    base = st.version
                    continue
                merged, new = self.settle(path, data, st.body)
                self.write(path, merged, h)
                self.agreed(path, st.version, st.hash, st.body)
                if new:
                    yield new
                if new is not None or merged == st.body:
                    return
                # Merged: sent on the Hub's version, as the file is now (write may have merged an edit made meanwhile)
                data = self.read(path)
                h, base = mf.data_hash(data), st.version
                if h == st.hash:
                    return
                continue
            except hubclient.HubError as e:
                if e.status in (400, 413):
                    # A name the Hub refuses, a path that clashes, a file too large: kept here, said in the status
                    self.report.refused(path, e)
                    return
                raise
            self.agreed(path, r["version"], h, data)
            if r.get("changed", True):
                self.report.sent += 1
            return

    def delete_one(self, path):
        m = self.man.get(path)
        try:
            r = self.hub.delete(self.name, path, m["v"])
        except hubclient.Conflict as e:
            st = e.state
            if st.deleted:
                self.agreed(path, st.version, None)
            elif st.version == 0:
                self.man.drop(path)
                self.bases.drop(path)
            elif st.damaged:
                # Its newest version's content is lost on the Hub: no edit to bring back, so the deletion goes on it
                self.agreed(path, st.version, st.hash)
                self.delete_one(path)
            elif self.rule.refuses(path, st.body):
                # What the pull didn't take must not come back here in the deleted file's place: the deletion goes on it
                self.agreed(path, st.version, st.hash)
                self.delete_one(path)
            elif self.rule.deletion_wins(path):
                # Edited on another device since the pull, and this deletion wins: made again on the edit's version
                self.agreed(path, st.version, st.hash, st.body)
                self.delete_one(path)
            elif (to := self.follow(path, m, st.body, self.made_here())):
                # Renamed here, edited on another device since the pull: the edit is in the new name, sent again, and
                # the old name's deletion made on the edit's version
                self.agreed(path, st.version, st.hash, st.body)
                h = self.local_hash(to)
                if h:
                    list(self.push_one(to, h))
                self.delete_one(path)
            else:
                # Edited on another device since: the edit wins, it comes back here
                self.write(path, st.body, None)
                self.agreed(path, st.version, st.hash, st.body)
                self.report.revived.append(path)
            return
        if r is None:
            self.man.drop(path)
            self.bases.drop(path)
            return
        self.agreed(path, r["version"], None)
        if r.get("changed", True):
            self.report.deleted_there += 1

    def run(self, server, newest=None):
        """One sync. `newest` is the Hub's newest version in the collection (protocol.md › Collections): one older
        than a version this computer has seen means the Hub went back (put back from a copy), and it starts fresh."""
        self.report.fresh = self.man.start(server, newest)
        for path in self.rule.begin():
            self.man.drop(path)
            self.man.before.pop(path, None)
            self.bases.drop(path)
        live = self.man.live() or {p: e["h"] for p, e in self.man.before.items() if e.get("h")}
        root = self.rule.root()
        items = len({self.rule.item(p) for p in live})      # Recorder's last recording is two files, one item
        found = root_check.check(root, self.rule.accept, self.man.place, items, self.rule.holds_emptied)
        if found == root_check.MISSING or (found == root_check.EMPTY and not self.allow_deletes):
            # The folder is gone, or has none of the files this computer synced in it: a disk not mounted (its mount
            # point an empty folder), a folder moved or emptied by mistake. Its deletions aren't sent, and nothing is
            # fetched either, which would make the folder again with a few files (on the wrong disk) and turn the rest
            # into deletions next time. The status says so; a person decides (--allow-deletes sends an emptied one's).
            self.report.missing = found == root_check.MISSING
            self.report.emptied = found == root_check.EMPTY
            self.report.held_deletes = len(live)
            return self.report
        if found == root_check.MOVED:
            # Another folder (Recorder's changed in its settings) or another disk under it: the manifest's files aren't
            # deleted, they are elsewhere. A fresh start adds and merges only, so the new folder fills from the Hub.
            self.report.moved = self.man.place["path"]
            self.report.fresh = True
            self.man.restart(server)
        place = root_check.place(root)      # kept once the sync went through: where its files are now
        try:
            self.pull()
            if self.pulled:
                self.report.adjusted = self.rule.after_pull(self.pulled)
            self.push()
            self.man.place = place
            self.man.finish()
            self.tidy_partials()
            self.rule.after_sync()
        finally:
            self.man.save()
        return self.report
