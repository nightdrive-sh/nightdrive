"""Files whose newest content the Hub has lost (a disk fault, a copy restored without it; #4681, #4916).

Each changes answer lists them as `damaged` (protocol.md › Changes). A computer that has the same content (its hash)
sends it again, which gives it back to the Hub: one that agreed with the Hub on it would otherwise never send it, so
the file would stay lost for every other computer. One with other content can't fetch the Hub's: the file stays as it
is here, said in the status, until someone sends it.

An edit or deletion made here on an older version gets a 409 with no content (Hub-Damaged): there is nothing to merge
with, so this side's goes over the lost version (sync.py's push_one and delete_one). Waiting instead would leave the
name damaged for every computer, for one that may be gone, while this side's is the only content of it anyone can
read. The Hub marks such a change (`replaced_lost`: the lost version's hash), so a computer whose file is still that
content, perhaps its last copy, keeps it as a conflict when the change comes (over_lost): both kept, or its file
brought back over the deletion. One that syncs before the edit sends it again instead, and the edit then meets it as
any conflict does.
"""
import apps
import client as hubclient
import manifest as mf
import sync_big
import trouble

LOST = "its content is lost on the Hub (hub doctor names it): a computer that has it sends it again"


class Lost(hubclient.HubError):
    """A change whose content the Hub lost: Sync.take holds it, says LOST in the status, and tries it each sync, as the
    content sent again keeps its version (no new change comes)."""

    def __init__(self):
        super().__init__(500, trouble.DAMAGED, LOST)

    def __str__(self):
        return LOST


class Damaged:
    def lost_there(self, path, here, m):
        """pull_one of a version the Hub lists as damaged: nothing to fetch. An edit or deletion here goes over it in
        the push, the same content is sent again by mend_damaged; otherwise the file stays as it is here."""
        if here is None and m and m["h"]:
            return      # deleted here: the push deletes it on the lost version
        if here is not None and not (m and m["h"] == here):
            return      # edited here (or new here): the push writes it over the lost version
        raise Lost()

    def over_lost(self, c, path, here, m):
        """pull_one of a version made on a lost one whose content is still the file here (c["replaced_lost"]): this
        side was that version, maybe its last copy, so it is kept as the other side of a conflict, never replaced as an
        older version would be."""
        if c["deleted"]:
            # Deleted on another computer that couldn't see it: the file comes back, as an edit does over a deletion
            self.report.revived.append(path)
            self.agreed(path, c["version"], None)
            return
        if self.is_big(path):
            st, part = sync_big.transfer.download(self.hub, self.name, path, c["hash"], c.get("size"))
            if part is not None:
                hubclient.checked_listed(c, st)
                self.place(path, st, part, here, keep_ours=True)       # this side aside first (sync_big.py)
                self.pulled.append(path)
            return
        st = self.hub.get(self.name, path)
        if st.deleted or st.version == 0:
            return      # deleted since the list was made: its tombstone is in a later page
        hubclient.checked_listed(c, st)
        self.keep_both(path, self.read(path))
        self.write(path, st.body, here)
        self.agreed(path, st.version, st.hash, st.body)
        self.pulled.append(path)

    def mend_damaged(self):
        """Sends again the files here whose content the Hub lost: the same hash as its damaged version."""
        for path, d in sorted(self.damaged.items(), key=lambda kv: kv[1]["version"]):
            if not apps.safe_path(path) or not self.rule.accept(path):
                continue
            with self.one_file(path):
                self.mend_one(path, d)

    def mend_one(self, path, d):
        h = self.local_hash(path)
        if h != d["hash"]:
            return
        data = None
        try:
            if self.is_big(path):
                r = sync_big.transfer.upload(self.hub, self.name, path, self.rule.full(path), d["version"], h)
            else:
                data = self.read(path)
                if mf.data_hash(data) != h:
                    return      # changed since the look at it: the push sends it as it is
                r = self.hub.put(self.name, path, data, d["version"], h)
        except (hubclient.Conflict, sync_big.transfer.Changed):
            return      # written again on the Hub, or here, meanwhile: the next sync goes by that
        self.agreed(path, r["version"], h, data)
        self.report.mended.append(path)
