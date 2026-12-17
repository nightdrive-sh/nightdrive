"""Two computers' edits of one message.json, merged (the Hub, #3513).

A message is written by its sender (post, update, revert) and marked by the user anywhere (read, archived, a task
made from it). When two devices changed it since they last agreed (base), each field is taken from the side that
changed it; when both changed one:

- the sender's fields (title, body, attachments, actions, …): the side with the newer `updated`, as one whole, so
  a message's text and its files never come from two different updates;
- read: read wins (read anywhere is read), at its first time; but an update on one side makes it news again
  (store.update clears read), so the newer update's null stands;
- archived_at: archived wins, at its first time;
- made: a task's number wins over none.

Pure (bytes in, bytes out) so the phone's copy can follow the same rules (#4075). Fields this version doesn't know
follow the sender's rule.
"""
import json

MARKS = ("read", "archived_at", "made")


def _load(data):
    msg = json.loads(data.decode("utf-8"))
    if not isinstance(msg, dict):
        raise ValueError("not a message")
    return msg


def _first(a, b):
    """The earlier of two times (ISO strings with the same offset sort as text), whichever is set."""
    return min(x for x in (a, b) if x) if (a or b) else None


def merge_msg(base, mine, theirs):
    """The merged message (dicts)."""
    mine_news = mine.get("updated") != base.get("updated")
    theirs_news = theirs.get("updated") != base.get("updated")
    # The sender's side: whole from one of them
    if mine_news and theirs_news:
        content = mine if (mine.get("updated") or "", 1) > (theirs.get("updated") or "", 0) else theirs
    elif mine_news:
        content = mine
    elif theirs_news:
        content = theirs
    else:
        content = None
    out = {}
    keys = list(dict.fromkeys([*mine, *theirs, *base]))     # the file's own order, for a readable diff
    for k in keys:
        if k in MARKS:
            continue
        if content is not None:
            if k in content:
                out[k] = content[k]
            continue
        # Neither updated: a field changed on one side only (or the same on both) is that side's
        m, t, b = mine.get(k), theirs.get(k), base.get(k)
        v = m if m != b else t
        if v is not None or k in mine or k in theirs:
            out[k] = v
    for k in [k for k in keys if k in MARKS]:
        b, m, t = base.get(k), mine.get(k), theirs.get(k)
        if m == b:
            v = t
        elif t == b:
            v = m
        elif k == "made":
            v = m if m is not None else t
        else:
            v = _first(m, t)
        out[k] = v
    if content is not None and out.get("read") and content.get("read") is None:
        # The newer update made it news again: unread, unless that side read it after its update
        out["read"] = None
    return out


def merge(base, mine, theirs):
    """merge_msg on the files' bytes; None when one of them isn't a message (the sync keeps both then)."""
    try:
        b, m, t = _load(base), _load(mine), _load(theirs)
    except (ValueError, UnicodeDecodeError):
        return None
    out = merge_msg(b, m, t)
    return (json.dumps(out, ensure_ascii=False, indent=1, sort_keys=False) + "\n").encode("utf-8")
