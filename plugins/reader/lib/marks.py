"""The stories' marks in state.json: read, saved and later ({story: when it was put there}), with when each was last changed
(#6375). The Hub's sync needs that time for a mark taken away too, or it would come back from another device (merge.py):

    state["at"] = {read|saved|later: {story: ms}}       a story here but not among the marks was taken out then

A state.json from before has none: a mark there counts as changed when it was made. Functions on the state, which the
caller loads and saves under store.locked()."""
import time

import merge


def at(state, key, iid):
    """When the mark was last changed (ms), or None when nothing is known of it."""
    noted, put = state.get("at", {}).get(key, {}).get(iid), state.get(key, {}).get(iid)
    known = [x for x in (noted, int(put * 1000) if put else None) if x is not None]     # put: also by an older Reader
    return max(known) if known else None


def put(state, key, iid, on, now=None, since=0):
    """Marks a story, or takes the mark away. since: when it was put there, for one put back (an undo); one there
    already keeps its own. The change counts as made now either way, also when it changes nothing here: another device
    may have the story the other way round, and this is the user's latest word."""
    now = now or time.time()
    changed = merge.stamp(now, at(state, key, iid))
    bag = state.setdefault(key, {})
    if on:
        bag.setdefault(iid, int(since or now))
    else:
        bag.pop(iid, None)
    state.setdefault("at", {}).setdefault(key, {})[iid] = changed


def get(state, iid):
    """The story's marks as merge.py has them: {key: [t, at]}, t 0 for one taken away."""
    out = {}
    for key in merge.KEYS:
        changed = at(state, key, iid)
        if changed is not None:
            out[key] = [state.get(key, {}).get(iid, 0), changed]
    return out


def take(state, iid, mark):
    """Another device's marks where they were changed later; whether any was."""
    mine, news = get(state, iid), False
    for key, (t, changed) in merge.join_mark(mine, mark).items():
        if mine.get(key) == [t, changed]:
            continue
        bag = state.setdefault(key, {})
        if t:
            bag[iid] = t
        else:
            bag.pop(iid, None)
        state.setdefault("at", {}).setdefault(key, {})[iid] = changed
        news = True
    return news


def every(state):
    """The stories with any mark, or one taken away."""
    return set().union(*(state.get(k, {}) for k in merge.KEYS), *state.get("at", {}).values())


def taken_out(state, iid):
    """Whether the story was in Saved or Read later and was taken out, rather than nothing being known of it."""
    m = get(state, iid)
    return bool({"saved", "later"} & set(m)) and not merge.kept(m)


def tidy(state, here, now=None):
    """Forgets the read marks of stories no longer here, and what was taken away, once every device has dropped the story
    (merge.KEEP). Not before: a mark from another device may come ahead of its story, which this one hasn't fetched."""
    now = now or time.time()
    left = {i: merge.fresh(m, now) for i, m in ((i, get(state, i)) for i in every(state) if i not in here)}
    state["read"] = {i: t for i, t in state.get("read", {}).items() if i in here or "read" in left[i]}
    state["at"] = {k: {i: t for i, t in state.get("at", {}).get(k, {}).items()
                       if i in state.get(k, {}) or i in here or k in left[i]} for k in merge.KEYS}


def opens(state):
    """{feed: how many of its stories were opened}, on every device together."""
    out = dict(state.get("opens", {}))
    for theirs in state.get("opens_elsewhere", {}).values():
        for fid, n in theirs.items():
            out[fid] = out.get(fid, 0) + n
    return out
