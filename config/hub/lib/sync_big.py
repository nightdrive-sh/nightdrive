"""The sync's way for a big file (over transfer.BIG: a recording), apart from sync.py's, which holds a file in memory.

A big file is never merged: Recorder's recordings and Inbox's attachments don't change once made, and nothing could
merge two WAVs. So of the sync's rules a big file keeps these: nothing is deleted because it is missing, a deletion
never wins over an edit, and when the Hub has another file of the same name, this side is kept beside it
(Rule.keep_file: Recorder's as "NAME (host).wav") and the Hub's takes the name. Renames aren't followed: an unchanged
big file renamed elsewhere goes as a deletion does, and its new name is fetched.

The sending and fetching themselves, in pieces and going on after a break, are transfer.py's.
"""
import errno
import os
import shutil

import client as hubclient
import fresh
import settings
import transfer


class BigFiles:
    """Mixed into sync.Sync: uses its rule, manifest, report and agreed()."""

    def ours(self, path):
        """Whether path here is this computer's own, not (yet) agreed with the Hub: for keep_file, which moves a
        recording's transcript with it only then (a transcript fetched from the Hub belongs to the Hub's recording)."""
        m = self.man.get(path)
        h = self.local_hash(path)
        return h is not None and not (m and m["h"] == h)

    def is_big(self, path):
        try:
            return os.path.getsize(self.rule.full(path)) > transfer.BIG
        except OSError:
            return False

    def pull_big(self, c, here, m, way):
        """Fetches the Hub's big file of change c (here: this side's hash or None; way: fresh.py's answer)."""
        path = c["path"]
        st, part = transfer.download(self.hub, self.name, path, c["hash"], c.get("size"))
        if part is None:
            return      # deleted since the list was made: its tombstone is in a later page
        hubclient.checked_listed(c, st)
        both = here is not None and not (m and m["h"] == here) and way != fresh.HUBS
        self.place(path, st, part, here, keep_ours=both)
        self.pulled.append(path)
        self.arrive(path, here, m)

    def place(self, path, st, part, decided, keep_ours):
        """Puts the fetched file in place, this side's first kept aside when it differs. decided: the hash of this side
        when keep_ours was decided, before the download, which may have taken minutes: a file saved or changed under
        the name since (a recording made meanwhile) is kept aside too, never replaced (#4678). Looked at again and
        replaced under the rule's lock, so an app writing it waits; the fetched file is first copied beside it, so the
        lock isn't held over a copy from another disk."""
        full = self.rule.full(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        tmp = settings.temp_beside(full)
        try:
            move_into(part, tmp)
            with self.rule.locked():
                while not self.put(path, tmp, full, st.hash, decided, keep_ours):
                    pass        # a file came under the name between the look and the move: looked at again
        except BaseException:
            try:
                os.replace(tmp, part)       # back to the state folder, where the next sync finds it fetched
            except OSError:
                tmp.unlink(missing_ok=True)
            raise
        self.report.fetched += 1
        self.agreed(path, st.version, st.hash)

    def put(self, path, tmp, full, theirs, decided, keep_ours):
        """place's look and move, False when a file took the name in between. An app without a lock the Hub knows
        (Recorder saves without one) may put a file there at any moment: so an empty name is taken with a hard link,
        which never replaces one, and only a file that is the Hub's or was agreed to go is replaced."""
        now = self.local_hash(path)
        if now is None or now == theirs:
            keep_ours = False       # nothing here, or the same file: nothing to keep
        elif now != decided:
            keep_ours = True
        if keep_ours:
            self.report.kept_both.append(path)
            self.rule.keep_file(path)
        if now is not None and not keep_ours:
            os.replace(tmp, full)
            return True
        try:
            os.link(tmp, full)
        except FileExistsError:
            return False
        except OSError:
            # A disk without hard links (exFAT): replaced after a look, as before
            if os.path.lexists(full):
                return False
            os.replace(tmp, full)
            return True
        os.unlink(tmp)
        return True

    def push_big(self, path, h):
        """Sends one big file; yields the path of this side's copy when the Hub had another file of the name."""
        m = self.man.get(path)
        base = m["v"] if m else 0
        for _ in range(3):
            try:
                r = transfer.upload(self.hub, self.name, path, self.rule.full(path), base, h)
            except transfer.Changed:
                return      # changed while it was sent: the next sync sends it as it is then
            except hubclient.Conflict as e:
                st = e.state
                if st.deleted or st.version == 0:
                    # Deleted on the Hub (or a new Hub): the file here wins over the deletion, sent on its version
                    if m and m["h"] is not None and st.deleted:
                        self.report.revived.append(path)
                    base = st.version
                    continue
                if st.damaged:
                    base = st.version       # its content lost on the Hub: this one goes over it (sync_damaged.py)
                    continue
                if st.hash == h:
                    self.agreed(path, st.version, h)
                    return
                # Another file of this name on the Hub: this one beside it under a name of its own, the Hub's here
                with self.rule.locked():
                    new = self.rule.keep_file(path)
                self.report.kept_both.append(path)
                got, part = transfer.download(self.hub, self.name, path, st.hash)
                if part is not None:
                    self.place(path, got, part, None, keep_ours=False)     # None: the name was left empty
                if new:
                    yield new
                return
            except hubclient.HubError as e:
                if e.status in (400, 413):
                    self.report.refused(path, e)
                    return
                raise
            self.agreed(path, r["version"], h)
            if r.get("changed", True):
                self.report.sent += 1
            return

    def tidy_partials(self):
        transfer.tidy(self.name)


def move_into(src, dest):
    """src to dest whole at once: the partial file is in the state folder, which may be another disk than the app's
    (Recorder's folder is a setting); then copied beside dest under a hidden name first, which the scan skips."""
    try:
        os.replace(src, dest)
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
        tmp = settings.temp_beside(dest)
        try:
            shutil.copyfile(src, tmp)
            os.replace(tmp, dest)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        os.unlink(src)
