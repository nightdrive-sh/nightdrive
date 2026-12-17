"""`nightdrive sync`'s three-way merge of one settings file (#3359, docs/sync.md › File format): what two machines
changed since the version both last had (base) becomes one file, and what both changed to different values is a
conflict, shown and picked, never guessed.

- JSON is merged key by key, objects inside the same way: changes to different keys merge by themselves, even keys
  next to each other, which a line merge would take for a conflict. A list is one value, except the lists in SETS,
  whose order means nothing (the bar's hidden modules): what either side added or removed.
- Any other file is merged line by line, as git does (`git merge-file`); a conflict there is the whole file.
- A file deleted on one side and changed on the other is a conflict too: keeping the change would bring back what the
  other machine deleted, deleting it would lose the change.
- base None: no version both had (two machines' first settings, unrelated histories). JSON merges from an empty
  object, so only the keys both set to different values conflict.

Pure functions over bytes, for ndsync.py and its tests; `pick(conflict)` answers each conflict with "here", "there"
or None (stop: the conflict is returned); "unknown" leaves UNKNOWN in its place (a virtual base's).
"""
import json
import os
import subprocess
import tempfile

# Lists merged as sets, by file and key path (docs/sync.md: "a list of things that has no order")
SETS = {
    "bar.json": {("hidden",)},
    "home.json": {("favorites",)},      # Home's pinned devices: a new one goes last on each machine anyway
}
MISSING = object()      # a key, or a file, that one side hasn't got
# A value the bases of a criss-cross couldn't agree on (pick's "unknown", ndsync.merge_two's virtual base): equal to
# no side's, so a change of it on either side is a conflict. Not valid JSON on its own: a whole file of it is too.
UNKNOWN = "\0ndsync: the bases disagree"


class Conflict:
    """The same setting changed to two values: file, key (a tuple, () for the whole file), and the three values
    (MISSING where it isn't there). here is this machine's, there the other's."""

    def __init__(self, file, key, base, here, there):
        self.file, self.key, self.base, self.here, self.there = file, key, base, here, there

    def name(self):
        return " › ".join((self.file,) + tuple(str(k) for k in self.key))

    def as_json(self):
        return {"file": self.file, "key": list(self.key), "here": show(self.here), "there": show(self.there),
                "name": self.name()}


def show(v):
    """A value as a person reads it: JSON, a file's text, or "(not set)"."""
    if v is MISSING:
        return "(not set)"
    if isinstance(v, (bytes, bytearray)):
        return v.decode("utf-8", "replace")
    return json.dumps(v, ensure_ascii=False)


def dumps(v):
    """The text ndsettings writes (keys sorted, two-space indent, a newline at the end), so a merged file reads as one
    written by hand would."""
    return (json.dumps(v, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def _set_merge(base, here, there):
    """here's order, without what there removed, then what there added."""
    base = base if isinstance(base, list) else []
    out = [x for x in here if not (x in base and x not in there)]
    out += [x for x in there if x not in base and x not in out]
    seen = []
    for x in out:
        if x not in seen:
            seen.append(x)
    return seen


def merge_value(file, key, base, here, there, pick, conflicts):
    """The merged value of one key (MISSING: not set). Conflicts that pick leaves open are appended to conflicts, here's
    value standing in for them so the rest can still be looked at."""
    if here == there:
        return here
    if base == here:
        return there
    if base == there:
        return here
    if isinstance(here, dict) and isinstance(there, dict) and (base is MISSING or isinstance(base, dict)):
        b = base if isinstance(base, dict) else {}
        out = {}
        for k in sorted(set(b) | set(here) | set(there)):
            v = merge_value(file, key + (k,), b.get(k, MISSING), here.get(k, MISSING), there.get(k, MISSING),
                            pick, conflicts)
            if v is not MISSING:
                out[k] = v
        return out
    if key in SETS.get(file, ()) and isinstance(here, list) and isinstance(there, list):
        return _set_merge(base, here, there)
    c = Conflict(file, key, base, here, there)
    side = pick(c)
    if side == "unknown":
        return UNKNOWN
    if side == "there":
        return there
    if side != "here":
        conflicts.append(c)
    return here


def _text_merge(base, here, there):
    """git merge-file's answer: (merged bytes, clean?)."""
    with tempfile.TemporaryDirectory(prefix="ndsync-") as d:
        paths = []
        for name, data in (("here", here), ("base", base or b""), ("there", there)):
            p = os.path.join(d, name)
            with open(p, "wb") as f:
                f.write(data)
            paths.append(p)
        r = subprocess.run(["git", "merge-file", "-p", "-q"] + paths, capture_output=True)
    return r.stdout, r.returncode == 0


def _json(data):
    try:
        v = json.loads(data)
    except ValueError:
        return MISSING
    return v


def merge_file(file, base, here, there, pick=lambda c: None):
    """(merged bytes or None for deleted, [open conflicts]) of one file; base, here and there are bytes or None (no
    such file on that side)."""
    if here == there:
        return here, []
    if base == here:
        return there, []
    if base == there:
        return here, []
    conflicts = []
    if here is not None and there is not None:
        if file.endswith(".json"):
            h, t = _json(here), _json(there)
            b = _json(base) if base is not None else MISSING
            if h is not MISSING and t is not MISSING and (base is None or b is not MISSING):
                if isinstance(h, dict) and isinstance(t, dict):
                    v = merge_value(file, (), b if isinstance(b, dict) else MISSING, h, t, pick, conflicts)
                    return dumps(v), conflicts
        else:
            merged, clean = _text_merge(base, here, there)
            if clean:
                return merged, []
    # The whole file: deleted on one side and changed on the other, a text conflict, or JSON that doesn't parse
    c = Conflict(file, (), MISSING if base is None else base, MISSING if here is None else here,
                 MISSING if there is None else there)
    side = pick(c)
    if side == "unknown":
        return UNKNOWN.encode(), []
    if side == "there":
        return there, []
    if side != "here":
        conflicts.append(c)
    return here, conflicts


def put_back(old, new, key):
    """new (a file's bytes or None) with old's value of one key in it, or old itself for the whole file's key ()."""
    if not key:
        return old
    o, n = ({} if x is None else _json(x) for x in (old, new))
    if not isinstance(n, dict):
        return new
    at = n
    for k in key[:-1]:
        o = o.get(k) if isinstance(o, dict) else None
        at = at.setdefault(k, {})
        if not isinstance(at, dict):
            return new
    v = o.get(key[-1], MISSING) if isinstance(o, dict) else MISSING
    if v is MISSING:
        at.pop(key[-1], None)
    else:
        at[key[-1]] = v
    return dumps(n)


def changes(file, old, new):
    """What changed in one file as lines a person reads: "theme.json › color: violet → blue", key by key for JSON."""
    if old == new:
        return []
    o = _json(old) if old is not None else MISSING
    n = _json(new) if new is not None else MISSING
    if file.endswith(".json") and isinstance(o if o is not MISSING else {}, dict) and \
            isinstance(n if n is not MISSING else {}, dict) and (old is None or o is not MISSING) and \
            (new is None or n is not MISSING):
        out = []
        _walk(file, (), {} if o is MISSING else o, {} if n is MISSING else n, out)
        return out
    if old is None:
        return ["%s: new" % file]
    if new is None:
        return ["%s: deleted" % file]
    return ["%s: changed" % file]


def _walk(file, key, o, n, out):
    for k in sorted(set(o) | set(n)):
        a, b = o.get(k, MISSING), n.get(k, MISSING)
        if a == b:
            continue
        if isinstance(a, dict) and isinstance(b, dict):
            _walk(file, key + (k,), a, b, out)
        else:
            name = " › ".join((file,) + tuple(str(x) for x in key + (k,)))
            out.append("%s: %s → %s" % (name, _short(a), _short(b)))


def _short(v, width=60):
    s = show(v)
    return s if len(s) <= width else s[:width - 1] + "…"
