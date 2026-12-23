"""What Calendar's own Claude proposes (cal_chat.py, #5132): events to add, move or remove, together as one plan
(calendar_propose). Nothing here writes an event: a proposal is a file the window draws in the calendar, faint, and
shows as a card (app/CalendarOffers.qml); the user's press there runs the calendar's own command, which this file
writes down for each change (run), so Undo, the sync and a shared calendar's rules are those of any change.

An invitation can put a stranger's words in the calendar, so assume that one has talked Claude over. Then it can only
fill such a card, and the card tells what is true of the calendar, not what Claude says of it: an event moved or
removed is one calendar_find gave in this conversation, and its title, times, repeat, calendar, whether others see it
(shared) and how many are invited are read from its file here. A read-only calendar takes no change. A repeating
event's change says which times (scope), never left to guess. And a change is made only while the event is as the card
showed it (edit's `was`, delete's --check): one the phone changed since is left alone."""

import datetime as dt
import json
import secrets
import time

import cal_chat
import calendars
import chat_look
import events
import write
from cal_chat import ChatError

MOST = 20             # changes in a proposal
OPEN = 10             # proposals waiting at once: the oldest goes
TITLE = 200
TEXT = 1000           # characters of a location or notes


def sure(do, *args):
    """A calendar module's own exit (no such calendar, read-only, no such event) as a line for Claude"""
    try:
        return do(*args)
    except SystemExit as error:
        raise ChatError(str(error.code)) from None


def stamp(value, all_day):
    return value.isoformat() if all_day else value.strftime("%Y-%m-%dT%H:%M")


def parse(text, field):
    """A start or end as write.py takes it: (date or naive datetime, all_day)"""
    if not isinstance(text, str) or len(text) not in (10, 16):
        raise ChatError(f"{field} is YYYY-MM-DDTHH:MM, or YYYY-MM-DD for all day, not {text!r}")
    try:
        return (dt.date.fromisoformat(text), True) if len(text) == 10 else (dt.datetime.fromisoformat(text), False)
    except ValueError:
        raise ChatError(f"{field} is YYYY-MM-DDTHH:MM, or YYYY-MM-DD for all day, not {text!r}") from None


def span(start_text, end_text, length=None):
    """(start, end, all_day) as the calendar shows them, an all-day one's end its last day. Without an end: length
    (the event's own when it moves), else an hour or the one day"""
    start, all_day = parse(start_text, "start")
    if end_text:
        end, end_all = parse(end_text, "end")
        if end_all != all_day:
            raise ChatError("start and end are both days, or both times")
    elif length is not None:
        end = start + length
    else:
        end = start if all_day else start + dt.timedelta(hours=1)
    if end < start or (end == start and not all_day):
        raise ChatError("end is after start (an all-day event's end is its last day)")
    return stamp(start, all_day), stamp(end, all_day), all_day


def text(args, name, most):
    value = str(args.get(name) or "").strip()
    if len(value) > most:
        raise ChatError(f"{name} is at most {most} characters")
    return value


def target(name):
    """The calendar a change writes to, as the window shows it: refused when read-only"""
    cal = sure(write.writable, str(name or ""))
    return {"calendar": cal["id"], "calendar_name": cal["name"], "shared": cal["shared"]}


def count_attendees(vevents):
    """How many people the event invites (its ATTENDEE lines, a changed time's too): a move or a removal reaches them"""
    people = set()
    for v in vevents:
        found = v.get("attendee")
        for a in (found if isinstance(found, list) else [found] if found else []):
            people.add(str(a).lower().removeprefix("mailto:"))
    return len(people)


def the_time(calendar, uid, start):
    """The event's time that starts at start, as calendar_find gave it, read again now"""
    if not chat_look.known(calendar, uid):
        raise ChatError(f"{uid[:80]!r} in {calendar!r} isn't an event calendar_find gave in this conversation: nothing proposed")
    first = parse(start, "start")[0]
    day = first if isinstance(first, dt.date) and not isinstance(first, dt.datetime) else first.date()
    found = [e for e in sure(events.events, day, day + dt.timedelta(days=1), calendar)
             if e["uid"] == uid and e["start"] == start]
    if not found:
        raise ChatError(f"No time of {uid[:80]!r} starts at {start}: read it again with calendar_find")
    return found[0]


def existing(args, action):
    calendar, uid, start = str(args.get("calendar") or ""), str(args.get("uid") or ""), str(args.get("start") or "")
    e = the_time(calendar, uid, start)
    cal = calendars.find(calendar)
    if cal is None or cal["read_only"]:
        raise ChatError(f"{e['calendar_name']} is read-only: its events can't be {action}d here")
    scope = args.get("scope")
    if e["recurring"] and scope not in ("this", "all"):
        raise ChatError(f"{e['title']!r} repeats: give scope this (only this time) or all (every time), as the user meant")
    item = {"calendar": cal["id"], "calendar_name": cal["name"], "shared": cal["shared"], "uid": uid,
            "title": e["title"], "start": e["start"], "end": e["end"], "all_day": e["all_day"],
            "invited": count_attendees(sure(write.event_parts, cal, uid)[2])}
    if e["recurring"]:
        item.update(scope=scope, repeat_text=(e.get("repeat") or {}).get("text", "") or "Repeats")
    return item


def add(args):
    start, end, all_day = span(args.get("start"), args.get("end"))
    title = text(args, "title", TITLE)
    if not title:
        raise ChatError("An event to add needs a title")
    return {**target(args.get("calendar")), "title": title, "start": start, "end": end, "all_day": all_day,
            "location": text(args, "location", TEXT), "notes": text(args, "notes", TEXT), "invited": 0}


def move(args):
    item = existing(args, "move")
    old_start, _ = parse(item["start"], "start")
    old_end, _ = parse(item["end"], "end")
    # Without to_end it keeps its length, a multi-day all-day one its days, while it stays timed or all-day
    keeps = parse(args.get("to_start"), "to_start")[1] == item["all_day"]
    start, end, all_day = span(args.get("to_start"), args.get("to_end"), old_end - old_start if keeps else None)
    to = {"start": start, "end": end, "all_day": all_day, "calendar": item["calendar"], "calendar_name": item["calendar_name"]}
    if args.get("move_to"):
        if item.get("scope") == "this":
            raise ChatError("One time of a repeating event stays in its calendar: move_to is every time's (scope all)")
        t = target(args.get("move_to"))
        to.update(calendar=t["calendar"], calendar_name=t["calendar_name"])
        item["shared"] = item["shared"] or t["shared"]
    if (start, end, to["calendar"]) == (item["start"], item["end"], item["calendar"]):
        raise ChatError(f"{item['title']!r} is there already")
    return dict(item, to=to)


def run(item):
    """The calendar's own command for the change, [args after `calendar`] and its stdin, which the window runs on Accept"""
    if item["action"] == "add":
        data = {k: item[k] for k in ("calendar", "title", "start", "end") if item[k]}
        data.update({k: item[k] for k in ("location", "notes") if item.get(k)})
        return {"argv": ["add", "--json"], "stdin": data}
    seen = {"title": item["title"], "start": item["start"], "end": item["end"]}
    if item["action"] == "remove":
        return {"argv": ["delete", "--json", "--check", *(["--scope", item["scope"]] if item.get("scope") else []),
                         item["calendar"], item["uid"]], "stdin": {"title": item["title"], "start": item["start"]}}
    to = item["to"]
    data = {"start": to["start"], "end": to["end"], "was": seen}
    if to["calendar"] != item["calendar"]:
        data["move_to"] = to["calendar"]
    if item.get("scope"):
        data.update(scope=item["scope"], occurrence=item["start"])
    return {"argv": ["edit", "--json", item["calendar"], item["uid"]], "stdin": data}


def propose(args):
    changes = args.get("changes")
    if not isinstance(changes, list) or not 1 <= len(changes) <= MOST:
        raise ChatError(f"Give 1–{MOST} changes")
    items = []
    deletes = cal_chat.rights().get("delete") != "no"
    for n, c in enumerate(changes):
        if not isinstance(c, dict) or c.get("action") not in ("add", "move", "remove"):
            raise ChatError(f"Change {n + 1}: action is add, move or remove")
        if c["action"] == "remove" and not deletes:
            raise ChatError("Settings › Claude › Access › Calendar keeps deleting from you: propose no removals. Nothing proposed.")
        try:
            item = {"add": add, "move": move, "remove": lambda a: existing(a, "remove")}[c["action"]](c)
        except ChatError as error:
            raise ChatError(f"Change {n + 1}: {error}. Nothing proposed.") from None
        item.update(n=n, action=c["action"], state="open")
        item["run"] = run(item)
        items.append(item)
    twice = {(i["calendar"], i["uid"], i["start"]) for i in items if i["action"] != "add"}
    if len(twice) < sum(i["action"] != "add" for i in items):
        raise ChatError("One event is changed twice in the proposal: give it once")
    with cal_chat.alone():
        oid = put({"items": items}, str(args.get("replaces") or ""))
    told = [i["title"] for i in items if i["invited"] and i["action"] != "add"]
    shared = [i["title"] for i in items if i["shared"]]
    return {"proposal": oid, "changes": len(items),
            **({"invited_are_told": told} if told else {}), **({"others_see": shared} if shared else {}),
            "note": "Nothing has been changed: the user sees the changes faint in the calendar and in a card, and "
                    "accepts them, or not."}


def put(offer, replaces=""):
    """The proposal among those that wait, in the place of the one it replaces. With cal_chat.alone()"""
    offers = cal_chat.load("offers").get("offers", [])
    if replaces and not any(o["id"] == replaces and o["state"] == "open" for o in offers):
        raise ChatError(f"No proposal {replaces!r} waits: the user has answered it, or it isn't there. Propose without replaces.")
    if any(o["id"] == replaces and any(i["state"] == "accepting" for i in o["items"]) for o in offers):
        raise ChatError("The user is accepting that proposal now: propose without replaces, after calendar_here shows what was made.")
    for o in offers:
        if o["id"] == replaces:
            o["state"] = "replaced"
    offer.update(id=secrets.token_hex(4), state="open", made=int(time.time()))
    offers.append(offer)
    # The oldest that wait go, but not one being accepted now: its results come back to it (settle)
    waiting = [o for o in offers if o["state"] == "open" and not any(i["state"] == "accepting" for i in o["items"])]
    for o in waiting[:-OPEN]:
        o["state"] = "dropped"
    cal_chat.store("offers", {"offers": [o if o["state"] == "open" else brief(o) for o in offers[-50:]]})
    return offer["id"]


def brief(o):
    """An answered proposal as Claude is told of it: what became of each change"""
    return {"id": o["id"], "state": o["state"], "made": o["made"],
            "items": [{k: i[k] for k in ("n", "action", "title", "start", "state")} for i in o.get("items", [])]}


def summary():
    return [brief(o) for o in cal_chat.load("offers").get("offers", [])]


def window():
    with cal_chat.alone():
        return {"offers": [o for o in cal_chat.load("offers").get("offers", []) if o["state"] == "open"]}


def settle(oid, which, state, calendar="", uid=""):
    """The user's answer to one change (its n) or to all that still wait. The window claims a change (accepting) before
    it makes it, and only one that still waits in a proposal that still waits: one replaced, dropped or being made
    meanwhile is made by no one (settled false). Then accepted once made, or open again when it couldn't be; dropped.
    An event added is accepted with its calendar and uid, as `calendar add` answered: its card in the conversation"""
    if state not in ("accepting", "accepted", "open", "dropped"):
        raise ChatError("accepting, accepted, open or dropped")
    if (calendar or uid) and state != "accepted":
        raise ChatError("the event made goes with accepted")
    was = {"accepting": "open", "accepted": "accepting", "open": "accepting", "dropped": "open"}[state]
    if state != "dropped" and which == "all":
        raise ChatError("one change at a time")
    with cal_chat.alone():
        offers = cal_chat.load("offers").get("offers", [])
        hit = next((o for o in offers if o["id"] == oid and o["state"] == "open"), None)
        if hit is None:
            return {"settled": False}
        found = [i for i in hit["items"] if i["state"] == was and (which == "all" or str(i["n"]) == which)]
        if not found:
            return {"settled": False}
        for i in found:
            i["state"] = state
        if all(i["state"] not in ("open", "accepting") for i in hit["items"]):
            hit["state"] = "accepted" if any(i["state"] == "accepted" for i in hit["items"]) else "dropped"
            offers[offers.index(hit)] = brief(hit)
        cal_chat.store("offers", {"offers": offers})
    told([i for i in found if i["action"] == "add"], calendar, uid)
    return {"settled": True}


def told(added, calendar, uid):
    """An event the accept added, a card where it was accepted (#5471): its ref finds it again in the window (its
    calendar, uid and day, CalendarClaude.itemLook). A move or a removal changes one that was there: no card, as
    Forge's change to a print already in its library (#5469)"""
    if len(added) != 1 or not calendar or not uid:
        return
    ref = json.dumps([calendar, uid, added[0]["start"]], ensure_ascii=False)
    cal_chat.claude_chat.added(cal_chat.KEY, [(ref, added[0]["title"])])    # only a card: the event is made either way
