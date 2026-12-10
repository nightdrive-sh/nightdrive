"""Two computers' snippets.json made one, for the Hub's sync (config/hub/lib/snippets_rule.py, #4575).

A snippet is known by its trigger, so the merge goes trigger by trigger from the version both computers last agreed on
(base; none on a first sync, when it is a union):

- added on either side: kept; removed on one side and left as it was on the other: removed;
- changed on one side: that side's text; removed on one and changed on the other: the change stays (an edit beats a
  deletion, as everywhere in the Hub's sync);
- changed on both to different texts: neither is lost. The Hub's keeps the trigger and this computer's becomes a
  snippet of its own beside it, "TRIGGER (host)", which shows in Launcher › Tools › Snippets for the person to keep or
  remove (as Notes' and Tasks' copies do). A copy already there with the same text isn't made again.

A side that isn't a list of snippets (a hand edit gone wrong), or that gives one trigger twice (only a hand edit does),
can't be merged: problem() says why, and the sync neither sends such a file nor takes one from the Hub
(snippets_rule.refuses). Should one meet the merge anyway, this side broken gives None (the sync keeps it aside,
apps.Rule.keep_both), and a broken Hub side gives way to a good one here, as the Hub keeps every version anyway.
"""
import json


def usable(s):
    # As the snippets command's own check: a row it would show and expand
    return isinstance(s, dict) and isinstance(s.get("trigger"), str) and s["trigger"] and isinstance(s.get("text"), str)


def read(data):
    """({trigger: snippet}, None) of a file's bytes, or (None, why it can't be merged). None data (no file): empty."""
    if data is None:
        return {}, None
    try:
        rows = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        return None, "it isn't JSON (%s)" % e
    if not isinstance(rows, list) or not all(map(usable, rows)):
        return None, "it isn't a list of {\"trigger\": text, \"text\": text}"
    out = {}
    for s in rows:
        if s["trigger"] in out:
            # Merged by trigger, one of the two would be lost
            return None, "two snippets have the trigger %r" % s["trigger"]
        out[s["trigger"]] = s
    return out, None


def parse(data):
    """{trigger: snippet} of a file's bytes, None when it can't be merged (problem says why)."""
    return read(data)[0]


def problem(data):
    """Why a file's bytes can't be merged, or None."""
    return read(data)[1]


def dump(snips):
    """The file's bytes, as the snippets command writes it: sorted by trigger, two spaces, a line break at the end."""
    rows = sorted(snips.values(), key=lambda s: s["trigger"])
    return (json.dumps(rows, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def copy_trigger(trigger, host, out, snip):
    """The trigger this computer's side of a conflict goes under: "TRIGGER (host)", "TRIGGER (host 2)" … the first
    that is free or already holds the same text."""
    n = 1
    while True:
        name = "%s (%s)" % (trigger, host if n == 1 else "%s %d" % (host, n))
        there = out.get(name)
        if there is None or there.get("text") == snip["text"]:
            return name
        n += 1


def merge(base, mine, theirs, host):
    """bytes of the merged file, or None when this side can't be read. base None: no agreed version."""
    b, m, t = parse(base) or {}, parse(mine), parse(theirs)
    if m is None:
        return None
    if t is None:
        return dump(m)
    out, mine_copies = {}, []
    for k in sorted(set(m) | set(t)):
        sm, st, sb = m.get(k), t.get(k), b.get(k)
        if sm is not None and st is not None:
            if sm == st or sm == sb:
                out[k] = st
            elif st == sb:
                out[k] = sm
            else:
                out[k] = st
                if sm.get("text") != st.get("text"):
                    mine_copies.append(sm)      # after the loop: the copy's name mustn't take a trigger of either side
        elif sm is not None:
            # Not on the Hub: added here, or removed there (kept only when it changed here since)
            if sb is None or sm != sb:
                out[k] = sm
        elif st is not None:
            if sb is None or st != sb:
                out[k] = st
    for sm in mine_copies:
        name = copy_trigger(sm["trigger"], host, out, sm)
        out[name] = dict(sm, trigger=name)
    return dump(out)
