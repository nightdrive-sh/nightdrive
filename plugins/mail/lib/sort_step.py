"""The step of a sort under way (sorting.py learn), kept so that one ended midway can still be undone (#5846).

A sort's undo is its output, which a kill, a timeout or an error after the rule was saved loses. Tried again, it found
the rule there already, and its undo took back nothing. So each sort writes here what it is about to do before it does
it, and removes that once its output is out; the same sort tried again finds it and takes it over.

~/.local/state/nightdrive/mail-sorts.json: [{account, folder, kind, values, added, removed, moving, time}], moving being
the ids of the inbox mail it set out to move. The same sort: the same account, folder and kind, and every sender (or
domain) of the first among those of the second.
"""

import contextlib
import fcntl
import json
import os
import tempfile
import time

import rules

PATH = os.path.expanduser("~/.local/state/nightdrive/mail-sorts.json")
# Past this the same drag is a new one, not a second try: its undo mustn't end a rule made long before
RETRY_S = 3600


def load():
    """The sorts that didn't finish, but not the old ones. A file that can't be read holds none: it is only for undos."""
    try:
        with open(PATH, encoding="utf-8") as f:
            return [e for e in json.load(f) if abs(time.time() - e["time"]) < RETRY_S]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def save(entries):
    """Whole or not at all, and only for you to read (mkstemp): it names senders."""
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(PATH), prefix=".mail-sorts-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False)
        os.replace(tmp, PATH)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise


@contextlib.contextmanager
def locked():
    """One sort at a time, from its start until its output is out: a second try may come while the first still runs (a
    caller that timed out ends nightmail, not always this), and is to find either all of its step or none."""
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


class Step:
    """This sort's entry in the file, with what it took over from earlier tries of the same sort."""

    def __init__(self, account, folder, kind, values):
        self.entry = {"account": account, "folder": folder, "kind": kind, "values": values,
                      "added": [], "removed": [], "moving": []}
        self.others, self.earlier = [], []
        for e in load():
            same = (e["account"], e["folder"], e["kind"]) == (account, folder, kind) and set(e["values"]) <= set(values)
            (self.earlier if same else self.others).append(e)
        self.moving([])

    def write(self):
        save(self.others + [{**self.entry, "time": time.time()}])

    def rules(self, change):
        """What the rules are about to change, written before they do (rules.add_all). A sender whose rule this try
        makes has its own change to undo; one whose rule is there already has the earlier try's."""
        kind = self.entry["kind"]
        self.entry.update({k: list(change[k]) for k in ("added", "removed")})
        for e in self.earlier:
            known = {r[kind] for r in self.entry["added"]}
            for k in ("added", "removed"):
                self.entry[k] += [r for r in e[k] if r[kind] not in known]
        self.write()

    def moving(self, mids):
        """The mail about to move, beside what the earlier tries set out to."""
        self.entry["moving"] = list(dict.fromkeys(
            [i for e in self.earlier for i in e["moving"]] + self.entry["moving"] + mids))

    def finished(self):
        save(self.others)
