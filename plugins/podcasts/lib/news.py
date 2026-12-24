"""New episodes on the signal bus: podcast.episode (../signals.json), once for each on this computer, whoever fetched it.
Run after a sync that brought a feed (podcasts_rule.py) and after a fetch here.

What was told is kept in the state folder. A podcast seen for the first time is only the baseline, or subscribing would
tell every episode it has; one published over two weeks ago isn't told either (a computer off for a month, a feed that
gives all its episodes new ids), nor one heard already elsewhere. Sending never waits, and with no bus nothing is sent.
"""
import sys
import time
from pathlib import Path

import episodes
import store

sys.path.append(str(Path(__file__).resolve().parents[3] / "config/signals"))
import signal_send  # noqa: E402

SEEN = "seen.json"      # state: {podcast: {episode: the day it was last in the feed}}
FORGET = 60             # days an episode gone from its feed is remembered: a feed may drop one for a while
MOST = 5                # signals for one podcast at a time: more at once is a feed made over, not news


def send(topic, data, key=None):
    """One event to the bus; False when it isn't running"""
    return signal_send.send("podcasts", topic, data, key)


def announce():
    """Sends what is new since the last time; the episodes sent, the oldest first."""
    today = int(time.time() // 86400)
    since, out, now_seen = time.time() - episodes.NEW_DAYS * 86400, [], {}
    with store.locked():        # a sync's and the timer's at once: each episode from one of them
        seen = store.read_state(SEEN)
        for pid in store.ids("subs"):
            all_of_it = episodes.of_podcast(pid)
            if store.read("feeds/%s.json" % pid) is None:       # nothing came yet: no baseline either
                if pid in seen:
                    now_seen[pid] = seen[pid]
                continue
            told = seen.get(pid) or {}
            now_seen[pid] = {**{i: d for i, d in told.items() if today - d < FORGET},
                             **{e["id"].partition("/")[2]: today for e in all_of_it}}
            if pid in seen:
                fresh = [e for e in all_of_it
                         if e["id"].partition("/")[2] not in told and e["published"] >= since and not e["played"]]
                out += reversed(fresh[:MOST])
        store.write_state(SEEN, now_seen)
    for e in out:
        send("podcast.episode", {"id": e["id"], "podcast": e["podcast"], "title": e["title"], "secs": e["secs"],
                                 "published": e["published"]}, key=e["id"])
    return out
