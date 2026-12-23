"""The step of a sort under way (sorting.py learn), kept so that one ended midway can still be undone (#5846).

A sort's undo is its output, which a kill, a timeout or an error after the rule was saved loses. Tried again, it found
the rule there already, and its undo took back nothing. So each sort writes here what it is about to do before it does
it, and removes that once its output is out; the same sort tried again finds it and takes it over.

~/.local/state/nightdrive/mail-sorts.json: [{account, folder, kind, idents, values, added, removed, moving, time}],
moving being {id: sender} of the inbox mail it set out to move. The same sort: the same account, folder and kind, and
the same mail asked for (a thread's sender may be another by now) or all its senders (or domains) among this one's.
With only some of them there, theirs is taken over and the rest waits for its own second try.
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


def under(kind, value, address):
    d = rules.domain(address)
    return address == value if kind == "sender" else d == value or d.endswith("." + value)


def split(e, values):
    """An entry in two: what is of the values, and the rest."""
    kind = e["kind"]

    def part(mine):
        return {**e, "values": [v for v in e["values"] if (v in values) == mine],
                **{k: [r for r in e[k] if (r[kind] in values) == mine] for k in ("added", "removed")},
                "moving": {i: a for i, a in e["moving"].items() if any(under(kind, v, a) for v in values) == mine}}
    return part(True), part(False)


class Step:
    """This sort's entry in the file, with what it took over from earlier tries of the same sort."""

    def __init__(self, account, folder, kind, idents, values):
        self.entry = {"account": account, "folder": folder, "kind": kind, "idents": idents, "values": values,
                      "added": [], "removed": [], "moving": {}}
        self.others, self.earlier = [], []
        self.whole = True       # the output has all of the undo: the entry can go
        for e in load():
            if (e["account"], e["folder"], e["kind"]) != (account, folder, kind) or (
                    set(e["idents"]) != set(idents) and not set(e["values"]) & set(values)):
                self.others.append(e)
            elif set(e["idents"]) == set(idents) or set(e["values"]) <= set(values):
                self.earlier.append(e)
            else:
                mine, rest = split(e, values)
                self.earlier.append(mine)
                self.others.append(rest)
        for e in self.earlier:
            self.entry["values"] = list(dict.fromkeys(self.entry["values"] + e["values"]))
            self.entry["moving"].update(e["moving"])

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

    def moving(self, senders):
        """The mail about to move ({id: sender}), beside what the earlier tries set out to, written before it does."""
        self.entry["moving"].update(senders)
        self.write()

    def finished(self):
        if self.whole:
            save(self.others)
