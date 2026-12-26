"""When the user's phone arrives at a place or leaves one (#5790, plan #5788): the rules only, as place_rules.py is for
the computer's Wi-Fi. The phone watches a circle around each place that has a centre (Companion's region monitoring) and
says only that it came in or went out, never where it is; place_report.py takes what it says and keeps the state. A
computer that stays at home tells of the phone in the same way, as a teller of its own (place_near_watch.py, #6003).

The computer may stay at home while its user goes: so a phone's arrival counts with the computer there all along, and
either one is enough. Kept per phone in the state (phones → device → {name, seen, places: {place: the entry below}}):
  here, arrived, left    in the circle now, and when it last came and went (Unix, the phone's clock)
  made                   its newest report's time: one that comes twice, or late behind a newer one, does nothing
  quiet                  its arrival wasn't told, being back too soon
  missed                 the phone itself said it was out, its leaving not heard yet
  told_arrive, told_leave   when it was told, by its own time; the Wi-Fi's entries (place_rules.py) have them too

- Arriving: back after AWAY. Much shorter than the Wi-Fi's 2 h, which is for a lid closed over lunch: a phone that says
  it was out was out, and an hour's shopping ends in coming home. AWAY only keeps a phone at the circle's edge quiet.
- Leaving: at once (the phone itself waits until it is well out), but for one that was back too soon to be told.
- The same arrival by the phone and the Wi-Fi is told once, by whichever comes first; SAME is how far apart they may be
  (a geofence can be minutes late). arrived_already and left_already ask that for the Wi-Fi.
- Two tellers of the phone (the app's circle, a computer that notices it) may be further apart: it reached the yard at six
  and its Wi-Fi at seven. The other's arrival since this one last saw it go, with the phone still there, is this
  arrival (#5736); a leaving the same way.
- A place the state doesn't know for this phone takes its first report as it is: crossing the edge is a crossing.
  What the phone finds as it starts to watch (watch) is no crossing, and tells nothing.
- A phone not heard of in GONE is forgotten: a reinstalled app or a new phone has another id, and the old one would
  stay at home for ever. Where "the phone" is, is the phone's that crossed last (here).
"""

AWAY = 10 * 60            # s out before coming back counts as arriving
SAME = 15 * 60            # s between the phone's and the Wi-Fi's word of one arrival or leaving
GONE = 14 * 24 * 3600     # s: the app says what it watches each time it is opened, and its crossings meanwhile
OLD = 24 * 3600           # s: a report older than this (the computer was off) only changes the state


def phones(state):
    p = state.get("phones")
    return p if isinstance(p, dict) else {}


def entries(state, name):
    """Each phone's entry of a place."""
    return [p["places"][name] for p in phones(state).values() if name in p.get("places", {})]


def watched(state):
    """The places some phone watches."""
    return {n for p in phones(state).values() for n in p.get("places", {})}


def here(state, names):
    """The places the phone is at, in the order of names: the one that crossed last, as an iPad may stay at home."""
    last = max((p.get("places", {}) for p in phones(state).values()), default={},
               key=lambda places: max((e.get("made", 0) for e in places.values()), default=0))
    return [n for n in names if last.get(n, {}).get("here")]


def tidy(state, names, now):
    """The phones' places follow places.json: a removed one goes, and a phone with none left or long silent."""
    for device, p in list(phones(state).items()):
        if now - p.get("seen", now) > GONE:
            del state["phones"][device]
            continue
        for n in [n for n in p.get("places", {}) if n not in names]:
            del p["places"][n]
        if not p.get("places"):
            del state["phones"][device]


def forget(state, name):
    """A place whose circle moved: where the phones are is asked anew."""
    for p in phones(state).values():
        p.get("places", {}).pop(name, None)


def watch(state, device, title, places, now):
    """The phone's list of what it watches, [(name, here)], in place of its last one. A place new to it is taken as it is.
    One known is put right where the phone says otherwise (a crossing that never got here), still untold: the crossing
    may be on its way, and counts when it comes."""
    old, new = phones(state).get(device, {}).get("places", {}), {}
    for n, there in places:
        e = new[n] = old.get(n) or {"here": there, "arrived": now if there else None, "left": None, "made": now}
        if e["here"] != there:
            e.update(here=there, missed=not there)
    if new:
        state.setdefault("phones", {})[device] = {"name": title, "seen": now, "places": new}
    else:
        phones(state).pop(device, None)


def _others(state, name, mine):
    wifi = (state.get("places") or {}).get(name)
    return [e for e in entries(state, name) + ([wifi] if wifi else []) if e is not mine]


def _told_by_phone(state, name, mine, event, since):
    """Whether another teller of the phone told this same crossing, however long ago: since this one saw the opposite."""
    here, key = event == "arrive", "told_" + event
    return bool(since) and any(e.get("here") == here and (e.get(key) or 0) >= since
                               for e in entries(state, name) if e is not mine)


def report(state, device, name, event, made, now, left=None):
    """report_whole's word of telling alone."""
    return report_whole(state, device, name, event, made, now, left)[0]


def report_whole(state, device, name, event, made, now, left=None):
    """One crossing: event "arrive" or "leave" at made. left: when the phone went out before this arrival, as a leaving
    the computer never heard of (it was off) is known only from it. → (whether it is to be told, the crossing {event,
    made, left?, arrived?} when it counts, told or not, else None: rules_hub.pass_on)."""
    state.setdefault("phones", {})
    phone = state["phones"].setdefault(device, {"name": "", "places": {}})
    phone["seen"] = now
    e = phone["places"].get(name)
    fresh = e is None
    if fresh:
        e = phone["places"][name] = {"here": event != "arrive", "arrived": None, "left": None, "made": 0}
    made = min(made, now)           # a phone's clock ahead of this one's
    if made <= e["made"]:
        return False, None
    if event == "arrive":
        since = max(filter(None, (left, e["left"])), default=None)
        if e["here"] and not (since and since > (e["arrived"] or 0)):
            return False, None      # there already, and it never went
        back = bool(since) and made - since < AWAY
        e.update(here=True, arrived=made, left=since, made=made, quiet=back, missed=False)
        tell, opposite = not back, {"left": since}
    else:
        gone = e["here"] or e.get("missed")
        tell, opposite = gone and not (e.get("quiet") and made - (e["arrived"] or 0) < AWAY), {"arrived": e["arrived"]}
        e.update(here=False, left=made, made=made, missed=False)
    key = "told_" + event
    crossing = {"event": event, "made": made, **{k: v for k, v in opposite.items() if v}} if tell else None
    if (not tell or now - made > OLD or any((o.get(key) or 0) >= made - SAME for o in _others(state, name, e))
            or _told_by_phone(state, name, e, event, next(iter(opposite.values())))):
        return False, crossing
    e[key] = made
    return True, crossing


def arrived_already(state, name, last_seen):
    """Whether a phone still there told this arrival while the computer was away from the place (since last_seen)."""
    return any(e.get("here") and (e.get("told_arrive") or 0) >= max(1, (last_seen or 0) - SAME)
               for e in entries(state, name))


def left_already(state, name, last_seen):
    """Whether a phone still away told this leaving, about when the computer's network went (last_seen) or after."""
    return any(not e.get("here") and (e.get("told_leave") or 0) >= max(1, (last_seen or 0) - SAME)
               for e in entries(state, name))
